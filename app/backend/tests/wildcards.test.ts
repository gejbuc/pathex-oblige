import { allocateWildcards, ALL_GROUPS } from '../src/wildcards';

function combinations(str: string, k: number): string[][] {
  const result: string[][] = [];
  function combine(start: number, combo: string[]) {
    if (combo.length === k) {
      result.push([...combo]);
      return;
    }
    for (let i = start; i < str.length; i++) {
      combo.push(str[i]);
      combine(i + 1, combo);
      combo.pop();
    }
  }
  combine(0, []);
  return result;
}

describe("Wildcard allocator", () => {
  it("all 495 combinations produce complete unique allocation", () => {
    const allCombos = combinations(ALL_GROUPS, 8);
    expect(allCombos.length).toBe(495);

    const failures: any[] = [];
    for (const combo of allCombos) {
      const qualifiedGroups = new Set(combo);
      const m = allocateWildcards(qualifiedGroups);
      
      if (!m) {
        failures.push({ combo, reason: "null allocation" });
        continue;
      }
      if (Object.keys(m).length !== 8) {
        failures.push({ combo, reason: "short", m });
        continue;
      }
      const uniqueValues = new Set(Object.values(m));
      if (uniqueValues.size !== 8) {
        failures.push({ combo, reason: "duplicates", m });
        continue;
      }
      for (const v of Object.values(m)) {
        if (!qualifiedGroups.has(v)) {
          failures.push({ combo, reason: "assigned un-qualified group", m });
        }
      }
    }
    expect(failures).toEqual([]);
  });
});
