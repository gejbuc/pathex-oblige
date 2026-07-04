"use client";

import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ArrowLeft, RefreshCw, Trophy, AlertTriangle, Calendar, MapPin } from 'lucide-react';
import { nationalColors, roundTier, roundShortLabel } from './utils';
import BracketPathView from './BracketPathView';

interface Team {
  name: string;
  flag: string;
  seed: string;
  played: number;
  points: number;
  goal_difference: number;
  goals_for: number;
  goals_against: number;
  eliminated: boolean;
}

interface Group {
  group: string;
  teams: Team[];
}

interface PathRound {
  stage: string;
  match_id: number;
  city: string;
  venue: string;
  date: string;
  region: string;
  opponent: {
    type: string;
    options: string[];
    default: string;
    label: string;
  };
  result?: {
    score: string;
    winner: string;
  };
}

interface PathData {
  team: string;
  seed: string;
  flag: string;
  group: string;
  current_position: number;
  current_standing: string;
  is_alive: boolean;
  eliminated?: boolean;
  eliminated_in_round?: string;
  eliminated_by?: string;
  elimination_score?: string;
  rounds: PathRound[];
  error?: string;
}

export default function Home() {
  const [groups, setGroups] = useState<Group[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedTeam, setSelectedTeam] = useState<string | null>(null);
  const [pathData, setPathData] = useState<PathData | null>(null);
  const [pathLoading, setPathLoading] = useState(false);
  // Hover mini-preview state (1.3)
  const [hoveredTeam, setHoveredTeam] = useState<string | null>(null);
  const [hoverPath, setHoverPath] = useState<PathData | null>(null);
  const [hoverLoading, setHoverLoading] = useState(false);
  // Simple prefetch cache: team name -> PathData
  const [pathCache, setPathCache] = useState<Record<string, PathData>>({});

  useEffect(() => {
    fetchTeams();
  }, []);

  const fetchTeams = async (triggerRefresh = false) => {
    setLoading(true);
    try {
      if (triggerRefresh) {
        await fetch('/api/refresh');
      }
      const res = await fetch('/api/teams');
      const data = await res.json();
      setGroups(data.groups || []);
    } catch (e) {
      console.error(e);
    }
    setLoading(false);
  };

  const fetchPath = async (team: string) => {
    setSelectedTeam(team);
    // Use cache for instant render (1.3)
    const cached = pathCache[team];
    if (cached) {
      setPathData(cached);
      setPathLoading(false);
      return;
    }
    setPathLoading(true);
    try {
      const res = await fetch(`/api/path?team=${encodeURIComponent(team)}`);
      const data = await res.json();
      setPathData(data);
      setPathCache((prev) => ({ ...prev, [team]: data }));
    } catch (e) {
      console.error(e);
    }
    setPathLoading(false);
  };

  // Prefetch path data on hover for the mini-preview (1.3)
  const prefetchPath = async (team: string) => {
    setHoveredTeam(team);
    if (pathCache[team]) {
      setHoverPath(pathCache[team]);
      setHoverLoading(false);
      return;
    }
    setHoverLoading(true);
    try {
      const res = await fetch(`/api/path?team=${encodeURIComponent(team)}`);
      const data = await res.json();
      setPathCache((prev) => ({ ...prev, [team]: data }));
      // Only update hover state if user is still hovering this team
      setHoverPath((curr) => (curr && curr.team === team ? data : data));
    } catch (e) {
      console.error(e);
    }
    setHoverLoading(false);
  };

  const clearHover = () => {
    setHoveredTeam(null);
    setHoverPath(null);
    setHoverLoading(false);
  };

  const heroColors = pathData ? nationalColors(pathData.team) : null;
  const eliminationLabel = pathData?.eliminated
    ? `ELIMINATED IN ${pathData.eliminated_in_round?.toUpperCase() || 'THE KNOCKOUTS'} · Lost to ${pathData.eliminated_by || 'opponent'} ${pathData.elimination_score || ''}`.trim()
    : '';

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 font-sans selection:bg-blue-500/30">
      <header className="backdrop-blur-md bg-slate-950/80 border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Trophy className="w-6 h-6 text-blue-500" />
            <h1 className="text-xl font-bold bg-gradient-to-r from-blue-400 to-indigo-500 bg-clip-text text-transparent">
              FIFA 2026 Path Explorer
            </h1>
          </div>
          {selectedTeam && (
            <button
              onClick={() => {
                setSelectedTeam(null);
                setPathData(null);
              }}
              className="flex items-center gap-2 text-sm font-medium text-slate-300 hover:text-white transition-colors px-3 py-1.5 rounded-md hover:bg-slate-800"
            >
              <ArrowLeft className="w-4 h-4" />
              Back to Teams
            </button>
          )}
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-8">
        <AnimatePresence mode="wait">
          {!selectedTeam ? (
            <motion.div
              key="teams"
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -20 }}
              transition={{ duration: 0.3 }}
            >
              <div className="flex items-center justify-between mb-8">
                <h2 className="text-3xl font-light tracking-tight text-slate-200">
                  Select a Team
                </h2>
                <button
                  onClick={() => fetchTeams(true)}
                  className="p-2 rounded-full hover:bg-slate-800 transition-colors text-slate-400 hover:text-white"
                  title="Refresh Standings"
                >
                  <RefreshCw className={`w-5 h-5 ${loading ? 'animate-spin' : ''}`} />
                </button>
              </div>

              {loading ? (
                <div className="flex items-center justify-center h-64">
                  <div className="animate-pulse flex flex-col items-center gap-4">
                    <div className="w-12 h-12 rounded-full border-4 border-blue-500 border-t-transparent animate-spin" />
                    <p className="text-slate-400">Loading live standings...</p>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                  {groups.map((g) => (
                    <div
                      key={g.group}
                      className="bg-slate-900 rounded-2xl border border-slate-800 overflow-hidden shadow-lg shadow-slate-900/50"
                    >
                      <div className="bg-slate-800/50 px-5 py-3 border-b border-slate-800">
                        <h3 className="font-semibold text-slate-200">Group {g.group}</h3>
                      </div>
                      <div className="p-3">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="text-slate-500 text-xs text-left">
                              <th className="px-2 py-2 font-medium">Team</th>
                              <th className="px-2 py-2 font-medium text-center">PL</th>
                              <th className="px-2 py-2 font-medium text-center">GD</th>
                              <th className="px-2 py-2 font-medium text-center">PTS</th>
                            </tr>
                          </thead>
                          <tbody>
                            {g.teams.map((t, idx) => (
                              <tr
                                key={t.name}
                                onClick={() => !t.eliminated && fetchPath(t.name)}
                                onMouseEnter={() => !t.eliminated && prefetchPath(t.name)}
                                onMouseLeave={clearHover}
                                className={`group cursor-pointer border-t border-slate-800/50 transition-colors relative
                                  ${t.eliminated ? 'cursor-not-allowed' : 'hover:bg-slate-800/80'}
                                `}
                              >
                                <td className="px-2 py-3 flex items-center gap-3 relative">
                                  <span className="text-slate-500 w-4 font-mono text-xs">{idx + 1}</span>
                                  <span className={`text-xl shadow-sm transition-all ${t.eliminated ? 'grayscale opacity-50' : ''}`}>{t.flag}</span>
                                  <span className={`font-medium ${t.eliminated ? 'text-slate-500' : 'text-slate-200 group-hover:text-blue-400 transition-colors'}`}>
                                    {t.name}
                                  </span>
                                  {/* Red diagonal slash overlay for eliminated teams (1.2) */}
                                  {t.eliminated && (
                                    <span
                                      aria-hidden
                                      className="pointer-events-none absolute inset-0 flex items-center"
                                    >
                                      <span className="block w-full h-px bg-red-500/50 rotate-[-18deg] origin-center" />
                                    </span>
                                  )}
                                </td>
                                <td className={`px-2 py-3 text-center text-slate-400 ${t.eliminated ? 'text-slate-600' : ''}`}>{t.played}</td>
                                <td className={`px-2 py-3 text-center text-slate-400 ${t.eliminated ? 'text-slate-600' : ''}`}>{t.goal_difference > 0 ? `+${t.goal_difference}` : t.goal_difference}</td>
                                <td className={`px-2 py-3 text-center font-bold ${t.eliminated ? 'text-slate-600' : 'text-slate-200'}`}>{t.points}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </motion.div>
          ) : (
            <motion.div
              key="path"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 1.05 }}
              transition={{ duration: 0.3 }}
              className="max-w-6xl mx-auto"
            >
              {pathLoading ? (
                <div className="flex items-center justify-center h-64">
                  <div className="animate-pulse flex flex-col items-center gap-4">
                    <div className="w-12 h-12 rounded-full border-4 border-indigo-500 border-t-transparent animate-spin" />
                    <p className="text-slate-400">Projecting knockout paths...</p>
                  </div>
                </div>
              ) : pathData ? (
                <div className="space-y-8">
                  {/* Header (1.4 typography hierarchy) */}
                  <div className="relative overflow-hidden rounded-3xl border border-slate-800 shadow-2xl shadow-slate-950/50">
                    <div
                      className="absolute inset-0"
                      style={{
                        background: heroColors
                          ? `linear-gradient(135deg, ${heroColors.primary}, ${heroColors.secondary})`
                          : 'linear-gradient(135deg, #0f172a, #020617)',
                      }}
                    />
                    <div className="absolute inset-0 bg-slate-950/25 backdrop-blur-sm" />
                    <div className="absolute top-0 right-0 p-8 opacity-10 pointer-events-none">
                      <Trophy className="w-64 h-64" />
                    </div>

                    <div className="relative z-10 px-6 py-10 md:px-10 md:py-12">
                      <div className="flex flex-col gap-8 lg:flex-row lg:items-end lg:justify-between">
                        <div className="flex items-start gap-6">
                          <div className={`text-[5.5rem] md:text-[7rem] leading-none drop-shadow-[0_12px_45px_rgba(0,0,0,0.45)] transition-all ${pathData.eliminated ? 'grayscale opacity-70' : ''}`}>
                            {pathData.flag}
                          </div>
                          <div className="min-w-0">
                            <p className="text-sm uppercase tracking-[0.35em] text-slate-100/75 mb-3">
                              Team Hero
                            </p>
                            <h2 className="text-5xl md:text-6xl font-extrabold text-white leading-tight tracking-tight">
                              {pathData.team}
                            </h2>
                            <p className="mt-4 max-w-2xl text-sm md:text-base text-slate-100/90 leading-relaxed">
                              {pathData.current_standing}
                            </p>
                          </div>
                        </div>

                        <div className="flex flex-col items-start gap-3 sm:items-end">
                          <span className="inline-flex items-center rounded-full bg-white/15 border border-white/20 px-4 py-2 text-sm text-white/90 backdrop-blur-sm">
                            {pathData.seed}
                          </span>
                          <span className="inline-flex items-center rounded-full bg-slate-950/75 border border-white/10 px-4 py-2 text-sm font-semibold text-slate-100">
                            {pathData.current_standing}
                          </span>
                        </div>
                      </div>

                      {pathData.eliminated && (
                        <div className="mt-8 rounded-3xl border border-red-500/30 bg-red-950/80 p-5 text-sm text-red-100 ring-1 ring-red-500/20">
                          <div className="font-semibold uppercase tracking-[0.18em] text-red-200 mb-1">Eliminated</div>
                          <p className="text-base leading-7">
                            Lost in <span className="font-semibold text-white">{pathData.eliminated_in_round || 'the Round of 32'}</span> to <span className="font-semibold text-white">{pathData.eliminated_by || 'their opponent'}</span>
                            {pathData.elimination_score ? ` ${pathData.elimination_score}` : ''}.
                          </p>
                        </div>
                      )}
                    </div>

                    {pathData.eliminated && (
                      <div className="absolute inset-0 bg-red-950/20 pointer-events-none" />
                    )}
                  </div>

                  {/* Knockout Path — horizontal bracket timeline */}
                  {!pathData.error && pathData.rounds && (
                    <BracketPathView team={pathData.team} rounds={pathData.rounds} />
                  )}
                </div>
              ) : null}
            </motion.div>
          )}
        </AnimatePresence>
      </main>

      {/* Hover mini-preview popover (1.3) */}
      <AnimatePresence>
        {hoveredTeam && !selectedTeam && (
          <motion.div
            key="hover-preview"
            initial={{ opacity: 0, y: 6, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 6, scale: 0.96 }}
            transition={{ duration: 0.15 }}
            className="fixed bottom-6 right-6 z-50 w-80 max-w-[90vw] pointer-events-none"
          >
            <div className="bg-slate-900/95 backdrop-blur-md border border-slate-700 rounded-2xl p-4 shadow-2xl shadow-slate-950/60">
              <div className="flex items-center gap-3 mb-3">
                <span className="text-2xl">
                  {hoverPath?.flag || groups.flatMap(g => g.teams).find(t => t.name === hoveredTeam)?.flag}
                </span>
                <div className="min-w-0">
                  <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500 font-semibold">Next Match</p>
                  <p className="text-sm font-semibold text-slate-100 truncate">{hoveredTeam}</p>
                </div>
              </div>

              {hoverLoading && !hoverPath ? (
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <div className="w-3 h-3 rounded-full border-2 border-indigo-500 border-t-transparent animate-spin" />
                  Loading knockout path…
                </div>
              ) : hoverPath && hoverPath.rounds && hoverPath.rounds.length > 0 ? (
                (() => {
                  // Show the next UNRESOLVED round. If all resolved (champion),
                  // show the final. If team was eliminated, show the first
                  // round with a loss or, failing that, the first round.
                  const rounds = hoverPath.rounds;
                  const teamName = hoverPath.team;
                  const nextUnresolved = rounds.find((r) => !r.result);
                  const lossRound = rounds.find((r) => r.result && r.result.winner !== teamName);
                  const upcoming = nextUnresolved || lossRound || rounds[rounds.length - 1] || rounds[0];
                  const tier = roundTier(upcoming.stage);
                  const isEliminated = !!hoverPath.eliminated && !nextUnresolved;
                  const headerLabel = isEliminated
                    ? 'Eliminated In'
                    : nextUnresolved
                      ? 'Next Match'
                      : 'Tournament Won';
                  return (
                    <div className="space-y-2">
                      <div className={`flex items-center justify-between rounded-lg px-3 py-2 ${tier.bg} ${tier.border} border`}>
                        <span className={`text-[10px] uppercase tracking-[0.18em] font-bold ${tier.label}`}>
                          {roundShortLabel(upcoming.stage)}
                        </span>
                        <span className="text-sm font-semibold text-slate-100 truncate ml-2">
                          vs {upcoming.opponent.label}
                        </span>
                      </div>
                      <div className="flex items-center gap-3 text-xs text-slate-400">
                        <span className="inline-flex items-center gap-1.5">
                          <Calendar className="w-3 h-3" />
                          {upcoming.date}
                        </span>
                        <span className="inline-flex items-center gap-1.5">
                          <MapPin className="w-3 h-3" />
                          {upcoming.city}
                        </span>
                      </div>
                      <p className="text-[10px] text-slate-500 pt-1">
                        {headerLabel} — click to view path
                      </p>
                    </div>
                  );
                })()
              ) : (
                <p className="text-xs text-slate-500">No knockout path available.</p>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
