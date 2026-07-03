import Database from 'better-sqlite3';
import * as path from 'path';
import * as fs from 'fs';

export const SCHEMA_VERSION = 3;

const DDL = `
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
`;

const _MIGRATIONS: Record<number, string> = {
  3: "ALTER TABLE results ADD COLUMN winner_team TEXT;"
};

export function openDb(dbPath: string): Database.Database {
  const dir = path.dirname(dbPath);
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  const db = new Database(dbPath);
  migrate(db);
  return db;
}

function migrate(db: Database.Database) {
  const row = db.prepare("PRAGMA user_version").get() as any;
  const version = row.user_version;
  
  if (version < 1) {
    db.exec(DDL);
    db.pragma(`user_version = ${SCHEMA_VERSION}`);
    return;
  }
  
  for (let targetVersion = version + 1; targetVersion <= SCHEMA_VERSION; targetVersion++) {
    const sql = _MIGRATIONS[targetVersion];
    if (sql) {
      db.exec(sql);
    }
    db.pragma(`user_version = ${targetVersion}`);
  }
}
