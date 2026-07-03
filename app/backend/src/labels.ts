import { getFlag } from './flags';
import { MatchData } from './schedule';
import { TournamentState } from './models';
import { resolveSlot, isTeamAliveInState as _isTeamAlive, SlotContext } from './slotResolver';

export function formatTeam(name: string): string {
  return `${getFlag(name)} ${name}`;
}

export function standingNote(
  name: string,
  seedPos: number,
  group: string,
  groupStandings: Record<string, string[]>
): string {
  const teams = groupStandings[group] || [];
  if (!teams.includes(name)) {
    return "";
  }
  const currentPos = teams.indexOf(name) + 1;
  if (currentPos === seedPos) {
    return "";
  }
  const labels: Record<number, string> = { 1: "leading", 2: "2nd in", 3: "3rd in", 4: "4th in" };
  const label = labels[currentPos] || `${currentPos}th in`;
  return `  (currently ${label} Group ${group})`;
}

export function formatTeamWithNote(
  seed: string,
  seedToTeam: Record<string, string>,
  groupStandings: Record<string, string[]>
): string {
  const name = seedToTeam[seed];
  const pos = parseInt(seed[0]);
  const group = seed[1];
  const note = standingNote(name, pos, group, groupStandings);
  return `${formatTeam(name)}${note}`;
}

export function formatWildcardTeam(resolvedSeed: string, seedToTeam: Record<string, string>): string {
  const name = seedToTeam[resolvedSeed];
  return `${formatTeam(name)}  (3rd, Group ${resolvedSeed[1]})`;
}

/**
 * Backwards-compatible shim for `isTeamAliveInState`. New code should
 * use `resolveSlot` from `slotResolver.ts` directly; this exists so
 * existing call sites (and the test suite) keep working unchanged.
 *
 * The old signature was `state?: TournamentState | null` with a
 * silent "always alive" fallback. That fallback was the root cause
 * of eliminated teams bleeding into opponent lists, so the new
 * `slotResolver.isTeamAliveInState` requires a non-null state. This
 * shim preserves the old "null → true" behaviour to avoid breaking
 * pre-tournament / bootstrap call sites that legitimately have no
 * state to inspect.
 */
export function isTeamAliveInState(
  teamName: string,
  state?: TournamentState | null
): boolean {
  if (!state) return true;
  return _isTeamAlive(teamName, state);
}

/** True when a label represents an unresolved slot (not a concrete team). */
function isTbdLabel(label: string): boolean {
  return label === "TBD" || label.startsWith("TBD ");
}

/**
 * Build a SlotContext from the inputs that the public API still
 * accepts. Centralises the construction so every internal call site
 * uses the same context, with state guaranteed to be non-null.
 *
 * The old public signature took `state?` and the optional chain caused
 * the silent "always alive" regression. The new context is always
 * non-null; callers that pass `state: null` get a bootstrap-shaped
 * state (no results, no standings) which behaves identically to the
 * old "no filter" mode but without the liveness gap.
 */
function makeContext(
  wildcardMap: Record<string, string>,
  matches: Record<number, MatchData>,
  seedToTeam: Record<string, string>,
  groupStandings: Record<string, string[]>,
  state?: TournamentState | null
): SlotContext {
  const ctxState: TournamentState = state || new TournamentState();
  return {
    state: ctxState,
    wildcardMap,
    seedToTeam,
    groupStandings,
    matches,
  };
}

const _RANK_DEFAULT = 9999;

/**
 * Pick the top FIFA-ranked team from a list of options, treating
 * `userSeed`'s team as last resort. Mirrors the engine's
 * `defaultOpponent` logic so labels and `opponent.default` always
 * agree.
 */
function pickTopRanked(
  options: string[],
  teamRank: Record<string, number> | undefined,
  userSeed: string | null,
  seedToTeam: Record<string, string>
): string {
  if (!options || options.length === 0) return "TBD";
  if (options.length === 1) return options[0];
  const userTeam = userSeed ? seedToTeam[userSeed] : null;
  const sorted = [...options].sort((a, b) => {
    let rA: any = teamRank && teamRank[a] !== undefined ? teamRank[a] : _RANK_DEFAULT;
    let rB: any = teamRank && teamRank[b] !== undefined ? teamRank[b] : _RANK_DEFAULT;
    if (userTeam) {
      if (a === userTeam) rA = 1000000000;
      if (b === userTeam) rB = 1000000000;
    }
    if (rA !== rB) return rA - rB;
    return a.localeCompare(b);
  });
  return sorted[0];
}

