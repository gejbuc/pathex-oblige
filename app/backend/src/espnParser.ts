import { MatchResult, TeamStanding } from './models';
import { FetchError } from './fetcher';
import { candidateSeeds } from './r32Source';
import { MatchData } from './schedule';

const ESPN_NAME_MAP: Record<string, string> = {
  "United States": "USA",
  "Korea Republic": "Korea Republic",
  "Republic of Korea": "Korea Republic",
  "South Korea": "Korea Republic",
  "Ivory Coast": "Côte d'Ivoire",
  "Côte D'Ivoire": "Côte d'Ivoire",
  "Iran": "IR Iran",
  "IR Iran": "IR Iran",
  "Turkey": "Türkiye",
  "Turkiye": "Türkiye",
  "Bosnia & Herzegovina": "Bosnia and Herzegovina",
  "Bosnia-Herzegovina": "Bosnia and Herzegovina",
  "DR Congo": "DR Congo",
  "Congo DR": "DR Congo",
  "Democratic Republic of Congo": "DR Congo",
  "Curacao": "Curaçao",
  "Czechia": "Czech Republic",
};

export function normalizeName(name: string): string {
  return ESPN_NAME_MAP[name] || name;
}

export function parseStandings(raw: any): { groups: Record<string, string[]>, standings: Record<string, TeamStanding> } {
  const groups: Record<string, string[]> = {};
  const standings: Record<string, TeamStanding> = {};

  try {
    const children = raw.children || [];
    for (const groupNode of children) {
      const groupLabel = groupNode.name || "";
      const m = /\b([A-L])\b/.exec(groupLabel);
      if (!m) continue;
      const grp = m[1].toUpperCase();
      groups[grp] = [];

      let entries = (groupNode.standings && groupNode.standings.entries) || groupNode.entries || [];
      entries.sort((a: any, b: any) => {
        let rankA = 99;
        let rankB = 99;
        for (const s of (a.stats || [])) {
          if (s.name === "rank" && s.value !== null && s.value !== undefined) {
            rankA = parseInt(s.value);
            break;
          }
        }
        for (const s of (b.stats || [])) {
          if (s.name === "rank" && s.value !== null && s.value !== undefined) {
            rankB = parseInt(s.value);
            break;
          }
        }
        return rankA - rankB;
      });

      for (const entry of entries) {
        const teamNode = entry.team || {};
        const rawName = teamNode.displayName || teamNode.name || "";
        const name = normalizeName(rawName);
        if (!name) continue;

        const statMap: Record<string, number> = {};
        for (const s of (entry.stats || [])) {
          const k = s.name || s.abbreviation || "";
          statMap[k] = parseFloat(s.value) || 0;
        }

        const pos = groups[grp].length + 1;
        groups[grp].push(name);
        
        standings[`${pos}${grp}`] = new TeamStanding(
          name,
          grp,
          pos,
          statMap["gamesPlayed"] || statMap["GP"] || 0,
          statMap["wins"] || statMap["W"] || 0,
          statMap["ties"] || statMap["D"] || 0,
          statMap["losses"] || statMap["L"] || 0,
          statMap["pointsFor"] || statMap["GF"] || 0,
          statMap["pointsAgainst"] || statMap["GA"] || 0,
          statMap["points"] || statMap["PTS"] || 0
        );
      }
    }
  } catch (exc: any) {
    throw new FetchError(`ESPN standings response has unexpected structure: ${exc.message}`);
  }

  if (Object.keys(groups).length === 0) {
    throw new FetchError("ESPN standings returned no group data.");
  }
  return { groups, standings };
}

const COMPLETED_STATUSES = new Set(["STATUS_FULL_TIME", "STATUS_FINAL_AET", "STATUS_FINAL_PEN"]);

function isCompleted(event: any): boolean {
  const statusName = event?.status?.type?.name;
  return COMPLETED_STATUSES.has(statusName);
}

