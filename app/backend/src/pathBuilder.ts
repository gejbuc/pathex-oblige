import { TournamentState } from './models';
import { getFlag } from './flags';
import { FIFA2026BracketEngine } from './engine';
import { loadFixedMatches } from './schedule';
import { SlotContext } from './slotResolver';
import { formatTeam } from './labels';

export const DEFAULT_WILDCARDS = ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"];
export const REFRESH_TTL_SECONDS = 300;

/**
 * Build a SlotContext for the current request. Centralised so every
 * internal code path (round building, opponent lookup, result lookup)
 * shares the same context, with state guaranteed to be non-null.
 *
 * Why: per GUIDE.md, the old code had state? as optional, which caused
 * liveness to silently degrade to "always alive" — that's how
 * eliminated teams bled into opponent lists. By constructing the
 * context here once, with state resolved from the function arg or
 * engine.state as fallback, downstream callers never see a missing
 * state.
 */
function makeSlotContext(
  state: TournamentState,
  wildcardMap: Record<string, string>,
  seedToTeam: Record<string, string>,
  groupStandings: Record<string, string[]>,
  engine: FIFA2026BracketEngine
): SlotContext {
  return {
    state,
    wildcardMap,
    seedToTeam,
    groupStandings,
    matches: engine.matches2026,
  };
}

export function buildPathData(
  team: string,
  engine: FIFA2026BracketEngine,
  collapseWildcards: boolean = true,
  view: string = "top",
  state?: TournamentState,
  lookups?: any
): any {
  // Resolve state up front so the SlotContext can be built with a
  // guaranteed non-null state. This is the single point where the
  // engine.state fallback lives — everywhere else sees a TournamentState.
  const st: TournamentState = state || engine.state;
  const seedToTeam = (lookups && lookups.seedToTeam) ? lookups.seedToTeam : engine.seedToTeam;
  const groupStandings = (lookups && lookups.groupStandings) ? lookups.groupStandings : engine.groupStandings;

  const seed = engine.resolveTeamToSeed(team);
  if (!seed) return { error: `Unknown team: '${team}'` };

  const teamName = seedToTeam[seed] || seed;

  if (!engine.isTeamAlive(team, st)) {
    const eliminatedInRound = findEliminationRound(teamName, st);
    const [eliminatedBy, eliminationScore] = findEliminator(teamName, st);
    const payload: any = {
      error: `${teamName} has been eliminated from the tournament.`,
      team: teamName,
      seed,
      eliminated: true,
    };
    if (eliminatedInRound) payload.eliminated_in_round = eliminatedInRound;
    if (eliminatedBy) payload.eliminated_by = eliminatedBy;
    if (eliminationScore) payload.elimination_score = eliminationScore;
    return payload;
  }

  // GUIDE.md "Known Bug: Wildcard Speculation Still Active":
  //
  // The previous version branched on `engine.isWildcardResolved(st)`,
  // which is true only when 8+ groups have *all three* group games
  // played. If ESPN returned a team with `played < 3` due to a data
  // quirk, the condition was false and we fell into
  // `getWildcardAllocation` — the pre-tournament backtracking solver.
  // That solver does not guarantee coverage of all 8 `3_` slots for
  // every possible input, so some slots got no entry in `wildcardMap`
  // and `resolveSlot` returned `{ team: null }` for them. That TBD
  // then propagated through W-slot recursion into SF and Final
  // labels.
  //
  // All R32 matches are done now. `actualWildcardMap` derives real
  // assignments from `state.results` and `state.groups`, so use it
  // unconditionally. The only safe fallback trigger is an *empty*
  // result map (genuinely no data at all) — not an uncertain
  // `isWildcardResolved` check.
  let wildcardMap: Record<string, string> = engine.actualWildcardMap(st);
  if (Object.keys(wildcardMap).length === 0) {
    wildcardMap = engine.getWildcardAllocation(DEFAULT_WILDCARDS);
  }

  let r32MatchId = engine.findMatchForSeed(seed);
  if (r32MatchId === null) {
    for (const [wcSlot, wcSeed] of Object.entries(wildcardMap)) {
      if (wcSeed === seed) {
        r32MatchId = engine.findMatchForSeed(wcSlot);
        break;
      }
    }
  }

  if (r32MatchId === null) {
    return { error: `${teamName} did not qualify for the knockout stage.` };
  }

  // Build SlotContext once, here, where all four inputs already exist.
  // buildRounds and friends take it instead of (wildcardMap, seedToTeam,
  // groupStandings, state) tuples — so they can never end up with a
  // mismatched set, and so the type system enforces state presence.
  const ctx = makeSlotContext(st, wildcardMap, seedToTeam, groupStandings, engine);

  const rounds = buildRounds(
    seed, teamName, r32MatchId, ctx, engine, collapseWildcards
  );

  const group = seed[1];
  const pos = parseInt(seed[0]);
  const groupTeams = groupStandings[group] || [];
  const currentPos = groupTeams.includes(teamName) ? groupTeams.indexOf(teamName) + 1 : pos;

  return {
    team: teamName,
    seed,
    flag: getFlag(teamName),
    group,
    current_position: currentPos,
    current_standing: engine.currentStanding(teamName, st),
    is_alive: true,
    view,
    wildcards_collapsed: collapseWildcards,
    wildcard_combos_remaining: engine.wildcardCombosRemaining(st),
    data_age_seconds: st.ageSeconds(),
    data_age_display: st.ageDisplay(),
    data_source: st.source,
    snapshot_id: st.snapshotId,
    rounds,
  };
}