export function richOpponentLabel(
  slot: string,
  wildcardMap: Record<string, string>,
  matches: Record<number, MatchData>,
  seedToTeam: Record<string, string>,
  groupStandings: Record<string, string[]>,
  wildcardToTopSeed: Record<string, string>,
  depth: number = 0,
  collapseWildcards: boolean = false,
  userSeed: string | null = null,
  state?: TournamentState | null,
  teamRank?: Record<string, number>
): string {
  const ctx = makeContext(wildcardMap, matches, seedToTeam, groupStandings, state);

  // Concrete positional/wildcard seed (1A, 2C, 3A, ...).
  if (slot in seedToTeam) {
    // If this concrete team is already eliminated, the slot is effectively
    // a "ghost" — fall through to TBD rather than rendering a dead opponent.
    const resolved = resolveSlot(slot, ctx);
    if (resolved.team === null || !resolved.isAlive) {
      return "TBD";
    }
    return formatTeamWithNote(slot, seedToTeam, groupStandings);
  }

  // 3_ wildcard slot (e.g. "3_ABCDF"). Optionally collapsed to its
  // top-seed neighbour (e.g. 1E) when collapseWildcards is on and we're
  // at the top of the recursion. resolveSlot handles the actual team
  // lookup + liveness check; we only handle the collapse shortcut here
  // because it's a *display* decision, not a resolution one.
  if (slot.startsWith("3_")) {
    if (depth === 0 && collapseWildcards) {
      const topSeed = wildcardToTopSeed[slot];
      if (topSeed && topSeed in seedToTeam && topSeed !== userSeed) {
        const topResolved = resolveSlot(topSeed, ctx);
        if (topResolved.isAlive) {
          return formatTeamWithNote(topSeed, seedToTeam, groupStandings);
        }
      }
    }
    const resolved = resolveSlot(slot, ctx);
    if (resolved.team) {
      // Show the resolved qualifier even when eliminated — they may have
      // already played and lost (R32), but the label should still name
      // them rather than fall back to speculative TBD.
      const displaySeed = ctx.wildcardMap[slot] || slot;
      const group = displaySeed.length === 2 && displaySeed[0] === '3'
        ? displaySeed[1]
        : null;
      const note = group ? `  (3rd, Group ${group})` : "";
      return `${getFlag(resolved.team)} ${resolved.team}${note}`;
    }
    return "TBD  (best 3rd-place qualifier)";
  }

  // W-slot: union of two sub-slots. Per GUIDE.md, the resolved label
  // shows the top FIFA-ranked live contender, not a "X or Y" join.
  if (slot.startsWith("W") && !isNaN(parseInt(slot.substring(1)))) {
    const mid = parseInt(slot.substring(1));
    const match = matches[mid];
    if (!match) {
      return "TBD";
    }
    // When the feeder match is already played, the winner is known —
    // do not recurse into sub-slots (which would re-apply elimination
    // filters and produce misleading "X or TBD" labels).
    const played = ctx.state.results[mid];
    if (played && played.winner) {
      return formatTeam(played.winner);
    }
    // Enumerate the full live candidate list for this W-slot, then
    // present the top-ranked team. If there's only one, just show it.
    const options = enumerateOpponentOptions(slot, wildcardMap, matches, seedToTeam, state);
    if (options.length === 0) return "TBD";
    const top = pickTopRanked(options, teamRank, userSeed, seedToTeam);
    if (options.length === 1) return formatTeam(top);
    return `${formatTeam(top)}  (top-ranked of ${options.length} remaining)`;
  }

  return "TBD";
}

export function enumerateOpponentOptions(
  slot: string,
  wildcardMap: Record<string, string>,
  matches: Record<number, MatchData>,
  seedToTeam: Record<string, string>,
  state?: TournamentState | null
): string[] {
  const ctx = makeContext(wildcardMap, matches, seedToTeam, {}, state);

  // Concrete seed → one option, only if alive. resolveSlot handles
  // both the team lookup and the liveness check.
  if (slot in seedToTeam) {
    const resolved = resolveSlot(slot, ctx);
    if (!resolved.isAlive || !resolved.team) return [];
    return [resolved.team];
  }

  // 3_ wildcard slot → one option (the live 3rd-place qualifier) if alive.
  if (slot.startsWith("3_")) {
    const resolved = resolveSlot(slot, ctx);
    if (resolved.isAlive && resolved.team) {
      return [resolved.team];
    }
    return [];
  }

  // W-slot → union of options from both sides, de-duplicated.
  if (slot.startsWith("W") && !isNaN(parseInt(slot.substring(1)))) {
    const mid = parseInt(slot.substring(1));
    const match = matches[mid];
    if (!match) {
      return [];
    }
    const played = ctx.state.results[mid];
    if (played && played.winner) {
      return [played.winner];
    }
    const [s1, s2] = match.slots;
    const left = enumerateOpponentOptions(s1, wildcardMap, matches, seedToTeam, state);
    const right = enumerateOpponentOptions(s2, wildcardMap, matches, seedToTeam, state);

    // remove duplicates while preserving order
    const combined = [...left, ...right];
    return Array.from(new Set(combined));
  }

  return [];
}
