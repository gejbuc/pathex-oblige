import * as fs from 'fs';
import * as path from 'path';

import { TournamentState, TeamStanding } from './models';
import { MatchData, loadFixedMatches } from './schedule';
import { ALL_GROUPS, buildWildcardLookup, getWildcardAllocation, WildcardMatrixEntry } from './wildcards';
import { enumerateOpponentOptions, richOpponentLabel } from './labels';
// Note: We avoid importing db directly here to prevent circular dependencies if possible.
// State should ideally be passed in.

const _ROOT = path.resolve(__dirname, '../../../');

export class DataLoadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'DataLoadError';
  }
}

function loadRankings(): Record<string, number> {
  const p = path.join(_ROOT, 'data', 'fifa_rankings.json');
  if (!fs.existsSync(p)) return {};
  try {
    const raw = JSON.parse(fs.readFileSync(p, 'utf-8'));
    const res: Record<string, number> = {};
    for (const [k, v] of Object.entries(raw)) {
      if (!k.startsWith('_') && typeof v === 'number') {
        res[k] = v;
      }
    }
    return res;
  } catch {
    return {};
  }
}

function loadWildcards(): WildcardMatrixEntry[] {
  const p = path.join(_ROOT, 'data', 'wildcards_2026.json');
  if (!fs.existsSync(p)) {
    throw new DataLoadError(`wildcards_2026.json not found at ${p}`);
  }
  try {
    const data = JSON.parse(fs.readFileSync(p, 'utf-8'));
    if (!Array.isArray(data)) throw new Error('Expected array');
    return data;
  } catch (exc: any) {
    throw new DataLoadError(`wildcards_2026.json is not valid JSON: ${exc.message}`);
  }
}

export class FIFA2026BracketEngine {
  state: TournamentState;
  wildcardMatrix: WildcardMatrixEntry[];
  teamRank: Record<string, number>;
  _rankDefault = 9999;
  matches2026: Record<number, MatchData>;
  _wildcardLookup: Record<string, Record<string, string>>;
  _wildcardToTopSeed: Record<string, string> = {};
  r32Overrides: Record<number, any> = {};

  teamToSeed: Record<string, string> = {};
  seedToTeam: Record<string, string> = {};
  groupStandings: Record<string, string[]> = {};

  constructor(state?: TournamentState) {
    if (!state) {
      throw new Error('State must be provided. DB auto-load is not implemented here.');
    }
    this.state = state;
    this.wildcardMatrix = loadWildcards();
    this.teamRank = loadRankings();
    this.matches2026 = loadFixedMatches();
    this._wildcardLookup = buildWildcardLookup(this.wildcardMatrix);
    
    for (const [midStr, m] of Object.entries(this.matches2026)) {
      const mid = parseInt(midStr);
      if (mid >= 73 && mid <= 88) {
        const [s1, s2] = m.slots;
        if (s1.startsWith("3_") || s2.startsWith("3_")) {
          const wc = s1.startsWith("3_") ? s1 : s2;
          const top = s1.startsWith("3_") ? s2 : s1;
          this._wildcardToTopSeed[wc] = top;
        }
      }
    }
    this._rebuildLookups();
  }

  _rebuildLookups() {
    this.teamToSeed = {};
    this.seedToTeam = {};
    this.groupStandings = {};
    
    for (const [group, teams] of Object.entries(this.state.groups)) {
      this.groupStandings[group] = [...teams];
      for (let pos = 0; pos < teams.length; pos++) {
        const team = teams[pos];
        const seed = `${pos + 1}${group}`;
        this.seedToTeam[seed] = team;
        this.teamToSeed[team.toLowerCase()] = seed;
        const aliases = this.state.teamAliases[team] || [];
        for (const alias of aliases) {
          this.teamToSeed[alias.toLowerCase()] = seed;
        }
      }
    }
  }

