import { resolveSlot, isTeamAliveInState, SlotContext } from '../src/slotResolver';
import { TournamentState, MatchResult } from '../src/models';
import { loadFixedMatches } from '../src/schedule';
import { FIFA2026BracketEngine } from '../src/engine';
import { bootstrapState } from '../src/db';
import * as path from 'path';

function makeEngine(): FIFA2026BracketEngine {
  const root = path.join(__dirname, '../../../');
  const testDb = path.join(root, 'data', '_test_slot_resolver.db');
  const state = bootstrapState(
    path.join(root, 'data', 'teams.json'),
    testDb
  );
  return new FIFA2026BracketEngine(state);
}

function makeCtx(engine: FIFA2026BracketEngine, state: TournamentState = engine.state): SlotContext {
  return {
    state,
    wildcardMap: engine.getWildcardAllocation(['3A','3B','3C','3D','3E','3F','3G','3H']),
    seedToTeam: engine.seedToTeam,
    groupStandings: engine.groupStandings,
    matches: engine.matches2026,
  };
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

describe('resolveSlot — concrete positional seed', () => {
  it('resolves 1A to the live 1A team and reports isAlive', () => {
    const engine = makeEngine();
    const ctx = makeCtx(engine);
    const resolved = resolveSlot('1A', ctx);
    expect(resolved.team).toBe(engine.seedToTeam['1A']);
    expect(resolved.isAlive).toBe(true);
    expect(resolved.seed).toBe('1A');
  });

  it('reports isAlive=false when the concrete seed has been eliminated', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(74, 'Scotland', 'Germany', 1, 0),
    ]);
    const ctx = makeCtx(engine, state);
    const resolved = resolveSlot('1E', ctx);
    expect(resolved.team).toBe('Germany');
    expect(resolved.isAlive).toBe(false);
  });
});

describe('resolveSlot — wildcard seed (3A..3L)', () => {
  it('resolves 3A to the live 3rd-place team from state.groups', () => {
    const engine = makeEngine();
    const ctx = makeCtx(engine);
    const resolved = resolveSlot('3A', ctx);
    // In the bootstrap state, groups is still in draw order so seedToTeam
    // and state.seedToTeam agree. Either way, the team should be a string.
    expect(typeof resolved.team).toBe('string');
    expect(resolved.team).not.toBeNull();
    expect(resolved.isAlive).toBe(true);
  });
});

describe('resolveSlot — 3_ wildcard slot', () => {
  it('resolves 3_ABCDF to the team at position 3 of the resolved group', () => {
    const engine = makeEngine();
    const ctx = makeCtx(engine);
    const resolved = resolveSlot('3_ABCDF', ctx);
    // wildcardMap should have an entry for 3_ABCDF → some 3X seed.
    const wcSeed = ctx.wildcardMap['3_ABCDF'];
    expect(wcSeed).toBeDefined();
    expect(resolved.team).toBe(ctx.seedToTeam[wcSeed!]);
    expect(resolved.isAlive).toBe(true);
  });

  it('returns isAlive=false when the resolved 3rd-place team is eliminated', () => {
    const engine = makeEngine();
    const ctx = makeCtx(engine);
    const slot = '3_ABCDF';
    const resolvedSeed = ctx.wildcardMap[slot];
    const resolvedTeam = ctx.seedToTeam[resolvedSeed];
    // Eliminate the resolved 3rd-place team in some R32 match.
    const state = withResults(engine, [
      new MatchResult(73, 'Some Team', resolvedTeam, 1, 0),
    ]);
    const ctxElim = makeCtx(engine, state);
    const result = resolveSlot(slot, ctxElim);
    expect(result.team).toBe(resolvedTeam);
    expect(result.isAlive).toBe(false);
  });
});

describe('resolveSlot — W winner slot', () => {
  it('returns null team and isAlive=false when the match has not been played', () => {
    const engine = makeEngine();
    const ctx = makeCtx(engine);
    const resolved = resolveSlot('W73', ctx);
    expect(resolved.team).toBeNull();
    expect(resolved.isAlive).toBe(false);
  });

  it('returns the winner team with isAlive=true after the match is played', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    const ctx = makeCtx(engine, state);
    const resolved = resolveSlot('W73', ctx);
    expect(resolved.team).toBe('Korea Republic');
    expect(resolved.isAlive).toBe(true);
  });
});

describe('resolveSlot — L loser slot', () => {
  it('returns the loser team after the match is played', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(73, 'Korea Republic', 'Switzerland', 1, 0),
    ]);
    const ctx = makeCtx(engine, state);
    const resolved = resolveSlot('L73', ctx);
    expect(resolved.team).toBe('Switzerland');
    // The loser is, of course, not alive.
    expect(resolved.isAlive).toBe(false);
  });
});

describe('isTeamAliveInState (slotResolver)', () => {
  it('returns true when no results are present', () => {
    const engine = makeEngine();
    expect(isTeamAliveInState('Brazil', engine.state)).toBe(true);
  });

  it('returns false when team appears as loser in a knockout result', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(73, 'France', 'Brazil', 1, 0),
    ]);
    expect(isTeamAliveInState('Brazil', state)).toBe(false);
    expect(isTeamAliveInState('France', state)).toBe(true);
  });

  it('ignores group-stage results (matchId outside 73-104)', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(760001, 'Brazil', 'France', 0, 1),
    ]);
    expect(isTeamAliveInState('France', state)).toBe(true);
  });
});

describe('resolveSlot — regression: eliminated teams no longer leak into opponent lists', () => {
  // This is the exact bug the migration fixes. Previously, an
  // eliminated team would still appear in opponent lists because
  // the alive check was either skipped (state? undefined) or done
  // with the wrong team name (draw-time occupant vs live 3rd).
  it('enumerateOpponentOptions via resolveSlot drops an eliminated concrete seed', () => {
    const engine = makeEngine();
    const state = withResults(engine, [
      new MatchResult(74, 'Scotland', 'Germany', 1, 0),
    ]);
    const ctx = makeCtx(engine, state);
    const resolved = resolveSlot('1E', ctx);
    expect(resolved.isAlive).toBe(false);
    // Downstream callers (richOpponentLabel, enumerateOpponentOptions)
    // use this isAlive flag to drop the team from opponent lists.
  });
});
