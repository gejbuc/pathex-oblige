"""
wildcards.py — Wildcard slot definitions, allocator, and O(1) lookup table.

The 2026 World Cup has 8 wildcard slots in R32, each eligible to be filled
by specific groups' 3rd-place teams. This module owns:
  - Slot-to-eligible-groups mapping (_SLOT_ELIGIBLE)
  - Backtracking solver (_allocate_wildcards) — runtime fallback
  - Precomputed O(1) lookup built from wildcards_2026.json
  - get_wildcard_allocation() — the public entry point

All functions are pure (no I/O, no state). The engine delegates here.
"""

from __future__ import annotations

from typing import Dict, List, Optional

# ── Constants ─────────────────────────────────────────────────────────────────

ALL_GROUPS = "ABCDEFGHIJKL"

# Each slot name encodes the eligible groups (e.g. "3_ABCDF" can be filled
# by the 3rd-place team from group A, B, C, D, or F).
SLOT_ELIGIBLE: Dict[str, set] = {
    "3_ABCDF": set("ABCDF"),
    "3_CDFGH": set("CDFGH"),
    "3_CEFHI": set("CEFHI"),
    "3_EHIJK": set("EHIJK"),
    "3_BEFIJ": set("BEFIJ"),
    "3_AEHIJ": set("AEHIJ"),
    "3_EFGIJ": set("EFGIJ"),
    "3_DEIJL": set("DEIJL"),
}
WILDCARD_SLOTS: List[str] = sorted(SLOT_ELIGIBLE.keys())


# ── Backtracking solver (runtime fallback) ────────────────────────────────────

def _allocate_wildcards(qualified_groups: set) -> Optional[Dict[str, str]]:
    """Assign each wildcard slot to a unique qualified group.

    Returns a complete {slot: group_letter} dict, or None if the input is
    not a valid 8-of-12 combination. Used when a combo isn't in the
    precomputed lookup table.
    """
    if any(not (SLOT_ELIGIBLE[s] & qualified_groups) for s in WILDCARD_SLOTS):
        return None

    slots_by_constraint = sorted(
        WILDCARD_SLOTS,
        key=lambda s: len(SLOT_ELIGIBLE[s] & qualified_groups),
    )
    assignment: Dict[str, str] = {}

    def solve(idx: int, used: set) -> Optional[Dict[str, str]]:
        if idx == len(slots_by_constraint):
            return dict(assignment)
        slot = slots_by_constraint[idx]
        for group in sorted(SLOT_ELIGIBLE[slot] & qualified_groups - used):
            assignment[slot] = group
            used.add(group)
            result = solve(idx + 1, used)
            if result is not None:
                return result
            used.remove(group)
            del assignment[slot]
        return None

    return solve(0, set())


# ── Public entry point ────────────────────────────────────────────────────────

def build_wildcard_lookup(wildcard_matrix: list) -> Dict[frozenset, Dict[str, str]]:
    """Build the O(1) lookup table from the precomputed wildcard matrix.

    wildcard_matrix is the list loaded from wildcards_2026.json.
    Returns {frozenset(groups): {slot: group_letter}}.
    """
    return {
        frozenset(entry["groups"]): entry["allocation"]
        for entry in wildcard_matrix
    }


def get_wildcard_allocation(
    qualified_wildcards: List[str],
    lookup: Dict[frozenset, Dict[str, str]],
) -> Dict[str, str]:
    """Map each 3_XXXXX slot to the concrete seed that fills it.

    Tries the precomputed lookup first, falls back to the backtracking solver.
    Returns {slot: '3X'} where X is the group letter.

    Parameters
    ----------
    qualified_wildcards : list of seeds like ["3A", "3C", ...]
    lookup              : precomputed table from build_wildcard_lookup()
    """
    qualified_groups = frozenset(g.replace("3", "") for g in qualified_wildcards)
    slot_to_group = lookup.get(qualified_groups)
    if slot_to_group is None:
        slot_to_group = _allocate_wildcards(set(qualified_groups)) or {}
    return {slot: f"3{group}" for slot, group in slot_to_group.items()}