  resolveTeamToSeed(teamInput: string): string | null {
    const t = teamInput.trim();
    if (t.length === 2 && "1234".includes(t[0]) && ALL_GROUPS.includes(t[1].toUpperCase())) {
      return t[0] + t[1].toUpperCase();
    }
    return this.teamToSeed[t.toLowerCase()] || null;
  }

  getWildcardAllocation(qualifiedWildcards: string[]): Record<string, string> {
    return getWildcardAllocation(qualifiedWildcards, this._wildcardLookup);
  }

  findMatchForSeed(seed: string): number | null {
    for (const [midStr, m] of Object.entries(this.matches2026)) {
      const mid = parseInt(midStr);
      if (mid >= 73 && mid <= 88 && m.slots.includes(seed)) {
        return mid;
      }
    }
    return null;
  }

  findMatchForWinner(winnerSlot: string): number | null {
    for (const [midStr, m] of Object.entries(this.matches2026)) {
      const mid = parseInt(midStr);
      if (m.slots.includes(winnerSlot)) return mid;
    }
    return null;
  }

  liveSeedToTeam(seed: string, state?: TournamentState): string | null {
    const st = state || this.state;
    if (seed.startsWith("W") || seed.startsWith("L")) {
      const mid = parseInt(seed.substring(1));
      if (isNaN(mid)) return null;
      const result = st.results[mid];
      if (!result) return null;
      return seed.startsWith("W") ? result.winner : result.loser;
    }
    const team = st.seedToTeam(seed);
    if (team) return team;
    return this.seedToTeam[seed] || null;
  }

  resolveWinnerSlot(winnerSlot: string, state?: TournamentState): string | null {
    return this.liveSeedToTeam(winnerSlot, state);
  }

  resolveLoserSlot(loserSlot: string, state?: TournamentState): string | null {
    if (loserSlot.startsWith("W")) {
      const mid = parseInt(loserSlot.substring(1));
      if (isNaN(mid)) return null;
      const st = state || this.state;
      const result = st.results[mid];
      if (!result) return null;
      return result.loser;
    }
    return this.liveSeedToTeam(loserSlot, state);
  }

  matchInfo(mid: number): any {
    const base = this.matches2026[mid];
    const info: any = { ...base, source: "hardcoded" };
    if (mid >= 73 && mid <= 88 && this.r32Overrides[mid]) {
      const ov = this.r32Overrides[mid];
      for (const k of ["slots", "date", "venue"]) {
        if (ov[k]) info[k] = ov[k];
      }
      info.source = "espn";
    }
    return info;
  }

  refreshR32Overrides(scoreboardRaw: any): number {
    // Porting the legacy fallback is skipped here, pass scoreboardRaw
    if (!scoreboardRaw) return Object.keys(this.r32Overrides).length;
    // We would import parseR32Scoreboard from r32Source.ts and use it.
    // To avoid circular or missing dependencies right now, we will handle that when r32Source is ported.
    return Object.keys(this.r32Overrides).length;
  }

  enumerateOpponentOptions(
    slot: string,
    wildcardMap: Record<string, string>,
    seedToTeam?: Record<string, string>,
    state?: TournamentState
  ): string[] {
    const st = state || this.state;
    return enumerateOpponentOptions(slot, wildcardMap, this.matches2026, seedToTeam || this.seedToTeam, st);
  }

  defaultOpponent(options: string[], userSeed: string | null = null): string {
    if (!options || options.length === 0) return "TBD";
    if (options.length === 1) return options[0];
    const userTeam = userSeed ? this.seedToTeam[userSeed] : null;

    options.sort((a, b) => {
      let rA: any = this.teamRank[a] !== undefined ? this.teamRank[a] : this._rankDefault;
      let rB: any = this.teamRank[b] !== undefined ? this.teamRank[b] : this._rankDefault;
      
      if (userTeam) {
        if (a === userTeam) rA = 1000000000;
        if (b === userTeam) rB = 1000000000;
      }
      if (rA !== rB) return rA - rB;
      return a.localeCompare(b);
    });
    return options[0];
  }

