"use client";

import { useMemo, useState, useEffect } from "react";
import { motion } from "framer-motion";
import { Calendar, MapPin, Trophy } from "lucide-react";
import { countdownFor, liveCountdownFor, roundShortLabel, roundTier, type LiveCountdownState } from "./utils";

/**
 * useCountdown — ticks every second for a live countdown label.
 */
function useCountdown(dateStr: string): LiveCountdownState {
  const [state, setState] = useState(() => liveCountdownFor(dateStr));

  useEffect(() => {
    const tick = () => setState(liveCountdownFor(dateStr));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [dateStr]);

  return state;
}

/**
 * LiveCountdownBadge — a seconds-precision ticking countdown for the next match.
 */
function LiveCountdownBadge({ dateStr }: { dateStr: string }) {
  const state = useCountdown(dateStr);
  const { status, label, secondsRemaining } = state;

  const badgeClass =
    status === "live"
      ? "bg-red-500/20 text-red-400 animate-pulse border border-red-500/50"
      : status === "today"
        ? "bg-amber-500/15 text-amber-300 border border-amber-500/40"
        : "bg-indigo-500/15 text-indigo-300 border border-indigo-500/40";

  const prefix = status === "live" ? "" : secondsRemaining !== null && secondsRemaining > 0 ? "in " : "";

  return (
    <motion.div
      key={status}
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.25 }}
      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-black tracking-[0.15em] ${badgeClass}`}
    >
      {status === "live" && (
        <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
      )}
      {prefix}
      {label.toUpperCase()}
    </motion.div>
  );
}

export interface BracketRound {
  stage: string;
  match_id: number;
  city: string;
  venue: string;
  date: string;
  region: string;
  opponent: {
    type: string;
    options?: string[];
    default?: string;
    label: string;
  };
  result?: {
    score: string;
    winner: string;
  };
}

interface BracketPathViewProps {
  team: string;
  rounds: BracketRound[];
}

type NodeState = "win" | "loss" | "current" | "future";

const TIER_FILL: Record<string, string> = {
  "text-slate-400": "#94a3b8",
  "text-indigo-300": "#a5b4fc",
  "text-amber-300": "#fcd34d",
  "text-orange-300": "#fdba74",
  "text-amber-200": "#fde68a",
};

function tierFill(labelClass: string): string {
  return TIER_FILL[labelClass] ?? "#94a3b8";
}

function nodeState(round: BracketRound, team: string, idx: number, rounds: BracketRound[]): NodeState {
  if (round.result) {
    return round.result.winner === team ? "win" : "loss";
  }
  const firstOpen = rounds.findIndex((r) => !r.result);
  return idx === firstOpen ? "current" : "future";
}

/** Arc positions for desktop bracket (viewBox 0 0 920 220). */
function arcLayout(count: number): { x: number; y: number }[] {
  const pad = 70;
  const span = 920 - pad * 2;
  return Array.from({ length: count }, (_, i) => {
    const t = count === 1 ? 0.5 : i / (count - 1);
    const x = pad + t * span;
    const y = 118 - Math.sin(t * Math.PI) * 42;
    return { x, y };
  });
}

function HexNode({
  x,
  y,
  size,
  state,
  tierLabel,
  tier,
  isFinal,
  shortLabel,
  score,
  delay,
}: {
  x: number;
  y: number;
  size: number;
  state: NodeState;
  tierLabel: string;
  tier: ReturnType<typeof roundTier>;
  isFinal: boolean;
  shortLabel: string;
  score?: string;
  delay: number;
}) {
  const r = size / 2;
  const points = useMemo(() => {
    const pts: string[] = [];
    for (let i = 0; i < 6; i++) {
      const angle = (Math.PI / 3) * i - Math.PI / 6;
      pts.push(`${x + r * Math.cos(angle)},${y + r * Math.sin(angle)}`);
    }
    return pts.join(" ");
  }, [x, y, r]);

  const fill =
    state === "win"
      ? "rgba(34,197,94,0.35)"
      : state === "loss"
        ? "rgba(239,68,68,0.35)"
        : state === "current"
          ? "rgba(99,102,241,0.25)"
          : "rgba(15,23,42,0.6)";

  const stroke =
    state === "win"
      ? "#4ade80"
      : state === "loss"
        ? "#f87171"
        : state === "current"
          ? "#818cf8"
          : isFinal
            ? "#fcd34d"
            : "#475569";

  const strokeDash = state === "future" ? "6 4" : undefined;
  const strokeW = isFinal ? 3 : state === "current" ? 2.5 : 2;

  return (
    <g>
      {state === "current" && (
        <motion.circle
          cx={x}
          cy={y}
          r={r + 10}
          fill="none"
          stroke="#818cf8"
          strokeWidth={1.5}
          initial={{ opacity: 0.5, scale: 0.85 }}
          animate={{ opacity: [0.35, 0.7, 0.35], scale: [0.95, 1.08, 0.95] }}
          transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
        />
      )}
      {isFinal && (
        <motion.circle
          cx={x}
          cy={y}
          r={r + 14}
          fill="none"
          stroke="url(#finalGlow)"
          strokeWidth={1.5}
          initial={{ opacity: 0, scale: 0.6 }}
          animate={{ opacity: [0.25, 0.55, 0.25], scale: 1 }}
          transition={{ delay: delay + 0.3, duration: 2.8, repeat: Infinity, ease: "easeInOut" }}
        />
      )}
      <motion.polygon
        points={points}
        fill={fill}
        stroke={stroke}
        strokeWidth={strokeW}
        strokeDasharray={strokeDash}
        initial={{ opacity: 0, scale: 0 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ delay, type: "spring", stiffness: 260, damping: 18 }}
        className={isFinal ? "drop-shadow-[0_0_12px_rgba(251,191,36,0.45)]" : ""}
      />
      <motion.text
        x={x}
        y={y + 1}
        textAnchor="middle"
        dominantBaseline="middle"
        fill={tierFill(tier.label)}
        style={{ fontSize: isFinal ? 13 : 11, letterSpacing: "0.12em", fontWeight: 900 }}
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: delay + 0.15 }}
      >
        {shortLabel}
      </motion.text>
      {score && (
        <motion.text
          x={x}
          y={y + r + 16}
          textAnchor="middle"
          fill={state === "win" ? "#4ade80" : "#f87171"}
          style={{ fontSize: 12, fontWeight: 700, fontFamily: "ui-monospace, monospace" }}
          initial={{ opacity: 0, y: y + r + 8 }}
          animate={{ opacity: 1, y: y + r + 16 }}
          transition={{ delay: delay + 0.25 }}
        >
          {score}
        </motion.text>
      )}
      {!score && state !== "future" && (
        <text
          x={x}
          y={y + r + 16}
          textAnchor="middle"
          fill="#64748b"
          style={{ fontSize: 9, letterSpacing: "0.15em" }}
        >
          {tierLabel.toUpperCase()}
        </text>
      )}
    </g>
  );
}

function SegmentPath({
  from,
  to,
  solid,
  delay,
}: {
  from: { x: number; y: number };
  to: { x: number; y: number };
  solid: boolean;
  delay: number;
}) {
  const midX = (from.x + to.x) / 2;
  const midY = Math.min(from.y, to.y) - 18;
  const d = `M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`;

  return (
    <>
      <path d={d} fill="none" stroke="rgba(30,41,59,0.8)" strokeWidth={3} />
      <motion.path
        d={d}
        fill="none"
        stroke={solid ? "#64748b" : "#334155"}
        strokeWidth={2}
        strokeDasharray={solid ? undefined : "7 6"}
        strokeLinecap="round"
        initial={{ pathLength: 0, opacity: 0 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ delay, duration: 0.55, ease: "easeOut" }}
      />
    </>
  );
}

function RoundDetail({
  round,
  state,
  compact,
  isNextMatch,
}: {
  round: BracketRound;
  state: NodeState;
  compact?: boolean;
  isNextMatch?: boolean;
}) {
  const tier = roundTier(round.stage);
  const countdown = countdownFor(round.date);
  const isWin = state === "win";

  return (
    <div
      className={`rounded-xl border ${tier.border} ${tier.bg} ${tier.glow} ${
        compact ? "p-3" : "p-4"
      } ${state === "current" ? "ring-1 ring-indigo-400/40" : ""}`}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <span className={`text-[10px] font-bold uppercase tracking-[0.22em] ${tier.label}`}>
          {round.stage}
        </span>
        {round.result ? (
          <span className={`font-mono font-black text-lg ${isWin ? "text-green-400" : "text-red-400"}`}>
            {round.result.score}
          </span>
        ) : isNextMatch ? (
          <div className="flex flex-col items-end gap-1.5">
            <LiveCountdownBadge dateStr={round.date} />
            <span className="text-[9px] text-slate-500 tracking-wider uppercase">Next match</span>
          </div>
        ) : (
          <span
            className={`text-[10px] font-black tracking-[0.15em] px-2 py-0.5 rounded-full ${
              countdown.status === "live"
                ? "bg-red-500/20 text-red-400 animate-pulse"
                : countdown.status === "today"
                  ? "bg-amber-500/15 text-amber-300"
                  : "bg-slate-800 text-slate-400"
            }`}
          >
            {countdown.label}
          </span>
        )}
      </div>
      <p className={`font-semibold text-white ${compact ? "text-sm" : "text-base"} truncate`}>
        <span className="mr-1.5">
          {round.opponent.label.match(/^\p{Emoji_Presentation}\S*/u)?.[0] ?? round.opponent.label.split(" ")[0]}
        </span>
        {round.opponent.label.replace(/^\p{Emoji_Presentation}\S*\s*/u, "")}
      </p>
      <div className={`flex flex-wrap items-center gap-x-3 gap-y-1 mt-2 text-slate-500 ${compact ? "text-[10px]" : "text-xs"}`}>
        <span className="inline-flex items-center gap-1">
          <Calendar className="w-3 h-3 shrink-0" />
          {round.date}
        </span>
        <span className="inline-flex items-center gap-1">
          <MapPin className="w-3 h-3 shrink-0" />
          {round.city}
        </span>
      </div>
      {round.result && (
        <span
          className={`inline-block mt-2 px-2 py-0.5 rounded-full text-[10px] font-black tracking-[0.18em] ${
            isWin ? "bg-green-500/10 text-green-400 border border-green-500/30" : "bg-red-500/10 text-red-400 border border-red-500/30"
          }`}
        >
          {isWin ? "WIN" : "LOSS"}
        </span>
      )}
    </div>
  );
}

export default function BracketPathView({ team, rounds }: BracketPathViewProps) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const positions = useMemo(() => arcLayout(rounds.length), [rounds.length]);

  const firstOpenIdx = rounds.findIndex((r) => !r.result);
  const allWon = firstOpenIdx === -1 && rounds.length > 0 && rounds.every((r) => r.result?.winner === team);

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between gap-4">
        <h3 className="text-2xl font-light tracking-tight text-slate-300">
          Path to the Final
        </h3>
        {allWon && (
          <motion.div
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            className="flex items-center gap-2 text-amber-300 text-sm font-semibold"
          >
            <Trophy className="w-4 h-4" />
            Champion path
          </motion.div>
        )}
      </div>

      {/* 2.3: Next match countdown banner */}
      {firstOpenIdx !== -1 && (
        <motion.div
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15, duration: 0.3 }}
          className="flex items-center gap-3 px-4 py-3 rounded-2xl bg-slate-900/70 border border-slate-800 w-fit"
        >
          <span className="text-xs text-slate-400 uppercase tracking-[0.18em] font-semibold shrink-0">
            Next match
          </span>
          <LiveCountdownBadge dateStr={rounds[firstOpenIdx].date} />
          <span className="text-lg leading-none" title={rounds[firstOpenIdx].opponent.label}>
            {/* Extract just the leading flag emoji from the opponent label */}
            {rounds[firstOpenIdx].opponent.label.match(/^\p{Emoji_Presentation}\S*/u)?.[0] ?? rounds[firstOpenIdx].opponent.label.split(" ")[0]}
          </span>
        </motion.div>
      )}

      {/* Desktop: horizontal arc bracket */}
      <div className="hidden md:block relative">
        <div className="bg-slate-900/60 rounded-3xl border border-slate-800/80 p-6 pb-8 overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-b from-indigo-950/20 via-transparent to-amber-950/10 pointer-events-none" />
          <svg
            viewBox="0 0 920 220"
            className="w-full h-auto relative z-10"
            role="img"
            aria-label={`Knockout bracket path for ${team}`}
          >
            <defs>
              <linearGradient id="finalGlow" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.8" />
                <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.2" />
              </linearGradient>
            </defs>

            {positions.map((pos, i) => {
              if (i === 0) return null;
              const prev = positions[i - 1];
              const solid = !!rounds[i - 1].result;
              return (
                <SegmentPath
                  key={`seg-${i}`}
                  from={prev}
                  to={pos}
                  solid={solid}
                  delay={0.15 + i * 0.12}
                />
              );
            })}

            {rounds.map((round, i) => {
              const pos = positions[i];
              const state = nodeState(round, team, i, rounds);
              const tier = roundTier(round.stage);
              const isFinal = round.stage === "Final";
              const size = isFinal ? 58 : 46;
              const short = roundShortLabel(round.stage);

              return (
                <g
                  key={round.stage}
                  style={{ cursor: "pointer" }}
                  onMouseEnter={() => setActiveIdx(i)}
                  onMouseLeave={() => setActiveIdx((c) => (c === i ? null : c))}
                  onClick={() => setActiveIdx((c) => (c === i ? null : i))}
                >
                  <circle cx={pos.x} cy={pos.y} r={size / 2 + 8} fill="transparent" />
                  <HexNode
                    x={pos.x}
                    y={pos.y}
                    size={size}
                    state={state}
                    tierLabel={round.stage}
                    tier={tier}
                    isFinal={isFinal}
                    shortLabel={short}
                    score={round.result?.score}
                    delay={0.2 + i * 0.1}
                  />
                </g>
              );
            })}
          </svg>

          {/* Hover / selected detail strip */}
          <motion.div
            className="relative z-10 mt-3 min-h-[132px]"
            layout
          >
            {activeIdx !== null ? (
              <motion.div
                key={activeIdx}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
              >
                <RoundDetail
                  round={rounds[activeIdx]}
                  state={nodeState(rounds[activeIdx], team, activeIdx, rounds)}
                  isNextMatch={activeIdx === firstOpenIdx}
                />
              </motion.div>
            ) : (
              <p className="text-center text-xs text-slate-500 pt-6 tracking-wide">
                Hover a stage node to see match details
              </p>
            )}
          </motion.div>

          {/* Opponent labels under nodes (hidden while detail card is open) */}
          <div
            className={`grid relative z-10 mt-4 pt-2 border-t border-slate-800/60 transition-opacity duration-150 ${
              activeIdx !== null ? "opacity-0 pointer-events-none" : "opacity-100"
            }`}
            style={{ gridTemplateColumns: `repeat(${rounds.length}, minmax(0, 1fr))` }}
          >
            {rounds.map((round, i) => {
              const state = nodeState(round, team, i, rounds);
              const isFinal = round.stage === "Final";
              return (
                <div key={`lbl-${round.stage}`} className="px-1 text-center">
                  <p
                    className={`truncate text-[10px] font-medium ${
                      state === "future" ? "text-slate-500" : "text-slate-300"
                    } ${isFinal ? "font-semibold text-amber-200/90" : ""}`}
                    title={round.opponent.label}
                  >
                    {round.opponent.label}
                  </p>
                  {!round.result && state === "future" && (
                    <p className="text-[9px] text-slate-600 mt-0.5 uppercase tracking-wider">projected</p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Mobile: vertical stepper */}
      <div className="md:hidden relative pl-6">
        <div className="absolute left-[11px] top-3 bottom-3 w-px bg-slate-800" />
        <div className="space-y-5">
          {rounds.map((round, i) => {
            const state = nodeState(round, team, i, rounds);
            const tier = roundTier(round.stage);
            const isFinal = round.stage === "Final";
            const segmentSolid = i > 0 ? !!rounds[i - 1].result : false;

            return (
              <motion.div
                key={round.stage}
                initial={{ opacity: 0, x: -16 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.08 }}
                className="relative flex gap-4"
              >
                <div className="absolute -left-6 top-5 flex flex-col items-center">
                  {i > 0 && (
                    <motion.div
                      className={`w-px h-5 -mt-5 mb-1 ${segmentSolid ? "bg-slate-500" : "border-l border-dashed border-slate-600"}`}
                      initial={{ scaleY: 0 }}
                      animate={{ scaleY: 1 }}
                      transition={{ delay: i * 0.08 }}
                      style={{ originY: 0 }}
                    />
                  )}
                  <div
                    className={`relative z-10 flex items-center justify-center rounded-full border-2 shrink-0 ${
                      isFinal ? "w-12 h-12" : "w-10 h-10"
                    } ${tier.border} ${tier.bg} ${tier.glow} ${
                      state === "win"
                        ? "border-green-500/60 bg-green-950/30"
                        : state === "loss"
                          ? "border-red-500/60 bg-red-950/30"
                          : state === "current"
                            ? "border-indigo-400/70 ring-2 ring-indigo-500/20"
                            : "border-dashed border-slate-600 bg-slate-900/80"
                    }`}
                  >
                    <span className={`text-[10px] font-black tracking-wider ${tier.label}`}>
                      {roundShortLabel(round.stage)}
                    </span>
                    {isFinal && allWon && (
                      <Trophy className="absolute -top-1 -right-1 w-3.5 h-3.5 text-amber-400" />
                    )}
                  </div>
                </div>
                <div className="flex-1 min-w-0 pb-1">
                  <RoundDetail round={round} state={state} compact isNextMatch={i === firstOpenIdx} />
                </div>
              </motion.div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
