import { enumerateOpponentOptions, richOpponentLabel, isTeamAliveInState } from '../src/labels';
import { loadFixedMatches } from '../src/schedule';
import { FIFA2026BracketEngine } from '../src/engine';
import { TournamentState, MatchResult } from '../src/models';
import { bootstrapState } from '../src/db';
import * as path from 'path';

function makeEngine(): FIFA2026BracketEngine {
  // Use a temp DB so tests don't pollute data/tournament.db
  const root = path.join(__dirname, '../../../');
  const testDb = path.join(root, 'data', '_test_labels_eliminated.db');
  const state = bootstrapState(
    path.join(root, 'data', 'teams.json'),
    testDb
  );
  return new FIFA2026BracketEngine(state);
}

function withResults(engine: FIFA2026BracketEngine, results: MatchResult[]): TournamentState {
  const st = new TournamentState();
  st.snapshotId = engine.state.snapshotId;
  st.fetchedAt = engine.state.fetchedAt;
  st.source = engine.state.source;
  st.groups = engine.state.groups;
  st.teamAliases = engine.state.teamAliases;
  st.standings = engine.state.standings;
  for (const r of results) st.results[r.matchId] = r;
  return st;
}

describe('isTeamAliveInState helper', () => {
  it('returns true when state is null/undefined', () => {
    expect(isTeamAliveInState('Brazil', null)).toBe(true);
    expect(isTeamAliveInState('Brazil', undefined)).toBe(true);
  });

  it('returns true when no results are present', () => {
    const state = new TournamentState();
    expect(isTeamAliveInState('Brazil', state)).toBe(true);
  });

  it('returns false when team appears as loser in a knockout result', () => {
    const state = new TournamentState();
    // France (home) beats Brazil (away) 1-0 → Brazil is the loser.
    state.results[73] = new MatchResult(73, 'France', 'Brazil', 1, 0);
    expect(isTeamAliveInState('Brazil', state)).toBe(false);
    expect(isTeamAliveInState('France', state)).toBe(true);
  });

  it('ignores group-stage results (matchId outside 73-104)', () => {
    const state = new TournamentState();
    state.results[760001] = new MatchResult(760001, 'Brazil', 'France', 0, 1);
    expect(isTeamAliveInState('France', state)).toBe(true);
  });
});

describe('enumerateOpponentOptions — eliminated-team filtering', () => {
  it('returns the same list as before when no teams are eliminated (backwards compat)', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // W73 = 2A vs 2B. No results yet → no filter applied.
    const opts = enumerateOpponentOptions('W73', wildcardMap, matches, engine.seedToTeam, engine.state);
    expect(opts.sort()).toEqual(['Korea Republic', 'Switzerland']);
  });

  it('filters out an eliminated team from a W-slot union', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // Knock out Switzerland in R32 match 73 — only Korea Republic survives.
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    const opts = enumerateOpponentOptions('W73', wildcardMap, matches, engine.seedToTeam, state);
    expect(opts).toEqual(['Korea Republic']);
  });

  it('returns an empty list when both teams in a W-slot are eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // Match 73 not played — both feeder teams eliminated in later fixtures.
    const eliminatedState = withResults(engine, [
      new MatchResult(90, 'Argentina', 'Korea Republic', 1, 0),
      new MatchResult(91, 'Germany', 'Switzerland', 1, 0),
    ]);
    const opts = enumerateOpponentOptions('W73', wildcardMap, matches, engine.seedToTeam, eliminatedState);
    expect(opts).toEqual([]);
  });

  it('returns empty list for a concrete seed that is eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // 1E = Germany; eliminate them in match 74.
    const state = withResults(engine, [
      new MatchResult(74, 'Scotland', 'Germany', 1, 0),
    ]);
    const opts = enumerateOpponentOptions('1E', wildcardMap, matches, engine.seedToTeam, state);
    expect(opts).toEqual([]);
  });

  it('returns the resolved wildcard team if it is still alive', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // Find which team fills 3_ABCDF in the default allocation.
    const slot = '3_ABCDF';
    const resolvedSeed = wildcardMap[slot];
    const resolvedTeam = engine.seedToTeam[resolvedSeed];
    const opts = enumerateOpponentOptions(slot, wildcardMap, matches, engine.seedToTeam, engine.state);
    expect(opts).toEqual([resolvedTeam]);
  });

  it('filters out a wildcard team that has been eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const slot = '3_ABCDF';
    const resolvedSeed = wildcardMap[slot];
    const resolvedTeam = engine.seedToTeam[resolvedSeed];
    // Eliminate the resolved team in some unrelated R32 match.
    const state = withResults(engine, [
      new MatchResult(73, 'Some Team', resolvedTeam, 1, 0),
    ]);
    const opts = enumerateOpponentOptions(slot, wildcardMap, matches, engine.seedToTeam, state);
    expect(opts).toEqual([]);
  });
});

