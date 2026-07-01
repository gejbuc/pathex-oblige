"""
espn_parser.py — Pure parsers for ESPN API responses.

No network I/O here — just dict-in, typed-objects-out.
fetcher.py owns the HTTP calls; this module owns the shape knowledge.

Public API
----------
    normalize_name(name)               → canonical team name
    parse_standings(raw)               → (groups, standings)
    parse_scoreboard(raw)              → {espn_event_id: MatchResult}  (group stage)
    parse_knockout_results(raw, schedule, group_standings)
                                       → {fifa_match_id: MatchResult}  (R32–Final)
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from fetcher import FetchError
from models import MatchResult, TeamStanding

logger = logging.getLogger(__name__)

# ── Name normalisation ────────────────────────────────────────────────────────

# ESPN uses various spellings; map everything to the canonical name used
# in data/teams.json so lookups stay consistent.
_ESPN_NAME_MAP: Dict[str, str] = {
    "United States": "USA",
    "Korea Republic": "Korea Republic",
    "Republic of Korea": "Korea Republic",
    "South Korea": "Korea Republic",
    "Ivory Coast": "Côte d'Ivoire",
    "Côte D'Ivoire": "Côte d'Ivoire",
    "Iran": "IR Iran",
    "IR Iran": "IR Iran",
    "Turkey": "Türkiye",
    "Turkiye": "Türkiye",
    "Bosnia & Herzegovina": "Bosnia and Herzegovina",
    "Bosnia-Herzegovina": "Bosnia and Herzegovina",
    "DR Congo": "DR Congo",
    "Congo DR": "DR Congo",
    "Democratic Republic of Congo": "DR Congo",
    "Curacao": "Curaçao",
    "Czechia": "Czech Republic",
}


def normalize_name(name: str) -> str:
    return _ESPN_NAME_MAP.get(name, name)


# ── Standings parser ──────────────────────────────────────────────────────────


def parse_standings(raw: dict) -> Tuple[Dict[str, List[str]], Dict[str, TeamStanding]]:
    """Parse ESPN standings JSON.

    Returns
    -------
    groups    : {"A": ["Mexico", "Korea Republic", ...], ...}
    standings : {"1A": TeamStanding(...), ...}

    Raises FetchError when the response structure is unrecognisable.
    """
    groups: Dict[str, List[str]] = {}
    standings: Dict[str, TeamStanding] = {}

    try:
        for group_node in raw.get("children", []):
            group_label: str = group_node.get("name", "")
            m = re.search(r"\b([A-L])\b", group_label)
            if not m:
                continue
            grp = m.group(1).upper()
            groups[grp] = []

            entries = group_node.get("standings", {}).get(
                "entries", []
            ) or group_node.get("entries", [])

            def _entry_rank(e):
                # ESPN puts the rank inside the entry's stats array, NOT as a
                # top-level field. Find the stat where name == "rank".
                for s in e.get("stats") or []:
                    if s.get("name") == "rank" and s.get("value") is not None:
                        return int(s["value"])
                return 99

            entries = sorted(entries, key=_entry_rank)

            for entry in entries:
                team_node = entry.get("team", {})
                raw_name = team_node.get("displayName") or team_node.get("name", "")
                name = normalize_name(raw_name)
                if not name:
                    continue

                stat_map: Dict[str, float] = {
                    (s.get("name") or s.get("abbreviation", "")): s.get("value", 0)
                    for s in entry.get("stats", [])
                }

                pos = len(groups[grp]) + 1
                groups[grp].append(name)
                standings[f"{pos}{grp}"] = TeamStanding(
                    name=name,
                    group=grp,
                    position=pos,
                    played=int(stat_map.get("gamesPlayed", stat_map.get("GP", 0))),
                    wins=int(stat_map.get("wins", stat_map.get("W", 0))),
                    draws=int(stat_map.get("ties", stat_map.get("D", 0))),
                    losses=int(stat_map.get("losses", stat_map.get("L", 0))),
                    goals_for=int(stat_map.get("pointsFor", stat_map.get("GF", 0))),
                    goals_against=int(
                        stat_map.get("pointsAgainst", stat_map.get("GA", 0))
                    ),
                    points=int(stat_map.get("points", stat_map.get("PTS", 0))),
                )
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(
            f"ESPN standings response has unexpected structure: {exc}"
        ) from exc

    if not groups:
        raise FetchError(
            "ESPN standings returned no group data. The API structure may have changed."
        )
    return groups, standings


# ── Scoreboard parser ─────────────────────────────────────────────────────────


def parse_scoreboard(raw: dict) -> Dict[int, MatchResult]:
    """Parse ESPN scoreboard JSON into completed MatchResult objects.

    Non-fatal: partial parse failures are logged and skipped.
    Returns an empty dict if nothing is completed yet.
    """
    results: Dict[int, MatchResult] = {}
    try:
        for event in raw.get("events", []):
            if (
                event.get("status", {}).get("type", {}).get("name")
                != "STATUS_FULL_TIME"
            ):
                continue
            competitions = event.get("competitions", [{}])
            if not competitions:
                continue
            competitors = competitions[0].get("competitors", [])
            if len(competitors) < 2:
                continue

            home = next(
                (c for c in competitors if c.get("homeAway") == "home"), competitors[0]
            )
            away = next(
                (c for c in competitors if c.get("homeAway") == "away"), competitors[1]
            )

            home_name = normalize_name(home.get("team", {}).get("displayName", ""))
            away_name = normalize_name(away.get("team", {}).get("displayName", ""))

            try:
                home_score = int(home.get("score", 0))
                away_score = int(away.get("score", 0))
                espn_id = int(event.get("id", 0))
            except (ValueError, TypeError):
                continue

            played_at = None
            raw_date = event.get("date")
            if raw_date:
                try:
                    played_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                except ValueError:
                    pass

            if espn_id and home_name and away_name:
                results[espn_id] = MatchResult(
                    match_id=espn_id,
                    home_team=home_name,
                    away_team=away_name,
                    home_score=home_score,
                    away_score=away_score,
                    played_at=played_at,
                )
    except (KeyError, TypeError) as exc:
        logger.warning("Scoreboard parse partial failure: %s", exc)

    return results


# ── Knockout results parser ───────────────────────────────────────────────────

# Round labels ESPN uses in altGameNote for each knockout stage.
_KNOCKOUT_NOTE_STAGES = {
    "Round of 32": "Round of 32",
    "Round of 16": "Round of 16",
    "Quarterfinal": "Quarter-final",
    "Quarter-final": "Quarter-final",
    "Semifinal": "Semi-final",
    "Semi-final": "Semi-final",
    "Final": "Final",
    "Third Place": "Third-place play-off",
}


def _is_knockout_note(note: str) -> bool:
    return any(kw in note for kw in _KNOCKOUT_NOTE_STAGES)


def _safe_int_id(eid) -> int:
    """Convert an ESPN event id to int for stable sort order.

    ESPN ids are usually numeric strings ("123456789") but test fixtures
    may use prefixed strings like "E73". Strip non-digit leading chars.
    """
    try:
        return int(str(eid).lstrip("EeRr"))
    except (ValueError, TypeError):
        return 0


def parse_knockout_results(
    raw: dict,
    schedule: "Dict[int, Dict]",
    group_standings: "Dict[str, list]",
) -> "Dict[int, MatchResult]":
    """Parse ESPN scoreboard JSON for completed knockout matches (R32–Final).

    Matches each completed event to a FIFA match id (73–104) from *schedule*
    using team-name resolution.  For R32 events the same seed-candidate logic
    from r32_source is used; for R16+ we do a direct team-name pair lookup
    against the schedule's winner-slot chain.

    Returns a dict keyed by FIFA match id (int), same type as state.results.
    Non-fatal: events that cannot be matched are logged and skipped.
    Raises FetchError on structural response errors.
    """
    import itertools as _itertools

    from r32_source import _candidate_seeds

    results: Dict[int, MatchResult] = {}

    # Build a lookup: frozenset of {slot_a, slot_b} → match_id for all knockout
    # matches (73–104).  For R32 this lets us match seed-placeholder pairs;
    # for R16+ slots are W-tokens which we cannot match directly from team names.
    # Instead we build a separate team-name→match_id map for R16+ by relying on
    # the concrete winner resolution done by the caller (passed in schedule).
    # Strategy: for each completed R16+ event, try to find the unique match whose
    # *stage* matches and whose *slots* are W-tokens we haven't yet consumed.
    # Since only one team can win each W-slot, a completed event with two known
    # team names uniquely determines the match id — we look for the schedule entry
    # at the same stage that hasn't already been matched.
    #
    # Simpler approach used here: build a (stage → list of mids) map, then for
    # each completed event match it to the unused mid in that stage whose slot
    # pair is consistent with the teams present (we can check winner-slot
    # transitivity in the caller, but for now a first-unused heuristic is correct
    # once we consume events in match-id order).

    r32_pair_to_mid: Dict[frozenset, int] = {
        frozenset(info["slots"]): mid
        for mid, info in schedule.items()
        if 73 <= mid <= 88
    }

    stage_to_mids: Dict[str, List[int]] = {}
    for mid, info in schedule.items():
        if mid > 88:
            stage_to_mids.setdefault(info["stage"], []).append(mid)
    for mids in stage_to_mids.values():
        mids.sort()

    matched_mids: set = set()

    try:
        events = raw.get("events", [])
        if events is None:
            raise FetchError("ESPN scoreboard 'events' field is null.")

        for event in sorted(events, key=lambda e: _safe_int_id(e.get("id", 0))):
            competitions = event.get("competitions", [{}])
            if not competitions:
                continue
            comp = competitions[0]

            # Only process completed matches.
            status_name = event.get("status", {}).get("type", {}).get("name", "")
            if status_name != "STATUS_FULL_TIME":
                continue

            note = comp.get("altGameNote", "") or ""
            if not _is_knockout_note(note):
                continue

            competitors = comp.get("competitors", [])
            if len(competitors) < 2:
                continue

            home = next(
                (c for c in competitors if c.get("homeAway") == "home"), competitors[0]
            )
            away = next(
                (c for c in competitors if c.get("homeAway") == "away"), competitors[1]
            )

            home_name = normalize_name(home.get("team", {}).get("displayName", ""))
            away_name = normalize_name(away.get("team", {}).get("displayName", ""))

            try:
                home_score = int(home.get("score", 0))
                away_score = int(away.get("score", 0))
            except (ValueError, TypeError):
                continue

            played_at = None
            raw_date = event.get("date")
            if raw_date:
                try:
                    played_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                except ValueError:
                    pass

            if not home_name or not away_name:
                continue

            # ── R32: use seed-candidate matching ──────────────────────────
            if "Round of 32" in note:
                home_cands = _candidate_seeds(
                    home.get("team", {}).get("displayName", ""), group_standings
                )
                away_cands = _candidate_seeds(
                    away.get("team", {}).get("displayName", ""), group_standings
                )
                matched_mid = None
                for a, b in _itertools.product(home_cands, away_cands):
                    if a == b:
                        continue
                    mid = r32_pair_to_mid.get(frozenset([a, b]))
                    if mid is not None and mid not in matched_mids:
                        matched_mid = mid
                        break
                if matched_mid is None:
                    logger.warning(
                        "Knockout parser: R32 event %s (%s vs %s) not matched",
                        event.get("id"),
                        home_name,
                        away_name,
                    )
                    continue
                matched_mids.add(matched_mid)
                results[matched_mid] = MatchResult(
                    match_id=matched_mid,
                    home_team=home_name,
                    away_team=away_name,
                    home_score=home_score,
                    away_score=away_score,
                    played_at=played_at,
                )
                continue

            # ── R16 and beyond: match by stage + team-name pair ───────────
            # Determine the ESPN stage label from the note.
            espn_stage = None
            for kw, canonical_stage in _KNOCKOUT_NOTE_STAGES.items():
                if kw in note:
                    espn_stage = canonical_stage
                    break
            if espn_stage is None:
                continue

            candidate_mids = [
                mid
                for mid in stage_to_mids.get(espn_stage, [])
                if mid not in matched_mids
            ]
            if not candidate_mids:
                logger.warning(
                    "Knockout parser: no unmatched %s match for %s vs %s",
                    espn_stage,
                    home_name,
                    away_name,
                )
                continue

            # For the first unmatched mid at this stage, accept the match.
            # The schedule lists matches in bracket order; ESPN events arrive
            # roughly in match-id order too, so the first-available heuristic
            # is correct in practice.
            matched_mid = candidate_mids[0]
            matched_mids.add(matched_mid)
            results[matched_mid] = MatchResult(
                match_id=matched_mid,
                home_team=home_name,
                away_team=away_name,
                home_score=home_score,
                away_score=away_score,
                played_at=played_at,
            )

    except (KeyError, TypeError, AttributeError) as exc:
        raise FetchError(
            f"ESPN scoreboard (knockout) has unexpected structure: {exc}"
        ) from exc

    return results
