"""
fetcher.py — Live data fetcher for 2026 World Cup standings + results.

Network I/O lives here. Parsing lives in espn_parser.py and r32_source.py.

Primary source : ESPN free public API (no key required)
Fallback policy: FAIL LOUDLY during the tournament.

Two ESPN calls per refresh:
  1. /standings  → group standings
  2. /scoreboard → match results (group-stage + knockout) AND R32 slot overrides

R32 overrides are parsed from the same scoreboard payload as results, so
there is no second network call. fetch_live_state() returns both the
TournamentState and the R32 overrides dict as a tuple.

Usage
-----
    from fetcher import fetch_and_store
    state, r32_overrides = fetch_and_store()
    state, r32_overrides = fetch_and_store(dry_run=True)
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional
from urllib.error import URLError
from urllib.request import Request, urlopen

from models import TournamentState

logger = logging.getLogger(__name__)

# ── ESPN endpoints ────────────────────────────────────────────────────────────

# ESPN uses two different API surfaces:
#   * v2 (apis/v2)        → standings
#   * site v2 (apis/site) → scoreboard (broader shape, requires dates=)
#
# The slug for the active 2026 World Cup on ESPN is "fifa.world".
# ("fifa.world.2026" returns HTTP 400 as of the 2026 tournament.)
_ESPN_COMPETITION_ID = "fifa.world"
_V2_BASE = f"https://site.api.espn.com/apis/v2/sports/soccer/{_ESPN_COMPETITION_ID}"
_SITE_V2_BASE = (
    f"https://site.api.espn.com/apis/site/v2/sports/soccer/{_ESPN_COMPETITION_ID}"
)
_ESPN_STANDINGS_URL = f"{_V2_BASE}/standings"
_ESPN_SCOREBOARD_URL = f"{_SITE_V2_BASE}/scoreboard"

_REQUEST_TIMEOUT = 10
_USER_AGENT = "WorldCupPathExplorer/1.0 (github.com/worldcup-path-explorer)"


class FetchError(RuntimeError):
    """Raised when a live fetch fails. Must NOT be swallowed silently."""


# ── HTTP ──────────────────────────────────────────────────────────────────────

def _get(url: str) -> dict:
    req = Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:
            body = resp.read()
    except (URLError, OSError) as exc:
        raise FetchError(f"Network error fetching {url}: {exc}") from exc
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise FetchError(f"ESPN returned non-JSON from {url}: {exc}") from exc


def _scoreboard_url() -> str:
    """Scoreboard at /scoreboard with no date range returns 0 events;
    a window around "now" returns the fixtures we care about (recent results
    + upcoming matches). Window is 7 days back, 14 days forward.
    """
    # ESPN requires compact YYYYMMDD with no separators inside dates=.
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=7)
    end = today + timedelta(days=14)
    return (
        f"{_ESPN_SCOREBOARD_URL}"
        f"?dates={start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}"
    )


# ── Public interface ──────────────────────────────────────────────────────────

def fetch_live_state(existing_aliases: Optional[Dict] = None) -> tuple:
    """Fetch standings + results from ESPN. Does NOT write to the DB.

    Returns (TournamentState, r32_overrides) where r32_overrides is a dict
    of {fifa_match_id: override_dict} parsed from the same scoreboard payload.

    Raises FetchError on network or parse failure.
    `existing_aliases` preserves team aliases that ESPN doesn't return.
    """
    from espn_parser import parse_knockout_results, parse_standings, parse_scoreboard
    from r32_source import parse_r32_scoreboard
    from schedule import load_fixed_matches

    logger.info("Fetching standings from ESPN...")
    standings_raw = _get(_ESPN_STANDINGS_URL)
    groups, standings = parse_standings(standings_raw)

    results: Dict = {}
    r32_overrides: Dict = {}
    logger.info("Fetching scoreboard from ESPN...")
    try:
        scoreboard_raw = _get(_scoreboard_url())
        results = parse_scoreboard(scoreboard_raw)
        # Knockout results (R32–Final keyed by FIFA match id 73–104).
        try:
            knockout = parse_knockout_results(
                scoreboard_raw, load_fixed_matches(), groups
            )
            results.update(knockout)
        except FetchError as exc:
            logger.warning("Knockout result parse failed (group results still usable): %s", exc)
        # R32 slot overrides — parsed from the same payload, no second HTTP call.
        try:
            r32_overrides = parse_r32_scoreboard(scoreboard_raw, groups)
        except FetchError as exc:
            logger.warning("R32 override parse failed (schedule defaults will be used): %s", exc)
    except FetchError as exc:
        logger.warning("Scoreboard fetch failed (standings still usable): %s", exc)

    state = TournamentState(
        snapshot_id=0,
        fetched_at=datetime.now(timezone.utc),
        source="espn",
        groups=groups,
        team_aliases=existing_aliases or {},
        standings=standings,
        results=results,
    )
    return state, r32_overrides


def fetch_and_store(
    dry_run: bool = False,
    db_path: Optional[Path] = None,
) -> tuple:
    """Fetch live state and persist it to the DB.

    Returns (TournamentState, r32_overrides). snapshot_id is set on the state
    unless dry_run=True. Raises FetchError on failure.
    """
    from db import _DEFAULT_DB_PATH, load_latest_state, write_snapshot
    resolved = db_path or _DEFAULT_DB_PATH

    aliases: Dict = {}
    try:
        existing = load_latest_state(resolved)
        if existing:
            aliases = existing.team_aliases
    except Exception:
        pass

    state, r32_overrides = fetch_live_state(existing_aliases=aliases)

    if not dry_run:
        state.snapshot_id = write_snapshot(state, db_path=resolved)
        logger.info("Snapshot %d written (source=%s)", state.snapshot_id, state.source)

    return state, r32_overrides
