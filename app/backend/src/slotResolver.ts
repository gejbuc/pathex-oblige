/**
 * slotResolver.ts — unified slot resolution for the 2026 bracket.
 *
 * Replaces the scattered `wildcardMap → seedToTeam → state.groups` chains
 * that previously lived in labels.ts and pathBuilder.ts. Every caller
 * now goes through `resolveSlot(slot, ctx)` so a positional seed, a `3_`
 * wildcard slot, and a `W`/`L` winner slot all flow through the same
 * alive-or-not logic.
 *
 * Why this exists: see the "Architecture: Known Structural Problem"
 * section of GUIDE.md. The old code had three failure modes —
 *   1. `seedToTeam["3A"]` silently missing (wildcards fell through to TBD).
 *   2. `state?` optional signatures caused liveness to silently degrade
 *      to "always alive" when state was omitted.
 *   3. Live R32 wildcard slots were sometimes rendered as TBD because
 *      the alive check used the draw-time occupant instead of the live
 *      3rd-place qualifier from `state.groups`.
 *
 * `resolveSlot` is the only place in the codebase that touches
 * `wildcardMap` and `seedToTeam` together.
 */
import { TournamentState } from './models';
import { MatchData } from './schedule';

export interface ResolvedSlot {
  /** Concrete team name, or null when the slot is genuinely unresolved. */
  team: string | null;
  /** True iff `team` is still alive in `ctx.state`. False for eliminated
   *  teams and false for unresolved slots. */
  isAlive: boolean;
  /** Canonical seed form: `1A` / `2C` / `3A` / `3_CEFHI` / `W73` / `L101`. */
  seed: string;
}

export interface SlotContext {
  /** Required. Liveness and live-third-place lookups both require it. */
  state: TournamentState;
  /** Maps `3_ABCDF` → `3E` (wildcard allocation). */
  wildcardMap: Record<string, string>;
  /** Maps `1A` / `2C` / `3A` / etc. → team name (draw-time ordering). */
  seedToTeam: Record<string, string>;
  /** Maps group letter → ordered team list (1st..4th live, may differ
   *  from `seedToTeam` once group games are played). */
  groupStandings: Record<string, string[]>;
  /** R32 match table — needed to expand `W`/`L` slots. */
  matches: Record<number, MatchData>;
}

const WINNER_SLOT = /^W(\d+)$/;
const LOSER_SLOT = /^L(\d+)$/;
const POSITIONAL_SEED = /^[1-4][A-L]$/;
const WILDCARD_SEED = /^3[A-L]$/;

/**
 * Single source of truth for turning a slot token into a team + liveness.
 *
 *   "Mexico"           → team: "Mexico",  isAlive: <from state>
 *   "1A"               → team: seedToTeam["1A"] ?? state.seedToTeam("1A"), isAlive: <from state>
 *   "3A"               → team: state.seedToTeam("3A") ?? seedToTeam["3A"], isAlive: <from state>
 *   "3_ABCDF"          → team: lookupLiveThirdTeam(wildcardMap[slot]), isAlive: <from state>
 *   "W73"              → team: state.results[73]?.winner ?? null, isAlive: <from state>
 *   "L101"             → team: state.results[101]?.loser ?? null, isAlive: <from state>
 *   anything else      → team: null, isAlive: false
 *
 * Liveness is always derived from `ctx.state.results` for matchIds
 * 73..104. There is no silent "always alive" fallback — `ctx.state` is
 * required, so the type system enforces it.
 */
