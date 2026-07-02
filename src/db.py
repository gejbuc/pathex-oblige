"""
db.py — SQLite persistence layer for tournament state.

Schema, connection management, and migration live in db_schema.py.
This module owns the read/write/diff/bootstrap logic.

Design principles (MAP.md Phase 1):
  - Append-only: every fetch writes a NEW snapshot row — nothing clobbered
  - Audit trail: full diff history queryable via diff_snapshots()
  - bootstrap_state() raises _DataLoadError loudly on missing/corrupt JSON
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from db_schema import open_db
from engine import _DataLoadError
from models import MatchResult, TeamStanding, TournamentState

_DEFAULT_DB_PATH = Path(__file__).parent.parent / "data" / "tournament.db"


class _DataLoadError(_DataLoadError):
    """Raised when teams.json is missing or corrupt during bootstrap.

    Subclassed from engine._DataLoadError so the API's single exception
    handler catches both bootstrap and reference-data failures. The engine
    also catches this and re-raises as its own type for backward compat.
    """


# ── Write ──────────────────────────────────────────────────────────────────────


def write_snapshot(
    state: TournamentState,
    raw_payload: Optional[dict] = None,
    db_path: Path = _DEFAULT_DB_PATH,
) -> int:
    """Append a new snapshot row. Returns the new snapshot_id."""
    conn = open_db(db_path)
    raw = json.dumps(raw_payload or {}, ensure_ascii=False)
    fetched_iso = state.fetched_at.astimezone(timezone.utc).isoformat()

    with conn:
        snap_id = conn.execute(
            "INSERT INTO snapshots (fetched_at, source, raw_json) VALUES (?, ?, ?)",
            (fetched_iso, state.source, raw),
        ).lastrowid

        conn.executemany(
            """INSERT INTO standings
               (snapshot_id, group_letter, position, team_name,
                played, wins, draws, losses, goals_for, goals_against, points)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            [
                (
                    snap_id,
                    s.group,
                    s.position,
                    s.name,
                    s.played,
                    s.wins,
                    s.draws,
                    s.losses,
                    s.goals_for,
                    s.goals_against,
                    s.points,
                )
                for s in state.standings.values()
            ],
        )

        conn.executemany(
            """INSERT INTO results
               (snapshot_id, match_id, home_team, away_team,
                home_score, away_score, played_at, winner_team)
               VALUES (?,?,?,?,?,?,?,?)""",
            [
                (
                    snap_id,
                    r.match_id,
                    r.home_team,
                    r.away_team,
                    r.home_score,
                    r.away_score,
                    r.played_at.astimezone(timezone.utc).isoformat()
                    if r.played_at
                    else None,
                    r.winner_override,
                )
                for r in state.results.values()
            ],
        )

        conn.executemany(
            "INSERT INTO aliases (snapshot_id, canonical_name, alias) VALUES (?,?,?)",
            [
                (snap_id, canonical, alias)
                for canonical, alias_list in state.team_aliases.items()
                for alias in alias_list
            ],
        )

    conn.close()
    return snap_id


# ── Read ───────────────────────────────────────────────────────────────────────


def load_latest_state(db_path: Path = _DEFAULT_DB_PATH) -> Optional[TournamentState]:
    """Return the most recent snapshot, or None if the DB is empty."""
    if not db_path.exists():
        return None
    conn = open_db(db_path)
    row = conn.execute(
        "SELECT id, fetched_at, source FROM snapshots ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        conn.close()
        return None

    snap_id = row["id"]
    fetched_at = datetime.fromisoformat(row["fetched_at"])
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)

    groups, standings = _load_standings(conn, snap_id)
    results = _load_results(conn, snap_id)
    team_aliases = _load_aliases(conn, snap_id)
    conn.close()

    return TournamentState(
        snapshot_id=snap_id,
        fetched_at=fetched_at,
        source=row["source"],
        groups=groups,
        team_aliases=team_aliases,
        standings=standings,
        results=results,
    )


def _load_standings(conn, snap_id: int):
    groups: Dict[str, List[str]] = {}
    standings: Dict[str, TeamStanding] = {}
    for r in conn.execute(
        "SELECT * FROM standings WHERE snapshot_id = ? ORDER BY group_letter, position",
        (snap_id,),
    ).fetchall():
        grp = r["group_letter"]
        groups.setdefault(grp, []).append(r["team_name"])
        standings[f"{r['position']}{grp}"] = TeamStanding(
            name=r["team_name"],
            group=grp,
            position=r["position"],
            played=r["played"],
            wins=r["wins"],
            draws=r["draws"],
            losses=r["losses"],
            goals_for=r["goals_for"],
            goals_against=r["goals_against"],
            points=r["points"],
        )
    return groups, standings


