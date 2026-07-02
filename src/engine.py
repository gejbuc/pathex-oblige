"""
engine.py — FIFA2026BracketEngine: bracket resolution and path tracing.

Delegates to:
  wildcards.py  — slot definitions, allocator, O(1) lookup
  labels.py     — rich_opponent_label, enumerate_opponent_options, formatters

Phase 1 API
-----------
    engine = FIFA2026BracketEngine(state)   ← preferred
    engine = FIFA2026BracketEngine()        ← backward-compat, bootstraps from DB

Pure-function methods:
    resolve_path(team, state)           ← main entry point
    is_team_alive(team, state)
    current_standing(team, state)
    wildcard_combos_remaining(state)
"""

from __future__ import annotations

import json
import logging
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

from flags import get_flag
from labels import (
    enumerate_opponent_options,
    format_team_with_note,
    format_wildcard_team,
    standing_note,
)
from labels import (
    rich_opponent_label as _rich_label,
)
from models import TournamentState
from schedule import load_fixed_matches
from wildcards import (
    ALL_GROUPS,
    SLOT_ELIGIBLE,
    WILDCARD_SLOTS,
    build_wildcard_lookup,
)
from wildcards import (
    get_wildcard_allocation as _get_wc_alloc,
)

_ROOT = Path(__file__).parent.parent


class _DataLoadError(RuntimeError):
    """Raised when required data files cannot be loaded.

    The HTTP layer catches this and returns a 503 with a clear message.
    """


# ── Reference-data loaders ────────────────────────────────────────────────────


def _load_rankings() -> Dict[str, int]:
    path = _ROOT / "data" / "fifa_rankings.json"
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {
            k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, int)
        }
    except (json.JSONDecodeError, OSError, ValueError):
        return {}


def _load_wildcards() -> list:
    path = _ROOT / "data" / "wildcards_2026.json"
    if not path.exists():
        raise _DataLoadError(
            f"wildcards_2026.json not found at {path}. "
            "Run scripts/generate_wildcards.py to regenerate."
        )
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise _DataLoadError(f"wildcards_2026.json is not valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise _DataLoadError(
            "wildcards_2026.json has unexpected structure: expected an array."
        )
    return data


# ── Engine ────────────────────────────────────────────────────────────────────