function penaltyWinner(competitors: any[], homeName: string, awayName: string, statusName: string): string | null {
  if (statusName !== "STATUS_FINAL_PEN") return null;
  for (const c of competitors) {
    if (c.winner) {
      const raw = c.team?.displayName || "";
      const name = normalizeName(raw);
      return name || null;
    }
  }
  return null;
}

export function parseScoreboard(raw: any): Record<number, MatchResult> {
  const results: Record<number, MatchResult> = {};
  try {
    for (const event of (raw.events || [])) {
      const statusName = event?.status?.type?.name || "";
      if (!COMPLETED_STATUSES.has(statusName)) continue;
      
      const competitions = event.competitions || [{}];
      if (competitions.length === 0) continue;
      
      const competitors = competitions[0].competitors || [];
      if (competitors.length < 2) continue;

      let home = competitors.find((c: any) => c.homeAway === "home") || competitors[0];
      let away = competitors.find((c: any) => c.homeAway === "away") || competitors[1];

      const homeName = normalizeName(home.team?.displayName || "");
      const awayName = normalizeName(away.team?.displayName || "");

      let homeScore = 0;
      let awayScore = 0;
      let espnId = 0;

      try {
        homeScore = parseInt(home.score || "0");
        awayScore = parseInt(away.score || "0");
        espnId = parseInt(event.id || "0");
      } catch {
        continue;
      }

      let playedAt: Date | null = null;
      const rawDate = event.date;
      if (rawDate) {
        try {
          playedAt = new Date(rawDate.replace("Z", "+00:00"));
        } catch {}
      }

      if (espnId && homeName && awayName) {
        results[espnId] = new MatchResult(
          espnId, homeName, awayName, homeScore, awayScore, playedAt,
          penaltyWinner(competitors, homeName, awayName, statusName)
        );
      }
    }
  } catch (exc: any) {
    console.warn("Scoreboard parse partial failure:", exc.message);
  }
  return results;
}

const KNOCKOUT_NOTE_STAGES: Record<string, string> = {
  "Round of 32": "Round of 32",
  "Round of 16": "Round of 16",
  "Quarterfinal": "Quarter-final",
  "Quarter-final": "Quarter-final",
  "Semifinal": "Semi-final",
  "Semi-final": "Semi-final",
  "Final": "Final",
  "Third Place": "Third-place play-off",
};

function isKnockoutNote(note: string): boolean {
  for (const kw of Object.keys(KNOCKOUT_NOTE_STAGES)) {
    if (note.includes(kw)) return true;
  }
  return false;
}

function safeIntId(eid: any): number {
  try {
    const s = String(eid).replace(/^[EeRr]+/, '');
    return parseInt(s) || 0;
  } catch {
    return 0;
  }
}

