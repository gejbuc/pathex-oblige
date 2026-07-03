import { buildPathData } from '../src/pathBuilder';
import { FIFA2026BracketEngine } from '../src/engine';
import { TournamentState, MatchResult, TeamStanding } from '../src/models';
import { bootstrapState } from '../src/db';
import * as path from 'path';

function makeEngine(): FIFA2026BracketEngine {
  const root = path.join(__dirname, '../../../');
  const testDb = path.join(root, 'data', '_test_wildcard_path.db');
  const state = bootstrapState(
    path.join(root, 'data', 'teams.json'),
    testDb
  );
  return new FIFA2026BracketEngine(state);
}

/**
 * Build a state that simulates "all R32 played, but ESPN returned a
 * team with played < 3". This is the exact precondition for the bug
 * from GUIDE.md "Known Bug: Wildcard Speculation Still Active":
 *
 *   `isWildcardResolved` returns false because not all teams in all
 *   8 groups have `played === 3`. The old `buildPathData` then fell
 *   into `getWildcardAllocation`, which can leave some `3_` slots
 *   unmapped → resolveSlot returns null → TBD.
 *
 * After the fix, `buildPathData` uses `actualWildcardMap`
 * unconditionally and resolves all 8 wildcard slots.
 */
function makeStateWithAllR32PlayedButDataQuirk(engine: FIFA2026BracketEngine): TournamentState {
  const st = new TournamentState();
  st.snapshotId = engine.state.snapshotId;
  st.fetchedAt = engine.state.fetchedAt;
  st.source = 'espn';
  st.groups = JSON.parse(JSON.stringify(engine.state.groups));
  st.teamAliases = JSON.parse(JSON.stringify(engine.state.teamAliases));

  // Build standings: all teams in all groups have played 3 EXCEPT one
  // team in group A has played 2 (the "data quirk"). This makes
  // `isWildcardResolved` return false (it requires 8+ finished groups,
  // and group A is not "finished" with played < 3 anywhere).
  st.standings = {};
  for (const [grp, teams] of Object.entries(st.groups)) {
    for (let i = 0; i < teams.length; i++) {
      const team = teams[i];
      // Group A, position 0: 2 games played (the quirk)
      // Everyone else: 3 games played.
      const played = (grp === 'A' && i === 0) ? 2 : 3;
      st.standings[team] = new TeamStanding(team, grp, i + 1, played);
    }
  }

  // Fill in all 16 R32 results with real winners and losers so
  // `actualWildcardMap` can derive concrete 3rd-place assignments
  // from the actual match data.
  // We need 16 results; we use simple synthetic match data.
  const r32Results: [number, string, string][] = [
    [73,  'Korea Republic', 'Switzerland'],
    [74,  'Germany',        'Scotland'],
    [75,  'France',         'Spain'],
    [76,  'Argentina',      'Brazil'],
    [77,  'England',        'USA'],
    [78,  'Italy',          'Netherlands'],
    [79,  'Mexico',         'Japan'],
    [80,  'Portugal',       'Belgium'],
    [81,  'Croatia',        'Denmark'],
    [82,  'Poland',         'Austria'],
    [83,  'Sweden',         'Norway'],
    [84,  'Uruguay',        'Colombia'],
    [85,  'Canada',         'Morocco'],
    [86,  'Senegal',        'Ecuador'],
    [87,  'Australia',      'Iran'],
    [88,  'Cameroon',       'Tunisia'],
  ];
  for (const [mid, home, away] of r32Results) {
    st.results[mid] = new MatchResult(mid, home, away, 1, 0);
  }

  return st;
}

describe('buildPathData — wildcard speculation bug regression', () => {
  it('uses actualWildcardMap unconditionally, even when isWildcardResolved is false', () => {
    const engine = makeEngine();
    const st = makeStateWithAllR32PlayedButDataQuirk(engine);

    // After the fix, the path data should still build successfully
    // for a team whose R32 opponent is determined by a 3_ slot.
    // Mexico (1A) plays the winner of 3_CEFHI in R32 match 79.
    const result = buildPathData('Mexico', engine, true, 'top', st);

    // The R32 round should NOT have a TBD label for the opponent.
    // The opponent should be the actual 3rd-place team from one of
    // the groups in CEFHI, not a TBD.
    const r32 = result.rounds[0];
    expect(r32.opponent.label).not.toContain('TBD');

    // And the W-slot chain (R16, QF, SF, F) should also be free of
    // cascading TBDs.
    for (const round of result.rounds) {
      expect(round.opponent.label).not.toMatch(/^TBD$/);
    }
  });
});
