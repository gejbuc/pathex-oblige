// Visual tier mapping for knockout rounds.
// Each tier returns a Tailwind class set for the round card.

export interface RoundTierStyle {
  card: string; // border + background tint classes
  glow: string; // box-shadow / glow classes
  badge: string; // small badge / pill classes for stage indicator
  scale: string; // sizing tweak (e.g. larger card for Final)
  label: string; // color identity for the round label
  border: string; // explicit border color
  bg: string; // explicit background tint
}

const slate: RoundTierStyle = {
  card: "border-slate-800 bg-slate-900",
  glow: "shadow-lg shadow-slate-900/50",
  badge: "bg-slate-800 text-slate-400 border-slate-800",
  scale: "",
  label: "text-slate-400",
  border: "border-slate-800",
  bg: "bg-slate-900",
};

const indigo: RoundTierStyle = {
  card: "border-indigo-500/40 bg-indigo-950/20",
  glow: "shadow-lg shadow-indigo-900/30",
  badge: "bg-indigo-950/60 text-indigo-300 border-indigo-500/30",
  scale: "",
  label: "text-indigo-300",
  border: "border-indigo-500/40",
  bg: "bg-indigo-950/20",
};

const amber: RoundTierStyle = {
  card: "border-amber-500/50 bg-amber-950/15",
  glow: "shadow-lg shadow-amber-900/40",
  badge: "bg-amber-950/60 text-amber-300 border-amber-500/40",
  scale: "",
  label: "text-amber-300",
  border: "border-amber-500/50",
  bg: "bg-amber-950/15",
};

const orange: RoundTierStyle = {
  card: "border-orange-500/60 bg-orange-950/20",
  glow: "shadow-xl shadow-orange-900/50",
  badge: "bg-orange-950/70 text-orange-300 border-orange-500/50",
  scale: "",
  label: "text-orange-300",
  border: "border-orange-500/60",
  bg: "bg-orange-950/20",
};

const gold: RoundTierStyle = {
  card: "border-amber-300 bg-gradient-to-br from-amber-500/20 via-yellow-500/15 to-amber-600/20",
  glow: "shadow-2xl shadow-amber-500/40 ring-1 ring-amber-300/40",
  badge: "bg-gradient-to-br from-amber-400 to-yellow-500 text-slate-950 border-amber-300",
  scale: "md:scale-[1.02]",
  label: "text-amber-200",
  border: "border-amber-300",
  bg: "bg-amber-500/10",
};

/**
 * roundTier returns Tailwind class set for a given knockout stage string.
 * The mapping is intentionally strict; unknown stages fall back to the slate tier.
 */
export function roundTier(stage: string | undefined | null): RoundTierStyle {
  if (!stage) return slate;
  switch (stage) {
    case "Round of 32":
      return slate;
    case "Round of 16":
      return indigo;
    case "Quarter-final":
      return amber;
    case "Semi-final":
      return orange;
    case "Final":
      return gold;
    case "Third-place":
      return slate;
    default:
      return slate;
  }
}

/**
 * Short label used in the round indicator (R32, R16, QF, SF, FIN, 3RD).
 */
export function roundShortLabel(stage: string | undefined | null): string {
  if (!stage) return "?";
  switch (stage) {
    case "Round of 32":
      return "R32";
    case "Round of 16":
      return "R16";
    case "Quarter-final":
      return "QF";
    case "Semi-final":
      return "SF";
    case "Final":
      return "FIN";
    case "Third-place":
      return "3RD";
    default:
      return stage.slice(0, 3).toUpperCase();
  }
}

// ---------------------------------------------------------------------------
// Phase 2.2: National color map for team hero gradient backgrounds.
// ---------------------------------------------------------------------------
export interface NationalColors {
  primary: string;
  secondary: string;
}

