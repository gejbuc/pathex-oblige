export const ALL_GROUPS = "ABCDEFGHIJKL";

export const SLOT_ELIGIBLE: Record<string, Set<string>> = {
  "3_ABCDF": new Set("ABCDF".split("")),
  "3_CDFGH": new Set("CDFGH".split("")),
  "3_CEFHI": new Set("CEFHI".split("")),
  "3_EHIJK": new Set("EHIJK".split("")),
  "3_BEFIJ": new Set("BEFIJ".split("")),
  "3_AEHIJ": new Set("AEHIJ".split("")),
  "3_EFGIJ": new Set("EFGIJ".split("")),
  "3_DEIJL": new Set("DEIJL".split("")),
};

export const WILDCARD_SLOTS: string[] = Object.keys(SLOT_ELIGIBLE).sort();

export function allocateWildcards(qualifiedGroups: Set<string>): Record<string, string> | null {
  for (const s of WILDCARD_SLOTS) {
    let hasIntersection = false;
    for (const g of SLOT_ELIGIBLE[s]) {
      if (qualifiedGroups.has(g)) {
        hasIntersection = true;
        break;
      }
    }
    if (!hasIntersection) return null;
  }

  const slotsByConstraint = [...WILDCARD_SLOTS].sort((a, b) => {
    let aCount = 0;
    for (const g of SLOT_ELIGIBLE[a]) if (qualifiedGroups.has(g)) aCount++;
    let bCount = 0;
    for (const g of SLOT_ELIGIBLE[b]) if (qualifiedGroups.has(g)) bCount++;
    return aCount - bCount;
  });

  const assignment: Record<string, string> = {};

  function solve(idx: number, used: Set<string>): Record<string, string> | null {
    if (idx === slotsByConstraint.length) {
      return { ...assignment };
    }
    const slot = slotsByConstraint[idx];
    const eligibleForSlot = Array.from(SLOT_ELIGIBLE[slot])
      .filter(g => qualifiedGroups.has(g) && !used.has(g))
      .sort();

    for (const group of eligibleForSlot) {
      assignment[slot] = group;
      used.add(group);
      const result = solve(idx + 1, used);
      if (result !== null) {
        return result;
      }
      used.delete(group);
      delete assignment[slot];
    }
    return null;
  }

  return solve(0, new Set());
}

export type WildcardMatrixEntry = { groups: string[]; allocation: Record<string, string> };

export function buildWildcardLookup(wildcardMatrix: WildcardMatrixEntry[]): Record<string, Record<string, string>> {
  const lookup: Record<string, Record<string, string>> = {};
  for (const entry of wildcardMatrix) {
    const key = [...entry.groups].sort().join("");
    lookup[key] = entry.allocation;
  }
  return lookup;
}

export function getWildcardAllocation(
  qualifiedWildcards: string[],
  lookup: Record<string, Record<string, string>>
): Record<string, string> {
  const qualifiedGroupsArray = qualifiedWildcards.map(g => g.replace("3", ""));
  const key = [...qualifiedGroupsArray].sort().join("");
  
  let slotToGroup = lookup[key];
  if (!slotToGroup) {
    slotToGroup = allocateWildcards(new Set(qualifiedGroupsArray)) || {};
  }
  
  const result: Record<string, string> = {};
  for (const [slot, group] of Object.entries(slotToGroup)) {
    result[slot] = `3${group}`;
  }
  return result;
}
