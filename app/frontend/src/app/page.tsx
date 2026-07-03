"use client";

import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ArrowLeft, RefreshCw, Trophy, AlertTriangle } from 'lucide-react';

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
    setPathLoading(true);
    try {
      const res = await fetch(`/api/path?team=${encodeURIComponent(team)}`);
      const data = await res.json();
      setPathData(data);
    } catch (e) {
      console.error(e);
    }
    setPathLoading(false);
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 font-sans selection:bg-blue-500/30">
      <header className="sticky top-0 z-10 backdrop-blur-md bg-slate-950/80 border-b border-slate-800">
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
                                className={`group cursor-pointer border-t border-slate-800/50 transition-colors
                                  ${t.eliminated ? 'opacity-50 grayscale cursor-not-allowed' : 'hover:bg-slate-800/80'}
                                `}
                              >
                                <td className="px-2 py-3 flex items-center gap-3">
                                  <span className="text-slate-500 w-4 font-mono text-xs">{idx + 1}</span>
                                  <span className="text-xl shadow-sm">{t.flag}</span>
                                  <span className={`font-medium ${t.eliminated ? 'line-through text-slate-500' : 'text-slate-200 group-hover:text-blue-400 transition-colors'}`}>
                                    {t.name}
                                  </span>
                                </td>
                                <td className="px-2 py-3 text-center text-slate-400">{t.played}</td>
                                <td className="px-2 py-3 text-center text-slate-400">{t.goal_difference > 0 ? `+${t.goal_difference}` : t.goal_difference}</td>
                                <td className="px-2 py-3 text-center font-bold text-slate-200">{t.points}</td>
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
              className="max-w-4xl mx-auto"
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
                  {/* Header */}
                  <div className="bg-slate-900 rounded-3xl p-8 border border-slate-800 shadow-xl relative overflow-hidden">
                    <div className="absolute top-0 right-0 p-8 opacity-10">
                      <Trophy className="w-64 h-64" />
                    </div>
                    
                    <div className="relative z-10 flex items-center gap-6">
                      <div className="text-8xl drop-shadow-lg">{pathData.flag}</div>
                      <div>
                        <h2 className="text-5xl font-bold text-white mb-2 tracking-tight">
                          {pathData.team}
                        </h2>
                        {pathData.error ? (
                          <div className="inline-flex items-center gap-2 bg-red-950/50 text-red-400 px-4 py-2 rounded-full text-sm font-medium border border-red-900/50">
                            <AlertTriangle className="w-4 h-4" />
                            {pathData.error}
                          </div>
                        ) : (
                          <p className="text-slate-400 text-lg flex items-center gap-2">
                            <span className="bg-slate-800 text-slate-300 px-2 py-0.5 rounded text-sm font-mono border border-slate-700">
                              {pathData.seed}
                            </span>
                            {pathData.current_standing}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Knockout Path */}
                  {!pathData.error && pathData.rounds && (
                    <div className="space-y-6">
                      <h3 className="text-2xl font-light tracking-tight text-slate-300 mb-6">
                        Projected Path to the Final
                      </h3>
                      
                      <div className="relative">
                        <div className="absolute top-8 bottom-8 left-8 w-px bg-slate-800 hidden md:block" />
                        
                        <div className="space-y-6">
                          {pathData.rounds.map((round, idx) => (
                            <motion.div
                              key={round.stage}
                              initial={{ opacity: 0, x: -20 }}
                              animate={{ opacity: 1, x: 0 }}
                              transition={{ delay: idx * 0.1 }}
                              className="relative flex flex-col md:flex-row gap-6 md:gap-8 items-start md:items-center"
                            >
                              {/* Stage Indicator */}
                              <div className="hidden md:flex z-10 w-16 h-16 rounded-full bg-slate-900 border-2 border-slate-800 items-center justify-center shadow-lg shrink-0">
                                <span className="font-bold text-slate-400 text-sm">
                                  {round.stage === 'Round of 32' ? 'R32' :
                                   round.stage === 'Round of 16' ? 'R16' :
                                   round.stage === 'Quarter-final' ? 'QF' :
                                   round.stage === 'Semi-final' ? 'SF' :
                                   round.stage === 'Final' ? 'FIN' : '3RD'}
                                </span>
                              </div>

                              {/* Card */}
                              <div className={`flex-1 w-full bg-slate-900 rounded-2xl border ${round.result ? (round.result.winner === pathData.team ? 'border-green-500/30' : 'border-red-500/30') : 'border-slate-800'} p-6 shadow-lg hover:border-slate-700 transition-colors`}>
                                <div className="flex flex-col md:flex-row justify-between gap-4">
                                  
                                  <div className="space-y-2">
                                    <div className="md:hidden inline-block px-2 py-1 bg-slate-800 rounded text-xs font-bold text-slate-400 mb-2">
                                      {round.stage}
                                    </div>
                                    <h4 className="text-slate-400 text-sm font-medium">Opponent</h4>
                                    <div className="text-2xl font-semibold text-white">
                                      {round.opponent.label}
                                    </div>
                              {/* The count annotation is now part of the label for W-slots */}
                                  </div>

                                  <div className="space-y-2 md:text-right">
                                    <h4 className="text-slate-400 text-sm font-medium">Details</h4>
                                    <p className="text-slate-300">{round.date}</p>
                                    <p className="text-slate-500 text-sm">{round.city} • {round.venue}</p>
                                    
                                    {round.result && (
                                      <div className={`mt-3 inline-block px-3 py-1 rounded-full text-sm font-bold ${round.result.winner === pathData.team ? 'bg-green-500/10 text-green-400 border border-green-500/20' : 'bg-red-500/10 text-red-400 border border-red-500/20'}`}>
                                        {round.result.score} {round.result.winner === pathData.team ? 'W' : 'L'}
                                      </div>
                                    )}
                                  </div>

                                </div>
                              </div>
                            </motion.div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              ) : null}
            </motion.div>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}
