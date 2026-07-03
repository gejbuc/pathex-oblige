import { FetchError } from './fetcher';
import { normalizeName } from './espnParser';
import { SLOT_ELIGIBLE } from './wildcards';
import { loadFixedMatches } from './schedule';

export type R32Override = Record<number, any>;

const GROUP_POSITION_RE = /^Group\s+([A-L])\s+(Winner|2nd Place)$/;
const THIRD_PLACE_RE = /^Third Place Group ([A-L](?:\/[A-L])*)$/;

function formatEventDate(rawDate: string): string {
  if (!rawDate) return "";
  try {
    const dt = new Date(rawDate.replace("Z", "+00:00"));
    const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    return `${months[dt.getUTCMonth()]} ${dt.getUTCDate()}`;
  } catch {
    return "";
  }
}

export function candidateSeeds(displayName: string, groupStandings: Record<string, string[]>): string[] {
  const name = displayName.trim();
  if (!name) return [];

  const mGroup = GROUP_POSITION_RE.exec(name);
  if (mGroup) {
    const group = mGroup[1];
    const position = mGroup[2];
    return [position === "Winner" ? `1${group}` : `2${group}`];
  }

  const mThird = THIRD_PLACE_RE.exec(name);
  if (mThird) {
    return [`3_${mThird[1].replace(/\//g, '')}`];
  }

  const canonical = normalizeName(name).toLowerCase();
  const candidates: string[] = [];

  for (const [group, teams] of Object.entries(groupStandings)) {
    for (let pos = 1; pos <= teams.length; pos++) {
      const team = teams[pos - 1];
      if (team.toLowerCase() === canonical || team.toLowerCase() === name.toLowerCase()) {
        if (pos === 1) {
          candidates.push(`1${group}`);
        } else if (pos === 2) {
          candidates.push(`2${group}`);
        } else if (pos === 3) {
          for (const [slot, eligible] of Object.entries(SLOT_ELIGIBLE)) {
            if (eligible.has(group)) {
              candidates.push(slot);
            }
          }
        }
      }
    }
  }
  return candidates;
}

export function parseR32Scoreboard(raw: any, groupStandings: Record<string, string[]>): R32Override {
  const schedule = loadFixedMatches();
  const pairToMid: Record<string, number> = {};

  for (const [midStr, info] of Object.entries(schedule)) {
    const mid = parseInt(midStr);
    if (mid >= 73 && mid <= 88) {
      pairToMid[JSON.stringify([...info.slots].sort())] = mid;
    }
  }

  const overrides: R32Override = {};
  try {
    for (const event of (raw.events || [])) {
      const note = (event.competitions && event.competitions[0]?.altGameNote) || "";
      if (!note.includes("Round of 32")) continue;

      const competitors = (event.competitions && event.competitions[0]?.competitors) || [];
      if (competitors.length < 2) continue;

      const candidateLists: string[][] = [];
      for (const c of competitors) {
        const cands = candidateSeeds(c.team?.displayName || "", groupStandings);
        if (cands.length === 0) {
          candidateLists.length = 0; // clear
          break;
        }
        candidateLists.push(cands);
      }

      if (candidateLists.length !== 2) {
        console.warn(`R32 event ${event.id}: could not resolve seeds from competitors`);
        continue;
      }

      let matchedMid: number | null = null;
      let matchedPair: [string, string] | null = null;

      for (const a of candidateLists[0]) {
        for (const b of candidateLists[1]) {
          if (a === b) continue;
          const key = JSON.stringify([a, b].sort());
          const mid = pairToMid[key];
          if (mid !== undefined) {
            matchedMid = mid;
            matchedPair = [a, b];
            break;
          }
        }
        if (matchedMid !== null) break;
      }

      if (matchedMid === null) {
        console.warn(`R32 event ${event.id}: candidates do not match any schedule entry`);
        continue;
      }

      const venue = event.competitions?.[0]?.venue?.fullName || "";
      const rawDate = event.date || "";
      const isoDate = formatEventDate(rawDate);

      overrides[matchedMid] = {
        slots: matchedPair,
        venue,
        date: isoDate,
        espn_event_id: event.id,
        source: "espn",
      };
    }
  } catch (exc: any) {
    throw new FetchError(`ESPN scoreboard response has unexpected structure: ${exc.message}`);
  }

  return overrides;
}