export function resolveSlot(slot: string, ctx: SlotContext): ResolvedSlot {
  // W-slot: winner of a knockout match. If the match hasn't been played
  // yet, the winner is genuinely unknown — return null, not TBD, not the
  // draw-time occupant. Callers can decide how to render that.
  const wMatch = WINNER_SLOT.exec(slot);
  if (wMatch) {
    const mid = parseInt(wMatch[1]);
    const result = ctx.state.results[mid];
    const team = result ? result.winner : null;
    return { team, isAlive: team !== null && isTeamAliveInState(team, ctx.state), seed: slot };
  }

  // L-slot: loser of a knockout match. Used only for the third-place
  // play-off. Same null-when-unplayed contract as W-slot.
  const lMatch = LOSER_SLOT.exec(slot);
  if (lMatch) {
    const mid = parseInt(lMatch[1]);
    const result = ctx.state.results[mid];
    const team = result ? result.loser : null;
    return { team, isAlive: team !== null && isTeamAliveInState(team, ctx.state), seed: slot };
  }

  // 3_ wildcard slot (e.g. "3_ABCDF"). Resolve via wildcardMap to a
  // 3X seed, then prefer the *live* 3rd-place team from state.groups
  // (which can diverge from the draw-time occupant once group games
  // are played). Fall back to seedToTeam[3X] for the bootstrap case
  // where state.groups is still in draw order.
  if (slot.startsWith("3_")) {
    const resolvedSeed = ctx.wildcardMap[slot];
    if (resolvedSeed) {
      const team = lookupLiveThirdTeam(resolvedSeed, ctx.state)
                || ctx.seedToTeam[resolvedSeed]
                || null;
      return {
        team,
        isAlive: team !== null && isTeamAliveInState(team, ctx.state),
        seed: slot,
      };
    }
    return { team: null, isAlive: false, seed: slot };
  }

  // Positional seed (1A..4L) or wildcard seed (3A..3L). Try the live
  // state first (so a 3A whose real 3rd-place finisher is a different
  // team is rendered correctly), then fall back to the draw-time map.
  if (POSITIONAL_SEED.test(slot) || WILDCARD_SEED.test(slot)) {
    const team = ctx.state.seedToTeam(slot) || ctx.seedToTeam[slot] || null;
    return {
      team,
      isAlive: team !== null && isTeamAliveInState(team, ctx.state),
      seed: slot,
    };
  }

  // Anything else (e.g. a free-form team name) — treat as a concrete
  // team reference and check liveness directly. This lets `resolveSlot`
  // also act as a team-liveness oracle for callers like
  // `enumerateOpponentOptions` that already have a team in hand.
  if (slot) {
    return {
      team: slot,
      isAlive: isTeamAliveInState(slot, ctx.state),
      seed: slot,
    };
  }

  return { team: null, isAlive: false, seed: slot };
}

/**
 * Returns true iff `teamName` has not lost any knockout match
 * (matchId 73..104) in `state`. Replaces the old
 * `labels.isTeamAliveInState`, but unlike the old version this is never
 * optional — callers must supply state, because the type system now
 * requires it via SlotContext.
 */
export function isTeamAliveInState(teamName: string, state: TournamentState): boolean {
  if (!teamName) return false;
  for (const result of Object.values(state.results)) {
    if (result.matchId >= 73 && result.matchId <= 104) {
      if (result.loser === teamName) return false;
    }
  }
  return true;
}

/**
 * Resolve a 3X seed (e.g. "3A") to the *live* 3rd-place team in that
 * group, using state.groups. Returns null if the group/position cannot
 * be resolved (pre-tournament, missing group, or fewer than 3 teams).
 *
 * Why: `seedToTeam["3A"]` reflects draw-time ordering and can diverge
 * from the actual 3rd-place finisher once group games are played.
 * Liveness checks must use the real qualifier, not the draw-time
 * occupant.
 */
function lookupLiveThirdTeam(resolvedSeed: string, state: TournamentState): string | null {
  if (!resolvedSeed || resolvedSeed.length < 2) return null;
  if (resolvedSeed[0] !== '3') return null;
  const group = resolvedSeed.substring(1).toUpperCase();
  const teams = state.groups[group];
  if (!teams || teams.length < 3) return null;
  return teams[2] || null;
}