export function parseKnockoutResults(raw: any, schedule: Record<number, MatchData>, groupStandings: Record<string, string[]>): Record<number, MatchResult> {
  const results: Record<number, MatchResult> = {};
  const r32PairToMid: Record<string, number> = {};

  for (const [midStr, info] of Object.entries(schedule)) {
    const mid = parseInt(midStr);
    if (mid >= 73 && mid <= 88) {
      const arr = [...info.slots].sort();
      r32PairToMid[JSON.stringify(arr)] = mid;
    }
  }

  const matchedMids = new Set<number>();

  function resolveSlot(slot: string): string | null {
    if (!slot.startsWith("W")) {
      for (const [grp, teams] of Object.entries(groupStandings)) {
        for (let pos = 1; pos <= teams.length; pos++) {
          if (`${pos}${grp}` === slot) {
            return teams[pos - 1];
          }
        }
      }
      return null;
    }
    const mid = parseInt(slot.substring(1));
    if (isNaN(mid)) return null;
    const r = results[mid];
    if (!r) return null;
    // Simple winner logic
    if (r.winnerOverride) return r.winnerOverride;
    if (r.homeScore > r.awayScore) return r.homeTeam;
    if (r.awayScore > r.homeScore) return r.awayTeam;
    return null;
  }

  function teamsForMid(mid: number): string[] | null {
    const info = schedule[mid];
    if (!info) return null;
    const t1 = resolveSlot(info.slots[0]);
    const t2 = resolveSlot(info.slots[1]);
    if (!t1 || !t2) return null;
    return [t1, t2].sort();
  }

  try {
    const events = raw.events || [];
    events.sort((a: any, b: any) => safeIntId(a.id) - safeIntId(b.id));

    for (const event of events) {
      const competitions = event.competitions || [{}];
      if (competitions.length === 0) continue;
      const comp = competitions[0];

      const statusName = event?.status?.type?.name || "";
      if (!COMPLETED_STATUSES.has(statusName)) continue;

      const note = comp.altGameNote || "";
      if (!isKnockoutNote(note)) continue;

      const competitors = comp.competitors || [];
      if (competitors.length < 2) continue;

      const home = competitors.find((c: any) => c.homeAway === "home") || competitors[0];
      const away = competitors.find((c: any) => c.homeAway === "away") || competitors[1];

      const homeName = normalizeName(home.team?.displayName || "");
      const awayName = normalizeName(away.team?.displayName || "");

      let homeScore = 0;
      let awayScore = 0;
      try {
        homeScore = parseInt(home.score || "0");
        awayScore = parseInt(away.score || "0");
      } catch {
        continue;
      }

      let playedAt: Date | null = null;
      const rawDate = event.date;
      if (rawDate) {
        try {
          playedAt = new Date(rawDate.replace("Z", "+00:00"));
        } catch {}
      }

      if (!homeName || !awayName) continue;

      if (note.includes("Round of 32")) {
        const homeCands = candidateSeeds(home.team?.displayName || "", groupStandings);
        const awayCands = candidateSeeds(away.team?.displayName || "", groupStandings);
        let matchedMid: number | null = null;
        
        for (const a of homeCands) {
          for (const b of awayCands) {
            if (a === b) continue;
            const key = JSON.stringify([a, b].sort());
            const mid = r32PairToMid[key];
            if (mid !== undefined && !matchedMids.has(mid)) {
              matchedMid = mid;
              break;
            }
          }
          if (matchedMid !== null) break;
        }

        if (matchedMid === null) {
          console.warn(`Knockout parser: R32 event ${event.id} not matched`);
          continue;
        }
        matchedMids.add(matchedMid);
        results[matchedMid] = new MatchResult(
          matchedMid, homeName, awayName, homeScore, awayScore, playedAt,
          penaltyWinner(competitors, homeName, awayName, statusName)
        );
      } else {
        let espnStage: string | null = null;
        for (const [kw, canonicalStage] of Object.entries(KNOCKOUT_NOTE_STAGES)) {
          if (note.includes(kw)) {
            espnStage = canonicalStage;
            break;
          }
        }
        if (!espnStage) continue;

        const eventPair = [homeName, awayName].sort();
        let matchedMid: number | null = null;
        
        for (const [midStr, info] of Object.entries(schedule)) {
          const mid = parseInt(midStr);
          if (info.stage !== espnStage || matchedMids.has(mid)) continue;
          const resolved = teamsForMid(mid);
          if (resolved && JSON.stringify(resolved) === JSON.stringify(eventPair)) {
            matchedMid = mid;
            break;
          }
        }

        if (matchedMid === null) {
          console.warn(`Knockout parser: ${espnStage} event ${event.id} not matched`);
          continue;
        }
        matchedMids.add(matchedMid);
        results[matchedMid] = new MatchResult(
          matchedMid, homeName, awayName, homeScore, awayScore, playedAt,
          penaltyWinner(competitors, homeName, awayName, statusName)
        );
      }
    }
  } catch (exc: any) {
    throw new FetchError(`ESPN scoreboard (knockout) has unexpected structure: ${exc.message}`);
  }

  return results;
}