  richOpponentLabel(
    slot: string,
    wildcardMap: Record<string, string>,
    depth: number = 0,
    collapseWildcards: boolean = false,
    userSeed: string | null = null,
    seedToTeam?: Record<string, string>,
    groupStandings?: Record<string, string[]>,
    state?: TournamentState
  ): string {
    const st = state || this.state;
    return richOpponentLabel(
      slot,
      wildcardMap,
      this.matches2026,
      seedToTeam || this.seedToTeam,
      groupStandings || this.groupStandings,
      this._wildcardToTopSeed,
      depth,
      collapseWildcards,
      userSeed,
      st,
      this.teamRank
    );
  }

  isTeamAlive(team: string, state?: TournamentState): boolean {
    const st = state || this.state;
    const seed = this.resolveTeamToSeed(team);
    if (!seed) return false;

    let teamName: string | null = null;
    if (seed.length === 2 && "1234".includes(seed[0])) {
      teamName = st.seedToTeam(seed);
      if (!teamName) return false;
    } else {
      teamName = this.seedToTeam[seed];
    }
    if (!teamName) return false;

    for (const result of Object.values(st.results)) {
      if (result.matchId >= 73 && result.matchId <= 104) {
        if (result.loser === teamName) return false;
      }
    }

    const currentSeed = st.teamToSeed(teamName) || seed;
    const group = currentSeed[1];
    const groupTeams = st.groups[group] || [];
    const livePos = groupTeams.indexOf(teamName) + 1;
    if (livePos === 0) return false;

    const standing = st.standingFor(teamName);
    const played = standing ? standing.played : 0;
    
    if (played === 3 && livePos === groupTeams.length && groupTeams.length >= 2) return false;
    if (played === 0) return true;

    if (livePos === 3 && played === 3 && this.isWildcardResolved(st)) {
      const thirdSeed = `3${group}`;
      const wcMap = this.actualWildcardMap(st);
      if (!Object.values(wcMap).includes(thirdSeed)) return false;
    }

    const remaining = 3 - played;
    const maxReachable = (standing ? standing.points : 0) + remaining * 3;
    if (groupTeams.length < 3) return true;

    const thirdName = groupTeams.length > 2 ? groupTeams[2] : null;
    const third = thirdName ? st.standingFor(thirdName) : null;
    return third === null || maxReachable >= third.points;
  }

  currentStanding(team: string, state?: TournamentState): string {
    const st = state || this.state;
    const seed = this.resolveTeamToSeed(team);
    if (!seed) return "Unknown team";

    const teamName = this.seedToTeam[seed] || team;
    const s = st.standingFor(teamName);
    const pos = parseInt(seed[0]);
    const group = seed[1];
    const ordinals: Record<number, string> = { 1: "1st", 2: "2nd", 3: "3rd", 4: "4th" };

    if (!s || s.played === 0) {
      const ord = ordinals[pos] || `${pos}th`;
      return `${ord} in Group ${group} (pre-tournament draw order)`;
    }

    const groupTeams = st.groups[group] || [];
    const livePos = groupTeams.includes(teamName) ? groupTeams.indexOf(teamName) + 1 : pos;
    const ord = ordinals[livePos] || `${livePos}th`;
    const gd = s.goalDifference;
    const gdStr = gd > 0 ? `+${gd}` : `${gd}`;

    return `${ord} in Group ${group} (${s.points} pts, ${gdStr} GD, ${s.played} played)`;
  }

  _finishedGroups(state: TournamentState): Set<string> {
    const finished = new Set<string>();
    for (const [grp, teams] of Object.entries(state.groups)) {
      if (teams && teams.length > 0) {
        let allFinished = true;
        for (const t of teams) {
          const s = state.standingFor(t);
          const played = s ? s.played : 0;
          if (played !== 3) {
            allFinished = false;
            break;
          }
        }
        if (allFinished) finished.add(grp);
      }
    }
    return finished;
  }

