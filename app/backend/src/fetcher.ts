import { TournamentState } from './models';
import { parseStandings, parseScoreboard, parseKnockoutResults } from './espnParser';
import { parseR32Scoreboard } from './r32Source';
import { loadFixedMatches } from './schedule';

export class FetchError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'FetchError';
  }
}

const ESPN_COMPETITION_ID = "fifa.world";
const V2_BASE = `https://site.api.espn.com/apis/v2/sports/soccer/${ESPN_COMPETITION_ID}`;
const SITE_V2_BASE = `https://site.api.espn.com/apis/site/v2/sports/soccer/${ESPN_COMPETITION_ID}`;
const ESPN_STANDINGS_URL = `${V2_BASE}/standings`;
const ESPN_SCOREBOARD_URL = `${SITE_V2_BASE}/scoreboard`;

const USER_AGENT = "WorldCupPathExplorer/1.0 (github.com/worldcup-path-explorer)";

async function getJSON(url: string): Promise<any> {
  try {
    const response = await fetch(url, {
      headers: { "User-Agent": USER_AGENT },
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    return await response.json();
  } catch (exc: any) {
    throw new FetchError(`Network error fetching ${url}: ${exc.message}`);
  }
}

function scoreboardUrl(): string {
  const today = new Date();
  const start = new Date(today);
  start.setDate(start.getDate() - 7);
  const end = new Date(today);
  end.setDate(end.getDate() + 14);

  const formatDt = (dt: Date) => {
    const y = dt.getUTCFullYear();
    const m = String(dt.getUTCMonth() + 1).padStart(2, '0');
    const d = String(dt.getUTCDate()).padStart(2, '0');
    return `${y}${m}${d}`;
  };

  return `${ESPN_SCOREBOARD_URL}?dates=${formatDt(start)}-${formatDt(end)}`;
}

export async function fetchLiveState(existingAliases: Record<string, string[]> = {}): Promise<[TournamentState, Record<number, any>]> {
  console.log("Fetching standings from ESPN...");
  const standingsRaw = await getJSON(ESPN_STANDINGS_URL);
  const { groups, standings } = parseStandings(standingsRaw);

  let results: Record<number, any> = {};
  let r32Overrides: Record<number, any> = {};

  console.log("Fetching scoreboard from ESPN...");
  try {
    const scoreboardRaw = await getJSON(scoreboardUrl());
    results = parseScoreboard(scoreboardRaw);

    try {
      const schedule = loadFixedMatches();
      const knockout = parseKnockoutResults(scoreboardRaw, schedule, groups);
      Object.assign(results, knockout);
    } catch (exc: any) {
      console.warn(`Knockout result parse failed: ${exc.message}`);
    }

    try {
      r32Overrides = parseR32Scoreboard(scoreboardRaw, groups);
    } catch (exc: any) {
      console.warn(`R32 override parse failed: ${exc.message}`);
    }
  } catch (exc: any) {
    console.warn(`Scoreboard fetch failed: ${exc.message}`);
  }

  const state = new TournamentState();
  state.snapshotId = 0;
  state.fetchedAt = new Date();
  state.source = "espn";
  state.groups = groups;
  state.teamAliases = existingAliases;
  state.standings = standings;
  state.results = results;

  return [state, r32Overrides];
}

export async function fetchAndStore(dryRun: boolean = false, dbPath?: string): Promise<[TournamentState, Record<number, any>]> {
  const { loadLatestState, writeSnapshot, DEFAULT_DB_PATH } = await import('./db');
  const resolved = dbPath || DEFAULT_DB_PATH;

  let aliases: Record<string, string[]> = {};
  try {
    const existing = loadLatestState(resolved);
    if (existing) {
      aliases = existing.teamAliases;
    }
  } catch (e) {}

  const [state, r32Overrides] = await fetchLiveState(aliases);

  if (!dryRun) {
    state.snapshotId = writeSnapshot(state, {}, resolved);
    console.log(`Snapshot ${state.snapshotId} written (source=${state.source})`);
  }

  return [state, r32Overrides];
}
