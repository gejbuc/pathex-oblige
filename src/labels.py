"""
labels.py — Opponent label formatters for the bracket display.

All functions are pure: they take data dicts and return strings.
No state, no I/O, no engine dependency at import time.

Public API
----------
    format_team(name)                  → "🇵🇹 Portugal"
    format_team_with_note(seed, ...)   → "🇵🇹 Portugal  (currently 2nd in Group K)"
    format_wildcard_team(seed, ...)    → "🏴󠁧󠁢󠁳󠁣󠁴󠁿 Scotland  (3rd, Group C)"
    rich_opponent_label(slot, ...)     → fan-friendly recursive label
    standing_note(name, pos, group, standings) → note string or ""
"""

from __future__ import annotations

from typing import Dict, List, Optional

from flags import get_flag


# ── Atomic formatters ─────────────────────────────────────────────────────────

def format_team(name: str) -> str:
    return f"{get_flag(name)} {name}"


def standing_note(
    name: str,
    seed_pos: int,
    group: str,
    group_standings: Dict[str, List[str]],
) -> str:
    """Return a short note if a team's live position differs from their seed."""
    teams = group_standings.get(group, [])
    if name not in teams:
        return ""
    current_pos = teams.index(name) + 1
    if current_pos == seed_pos:
        return ""
    labels = {1: "leading", 2: "2nd in", 3: "3rd in", 4: "4th in"}
    label = labels.get(current_pos, f"{current_pos}th in")
    return f"  (currently {label} Group {group})"


def format_team_with_note(
    seed: str,
    seed_to_team: Dict[str, str],
    group_standings: Dict[str, List[str]],
) -> str:
    name = seed_to_team[seed]
    pos = int(seed[0])
    group = seed[1]
    note = standing_note(name, pos, group, group_standings)
    return f"{format_team(name)}{note}"


def format_wildcard_team(resolved_seed: str, seed_to_team: Dict[str, str]) -> str:
    name = seed_to_team[resolved_seed]
    return f"{format_team(name)}  (3rd, Group {resolved_seed[1]})"


# ── Recursive rich label ──────────────────────────────────────────────────────

def rich_opponent_label(
    slot: str,
    wildcard_map: Dict[str, str],
    matches: Dict[int, Dict],
    seed_to_team: Dict[str, str],
    group_standings: Dict[str, List[str]],
    wildcard_to_top_seed: Dict[str, str],
    depth: int = 0,
    collapse_wildcards: bool = False,
    user_seed: Optional[str] = None,
) -> str:
    """Fan-friendly opponent description, recursively resolving match winners.

    Parameters
    ----------
    slot                  : e.g. "1E", "3_ABCDF", "W74"
    wildcard_map          : {slot: '3X'} from get_wildcard_allocation()
    matches               : load_fixed_matches() result
    seed_to_team          : {"1A": "Mexico", ...}
    group_standings       : {"A": ["Mexico", ...], ...}
    wildcard_to_top_seed  : {"3_ABCDF": "1E", ...}
    depth                 : recursion depth (0 = immediate R32 opponent)
    collapse_wildcards    : at depth 0, show 1X partner instead of 3X
    user_seed             : the user's own seed (guards against "vs themselves")
    """
    # Concrete seed
    if slot in seed_to_team:
        return format_team_with_note(slot, seed_to_team, group_standings)

    # Wildcard slot
    if slot.startswith("3_"):
        if depth == 0 and collapse_wildcards:
            top_seed = wildcard_to_top_seed.get(slot)
            if top_seed and top_seed in seed_to_team and top_seed != user_seed:
                return format_team_with_note(top_seed, seed_to_team, group_standings)
        resolved = wildcard_map.get(slot)
        if resolved and resolved in seed_to_team:
            return format_wildcard_team(resolved, seed_to_team)
        return "TBD  (best 3rd-place qualifier)"

    # Winner slot
    if slot.startswith("W") and slot[1:].isdigit():
        mid = int(slot[1:])
        match = matches.get(mid)
        if not match:
            return "TBD"
        s1, s2 = match["slots"]
        t1 = rich_opponent_label(
            s1, wildcard_map, matches, seed_to_team, group_standings,
            wildcard_to_top_seed, depth + 1, False, user_seed,
        )
        t2 = rich_opponent_label(
            s2, wildcard_map, matches, seed_to_team, group_standings,
            wildcard_to_top_seed, depth + 1, False, user_seed,
        )
        t1_short = t1.split("  or  ")[0]
        t2_short = t2.split("  or  ")[-1]
        if t1_short == t2_short:
            return t1_short
        return f"{t1_short}  or  {t2_short}"

    return "TBD"


# ── Enumerate all possible opponents ─────────────────────────────────────────

def enumerate_opponent_options(
    slot: str,
    wildcard_map: Dict[str, str],
    matches: Dict[int, Dict],
    seed_to_team: Dict[str, str],
) -> List[str]:
    """Return the full list of concrete team names for an opponent slot.

    Returns 1, 2, 4, 8, or 16 names depending on how many matches chain
    through the slot. Duplicates are removed (order preserved).
    """
    if slot in seed_to_team:
        return [seed_to_team[slot]]

    if slot.startswith("3_"):
        resolved = wildcard_map.get(slot)
        if resolved and resolved in seed_to_team:
            return [seed_to_team[resolved]]
        return []

    if slot.startswith("W") and slot[1:].isdigit():
        mid = int(slot[1:])
        match = matches.get(mid)
        if not match:
            return []
        s1, s2 = match["slots"]
        left = enumerate_opponent_options(s1, wildcard_map, matches, seed_to_team)
        right = enumerate_opponent_options(s2, wildcard_map, matches, seed_to_team)
        return list(dict.fromkeys(left + right))

    return []
