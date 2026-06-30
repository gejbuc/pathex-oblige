"""
fetcher.py — Live data fetcher for 2026 World Cup standings + results.

Network I/O lives here. Parsing lives in espn_parser.py.

Primary source : ESPN free public API (no key required)
Fallback policy: FAIL LOUDLY during the tournament (MAP.md Phase 1).
  "Fallback during the tournament should fail loudly, not silently substitute
   the December 2025 draw order."

Usage
-----
    from fetcher import fetch_and_store
    state = fetch_and_store()              # fetch ESPN → DB → return state
    state = fetch_and_store(dry_run=True)  # fetch but skip DB write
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

def fetch_live_state(existing_aliases: Optional[Dict] = None) -> TournamentState:
    """Fetch standings + results from ESPN. Does NOT write to the DB.

    Raises FetchError on network or parse failure.
    `existing_aliases` preserves team aliases that ESPN doesn't return.

    Fetches both group-stage and knockout results from the scoreboard in a
    single HTTP call.  Group results (ESPN event id keys) and knockout
    results (FIFA match id keys 73–104) are merged into a single dict; the
    knockout results take precedence for any id overlap since they are keyed
    by FIFA match id while group results use ESPN event ids (different
    namespaces in practice, but the merge is explicit for correctness).
    """
    from espn_parser import parse_knockout_results, parse_standings, parse_scoreboard
    from schedule import load_fixed_matches

    logger.info("Fetching standings from ESPN...")
    standings_raw = _get(_ESPN_STANDINGS_URL)

    groups, standings = parse_standings(standings_raw)

    results: Dict = {}
    logger.info("Fetching scoreboard from ESPN...")
    try:
        scoreboard_raw = _get(_scoreboard_url())
        results = parse_scoreboard(scoreboard_raw)
        # Merge knockout results (R32–Final keyed by FIFA match id 73–104).
        try:
            knockout = parse_knockout_results(
                scoreboard_raw, load_fixed_matches(), groups
            )
            results.update(knockout)
        except FetchError as exc:
            logger.warning("Knockout result parse failed (group results still usable): %s", exc)
    except FetchError as exc:
        logger.warning("Scoreboard fetch failed (standings still usable): %s", exc)

    return TournamentState(
        snapshot_id=0,
        fetched_at=datetime.now(timezone.utc),
        source="espn",
        groups=groups,
        team_aliases=existing_aliases or {},
        standings=standings,
        results=results,
    )


def fetch_and_store(
    dry_run: bool = False,
    db_path: Optional[Path] = None,
) -> TournamentState:
    """Fetch live state and persist it to the DB.

    Returns the new TournamentState (snapshot_id set unless dry_run=True).
    Raises FetchError on failure — callers must not silently fall back.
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

    state = fetch_live_state(existing_aliases=aliases)

    if not dry_run:
        state.snapshot_id = write_snapshot(state, db_path=resolved)
        logger.info("Snapshot %d written (source=%s)", state.snapshot_id, state.source)

    return state