function buildRounds(
  seed: string,
  teamName: string,
  r32MatchId: number,
  ctx: SlotContext,
  engine: FIFA2026BracketEngine,
  collapseWildcards: boolean
): any[] {
  const rounds = [];
  let currentWinnerSlot = `W${r32MatchId}`;

  for (let roundNum = 0; roundNum < 6; roundNum++) {
    const matchId = roundNum === 0 ? r32MatchId : engine.findMatchForWinner(currentWinnerSlot);
    if (matchId === null) break;

    const match = engine.matchInfo(matchId);
    const stage = match.stage || "";
    const [s1, s2] = match.slots;

    const oppSlot = findOpponentSlot(roundNum, seed, s1, s2, ctx.wildcardMap, currentWinnerSlot);

    // The engine wrapper now also accepts an optional ctx/state pair,
    // but it falls back to engine.state. We pass ctx.state explicitly
    // so the engine's wrappers use the same state the rest of this
    // function is using — no chance of a stale engine.state slipping
    // through if the caller passed a different state.
    const resultInfo = findMatchResult(roundNum, matchId, oppSlot, teamName, engine, ctx.state, ctx.seedToTeam);

    let options = engine.enumerateOpponentOptions(oppSlot, ctx.wildcardMap, ctx.seedToTeam, ctx.state);
    let oppLabel = engine.richOpponentLabel(
      oppSlot, ctx.wildcardMap, 0, collapseWildcards, seed, ctx.seedToTeam, ctx.groupStandings, ctx.state
    );

    // Played rounds: use the actual opponent from the result, not
    // speculative slot labels that hide eliminated teams as TBD.
    const played = ctx.state.results[matchId];
    if (played && (played.homeTeam === teamName || played.awayTeam === teamName)) {
      const actualOpp = played.homeTeam === teamName ? played.awayTeam : played.homeTeam;
      options = [actualOpp];
      oppLabel = formatTeam(actualOpp);
    }

    const sanitized = options.map(o => o === teamName ? "__SELF__" : o);
    const defaultName = pickDefault(engine, options, seed, teamName);

    const roundEntry = {
      stage,
      match_id: matchId,
      city: match.city || "",
      venue: match.venue || "",
      date: match.date,
      region: match.region,
      source: match.source || "hardcoded",
      opponent: {
        type: options.length === 1 ? "certain" : "either",
        options: sanitized,
        default: defaultName === teamName ? "__SELF__" : defaultName,
        label: oppLabel,
      },
      result: resultInfo,
    };
    rounds.push(roundEntry);

    if (resultInfo && resultInfo.winner && resultInfo.winner !== teamName) {
      break;
    }

    currentWinnerSlot = `W${matchId}`;
    if (stage === "Final") break;
  }

  return rounds;
}

function findOpponentSlot(
  roundNum: number, seed: string, s1: string, s2: string, wildcardMap: Record<string, string>, currentWinnerSlot: string
): string {
  if (roundNum === 0) {
    for (const ms of [s1, s2]) {
      if (ms === seed) return ms === s1 ? s2 : s1;
      if (ms.startsWith("3_") && wildcardMap[ms] === seed) {
        return ms === s1 ? s2 : s1;
      }
    }
    return s1 === seed ? s2 : s1;
  }
  return s1 === currentWinnerSlot ? s2 : s1;
}

export function nextOpponentSlot(
  roundNum: number, seed: string, s1: string, s2: string, wildcardMap: Record<string, string>, currentWinnerSlot: string
): string {
  return findOpponentSlot(roundNum, seed, s1, s2, wildcardMap, currentWinnerSlot);
}

function pickDefault(engine: FIFA2026BracketEngine, options: string[], userSeed: string, teamName: string): string {
  let name = engine.defaultOpponent(options, userSeed);
  if (name === teamName) {
    name = options.find(o => o !== teamName) || "TBD";
  }
  return name;
}

function findMatchResult(
  roundNum: number, matchId: number, oppSlot: string, teamName: string, engine: FIFA2026BracketEngine, st: TournamentState, seedToTeam?: Record<string, string>
): any {
  const _seedToTeam = seedToTeam || engine.seedToTeam;
  const result = st.results[matchId];

  if (result) {
    if (result.homeTeam === teamName || result.awayTeam === teamName) {
      return { score: result.scoreLine(), winner: result.winner };
    }
    return null;
  }

  if (roundNum === 0 && _seedToTeam[oppSlot]) {
    const oppName = _seedToTeam[oppSlot];
    const r = st.resultForTeams(teamName, oppName);
    if (r) {
      return { score: r.scoreLine(), winner: r.winner };
    }
  }

  return null;
}

function findEliminationRound(teamName: string, st: TournamentState): string | null {
  const schedule = loadFixedMatches();
  for (const result of Object.values(st.results)) {
    if (result.matchId >= 73 && result.matchId <= 104 && result.loser === teamName) {
      return schedule[result.matchId]?.stage || null;
    }
  }
  return null;
}

function findEliminator(teamName: string, st: TournamentState): [string | null, string | null] {
  for (const result of Object.values(st.results)) {
    if (result.matchId >= 73 && result.matchId <= 104 && result.loser === teamName) {
      return [result.winner, result.scoreLine()];
    }
  }
  return [null, null];
}