  isWildcardResolved(state?: TournamentState): boolean {
    const st = state || this.state;
    return this._finishedGroups(st).size >= 8;
  }

  actualWildcardMap(state?: TournamentState): Record<string, string> {
    const st = state || this.state;
    const resultMap: Record<string, string> = {};

    for (let mid = 73; mid <= 88; mid++) {
      const match = this.matches2026[mid];
      if (!match) continue;
      const result = st.results[mid];
      if (!result) continue;

      const pairs = [[match.slots[0], match.slots[1]], [match.slots[1], match.slots[0]]];
      for (const [wcSlot, fixedSlot] of pairs) {
        if (!wcSlot.startsWith("3_")) continue;
        const fixedTeam = this.seedToTeam[fixedSlot];
        if (!fixedTeam) break;
        const wcTeam = result.homeTeam === fixedTeam ? result.awayTeam : result.homeTeam;
        const wcSeed = this._teamToThirdSeed(wcTeam, st);
        if (wcSeed) resultMap[wcSlot] = wcSeed;
        break;
      }
    }

    const thirdPlace: { seed: string; s: TeamStanding | null }[] = [];
    for (const [grp, teams] of Object.entries(st.groups)) {
      if (teams.length < 3) continue;
      const name = teams[2];
      const s = st.standingFor(name);
      thirdPlace.push({ seed: `3${grp}`, s });
    }

    thirdPlace.sort((a, b) => {
      if (!a.s && !b.s) return a.seed.localeCompare(b.seed);
      if (!a.s) return 1;
      if (!b.s) return -1;
      if (a.s.points !== b.s.points) return b.s.points - a.s.points;
      if (a.s.goalDifference !== b.s.goalDifference) return b.s.goalDifference - a.s.goalDifference;
      if (a.s.goalsFor !== b.s.goalsFor) return b.s.goalsFor - a.s.goalsFor;
      return a.seed.localeCompare(b.seed);
    });

    const qualifiedSeeds = thirdPlace.slice(0, 8).map(x => x.seed);
    const algoMap = this.getWildcardAllocation(qualifiedSeeds);

    if (Object.keys(resultMap).length === 0) return algoMap;

    const merged = { ...algoMap };
    for (const [slot, realSeed] of Object.entries(resultMap)) {
      const algoSeed = merged[slot];
      if (algoSeed === realSeed) continue;

      for (const [otherSlot, otherSeed] of Object.entries(merged)) {
        if (otherSlot !== slot && otherSeed === realSeed) {
          merged[otherSlot] = algoSeed ? algoSeed : otherSeed;
          break;
        }
      }
      merged[slot] = realSeed;
    }

    return merged;
  }

  _teamToThirdSeed(teamName: string, state?: TournamentState): string | null {
    const st = state || this.state;
    for (const [grp, teams] of Object.entries(st.groups)) {
      if (teams.length >= 3 && teams[2] === teamName) {
        return `3${grp}`;
      }
    }
    return null;
  }

  wildcardCombosRemaining(state?: TournamentState): number | null {
    const st = state || this.state;
    if (!st.isLive) return null;
    // All R32 wildcard slots are determined from live results — no
    // pre-tournament combinations remain.
    return 0;
  }

  resolvePath(team: string, state?: TournamentState): any {
    const pathBuilder = require('./pathBuilder');

    if (state && state !== this.state) {
      const old = this.state;
      this.state = state;
      this._rebuildLookups();
      try {
        return pathBuilder.buildPathData(team, this, true, "top", state);
      } finally {
        this.state = old;
        this._rebuildLookups();
      }
    }
    return pathBuilder.buildPathData(team, this);
  }
}