def _load_results(conn, snap_id: int) -> Dict[int, MatchResult]:
    results: Dict[int, MatchResult] = {}
    for r in conn.execute(
        "SELECT * FROM results WHERE snapshot_id = ?", (snap_id,)
    ).fetchall():
        played_at = None
        if r["played_at"]:
            played_at = datetime.fromisoformat(r["played_at"])
            if played_at.tzinfo is None:
                played_at = played_at.replace(tzinfo=timezone.utc)
        results[r["match_id"]] = MatchResult(
            match_id=r["match_id"],
            home_team=r["home_team"],
            away_team=r["away_team"],
            home_score=r["home_score"],
            away_score=r["away_score"],
            played_at=played_at,
            winner_override=r["winner_team"] if r["winner_team"] else None,
        )
    return results


def _load_aliases(conn, snap_id: int) -> Dict[str, List[str]]:
    aliases: Dict[str, List[str]] = {}
    for r in conn.execute(
        "SELECT canonical_name, alias FROM aliases WHERE snapshot_id = ?", (snap_id,)
    ).fetchall():
        aliases.setdefault(r["canonical_name"], []).append(r["alias"])
    return aliases


def list_snapshots(limit: int = 20, db_path: Path = _DEFAULT_DB_PATH) -> List[dict]:
    """Return summary dicts for recent snapshots (audit trail)."""
    if not db_path.exists():
        return []
    conn = open_db(db_path)
    rows = conn.execute(
        "SELECT id, fetched_at, source FROM snapshots ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def diff_snapshots(
    snap_id_old: int, snap_id_new: int, db_path: Path = _DEFAULT_DB_PATH
) -> dict:
    """Return a structured diff between two snapshots."""
    conn = open_db(db_path)

    def _standings(sid):
        return {
            r["team_name"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM standings WHERE snapshot_id = ?", (sid,)
            ).fetchall()
        }

    def _results(sid):
        return {
            r["match_id"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM results WHERE snapshot_id = ?", (sid,)
            ).fetchall()
        }

    old_s, new_s = _standings(snap_id_old), _standings(snap_id_new)
    old_r, new_r = _results(snap_id_old), _results(snap_id_new)
    conn.close()

    FIELDS = (
        "position",
        "played",
        "wins",
        "draws",
        "losses",
        "goals_for",
        "goals_against",
        "points",
    )
    changes = [
        {
            "team": team,
            "group": new_row["group_letter"],
            "field": f,
            "old": old_s.get(team, {}).get(f),
            "new": new_row[f],
        }
        for team, new_row in new_s.items()
        for f in FIELDS
        if old_s.get(team, {}).get(f) != new_row[f]
    ]
    new_results = [
        {
            "match_id": r["match_id"],
            "home_team": r["home_team"],
            "away_team": r["away_team"],
            "score": f"{r['home_score']}–{r['away_score']}",
        }
        for mid, r in new_r.items()
        if mid not in old_r
    ]
    return {
        "snapshot_old": snap_id_old,
        "snapshot_new": snap_id_new,
        "standings_changes": changes,
        "new_results": new_results,
    }


# ── Bootstrap ──────────────────────────────────────────────────────────────────


def bootstrap_state(
    teams_json_path: Optional[Path] = None,
    db_path: Path = _DEFAULT_DB_PATH,
) -> TournamentState:
    """Build a zero-stats TournamentState from teams.json and write it to DB.

    Raises _DataLoadError on missing or corrupt JSON.
    """
    root = Path(__file__).parent.parent
    path = teams_json_path or (root / "data" / "teams.json")

    if not path.exists():
        raise _DataLoadError(
            f"teams.json not found at {path}. "
            "This file is the pre-tournament draw snapshot (Dec 5 2025). "
            "Restore it from version control or run the tournament before refresh."
        )
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except json.JSONDecodeError as exc:
        raise _DataLoadError(f"teams.json is not valid JSON: {exc}") from exc

    if "groups" not in raw:
        raise _DataLoadError("teams.json is missing the required 'groups' key.")
    if "team_aliases" not in raw:
        raise _DataLoadError("teams.json is missing the required 'team_aliases' key.")

    groups: Dict[str, List[str]] = raw["groups"]
    aliases: Dict[str, List[str]] = raw["team_aliases"]
    standings = {
        f"{pos + 1}{grp}": TeamStanding(name=team, group=grp, position=pos + 1)
        for grp, teams in groups.items()
        for pos, team in enumerate(teams)
    }
    state = TournamentState(
        snapshot_id=0,
        fetched_at=datetime.now(timezone.utc),
        source="bootstrap",
        groups=groups,
        team_aliases=aliases,
        standings=standings,
        results={},
    )
    state.snapshot_id = write_snapshot(state, raw_payload=raw, db_path=db_path)
    return state


def get_or_bootstrap(
    db_path: Path = _DEFAULT_DB_PATH,
    teams_json_path: Optional[Path] = None,
) -> TournamentState:
    """Return the latest DB state, bootstrapping from JSON if the DB is empty."""
    state = load_latest_state(db_path)
    if state is None:
        state = bootstrap_state(teams_json_path=teams_json_path, db_path=db_path)
    return state
