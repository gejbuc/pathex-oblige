import express from 'express';
import cors from 'cors';
import * as path from 'path';
import { getFlag } from './flags';
import { FIFA2026BracketEngine, DataLoadError } from './engine';
import { getOrBootstrap, listSnapshots, diffSnapshots } from './db';
import { fetchAndStore } from './fetcher';
import { buildPathData, REFRESH_TTL_SECONDS } from './pathBuilder';

const app = express();
app.use(cors());

let _engine: FIFA2026BracketEngine | null = null;

function getEngine(): FIFA2026BracketEngine {
  if (!_engine) {
    const state = getOrBootstrap();
    _engine = new FIFA2026BracketEngine(state);
  }
  return _engine;
}

function resetEngine() {
  _engine = null;
}

let refreshTimer: NodeJS.Timeout | null = null;
async function backgroundRefreshLoop() {
  const engine = getEngine();
  if (engine.state.ageSeconds() >= REFRESH_TTL_SECONDS) {
    try {
      const [state, r32Overrides] = await fetchAndStore();
      engine.state = state;
      engine._rebuildLookups();
      engine.r32Overrides = r32Overrides;
      console.log(`Background refresh: snapshot ${state.snapshotId} written.`);
    } catch (e: any) {
      console.warn(`Background refresh failed, keeping cached state: ${e.message}`);
    }
  }
}

app.use((err: any, req: express.Request, res: express.Response, next: express.NextFunction) => {
  if (err instanceof DataLoadError) {
    resetEngine();
    return res.status(503).json({ error: err.message, type: "data_unavailable" });
  }
  next(err);
});

app.get('/api/path', async (req, res) => {
  const team = req.query.team as string;
  let collapse_wildcards = req.query.collapse_wildcards !== 'false';
  const view = (req.query.view as string) || "top";
  const refresh = (req.query.refresh as string) || "manual";

  if (!team) {
    return res.status(400).json({ error: "Missing team" });
  }

  if (view !== "top" && view !== "full") {
    return res.status(400).json({ error: `Invalid view '${view}'. Use 'top' or 'full'.` });
  }

  const engine = getEngine();
  if (refresh === "auto") {
    if (engine.state.ageSeconds() > REFRESH_TTL_SECONDS) {
      try {
        const [state, r32Overrides] = await fetchAndStore();
        engine.state = state;
        engine._rebuildLookups();
        engine.r32Overrides = r32Overrides;
      } catch (e: any) {
        console.warn(`Auto-refresh failed: ${e.message}`);
      }
    }
  }

  res.json(buildPathData(team, engine, collapse_wildcards, view));
});

app.get('/api/teams', (req, res) => {
  const engine = getEngine();
  const st = engine.state;
  const groups: any[] = [];

  for (const [grp, teams] of Object.entries(engine.groupStandings)) {
    const detail: any[] = [];
    let i = 0;
    for (const t of teams) {
      const s = st.standingFor(t);
      const info: any = { name: t, flag: getFlag(t), seed: `${i + 1}${grp}` };
      if (s && s.played > 0) {
        info.played = s.played;
        info.points = s.points;
        info.goal_difference = s.goalDifference;
        info.goals_for = s.goalsFor;
        info.goals_against = s.goalsAgainst;
      }
      info.eliminated = !engine.isTeamAlive(t, st);
      detail.push(info);
      i++;
    }
    groups.push({ group: grp, teams: detail });
  }
  res.json({
    groups,
    data_age_seconds: st.ageSeconds(),
    data_age_display: st.ageDisplay(),
    data_source: st.source,
    snapshot_id: st.snapshotId
  });
});

app.get('/api/rankings', (req, res) => {
  res.json(getEngine().teamRank);
});

app.get('/api/refresh', async (req, res) => {
  try {
    const [state, r32Overrides] = await fetchAndStore();
    const engine = getEngine();
    engine.state = state;
    engine._rebuildLookups();
    engine.r32Overrides = r32Overrides;
    res.json({
      ok: true,
      snapshot_id: state.snapshotId,
      source: state.source,
      data_age_display: state.ageDisplay(),
      groups_loaded: Object.keys(state.groups).length,
      results_loaded: Object.keys(state.results).length,
      r32_overrides: Object.keys(r32Overrides).length
    });
  } catch (e: any) {
    res.status(503).json({
      error: e.message,
      type: "fetch_failed",
      message: "Live fetch failed. Last known state still available via /api/teams."
    });
  }
});

app.get('/api/history', (req, res) => {
  const limit = parseInt(req.query.limit as string) || 20;
  const snapshots = listSnapshots(limit);
  res.json({ snapshots, count: snapshots.length });
});

app.get('/api/diff', (req, res) => {
  const oldId = parseInt(req.query.old as string);
  const newId = parseInt(req.query.new as string);
  if (isNaN(oldId) || isNaN(newId)) {
    return res.status(400).json({ error: "old and new snapshot ids required" });
  }
  try {
    res.json(diffSnapshots(oldId, newId));
  } catch (e: any) {
    res.status(400).json({ error: `Could not diff ${oldId}↔${newId}: ${e.message}` });
  }
});

app.get('/api/staleness', (req, res) => {
  const engine = getEngine();
  const st = engine.state;
  res.json({
    snapshot_id: st.snapshotId,
    source: st.source,
    fetched_at: st.fetchedAt.toISOString(),
    age_seconds: st.ageSeconds(),
    age_display: st.ageDisplay(),
    is_live: st.isLive,
    results_count: Object.keys(st.results).length,
    wildcard_combos_remaining: engine.wildcardCombosRemaining(st),
    refresh_ttl_seconds: REFRESH_TTL_SECONDS,
    refresh_cadence: `background every ${REFRESH_TTL_SECONDS}s; manual via /api/refresh`
  });
});

app.use(express.static(path.join(__dirname, '../../../../static')));

const PORT = process.env.PORT || 8000;
app.listen(PORT, () => {
  console.log(`Server running on port ${PORT}`);
  refreshTimer = setInterval(backgroundRefreshLoop, REFRESH_TTL_SECONDS * 1000);
});

export { app };
