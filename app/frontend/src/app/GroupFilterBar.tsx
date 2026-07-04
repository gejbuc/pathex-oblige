"use client";

import { motion } from 'framer-motion';
import { Search, X } from 'lucide-react';

type FilterMode = 'all' | 'advancing' | 'at-risk';

interface GroupFilterBarProps {
  filterMode: FilterMode;
  searchQuery: string;
  onFilterChange: (mode: FilterMode) => void;
  onSearchChange: (query: string) => void;
}

/**
 * Phase 3.2: Group Filter/Search Bar
 * Allows filtering by status and instant search by team name
 */
export default function GroupFilterBar({
  filterMode,
  searchQuery,
  onFilterChange,
  onSearchChange,
}: GroupFilterBarProps) {
  const filters: { label: string; value: FilterMode; description: string }[] = [
    { label: 'Show All', value: 'all', description: 'All groups and teams' },
    { label: 'Advancing', value: 'advancing', description: 'Top 2 per group' },
    { label: 'At Risk', value: 'at-risk', description: '3rd & 4th place' },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="mb-8 space-y-4"
    >
      {/* Filter buttons */}
      <div className="flex flex-wrap gap-3 items-center">
        {filters.map((f) => (
          <motion.button
            key={f.value}
            onClick={() => onFilterChange(f.value)}
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            className={`px-4 py-2 rounded-lg font-medium text-sm transition-all border
              ${
                filterMode === f.value
                  ? 'bg-blue-600 border-blue-500 text-white shadow-lg shadow-blue-500/30'
                  : 'bg-slate-800 border-slate-700 text-slate-300 hover:border-slate-600'
              }
            `}
            title={f.description}
          >
            {f.label}
          </motion.button>
        ))}
      </div>

      {/* Search input */}
      <div className="relative max-w-xs">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
        <input
          type="text"
          placeholder="Search team name..."
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          className="w-full pl-9 pr-9 py-2 bg-slate-800 border border-slate-700 rounded-lg text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-slate-600 focus:ring-2 focus:ring-blue-500/20 transition-all"
        />
        {searchQuery && (
          <button
            onClick={() => onSearchChange('')}
            className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Active filters summary */}
      {(filterMode !== 'all' || searchQuery) && (
        <motion.div
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: 'auto' }}
          exit={{ opacity: 0, height: 0 }}
          className="flex items-center gap-2 text-xs text-slate-400"
        >
          <span>Active filters:</span>
          {filterMode !== 'all' && (
            <span className="px-2 py-1 rounded bg-slate-800 border border-slate-700">
              {filterMode === 'advancing' ? 'Top 2 Teams' : '3rd & 4th Place'}
            </span>
          )}
          {searchQuery && (
            <span className="px-2 py-1 rounded bg-slate-800 border border-slate-700">
              "{searchQuery}"
            </span>
          )}
        </motion.div>
      )}
    </motion.div>
  );
}
