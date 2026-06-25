"""
engine.py — FIFA2026BracketEngine: bracket resolution and path tracing logic.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from flags import ROUND_STYLE, get_flag
from schedule import load_fixed_matches

_ROOT = Path(__file__).parent.parent


class _DataLoadError(RuntimeError):
    """Raised when required data files (teams.json, wildcards_2026.json) cannot be loaded.

    The HTTP layer catches this and returns a 503 with a clear message
    instead of a 500 with a stack trace.
    """


def _load_json(path: Path, label: str, expected: type = dict) -> dict | list:
    """Read a JSON file, raising _DataLoadError with context on any failure.

    `expected` is the required top-level type (dict or list).
    """
    if not path.exists():
        raise _DataLoadError(
            f"{label} not found at {path}. "
            f"Run scripts/fetch_teams.py to (re)generate it."
        )
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise _DataLoadError(f"{label} is not valid JSON: {exc}") from exc
    if not isinstance(data, expected):
        type_name = "object" if expected is dict else "array"
        raise _DataLoadError(
            f"{label} has unexpected structure: expected a {type_name} at the top level."
        )
    return data


class FIFA2026BracketEngine:
    def __init__(self) -> None:
        # FIFA rankings — best-effort load from data/fifa_rankings.json.
        # Lower number = stronger team. Teams not in the file get a high
        # sentinel so they sort last in "show top seed" default views.
        wildcard_data = _load_json(
            _ROOT / "data" / "wildcards_2026.json",
            "wildcards_2026.json",
            expected=list,
        )
        self.wildcard_matrix = wildcard_data

        teams_data = _load_json(_ROOT / "data" / "teams.json", "teams.json")
        if "groups" not in teams_data:
            raise _DataLoadError("teams.json is missing the required 'groups' key.")
        if "team_aliases" not in teams_data:
            raise _DataLoadError(
                "teams.json is missing the required 'team_aliases' key."
            )
        self.teams_data = teams_data

        self.team_rank: Dict[str, int] = {}
        rankings_path = _ROOT / "data" / "fifa_rankings.json"
        if rankings_path.exists():
            try:
                with open(rankings_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                for name, rank in raw.items():
                    if name.startswith("_") or not isinstance(rank, int):
                        continue
                    self.team_rank[name] = rank
            except (json.JSONDecodeError, OSError, ValueError):
                # Don't fail the whole engine if the rankings file is busted;
                # just log via the engine's own warning path.
                self.team_rank = {}
        self._rank_default = 9999  # teams not in the file sort last

        # lowercase name/alias → seed  e.g. "portugal" → "2K"
        self.team_to_seed: Dict[str, str] = {}
        for group, teams in self.teams_data["groups"].items():
            for pos, team in enumerate(teams):
                seed = f"{pos + 1}{group}"
                self.team_to_seed[team.lower()] = seed
                for alias in self.teams_data["team_aliases"].get(team, []):
                    self.team_to_seed[alias.lower()] = seed

        # seed → canonical team name  e.g. "2K" → "Portugal"
        self.seed_to_team: Dict[str, str] = {
            f"{pos + 1}{group}": team
            for group, teams in self.teams_data["groups"].items()
            for pos, team in enumerate(teams)
        }

        # group letter → ordered list of teams (index 0 = current 1st place)
        self.group_standings: Dict[str, List[str]] = self.teams_data["groups"]

        self.matches_2026 = load_fixed_matches()

        # Precompute the 1X seed that is paired with each wildcard slot in R32.
        # Simplification heuristic: when a group winner (1X) plays a 3rd-place
        # wildcard team, the 1X almost always advances. So we collapse those
        # branches to just the 1X team.
        # Map: {3_XXXXX slot -> 1X seed that is its R32 opponent, e.g.
        #       "3_ABCDF" -> "1E", "3_CEFHI" -> "1A", ...}
        self._wildcard_to_top_seed: Dict[str, str] = {}
        for match_id, match in self.matches_2026.items():
            if not (73 <= match_id <= 88):
                continue
            s1, s2 = match["slots"]
            if s1.startswith("3_"):
                self._wildcard_to_top_seed[s1] = s2
            elif s2.startswith("3_"):
                self._wildcard_to_top_seed[s2] = s1

        # qualified-groups frozenset → {slot: group_letter}, precomputed for all
        # 495 valid 8-of-12 combinations. Loaded from data/wildcards_2026.json
        # (generated by scripts/generate_wildcards.py). Gives O(1) lookups.
        self._wildcard_lookup: Dict[frozenset, Dict[str, str]] = {
            frozenset(entry["groups"]): entry["allocation"]
            for entry in self.wildcard_matrix
        }

    # ── Seed resolution ──────────────────────────────────────────────────────────

    def resolve_team_to_seed(self, team_input: str) -> Optional[str]:
        t = team_input.strip()
        if len(t) == 2 and t[0] in "123" and t[1].upper() in "ABCDEFGHIJKL":
            return t[0] + t[1].upper()
        return self.team_to_seed.get(t.lower())

    # ── Wildcard slot definitions ────────────────────────────────────────────────
    # Each knockout wildcard slot name encodes the group letters that are
    # eligible to fill it (e.g. 3_ABCDF may be filled by group A, B, C, D, or F).
    _SLOT_ELIGIBLE: Dict[str, set] = {
        "3_ABCDF": set("ABCDF"),
        "3_CDFGH": set("CDFGH"),
        "3_CEFHI": set("CEFHI"),
        "3_EHIJK": set("EHIJK"),
        "3_BEFIJ": set("BEFIJ"),
        "3_AEHIJ": set("AEHIJ"),
        "3_EFGIJ": set("EFGIJ"),
        "3_DEIJL": set("DEIJL"),
    }
    _WILDCARD_SLOTS: List[str] = sorted(_SLOT_ELIGIBLE.keys())

    def _allocate_wildcards(self, qualified_groups: set) -> Optional[Dict[str, str]]:
        """Backtracking solver: assign each wildcard slot to a unique qualified group.

        Used as a runtime fallback for combinations not in the precomputed
        lookup table. Returns a complete {slot: group_letter} dict, or None
        if the input is not a valid 8-of-12 combination.
        """
        if any(
            not (self._SLOT_ELIGIBLE[s] & qualified_groups)
            for s in self._WILDCARD_SLOTS
        ):
            return None

        slots_by_constraint = sorted(
            self._WILDCARD_SLOTS,
            key=lambda s: len(self._SLOT_ELIGIBLE[s] & qualified_groups),
        )
        assignment: Dict[str, str] = {}

        def solve(idx: int, used: set) -> Optional[Dict[str, str]]:
            if idx == len(slots_by_constraint):
                return dict(assignment)
            slot = slots_by_constraint[idx]
            for group in sorted(self._SLOT_ELIGIBLE[slot] & qualified_groups - used):
                assignment[slot] = group
                used.add(group)
                result = solve(idx + 1, used)
                if result is not None:
                    return result
                used.remove(group)
                del assignment[slot]
            return None

        return solve(0, set())

    def get_wildcard_allocation(self, qualified_wildcards: List[str]) -> Dict[str, str]:
        """Map each 3_XXXXX slot to the concrete seed that fills it.

        Tries the precomputed lookup table first, then falls back to a runtime
        backtracking solver. Returns {slot: '3X'} where X is the group letter.
        """
        qualified_groups = frozenset(g.replace("3", "") for g in qualified_wildcards)
        slot_to_group = self._wildcard_lookup.get(qualified_groups)
        if slot_to_group is None:
            slot_to_group = self._allocate_wildcards(set(qualified_groups)) or {}
        return {slot: f"3{group}" for slot, group in slot_to_group.items()}

    # ── Match lookup ───────────────────────────────────────────────────────────

    def find_match_for_seed(self, seed: str) -> Optional[int]:
        """Return the R32 match id that contains `seed` as a slot."""
        for match_id, match in self.matches_2026.items():
            if not (73 <= match_id <= 88):
                continue
            if seed in match["slots"]:
                return match_id
        return None

    def find_match_for_winner(self, winner_slot: str) -> Optional[int]:
        """Return the match id where `winner_slot` (e.g. 'W74') appears."""
        for match_id, match in self.matches_2026.items():
            if winner_slot in match["slots"]:
                return match_id
        return None

    # ── Label helpers ──────────────────────────────────────────────────────────────

    # ── Enumerate the full set of possible opponents ────────────────────────────
    # The engine treats an opponent slot as a *set* of concrete team names, not
    # a single "or"-separated string. A 1X seed → ["Germany"], a wildcard slot
    # → ["Scotland"] (one of the 8 3X qualifiers), a W-slot → Cartesian product
    # of both sides. This is the data the UI now renders: 1, 2, 4, 8, or 16
    # concrete teams, no recursion into the next round hidden inside labels.

    def enumerate_opponent_options(
        self,
        slot: str,
        wildcard_map: Dict[str, str],
    ) -> List[str]:
        """Return the full list of possible opponent teams for `slot`.

        Always returns concrete team names (no "or" labels). Length is exactly
        1, 2, 4, 8, or 16 depending on how many R32 wildcards the slot chains
        through. Duplicate names are removed (a 1X that plays itself through
        a wildcard collapse appears once).
        """
        # Concrete seed
        if slot in self.seed_to_team:
            return [self.seed_to_team[slot]]

        # 3_XXXXX → concrete 3X (or empty if the slot isn't allocated)
        if slot.startswith("3_"):
            resolved = wildcard_map.get(slot)
            if resolved and resolved in self.seed_to_team:
                return [self.seed_to_team[resolved]]
            return []

        # W-slot → Cartesian product of both sides
        if slot.startswith("W") and slot[1:].isdigit():
            mid = int(slot[1:])
            match = self.matches_2026.get(mid)
            if not match:
                return []
            s1, s2 = match["slots"]
            left = self.enumerate_opponent_options(s1, wildcard_map)
            right = self.enumerate_opponent_options(s2, wildcard_map)
            combined = list(dict.fromkeys(left + right))  # de-dup, preserve order
            return combined

        return []

    def default_opponent(
        self,
        options: List[str],
        user_seed: Optional[str] = None,
    ) -> str:
        """Pick the best 'default' team from a list of opponent options.

        Uses FIFA ranking from data/fifa_rankings.json (lower = better). If the
        user themselves is in the list, they're skipped — otherwise their own
        path would render "vs <themselves>". Ties break alphabetically for
        stable output.
        """
        if not options:
            return "TBD"
        if len(options) == 1:
            return options[0]

        user_team = self.seed_to_team.get(user_seed) if user_seed else None

        def _sort_key(name: str) -> tuple[int, str]:
            rank = self.team_rank.get(name, self._rank_default)
            # If the user is in the list, push them to the end so they're
            # never picked as the default. We use a sentinel of (1e9, name)
            # so they're sorted after every other team but still break
            # ties stably.
            if user_team and name == user_team:
                return (1_000_000_000, name)
            return (rank, name)

        return sorted(options, key=_sort_key)[0]

    def _format_team(self, name: str) -> str:
        """Render a single team as '🇵🇹 Portugal' (flag + name, no notes)."""
        return f"{get_flag(name)} {name}"

    def _format_team_with_note(self, seed: str) -> str:
        """Render a seed as '🇵🇹 Portugal' with a current-standing note."""
        name = self.seed_to_team[seed]
        pos = int(seed[0])
        group = seed[1]
        note = self._standing_note(name, pos, group)
        return f"{self._format_team(name)}{note}"

    def _format_wildcard_team(self, resolved_seed: str) -> str:
        """Render a concrete 3X team as '🇸🇨 Scotland  (3rd, Group C)'."""
        name = self.seed_to_team[resolved_seed]
        return f"{self._format_team(name)}  (3rd, Group {resolved_seed[1]})"

    def rich_opponent_label(
        self,
        slot: str,
        wildcard_map: Dict[str, str],
        depth: int = 0,
        collapse_wildcards: bool = False,
        user_seed: Optional[str] = None,
    ) -> str:
        """Fan-friendly opponent description, recursively resolving match winners.

        Behaviour:
        - At depth 0, a 3_XXXXX slot is the immediate R32 opponent of the user.
          When `collapse_wildcards=True` and the 1X partner would be the
          simplification target, we render that 1X team directly so the R32
          card stays clean ("vs Germany" instead of "vs Germany or Scotland").
          The user_seed guard keeps a 1X from seeing "vs <themselves>".
        - Inside W-slot recursion (depth > 0), `collapse_wildcards` is
          deliberately *ignored*. Inner 3_XXXXX slots render as the concrete
          3X so the full "X or Y" tree is preserved through the bracket.

        The UI gets the full set of options separately via
        `enumerate_opponent_options`, so the recursive label only needs to be
        a readable summary — the structured options drive the display.
        """
        # Concrete seed
        if slot in self.seed_to_team:
            return self._format_team_with_note(slot)

        # 3_XXXXX
        if slot.startswith("3_"):
            # Depth-0 simplification: when the user is looking at their own
            # R32 opponent, prefer showing the 1X partner over the 3X.
            if depth == 0 and collapse_wildcards:
                top_seed = self._wildcard_to_top_seed.get(slot)
                if top_seed and top_seed in self.seed_to_team and top_seed != user_seed:
                    return self._format_team_with_note(top_seed)
            # Default: render the concrete 3X
            resolved = wildcard_map.get(slot)
            if resolved and resolved in self.seed_to_team:
                return self._format_wildcard_team(resolved)
            return "TBD  (best 3rd-place qualifier)"

        # W-slot
        if slot.startswith("W") and slot[1:].isdigit():
            mid = int(slot[1:])
            match = self.matches_2026.get(mid)
            if not match:
                return "TBD"
            s1, s2 = match["slots"]
            t1 = self.rich_opponent_label(s1, wildcard_map, depth + 1, False, user_seed)
            t2 = self.rich_opponent_label(s2, wildcard_map, depth + 1, False, user_seed)
            t1_short = t1.split("  or  ")[0]
            t2_short = t2.split("  or  ")[-1]
            if t1_short == t2_short:
                # Both sides resolved to the same team (e.g. when the 1X
                # partner of a wildcard happens to feed through a W-slot on
                # the same side). No uncertainty left to show.
                return t1_short
            return f"{t1_short}  or  {t2_short}"

        return "TBD"

    def _standing_note(self, name: str, pos: int, group: str) -> str:
        """Short note if a team's current standing differs from their seed position."""
        teams = self.group_standings.get(group, [])
        if name not in teams:
            return ""
        current_pos = teams.index(name) + 1
        if current_pos == pos:
            return ""
        labels = {1: "leading", 2: "2nd in", 3: "3rd in", 4: "4th in"}
        label = labels.get(current_pos, f"{current_pos}th in")
        return f"  (currently {label} Group {group})"
