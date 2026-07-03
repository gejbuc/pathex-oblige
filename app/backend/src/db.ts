import * as path from 'path';
import * as fs from 'fs';
import { openDb } from './dbSchema';
import { TournamentState, TeamStanding, MatchResult } from './models';
import { DataLoadError } from './engine';

export const DEFAULT_DB_PATH = path.join(__dirname, '../../../data/tournament.db');

export function writeSnapshot(state: TournamentState, rawPayload: any = {}, dbPath: string = DEFAULT_DB_PATH): number {
  const db = openDb(dbPath);
  const raw = JSON.stringify(rawPayload);
  const fetchedIso = state.fetchedAt.toISOString();

  let snapId = 0;

  const runWrite = db.transaction(() => {
    const stmt = db.prepare("INSERT INTO snapshots (fetched_at, source, raw_json) VALUES (?, ?, ?)");
    const info = stmt.run(fetchedIso, state.source, raw);
    snapId = info.lastInsertRowid as number;

    const standingStmt = db.prepare(`
      INSERT INTO standings
      (snapshot_id, group_letter, position, team_name, played, wins, draws, losses, goals_for, goals_against, points)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    for (const s of Object.values(state.standings)) {
      standingStmt.run(snapId, s.group, s.position, s.name, s.played, s.wins, s.draws, s.losses, s.goalsFor, s.goalsAgainst, s.points);
    }

    const resultStmt = db.prepare(`
      INSERT INTO results
      (snapshot_id, match_id, home_team, away_team, home_score, away_score, played_at, winner_team)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    `);
    for (const r of Object.values(state.results)) {
      resultStmt.run(
        snapId, r.matchId, r.homeTeam, r.awayTeam, r.homeScore, r.awayScore,
        r.playedAt ? r.playedAt.toISOString() : null,
        r.winnerOverride
      );
    }

    const aliasStmt = db.prepare("INSERT INTO aliases (snapshot_id, canonical_name, alias) VALUES (?, ?, ?)");
    for (const [canonical, aliases] of Object.entries(state.teamAliases)) {
      for (const alias of aliases) {
        aliasStmt.run(snapId, canonical, alias);
      }
    }
  });

  runWrite();
  db.close();
  return snapId;
}

export function loadLatestState(dbPath: string = DEFAULT_DB_PATH): TournamentState | null {
  if (!fs.existsSync(dbPath)) return null;

  const db = openDb(dbPath);
  const row = db.prepare("SELECT id, fetched_at, source FROM snapshots ORDER BY id DESC LIMIT 1").get() as any;
  if (!row) {
    db.close();
    return null;
  }

  const snapId = row.id;
  const fetchedAt = new Date(row.fetched_at);
  const source = row.source;

  const groups: Record<string, string[]> = {};
  const standings: Record<string, TeamStanding> = {};

  const standingRows = db.prepare("SELECT * FROM standings WHERE snapshot_id = ? ORDER BY group_letter, position").all(snapId) as any[];
  for (const r of standingRows) {
    const grp = r.group_letter;
    if (!groups[grp]) groups[grp] = [];
    groups[grp].push(r.team_name);
    standings[`${r.position}${grp}`] = new TeamStanding(
      r.team_name, grp, r.position, r.played, r.wins, r.draws, r.losses, r.goals_for, r.goals_against, r.points
    );
  }

  const results: Record<number, MatchResult> = {};
  const resultRows = db.prepare("SELECT * FROM results WHERE snapshot_id = ?").all(snapId) as any[];
  for (const r of resultRows) {
    const playedAt = r.played_at ? new Date(r.played_at) : null;
    results[r.match_id] = new MatchResult(
      r.match_id, r.home_team, r.away_team, r.home_score, r.away_score, playedAt, r.winner_team
    );
  }

  const aliases: Record<string, string[]> = {};
  const aliasRows = db.prepare("SELECT canonical_name, alias FROM aliases WHERE snapshot_id = ?").all(snapId) as any[];
  for (const r of aliasRows) {
    if (!aliases[r.canonical_name]) aliases[r.canonical_name] = [];
    aliases[r.canonical_name].push(r.alias);
  }

  db.close();

  const state = new TournamentState();
  state.snapshotId = snapId;
  state.fetchedAt = fetchedAt;
  state.source = source;
  state.groups = groups;
  state.standings = standings;
  state.results = results;
  state.teamAliases = aliases;

  return state;
}

export function listSnapshots(limit: number = 20, dbPath: string = DEFAULT_DB_PATH): any[] {
  if (!fs.existsSync(dbPath)) return [];
  const db = openDb(dbPath);
  const rows = db.prepare("SELECT id, fetched_at, source FROM snapshots ORDER BY id DESC LIMIT ?").all(limit);
  db.close();
  return rows;
}

export function diffSnapshots(snapIdOld: number, snapIdNew: number, dbPath: string = DEFAULT_DB_PATH): any {
  const db = openDb(dbPath);

  function getStandings(sid: number) {
    const rows = db.prepare("SELECT * FROM standings WHERE snapshot_id = ?").all(sid) as any[];
    const res: Record<string, any> = {};
    for (const r of rows) res[r.team_name] = r;
    return res;
  }

  function getResults(sid: number) {
    const rows = db.prepare("SELECT * FROM results WHERE snapshot_id = ?").all(sid) as any[];
    const res: Record<number, any> = {};
    for (const r of rows) res[r.match_id] = r;
    return res;
  }

  const oldS = getStandings(snapIdOld);
  const newS = getStandings(snapIdNew);
  const oldR = getResults(snapIdOld);
  const newR = getResults(snapIdNew);
  db.close();

  const FIELDS = ["position", "played", "wins", "draws", "losses", "goals_for", "goals_against", "points"];
  const changes = [];

  for (const [team, newRow] of Object.entries(newS)) {
    const oldRow = oldS[team] || {};
    for (const f of FIELDS) {
      if (oldRow[f] !== newRow[f]) {
        changes.push({
          team,
          group: newRow.group_letter,
          field: f,
          old: oldRow[f],
          new: newRow[f]
        });
      }
    }
  }

  const newResults = [];
  for (const [midStr, r] of Object.entries(newR)) {
    const mid = parseInt(midStr);
    if (!oldR[mid]) {
      newResults.push({
        match_id: r.match_id,
        home_team: r.home_team,
        away_team: r.away_team,
        score: `${r.home_score}–${r.away_score}`
      });
    }
  }

  return {
    snapshot_old: snapIdOld,
    snapshot_new: snapIdNew,
    standings_changes: changes,
    new_results: newResults
  };
}

export function bootstrapState(teamsJsonPath?: string, dbPath: string = DEFAULT_DB_PATH): TournamentState {
  const root = path.join(__dirname, '../../../');
  const p = teamsJsonPath || path.join(root, 'data', 'teams.json');

  if (!fs.existsSync(p)) {
    throw new DataLoadError(`teams.json not found at ${p}. Restore it from version control.`);
  }

  let raw: any;
  try {
    raw = JSON.parse(fs.readFileSync(p, 'utf-8'));
  } catch (exc: any) {
    throw new DataLoadError(`teams.json is not valid JSON: ${exc.message}`);
  }

  if (!raw.groups) throw new DataLoadError("teams.json is missing the required 'groups' key.");
  if (!raw.team_aliases) throw new DataLoadError("teams.json is missing the required 'team_aliases' key.");

  const groups = raw.groups as Record<string, string[]>;
  const aliases = raw.team_aliases as Record<string, string[]>;
  const standings: Record<string, TeamStanding> = {};

  for (const [grp, teams] of Object.entries(groups)) {
    for (let pos = 0; pos < teams.length; pos++) {
      standings[`${pos + 1}${grp}`] = new TeamStanding(teams[pos], grp, pos + 1);
    }
  }

  const state = new TournamentState();
  state.snapshotId = 0;
  state.fetchedAt = new Date();
  state.source = "bootstrap";
  state.groups = groups;
  state.teamAliases = aliases;
  state.standings = standings;
  state.results = {};

  state.snapshotId = writeSnapshot(state, raw, dbPath);
  return state;
}

export function getOrBootstrap(dbPath: string = DEFAULT_DB_PATH, teamsJsonPath?: string): TournamentState {
  let state = loadLatestState(dbPath);
  if (!state) {
    state = bootstrapState(teamsJsonPath, dbPath);
  }
  return state;
}
