"""
espn_parser.py — Pure parsers for ESPN API responses.

No network I/O here — just dict-in, typed-objects-out.
fetcher.py owns the HTTP calls; this module owns the shape knowledge.

Public API
----------
    normalize_name(name)          → canonical team name
    parse_standings(raw)          → (groups, standings)
    parse_scoreboard(raw)         → {match_id: MatchResult}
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
