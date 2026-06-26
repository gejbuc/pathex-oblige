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
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional
from urllib.error import URLError
from urllib.request import Request, urlopen

from models import TournamentState

logger = logging.getLogger(__name__)

# ── ESPN endpoints ────────────────────────────────────────────────────────────

_ESPN_COMPETITION_ID = "fifa.world.2026"
_BASE = f"https://site.api.espn.com/apis/v2/sports/soccer/{_ESPN_COMPETITION_ID}"
_ESPN_STANDINGS_URL = f"{_BASE}/standings"
_ESPN_SCOREBOARD_URL = f"{_BASE}/scoreboard"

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


# ── Public interface ──────────────────────────────────────────────────────────

def fetch_live_state(existing_aliases: Optional[Dict] = None) -> TournamentState:
    """Fetch standings + results from ESPN. Does NOT write to the DB.

    Raises FetchError on network or parse failure.
    `existing_aliases` preserves team aliases that ESPN doesn't return.
    """
    from espn_parser import parse_standings, parse_scoreboard

    logger.info("Fetching standings from ESPN...")
    standings_raw = _get(_ESPN_STANDINGS_URL)

    results = {}
    logger.info("Fetching scoreboard from ESPN...")
    try:
        results = parse_scoreboard(_get(_ESPN_SCOREBOARD_URL))
    except FetchError as exc:
        logger.warning("Scoreboard fetch failed (standings still usable): %s", exc)

    groups, standings = parse_standings(standings_raw)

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
    from db import load_latest_state, write_snapshot, _DEFAULT_DB_PATH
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