const NATIONAL_COLOR_MAP: Record<string, NationalColors> = {
  Brazil: { primary: "#009c3b", secondary: "#002776" },
  France: { primary: "#002395", secondary: "#ED2939" },
  Germany: { primary: "#000000", secondary: "#DD0000" },
  Spain: { primary: "#c60b1e", secondary: "#f1bf00" },
  Argentina: { primary: "#74ACDF", secondary: "#FFFFFF" },
  England: { primary: "#012169", secondary: "#C8102E" },
  Mexico: { primary: "#006847", secondary: "#CE1126" },
  USA: { primary: "#002868", secondary: "#BF0A30" },
  Portugal: { primary: "#006600", secondary: "#FF0000" },
  Morocco: { primary: "#c1272d", secondary: "#006233" },
  Netherlands: { primary: "#AE1C28", secondary: "#21468B" },
  Italy: { primary: "#008C45", secondary: "#CD212A" },
  Belgium: { primary: "#000000", secondary: "#FDDA24" },
  Croatia: { primary: "#FF0000", secondary: "#FFFFFF" },
  Uruguay: { primary: "#0038A8", secondary: "#FFFFFF" },
  Colombia: { primary: "#FCD116", secondary: "#003893" },
  Japan: { primary: "#BC002D", secondary: "#FFFFFF" },
  "South Korea": { primary: "#003478", secondary: "#C60C30" },
  Switzerland: { primary: "#FF0000", secondary: "#FFFFFF" },
  Senegal: { primary: "#00853F", secondary: "#FDEF42" },
};

const DEFAULT_COLORS: NationalColors = {
  primary: "#0c4a6e",
  secondary: "#0f172a",
};

export function nationalColors(team: string | undefined | null): NationalColors {
  if (!team) return DEFAULT_COLORS;
  return NATIONAL_COLOR_MAP[team] || DEFAULT_COLORS;
}

// ---------------------------------------------------------------------------
// Phase 2.3: Countdown helper. Parses the schedule `date` string and
// returns a friendly relative-time label + status.
// ---------------------------------------------------------------------------
export interface CountdownState {
  status: "live" | "today" | "upcoming";
  label: string;
}