describe('richOpponentLabel — eliminated-team filtering', () => {
  it('returns TBD for a concrete seed that is eliminated (not the team name)', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // Knock Germany out in match 74.
    const state = withResults(engine, [
      new MatchResult(74, 'Scotland', 'Germany', 1, 0),
    ]);
    const label = richOpponentLabel(
      '1E', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, false, null, state
    );
    expect(label).toBe('TBD');
  });

  it('returns just the surviving side when one team in a W-slot is eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // Knock Switzerland out — only Korea Republic survives.
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    const label = richOpponentLabel(
      'W73', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, false, null, state
    );
    expect(label).toContain('Korea Republic');
    expect(label).not.toContain('Switzerland');
    expect(label).not.toContain('  or  ');
  });

  it('returns TBD when both W-slot candidates are eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const state = withResults(engine, [
      new MatchResult(90, 'Argentina', 'Korea Republic', 1, 0),
      new MatchResult(91, 'Germany', 'Switzerland', 1, 0),
    ]);
    const label = richOpponentLabel(
      'W73', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, false, null, state
    );
    expect(label).toBe('TBD');
  });

  it('returns the played winner when the feeder match is already decided', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const state = withResults(engine, [
      new MatchResult(73, 'Argentina', 'Korea Republic', 1, 0),
    ]);
    const label = richOpponentLabel(
      'W73', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, false, null, state
    );
    expect(label).toContain('Argentina');
    expect(label).not.toContain('  or  ');
  });

  it('falls through to wildcard team when top-seed (collapse target) is eliminated', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    // 3_ABCDF collaposes to 1E (Germany) by default.
    // Eliminate Germany → fallback should be the 3X concrete team.
    const state = withResults(engine, [
      new MatchResult(74, 'Scotland', 'Germany', 1, 0),
    ]);
    const label = richOpponentLabel(
      '3_ABCDF', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, true, '2K', state
    );
    expect(label).not.toContain('Germany');
    expect(label).toContain('3rd');
  });

  it('still works correctly when no teams are eliminated (no state change)', () => {
    const engine = makeEngine();
    const matches = engine.matches2026;
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const label = richOpponentLabel(
      'W73', wildcardMap, matches, engine.seedToTeam, engine.groupStandings,
      engine._wildcardToTopSeed, 0, false, null, engine.state
    );
    // After the fix, only the surviving side should be shown, without the "or" join.
    expect(label).toContain('Korea Republic');
    expect(label).not.toContain('Switzerland');
    expect(label).not.toContain('  or  ');
  });
});

describe('engine wrapper — state threading', () => {
  it('enumerateOpponentOptions applies elimination filter when state is passed', () => {
    const engine = makeEngine();
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    // Without state — both teams returned.
    const fullOpts = engine.enumerateOpponentOptions('W73', wildcardMap);
    expect(fullOpts.sort()).toEqual(['Korea Republic', 'Switzerland']);
    // With state — Switzerland filtered out.
    const filteredOpts = engine.enumerateOpponentOptions('W73', wildcardMap, undefined, state);
    expect(filteredOpts).toEqual(['Korea Republic']);
  });

  it('richOpponentLabel applies elimination filter when state is passed', () => {
    const engine = makeEngine();
    const wildcardMap = engine.getWildcardAllocation([
      '3A', '3B', '3C', '3D', '3E', '3F', '3G', '3H',
    ]);
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    const label = engine.richOpponentLabel('W73', wildcardMap, 0, false, null, undefined, undefined, state);
    expect(label).toContain('Korea Republic');
    expect(label).not.toContain('Switzerland');
    expect(label).not.toContain('  or  ');
  });
});
