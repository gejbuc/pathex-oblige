"""
db_schema.py — SQLite schema definition and connection management.

Owns the DDL, schema version, _open(), and _migrate().
Imported by db.py only — nothing else should need it directly.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

# Bump this when the schema changes — triggers automatic migration.
SCHEMA_VERSION = 3

DDL = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fetched_at  TEXT    NOT NULL,
    source      TEXT    NOT NULL,
    raw_json    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS standings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id     INTEGER NOT NULL REFERENCES snapshots(id),
    group_letter    TEXT    NOT NULL,
    position        INTEGER NOT NULL,
    team_name       TEXT    NOT NULL,
    played          INTEGER NOT NULL DEFAULT 0,
    wins            INTEGER NOT NULL DEFAULT 0,
    draws           INTEGER NOT NULL DEFAULT 0,
    losses          INTEGER NOT NULL DEFAULT 0,
    goals_for       INTEGER NOT NULL DEFAULT 0,
    goals_against   INTEGER NOT NULL DEFAULT 0,
    points          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS results (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id  INTEGER NOT NULL REFERENCES snapshots(id),
    match_id     INTEGER NOT NULL,
    home_team    TEXT    NOT NULL,
    away_team    TEXT    NOT NULL,
    home_score   INTEGER NOT NULL,
    away_score   INTEGER NOT NULL,
    played_at    TEXT,
    winner_team  TEXT
);

CREATE TABLE IF NOT EXISTS aliases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id     INTEGER NOT NULL REFERENCES snapshots(id),
    canonical_name  TEXT    NOT NULL,
    alias           TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_standings_snapshot ON standings(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_results_snapshot   ON results(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_aliases_snapshot   ON aliases(snapshot_id);
"""

# Incremental migrations: version → SQL to apply when upgrading FROM that version.
_MIGRATIONS = {
    3: "ALTER TABLE results ADD COLUMN winner_team TEXT;",
}


def open_db(db_path: Path) -> sqlite3.Connection:
    """Open (or create) the DB at `db_path`, run migrations, return connection."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        conn.executescript(DDL)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
        return
    # Incremental migrations for versions > 1.
    for target_version in range(version + 1, SCHEMA_VERSION + 1):
        sql = _MIGRATIONS.get(target_version)
        if sql:
            conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {target_version}")
        conn.commit()
