"""
generate_wildcards.py — Precompute third-place wildcard slot allocations.

The 2026 World Cup has 12 groups. The top two in each group advance directly
(24 teams), plus the best 8 of the 12 third-place teams advance (8 more), for
32 total in the knockout stage.

The knockout bracket has 8 wildcard slots (3_ABCDF, 3_CDFGH, …, 3_DEIJL).
Each slot's name encodes the set of group letters that are *eligible* to fill
it. Given which 8 of the 12 groups actually qualify, we assign each slot a
unique group using a deterministic backtracking solver.

Output: data/wildcards_2026.json
  [
    {
      "qualified": ["3A", "3B", ...],   # 3rd-place seeds that qualified
      "groups":    ["A", "B", ...],     # corresponding group letters
      "allocation": {                    # slot -> qualified group letter
        "3_ABCDF": "A",
        "3_CDFGH": "B",
        ...
      }
    },
    ...
  ]
"""

import json
from itertools import combinations
from pathlib import Path

GROUPS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]

# Knockout wildcard slot names in the schedule, with the set of group letters
# that are eligible to fill each. Source: official 2026 bracket definition.
SLOT_ELIGIBLE = {
    "3_ABCDF": set("ABCDF"),
    "3_CDFGH": set("CDFGH"),
    "3_CEFHI": set("CEFHI"),
    "3_EHIJK": set("EHIJK"),
    "3_BEFIJ": set("BEFIJ"),
    "3_AEHIJ": set("AEHIJ"),
    "3_EFGIJ": set("EFGIJ"),
    "3_DEIJL": set("DEIJL"),
}

# Slots in alphabetical order — used as the tiebreaker when multiple groups
# are eligible for a slot. Together with the backtracking solver below, this
# gives a fully deterministic, complete allocation for every valid input.
SLOTS = sorted(SLOT_ELIGIBLE.keys())


def allocate(qualified_groups):
    """Assign each of the 8 wildcard slots to a unique qualified group.

    Uses backtracking with most-constrained-first slot ordering. Returns a
    dict {slot: group_letter} covering all 8 slots, or None if the input is
    not a valid 8-of-12 combination (i.e. some slot has no eligible group).
    """
    qualified = set(qualified_groups)

    # Quick rejection: every slot must have at least one eligible group
    for slot in SLOTS:
        if not (SLOT_ELIGIBLE[slot] & qualified):
            return None

    # Process the most-constrained slots first to fail fast
    slots_by_constraint = sorted(SLOTS, key=lambda s: len(SLOT_ELIGIBLE[s] & qualified))

    assignment = {}

    def solve(idx, used):
        if idx == len(slots_by_constraint):
            return dict(assignment)
        slot = slots_by_constraint[idx]
        for group in sorted(SLOT_ELIGIBLE[slot] & qualified - used):
            assignment[slot] = group
            used.add(group)
            result = solve(idx + 1, used)
            if result is not None:
                return result
            used.remove(group)
            del assignment[slot]
        return None

    return solve(0, set())


def generate_all():
    """Generate allocations for every 8-of-12 combination of group qualifiers."""
    third_place_seeds = [f"3{g}" for g in GROUPS]
    results = []
    failures = 0
    for qualified_seeds in combinations(third_place_seeds, 8):
        groups = tuple(s[1] for s in qualified_seeds)
        allocation = allocate(groups)
        if allocation is None:
            failures += 1
            continue
        results.append(
            {
                "qualified": list(qualified_seeds),
                "groups": list(groups),
                "allocation": allocation,
            }
        )
    return results, failures


if __name__ == "__main__":
    data, failures = generate_all()
    output_path = Path(__file__).parent.parent / "data" / "wildcards_2026.json"
    output_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Generated {len(data)} allocations in {output_path}"
        + (f" ({failures} skipped)" if failures else "")
    )