class FIFA2026BracketEngine:
    """Bracket resolver for the 2026 World Cup."""

    def __init__(self, state: Optional[TournamentState] = None) -> None:
        if state is None:
            from db import _DataLoadError as _DbLoadError
            from db import get_or_bootstrap

            try:
                state = get_or_bootstrap(
                    db_path=_ROOT / "data" / "tournament.db",
                    teams_json_path=_ROOT / "data" / "teams.json",
                )
            except _DbLoadError as exc:
                raise _DataLoadError(str(exc)) from exc

        self.state = state
        self.wildcard_matrix = _load_wildcards()
        self.team_rank: Dict[str, int] = _load_rankings()
        self._rank_default = 9999
        self.matches_2026 = load_fixed_matches()
        self._wildcard_lookup = build_wildcard_lookup(self.wildcard_matrix)
        self._rebuild_lookups()
        self._wildcard_to_top_seed: Dict[str, str] = {
            (s1 if s1.startswith("3_") else s2): (s2 if s1.startswith("3_") else s1)
            for mid, m in self.matches_2026.items()
            if 73 <= mid <= 88
            for s1, s2 in [m["slots"]]
            if s1.startswith("3_") or s2.startswith("3_")
        }
        # ESPN R32 overrides fetched from scoreboard; keyed by FIFA match id (73-88).
        # Populated by refresh_r32_overrides(); falls back to schedule.py fields
        # when a match has no override entry.
        self.r32_overrides: Dict[int, Dict] = {}

    def _rebuild_lookups(self) -> None:
        self.team_to_seed: Dict[str, str] = {}
        self.seed_to_team: Dict[str, str] = {}
        self.group_standings: Dict[str, List[str]] = {}
        for group, teams in self.state.groups.items():
            self.group_standings[group] = list(teams)
            for pos, team in enumerate(teams):
                seed = f"{pos + 1}{group}"
                self.seed_to_team[seed] = team
                self.team_to_seed[team.lower()] = seed
                for alias in self.state.team_aliases.get(team, []):
                    self.team_to_seed[alias.lower()] = seed

    # ── Seed resolution ──────────────────────────────────────────────────────

    def resolve_team_to_seed(self, team_input: str) -> Optional[str]:
        t = team_input.strip()
        if len(t) == 2 and t[0] in "1234" and t[1].upper() in ALL_GROUPS:
            return t[0] + t[1].upper()
        return self.team_to_seed.get(t.lower())

    # ── Wildcard allocation (delegates to wildcards.py) ──────────────────────

    def get_wildcard_allocation(self, qualified_wildcards: List[str]) -> Dict[str, str]:
        return _get_wc_alloc(qualified_wildcards, self._wildcard_lookup)

    # ── Match lookup ─────────────────────────────────────────────────────────

    def find_match_for_seed(self, seed: str) -> Optional[int]:
        return next(
            (
                mid
                for mid, m in self.matches_2026.items()
                if 73 <= mid <= 88 and seed in m["slots"]
            ),
            None,
        )

    def find_match_for_winner(self, winner_slot: str) -> Optional[int]:
        return next(
            (mid for mid, m in self.matches_2026.items() if winner_slot in m["slots"]),
            None,
        )

    # ── Knockout winner/loser slot resolution ────────────────────────────────

    def live_seed_to_team(
        self, seed: str, state: Optional[TournamentState] = None
    ) -> Optional[str]:
        """Resolve a seed or W/L-slot to a concrete team name using live results.

        - Regular seeds like "1E" or "3_ABCDF" fall through to seed_to_team.
        - "W<mid>" resolves to the winner of the match with that id (if played).
        - "L<mid>" resolves to the loser of the match with that id (if played).
        Returns None if the slot is not yet determined.
        """
        st = state or self.state
        if seed.startswith("W") or seed.startswith("L"):
            try:
                mid = int(seed[1:])
            except ValueError:
                return None
            result = st.results.get(mid)
            if result is None:
                return None
            return result.winner if seed.startswith("W") else result.loser
        # Regular seed — use live state groups first, then engine cache.
        team = st.seed_to_team(seed)
        if team:
            return team
        return self.seed_to_team.get(seed)

    def resolve_winner_slot(
        self, winner_slot: str, state: Optional[TournamentState] = None
    ) -> Optional[str]:
        """Return the team name that won match *winner_slot* (e.g. "W74"),
        or None if that match has not been played yet.
        """
        return self.live_seed_to_team(winner_slot, state)

    def resolve_loser_slot(
        self, loser_slot: str, state: Optional[TournamentState] = None
    ) -> Optional[str]:
        """Return the team name that lost match *loser_slot*.

        Accepts both "W<mid>" (winner slot — extracts the loser from that match)
        and "L<mid>" (loser slot) conventions.
        Returns None if that match has not been played yet.
        """
        if loser_slot.startswith("W"):
            # Caller passed a W-slot; they want the loser of that match.
            try:
                mid = int(loser_slot[1:])
            except ValueError:
                return None
            st = state or self.state
            result = st.results.get(mid)
            if result is None:
                return None
            return result.loser
        return self.live_seed_to_team(loser_slot, state)

    def match_info(self, mid: int) -> Dict:
        """Return match metadata for `mid`, overlaying ESPN R32 overrides.

        The base info comes from schedule.py. For R32 matches (73-88) where
        ESPN has published an override (date, venue, or slots), the override
        wins. Other fields fall through.
        """
        info = dict(self.matches_2026[mid])
        info["source"] = "hardcoded"
        if 73 <= mid <= 88 and mid in self.r32_overrides:
            ov = self.r32_overrides[mid]
            for k in ("slots", "date", "venue"):
                if ov.get(k):
                    info[k] = ov[k]
            info["source"] = "espn"
        return info

    def refresh_r32_overrides(self, scoreboard_raw: Optional[Dict] = None) -> int:
        """Parse R32 fixture overrides from a scoreboard payload.

        `scoreboard_raw` is the already-fetched ESPN scoreboard dict — no
        network call is made here. If None, falls back to fetching directly
        (legacy path, avoided in normal operation).

        Returns the number of matches successfully overridden. Parse errors
        are caught and logged; on failure the existing overrides are left
        untouched.
        """
        from r32_source import parse_r32_scoreboard

        if scoreboard_raw is None:
            # Legacy fallback: fetch the scoreboard ourselves. This path
            # exists so callers that haven't been updated yet still work,
            # but it makes a redundant network call. Prefer passing
            # scoreboard_raw from an already-completed fetch_and_store().
            from fetcher import FetchError, _get, _scoreboard_url
            try:
                scoreboard_raw = _get(_scoreboard_url())
            except FetchError as exc:
                logger.warning("R32 override fetch failed: %s", exc)
                return len(self.r32_overrides)

        try:
            overrides = parse_r32_scoreboard(scoreboard_raw, self.group_standings)
        except Exception as exc:
            logger.warning("R32 override parse failed: %s", exc)
            return len(self.r32_overrides)
        self.r32_overrides = overrides
        return len(overrides)

    # ── Opponent enumeration + default (delegates to labels.py) ─────────────

    def enumerate_opponent_options(
        self,
        slot: str,
        wildcard_map: Dict[str, str],
        seed_to_team: Optional[Dict[str, str]] = None,
    ) -> List[str]:
        return enumerate_opponent_options(
            slot, wildcard_map, self.matches_2026, seed_to_team or self.seed_to_team
        )

    def default_opponent(
        self, options: List[str], user_seed: Optional[str] = None
    ) -> str:
        if not options:
            return "TBD"
        if len(options) == 1:
            return options[0]
        user_team = self.seed_to_team.get(user_seed) if user_seed else None

        def _key(name):
            rank = self.team_rank.get(name, self._rank_default)
            return (
                (1_000_000_000, name)
                if user_team and name == user_team
                else (rank, name)
            )

        return sorted(options, key=_key)[0]

    def rich_opponent_label(
        self,
        slot: str,
        wildcard_map: Dict[str, str],
        depth: int = 0,
        collapse_wildcards: bool = False,
        user_seed: Optional[str] = None,
        seed_to_team: Optional[Dict[str, str]] = None,
        group_standings: Optional[Dict[str, List[str]]] = None,
    ) -> str:
        return _rich_label(
            slot,
            wildcard_map,
            self.matches_2026,
            seed_to_team or self.seed_to_team,
            group_standings or self.group_standings,
            self._wildcard_to_top_seed,
            depth,
            collapse_wildcards,
            user_seed,
        )

    # ── Phase 1 pure-function API ────────────────────────────────────────────

    def is_team_alive(self, team: str, state: Optional[TournamentState] = None) -> bool:
        st = state or self.state
        seed = self.resolve_team_to_seed(team)
        if seed is None:
            return False
        # If the team is being looked up by seed (e.g. "2A"), find out which
        # team is *currently* in that slot in the live state. The draw-order
        # team may no longer occupy the slot mid-tournament.
        if len(seed) == 2 and seed[0] in "1234":
            live_team = st.seed_to_team(seed)
            if live_team is None:
                return False
            team_name = live_team
        else:
            team_name = self.seed_to_team.get(seed)
        if not team_name:
            return False
        # ── Knockout elimination check ────────────────────────────────────
        # If the team has lost any knockout match (R32–Final), it's out.
        # FIFA knockout match IDs are 73–104 (from schedule.py). ESPN group-stage
        # event IDs are in the 760xxx range and must NOT be treated as knockouts.
        for result in st.results.values():
            if 73 <= result.match_id <= 104:
                if result.loser == team_name:
                    return False
        # Resolve the team to its CURRENT group/position from the live state,
        # not the engine's cached seed_to_team. Stale caches lie.
        current_seed = st.team_to_seed(team_name) or seed
        group = current_seed[1]
        group_teams = st.groups.get(group, [])
        try:
            live_pos = group_teams.index(team_name) + 1
        except ValueError:
            # Team is not in the live group list (dropped from standings).
            # Conservative: they are out.
            return False
        # Already played all 3 group games and finishing last → eliminated.
        standing = st.standing_for(team_name)
        played = standing.played if standing else 0
        if played == 3 and live_pos == len(group_teams) and len(group_teams) >= 2:
            return False
        # Pre-tournament (no games played yet) → alive.
        if played == 0:
            return True
        # Once wildcards are fully resolved, a 3rd-place team that didn't make
        # the top-8 is eliminated regardless of points vs their group's 3rd.
        if live_pos == 3 and played == 3 and self.is_wildcard_resolved(st):
            third_seed = f"3{group}"
            wc_map = self.actual_wildcard_map(st)
            if third_seed not in wc_map.values():
                return False
        # Mid-tournament math: can the team still reach 3rd place?
        remaining = 3 - played
        max_reachable = standing.points + remaining * 3
        if len(group_teams) < 3:
            return True
        third_name = group_teams[2] if len(group_teams) > 2 else None
        third = st.standing_for(third_name) if third_name else None
        return third is None or max_reachable >= third.points

    def current_standing(
        self, team: str, state: Optional[TournamentState] = None
    ) -> str:
        st = state or self.state
        seed = self.resolve_team_to_seed(team)
        if seed is None:
            return "Unknown team"
        team_name = self.seed_to_team.get(seed, team)
        s = st.standing_for(team_name)
        pos, group = int(seed[0]), seed[1]
        ordinals = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
        if s is None or s.played == 0:
            return f"{ordinals.get(pos, f'{pos}th')} in Group {group} (pre-tournament draw order)"
        live_pos = (
            st.groups.get(group, []).index(team_name) + 1
            if team_name in st.groups.get(group, [])
            else pos
        )
        gd = s.goal_difference
        gd_str = f"+{gd}" if gd > 0 else str(gd)
        return (
            f"{ordinals.get(live_pos, f'{live_pos}th')} in Group {group} "
            f"({s.points} pts, {gd_str} GD, {s.played} played)"
        )

    def _finished_groups(self, state: TournamentState) -> set:
        """Return the set of group letters whose teams have all played 3 games.

        Helper for wildcard math; tolerates missing standings entries so a
        partial ESPN payload does not crash the count.
        """
        finished: set = set()
        for grp, teams in state.groups.items():
            if teams and all(
                (state.standing_for(t) or type("", (), {"played": 0})()).played == 3
                for t in teams
            ):
                finished.add(grp)
        return finished

    def is_wildcard_resolved(self, state: Optional[TournamentState] = None) -> bool:
        """True when eight or more groups are finished and the wildcard slots
        are fully determined.
        """
        st = state or self.state
        return len(self._finished_groups(st)) >= 8

    def actual_wildcard_map(
        self, state: Optional[TournamentState] = None
    ) -> Dict[str, str]:
        """When wildcards are fully resolved, return a map keyed by R32
        wildcard-slot name (e.g. "3_ABCDF") whose value is the qualifying
        3X seed (e.g. "3C"). The path builder / labels code resolves each
        3X seed through `seed_to_team` to get the team name.

        Strategy:
        1. For every R32 match (73-88) that contains a wildcard slot AND has
           been played, derive the concrete 3X seed from the result — this is
           ground truth and overrides any algorithmic guess.
        2. Run the algorithmic allocation (sort 3rd-place teams by pts/GD/GF,
           allocate via the precomputed wildcard solver) for ALL 8 slots.
        3. For each slot where a played result gave us the real team, replace
           the algorithmic value with the result-derived one and also swap the
           other slot that held that same team (so no 3X seed appears twice).
        """
        st = state or self.state

        # Step 1: collect result-derived slot assignments.
        # result_map: wildcard_slot_name -> 3X seed (e.g. "3_CEFHI" -> "3E")
        result_map: Dict[str, str] = {}
        for mid in range(73, 89):
            match = self.matches_2026.get(mid)
            if match is None:
                continue
            result = st.results.get(mid)
            if result is None:
                continue
            s1, s2 = match["slots"]
            for wc_slot, fixed_slot in [(s1, s2), (s2, s1)]:
                if not wc_slot.startswith("3_"):
                    continue
                fixed_team = self.seed_to_team.get(fixed_slot)
                if not fixed_team:
                    break
                wc_team = (
                    result.away_team
                    if result.home_team == fixed_team
                    else result.home_team
                )
                wc_seed = self._team_to_third_seed(wc_team, st)
                if wc_seed:
                    result_map[wc_slot] = wc_seed
                break  # Only one wildcard slot per match.

        # Step 2: run the algorithmic allocation as the baseline.
        third_place: List[Tuple[str, "TeamStanding"]] = []
        for grp, teams in st.groups.items():
            if len(teams) < 3:
                continue
            name = teams[2]
            s = st.standing_for(name)
            third_place.append((f"3{grp}", s))

        def _sort_key(item):
            seed, s = item
            if s is None:
                return (-1, 0, 0, seed)
            return (-s.points, -s.goal_difference, -s.goals_for, seed)

        third_place.sort(key=_sort_key)
        qualified_seeds = [seed for seed, _ in third_place[:8]]
        algo_map = self.get_wildcard_allocation(qualified_seeds)

        if not result_map:
            return algo_map

        # Step 3: merge result-derived assignments into the algorithmic map.
        # For each slot where the result gives a different team than the
        # algorithm, swap the two slots' values so no seed appears twice.
        merged = dict(algo_map)
        for slot, real_seed in result_map.items():
            algo_seed = merged.get(slot)
            if algo_seed == real_seed:
                continue  # Already correct — no swap needed.
            # Find which slot the algorithm placed real_seed in, and give
            # that slot the algo_seed instead (swap the two).
            for other_slot, other_seed in list(merged.items()):
                if other_slot != slot and other_seed == real_seed:
                    merged[other_slot] = algo_seed if algo_seed else other_seed
                    break
            merged[slot] = real_seed

        return merged

    def _team_to_third_seed(
        self, team_name: str, state: Optional[TournamentState] = None
    ) -> Optional[str]:
        """Return the 3X seed for a team that finished 3rd in its group.

        Uses the live state's group ordering to find the team's current
        position. Returns None if the team is not 3rd in any group.
        """
        st = state or self.state
        for grp, teams in st.groups.items():
            if len(teams) >= 3 and teams[2] == team_name:
                return f"3{grp}"
        return None

    def wildcard_combos_remaining(
        self, state: Optional[TournamentState] = None
    ) -> Optional[int]:
        st = state or self.state
        if not st.is_live:
            return None
        finished = self._finished_groups(st)
        if not finished:
            return 495
        unfinished = set(ALL_GROUPS) - finished
        needed = 8 - len(finished)
        # Once eight or more groups are done, there is no more ambiguity
        # in the wildcard set: return 0 to signal "resolved".
        if needed <= 0:
            return 0
        if needed > len(unfinished):
            return 0
        return len(list(combinations(unfinished, needed)))

    # ── Main Phase 1 entry point ─────────────────────────────────────────────

    def resolve_path(
        self,
        team: str,
        state: Optional[TournamentState] = None,
        wildcards: Optional[List[str]] = None,
    ) -> dict:
        """Pure function: resolve a team's knockout path given a state."""
        from path_builder import build_path_data

        st = state or self.state
        wc = wildcards or ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
        if state is not None and state is not self.state:
            old, self.state = self.state, state
            self._rebuild_lookups()
            try:
                return build_path_data(team, wc, self)
            finally:
                self.state = old
                self._rebuild_lookups()
        return build_path_data(team, wc, self)
