"use client";

import { motion } from 'framer-motion';
import { ChevronDown, X } from 'lucide-react';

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

interface GroupStandingsStripProps {
  group: string;
  teams: Team[];
  onTeamClick: (teamName: string) => void;
  onTeamHover: (teamName: string | null) => void;
  expandedTeams?: Record<string, boolean>;
  onExpandedChange?: (teamName: string, isExpanded: boolean) => void;
  isLive?: boolean;
}

/**
 * Phase 3.1: Ranked Strip Layout
 * Replaces the table-based group standings with a vertical ranked strip.
 * - Rank badges with color-coded position indicators (advancing/wildcard/eliminated)
 * - Smooth animated reordering with Framer Motion
 * - Clear visual hierarchy: top 2 (green), 3rd (amber), 4th (red/faded)
 */
export default function GroupStandingsStrip({
  group,
  teams,
  onTeamClick,
  onTeamHover,
  expandedTeams = {},
  onExpandedChange,
  isLive = false,
}: GroupStandingsStripProps) {
  // Get position indicator styling based on rank
  const getPositionStyles = (rank: number, eliminated: boolean) => {
    if (eliminated) {
      return {
        badge: 'bg-red-950/60 border-red-800/40 text-red-300',
        left: 'bg-red-600/20',
        status: 'Eliminated',
      };
    }
    if (rank <= 2) {
      return {
        badge: 'bg-green-950/60 border-green-800/40 text-green-300',
        left: 'bg-green-500/40',
        status: 'Advancing',
      };
    }
    if (rank === 3) {
      return {
        badge: 'bg-amber-950/60 border-amber-800/40 text-amber-300',
        left: 'bg-amber-500/30',
        status: 'Wildcard Zone',
      };
    }
    return {
      badge: 'bg-slate-800/60 border-slate-700/40 text-slate-400',
      left: '',
      status: 'At Risk',
    };
  };

  const container = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: {
        staggerChildren: 0.03,
        delayChildren: 0.1,
      },
    },
  };

  const itemVariants = {
    hidden: { opacity: 0, y: 10 },
    show: {
      opacity: 1,
      y: 0,
      transition: { duration: 0.25 },
    },
  };

  return (
    <motion.div
      key={group}
      className="bg-slate-900 rounded-2xl border border-slate-800 overflow-hidden shadow-lg shadow-slate-900/50"
    >
      {/* Group Header */}
      <div className="bg-slate-800/50 px-6 py-4 border-b border-slate-800 flex items-center justify-between">
        <h3 className="font-semibold text-slate-200 text-lg">Group {group}</h3>
        {/* Phase 3.3: Live Match Indicator */}
        {isLive && (
          <motion.div
            animate={{ opacity: [1, 0.5, 1] }}
            transition={{ duration: 1.5, repeat: Infinity }}
            className="flex items-center gap-2"
          >
            <div className="w-2 h-2 rounded-full bg-red-500" />
            <span className="text-xs uppercase tracking-widest font-bold text-red-400">LIVE</span>
          </motion.div>
        )}
      </div>

      {/* Ranked Strip Container */}
      <motion.div
        className="p-4 space-y-2"
        variants={container}
        initial="hidden"
        animate="show"
      >
        {teams.map((team, idx) => {
          const rank = idx + 1;
          const styles = getPositionStyles(rank, team.eliminated);
          const isExpanded = expandedTeams[team.name] || false;

          return (
            <motion.div
              key={team.name}
              layout
              layoutId={`${group}-${team.name}`}
              variants={itemVariants}
              className={`relative group transition-all rounded-lg border border-slate-700/50 overflow-hidden
                ${team.eliminated ? '' : 'hover:border-slate-600'}
              `}
            >
              {/* Left position indicator bar */}
              {styles.left && (
                <div className={`absolute left-0 top-0 bottom-0 w-1 ${styles.left}`} />
              )}

              {/* Compact main content */}
              <div className={`px-4 py-3 transition-colors
                ${team.eliminated ? 'bg-slate-800/30' : 'bg-slate-800/20 group-hover:bg-slate-800/40'}
              `}>
                {/* Single line: rank + team info + status + expand button */}
                <div className="flex items-center gap-3 justify-between">
                  {/* Left: rank badge + flag + name (clickable for team nav) */}
                  <button
                    onClick={() => !team.eliminated && onTeamClick(team.name)}
                    onMouseEnter={() => !team.eliminated && onTeamHover(team.name)}
                    onMouseLeave={() => onTeamHover(null)}
                    disabled={team.eliminated}
                    className={`flex items-center gap-3 min-w-0 flex-1 text-left transition-colors
                      ${team.eliminated ? '' : 'hover:opacity-80'}
                    `}
                  >
                    {/* Rank badge */}
                    <div className={`flex-shrink-0 w-10 h-10 rounded-lg border flex items-center justify-center font-bold text-sm
                      ${styles.badge}
                    `}>
                      {rank}
                    </div>

                    {/* Team info: flag + name */}
                    <div className="flex items-center gap-2 min-w-0 flex-1">
                      <span className={`text-2xl leading-none transition-all flex-shrink-0
                        ${team.eliminated ? 'grayscale opacity-50' : ''}
                      `}>
                        {team.flag}
                      </span>
                      <span 
                        title={team.name}
                        className={`font-semibold transition-colors truncate
                        ${team.eliminated ? 'text-slate-500' : 'text-slate-100 group-hover:text-blue-400'}
                      `}>
                        {team.name}
                      </span>
                    </div>
                  </button>

                  {/* Right: status badge + expand/close button */}
                  <div className="flex-shrink-0 flex items-center gap-2 ml-2">
                    <span className={`inline-flex items-center px-2 py-1 rounded-md text-[10px] uppercase tracking-wider font-semibold
                      ${team.eliminated ? 'text-red-300 bg-red-950/40' : ''}
                      ${!team.eliminated && rank <= 2 ? 'text-green-300 bg-green-950/40' : ''}
                      ${!team.eliminated && rank === 3 ? 'text-amber-300 bg-amber-950/40' : ''}
                      ${!team.eliminated && rank >= 4 ? 'text-slate-400 bg-slate-800/40' : ''}
                    `}>
                      {styles.status}
                    </span>
                    
                    {/* Expand/Collapse button */}
                    {!team.eliminated && (
                      <button
                        onClick={() => onExpandedChange?.(team.name, !isExpanded)}
                        className="p-1 text-slate-600 hover:text-slate-400 transition-colors"
                        title={isExpanded ? 'Hide stats' : 'Show stats'}
                      >
                        <ChevronDown className={`w-4 h-4 transition-transform
                          ${isExpanded ? 'rotate-180' : ''}
                        `} />
                      </button>
                    )}
                    {team.eliminated && (
                      <X className="w-4 h-4 text-red-600" />
                    )}
                  </div>
                </div>

                {/* Clickable stats reveal */}
                <motion.div
                  initial={{ opacity: 0, height: 0, marginTop: 0 }}
                  animate={
                    isExpanded
                      ? { opacity: 1, height: 'auto', marginTop: 8 }
                      : { opacity: 0, height: 0, marginTop: 0 }
                  }
                  transition={{ duration: 0.2 }}
                  className="overflow-hidden"
                >
                  <div className="flex justify-end gap-6 pt-2 border-t border-slate-700/30">
                    <div className="text-right">
                      <div className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-1">Pts</div>
                      <motion.div
                        initial={{ scale: 0.8, opacity: 0 }}
                        animate={isExpanded ? { scale: 1, opacity: 1 } : { scale: 0.8, opacity: 0 }}
                        transition={{ delay: 0.05 }}
                        className={`text-base font-bold ${team.eliminated ? 'text-slate-600' : 'text-slate-200'}`}
                      >
                        {team.points}
                      </motion.div>
                    </div>

                    <div className="text-right">
                      <div className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-1">GD</div>
                      <motion.div
                        initial={{ scale: 0.8, opacity: 0 }}
                        animate={isExpanded ? { scale: 1, opacity: 1 } : { scale: 0.8, opacity: 0 }}
                        transition={{ delay: 0.08 }}
                        className={`text-base font-bold font-mono ${
                          team.eliminated ? 'text-slate-600' : 'text-slate-200'
                        } ${team.goal_difference > 0 ? 'text-green-400' : team.goal_difference < 0 ? 'text-red-400' : ''}`}
                      >
                        {team.goal_difference > 0 ? '+' : ''}{team.goal_difference}
                      </motion.div>
                    </div>
                  </div>
                </motion.div>
              </div>

              {/* Elimination overlay for eliminated teams */}
              {team.eliminated && (
                <div className="absolute inset-0 pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity duration-200">
                  <div className="absolute inset-0 bg-red-950/5 backdrop-blur-[0.5px]" />
                </div>
              )}
            </motion.div>
          );
        })}
      </motion.div>
    </motion.div>
  );
}