function parseScheduleDate(dateStr: string, now: Date = new Date()): Date | null {
  if (!dateStr) return null;
  const cleaned = dateStr.split("\u00b7")[0].trim();

  // Format 1 (ESPN): "Sat, Jul 4 · 3:00 PM" or "Sat, Jul 4"
  const espnMatch = cleaned.match(/([A-Za-z]{3}),\s*([A-Za-z]{3})\s+(\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?/);
  if (espnMatch) {
    const [, , monthAbbr, dayStr, hourStr, minStr] = espnMatch;
    const monthMap: Record<string, number> = {
      Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5,
      Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11,
    };
    const month = monthMap[monthAbbr];
    if (month === undefined) return null;
    const day = parseInt(dayStr, 10);
    const hour = hourStr ? parseInt(hourStr, 10) : 20;
    const min = minStr ? parseInt(minStr, 10) : 0;
    const year = now.getFullYear();
    let target = new Date(year, month, day, hour, min, 0, 0);
    if (target.getTime() < now.getTime() - 1000 * 60 * 60 * 24 * 30) {
      target = new Date(year + 1, month, day, hour, min, 0, 0);
    }
    return target;
  }

  // Format 2 (schedule.ts): "July 4" or "June 28"
  const scheduleMatch = cleaned.match(/([A-Za-z]+)\s+(\d{1,2})/);
  if (scheduleMatch) {
    const [, monthFull, dayStr] = scheduleMatch;
    const monthMap: Record<string, number> = {
      January: 0, February: 1, March: 2, April: 3, May: 4, June: 5,
      July: 6, August: 7, September: 8, October: 9, November: 10, December: 11,
      // Short forms too, just in case
      Jan: 0, Feb: 1, Mar: 2, Apr: 3, Jun: 5, Jul: 6,
      Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11,
    };
    const month = monthMap[monthFull];
    if (month === undefined) return null;
    const day = parseInt(dayStr, 10);
    const year = now.getFullYear();
    // Default kickoff 20:00 local when no time is present
    let target = new Date(year, month, day, 20, 0, 0, 0);
    if (target.getTime() < now.getTime() - 1000 * 60 * 60 * 24 * 30) {
      target = new Date(year + 1, month, day, 20, 0, 0, 0);
    }
    return target;
  }

  return null;
}

export function countdownFor(
  dateStr: string,
  now: Date = new Date()
): CountdownState {
  const target = parseScheduleDate(dateStr, now);
  if (!target) return { status: "upcoming", label: "TBD" };
  const diff = target.getTime() - now.getTime();
  const absDiff = Math.abs(diff);
  const NINETY_MIN = 90 * 60 * 1000;
  if (absDiff <= NINETY_MIN) {
    return { status: "live", label: "LIVE" };
  }
  const sameDay =
    target.getFullYear() === now.getFullYear() &&
    target.getMonth() === now.getMonth() &&
    target.getDate() === now.getDate();
  if (sameDay) {
    return { status: "today", label: "TODAY" };
  }
  const future = diff > 0;
  const totalMinutes = Math.floor(absDiff / (1000 * 60));
  const days = Math.floor(totalMinutes / (60 * 24));
  const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
  const minutes = totalMinutes % 60;
  let label: string;
  if (days > 0) {
    label = `${days}d ${hours}h`;
  } else if (hours > 0) {
    label = `${hours}h ${minutes}m`;
  } else {
    label = `${minutes}m`;
  }
  return { status: "upcoming", label: future ? `in ${label}` : `${label} ago` };
}

// ---------------------------------------------------------------------------
// Phase 2.3: Live countdown state — seconds-precision for ±90 min window.
// ---------------------------------------------------------------------------
export interface LiveCountdownState extends CountdownState {
  /** Remaining seconds (negative = past kickoff), null when date unparseable. */
  secondsRemaining: number | null;
  /** Full decomposed time for rendering h/m/s */
  parts: { days: number; hours: number; minutes: number; seconds: number };
}

export function liveCountdownFor(
  dateStr: string,
  now: Date = new Date()
): LiveCountdownState {
  const target = parseScheduleDate(dateStr, now);
  if (!target) {
    return {
      status: "upcoming",
      label: "TBD",
      secondsRemaining: null,
      parts: { days: 0, hours: 0, minutes: 0, seconds: 0 },
    };
  }

  const diffMs = target.getTime() - now.getTime();
  const diffSec = Math.floor(diffMs / 1000);
  const absSec = Math.abs(diffSec);
  const NINETY_MIN_SEC = 90 * 60;

  const days = Math.floor(absSec / 86400);
  const hours = Math.floor((absSec % 86400) / 3600);
  const minutes = Math.floor((absSec % 3600) / 60);
  const seconds = absSec % 60;
  const parts = { days, hours, minutes, seconds };

  if (absSec <= NINETY_MIN_SEC) {
    return { status: "live", label: "LIVE", secondsRemaining: diffSec, parts };
  }

  const sameDay =
    target.getFullYear() === now.getFullYear() &&
    target.getMonth() === now.getMonth() &&
    target.getDate() === now.getDate();

  if (sameDay) {
    // Still show a ticking label with h/m/s precision on match day
    const timeLabel =
      hours > 0
        ? `${hours}h ${minutes}m ${String(seconds).padStart(2, "0")}s`
        : `${minutes}m ${String(seconds).padStart(2, "0")}s`;
    return {
      status: "today",
      label: timeLabel,
      secondsRemaining: diffSec,
      parts,
    };
  }

  const future = diffSec > 0;
  let label: string;
  if (days > 0) {
    label = `${days}d ${hours}h ${minutes}m`;
  } else if (hours > 0) {
    label = `${hours}h ${minutes}m`;
  } else {
    label = `${minutes}m ${String(seconds).padStart(2, "0")}s`;
  }

  return {
    status: "upcoming",
    label: future ? label : `${label} ago`,
    secondsRemaining: diffSec,
    parts,
  };
}

// ---------------------------------------------------------------------------
// Phase 3.3: Live Match Indicator for Groups
// Detects if a group has an R32 match within ±90 minutes of now
// ---------------------------------------------------------------------------

// R32 schedule: maps date strings to groups that have matches that day
const R32_SCHEDULE: Record<string, string[]> = {
  "June 28": ["A", "B"],
  "June 29": ["E", "F", "C"],
  "June 30": ["I", "A", "E"],
  "July 1": ["L", "D", "G"],
  "July 2": ["K", "L", "H", "B"],
  "July 3": ["J", "K", "D", "G"],
};

export function isGroupLive(group: string, now: Date = new Date()): boolean {
  // Get today's date string in the same format as the schedule
  const monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
  ];
  const todayStr = `${monthNames[now.getMonth()].slice(0, 3)} ${now.getDate()}`;
  // Remove leading zero from day if present
  const todayFormatted = todayStr.replace(" 0", " ");
  
  // Check if today has matches for this group
  const groupsPlayingToday = R32_SCHEDULE[todayFormatted] || [];
  if (!groupsPlayingToday.includes(group)) {
    return false;
  }
  
  // For groups playing today, check if any matches are within ±90 min
  // Using a heuristic: if it's during tournament hours (8 AM - 11 PM), consider it "live"
  const hour = now.getHours();
  const isWithinTournamentHours = hour >= 8 && hour < 23;
  
  return isWithinTournamentHours;
}
