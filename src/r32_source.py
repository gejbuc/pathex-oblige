"""
r32_source.py — Fetch R32 fixture data from ESPN scoreboard.

The R32 bracket has 16 matches. Once FIFA finalizes the wildcard allocation
(typically the day after the last group-stage match), ESPN's scoreboard
events for the R32 window will reflect real team names instead of placeholders.
This module fetches those events, parses each side into our seed format
("1E", "2C", "3_ABCDF"), and matches them against the hardcoded schedule.

The result is an *override* dict: {fifa_match_id: {slots, date, venue, source}}.
Where overrides are unavailable, callers fall back to schedule.py.

Network I/O is here. Parsing is here. Schedule matching is here.
"""

from __future__ import annotations

import itertools
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from fetcher import FetchError

logger = logging.getLogger(__name__)


# ── Public types ──────────────────────────────────────────────────────────────

# An R32 override is {fifa_match_id: {"slots": (seed_a, seed_b), ...}}.
R32Override = Dict[int, Dict]


# ── Slot parsing ──────────────────────────────────────────────────────────────

# Patterns observed in ESPN's scoreboard:
#   "Germany"                       → real team (look up seed from standings)
#   "Group I 2nd Place"             → "2I"
#   "Group H Winner"                → "1H"
#   "Third Place Group A/B/C/D/F"   → "3_ABCDF"
_GROUP_POSITION_RE = re.compile(r"^Group\s+([A-L])\s+(Winner|2nd Place)$")
_THIRD_PLACE_RE = re.compile(r"^Third Place Group ([A-L](?:/[A-L])*)$")


def _format_event_date(raw_date: str) -> str:
    """Format an ESPN ISO date as 'Month D' (e.g. 'June 28').

    Cross-platform: Windows strftime doesn't accept %-d, so we strip a
    leading zero manually.
    """
    if not raw_date:
        return ""
    try:
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).astimezone(
            timezone.utc
        )
        return f"{dt.strftime('%B')} {int(dt.strftime('%d'))}"
    except ValueError:
        return ""


def _candidate_seeds(display_name: str, group_standings: Dict[str, list]) -> List[str]:
    """Return every seed an ESPN competitor could plausibly fill.

    A "Group X Winner" placeholder → only "1X" (one option).
    A "Third Place Group A/B/C/D/F" placeholder → only "3_ABCDF".
    A real team name like "Bosnia-Herzegovina" (currently 3rd in group B)
        → "3B" (one option). Top-2 teams produce "1X" / "2X".
    Unknown team → [] (caller skips the event).
    """
    from espn_parser import normalize_name
    from wildcards import SLOT_ELIGIBLE

    name = display_name.strip()
    if not name:
        return []

    m = _GROUP_POSITION_RE.match(name)
    if m:
        group, position = m.group(1), m.group(2)
        return [f"1{group}" if position == "Winner" else f"2{group}"]

    m = _THIRD_PLACE_RE.match(name)
    if m:
        return [f"3_{m.group(1).replace('/', '')}"]

    canonical = normalize_name(name).lower()
    candidates: List[str] = []
    for group, teams in group_standings.items():
        for pos, team in enumerate(teams, start=1):
            if team.lower() == canonical or team.lower() == name.lower():
                if pos == 1:
                    candidates.append(f"1{group}")
                elif pos == 2:
                    candidates.append(f"2{group}")
                elif pos == 3:
                    # 3rd-place team — could fill any wildcard slot that accepts this group
                    for slot, eligible in SLOT_ELIGIBLE.items():
                        if group in eligible:
                            candidates.append(slot)
    return candidates


# ── Scoreboard parser ─────────────────────────────────────────────────────────


def parse_r32_scoreboard(raw: dict, group_standings: Dict[str, list]) -> R32Override:
    """Parse an ESPN scoreboard response into {fifa_match_id: override_dict}.

    Only events with altGameNote containing "Round of 32" are considered.
    Each event's competitor pair must match exactly one R32 entry in schedule.py.
    A team-name seed like "3B" (3rd in group B) is allowed to satisfy any wildcard
    slot whose eligibility set contains B, since "3B" and "3_BEFIJ" are the same
    team once allocation is decided.

    Returns an empty dict if no R32 events are present. Raises FetchError if the
    response structure is unrecognisable.
    """
    from schedule import load_fixed_matches

    schedule = load_fixed_matches()
    pair_to_mid: Dict[frozenset, int] = {
        frozenset(info["slots"]): mid
        for mid, info in schedule.items()
        if 73 <= mid <= 88
    }

    overrides: R32Override = {}
    try:
        for event in raw.get("events", []):
            note = event.get("competitions", [{}])[0].get("altGameNote", "") or ""
            if "Round of 32" not in note:
                continue

            competitors = event.get("competitions", [{}])[0].get("competitors", [])
            if len(competitors) < 2:
                continue

            candidate_lists: List[List[str]] = []
            for c in competitors:
                cands = _candidate_seeds(
                    c.get("team", {}).get("displayName", ""),
                    group_standings,
                )
                if not cands:
                    candidate_lists = []
                    break
                candidate_lists.append(cands)

            if len(candidate_lists) != 2:
                logger.warning(
                    "R32 event %s: could not resolve seeds from competitors",
                    event.get("id"),
                )
                continue

            matched_mid: Optional[int] = None
            matched_pair: Optional[Tuple[str, str]] = None
            for a, b in itertools.product(candidate_lists[0], candidate_lists[1]):
                if a == b:
                    continue
                mid = pair_to_mid.get(frozenset([a, b]))
                if mid is not None:
                    matched_mid = mid
                    matched_pair = (a, b)
                    break

            if matched_mid is None:
                logger.warning(
                    "R32 event %s: candidates %s do not match any schedule entry",
                    event.get("id"),
                    candidate_lists,
                )
                continue

            venue = (
                event.get("competitions", [{}])[0].get("venue", {}).get("fullName", "")
            )
            raw_date = event.get("date", "")
            iso_date = _format_event_date(raw_date)

            overrides[matched_mid] = {
                "slots": matched_pair,
                "venue": venue,
                "date": iso_date,
                "espn_event_id": event.get("id"),
                "source": "espn",
            }
    except (KeyError, TypeError, AttributeError) as exc:
        raise FetchError(
            f"ESPN scoreboard response has unexpected structure: {exc}"
        ) from exc

    return overrides


# ── Fetcher ───────────────────────────────────────────────────────────────────


def fetch_r32_overrides(
    group_standings: Dict[str, list],
) -> R32Override:
    """Fetch live R32 overrides from ESPN.

    Returns {} if no R32 events are found (group stage still in progress).
    Raises FetchError on network failure.
    """
    from fetcher import _get, _scoreboard_url

    raw = _get(_scoreboard_url())
    return parse_r32_scoreboard(raw, group_standings)
