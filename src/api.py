"""
api.py — FastAPI backend for the 2026 World Cup Path Explorer.

Route handlers only. Path assembly lives in path_builder.py.

Run:
    uvicorn src.api:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

sys.path.insert(0, str(Path(__file__).parent))

from db import _DEFAULT_DB_PATH as _DB_PATH
from engine import FIFA2026BracketEngine, _DataLoadError
from fetcher import FetchError, fetch_and_store
from flags import get_flag as _flag
from path_builder import REFRESH_TTL_SECONDS, build_path_data

_logger = logging.getLogger(__name__)

_ROOT = Path(__file__).parent.parent
_STATIC = _ROOT / "static"
_STATIC.mkdir(exist_ok=True)


# ── Background refresh task ───────────────────────────────────────────────────

async def _background_refresh_loop() -> None:
    """Poll every REFRESH_TTL_SECONDS; hot-swap the engine state when stale."""
    while True:
        await asyncio.sleep(REFRESH_TTL_SECONDS)
        engine = get_engine()
        if engine.state.age_seconds() < REFRESH_TTL_SECONDS:
            # Already fresh (e.g. a manual /api/refresh just ran).
            continue
        try:
            state, r32_overrides = fetch_and_store()
            engine.state = state
            engine._rebuild_lookups()
            engine.refresh_r32_overrides(r32_overrides)
            _logger.info(
                "Background refresh: snapshot %d written (%d results).",
                state.snapshot_id,
                len(state.results),
            )
        except FetchError as exc:
            _logger.warning("Background refresh failed, keeping cached state: %s", exc)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    task = asyncio.create_task(_background_refresh_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="2026 World Cup Path Explorer", version="2.0.0", lifespan=_lifespan)


@app.exception_handler(_DataLoadError)
async def _data_load_error_handler(request, exc: _DataLoadError):
    reset_engine()
    return JSONResponse(
        status_code=503,
        content={"error": str(exc), "type": "data_unavailable"},
    )


# ── Engine singleton ──────────────────────────────────────────────────────────

_engine: Optional[FIFA2026BracketEngine] = None


def get_engine() -> FIFA2026BracketEngine:
    global _engine
    if _engine is None:
        _engine = FIFA2026BracketEngine()
    return _engine


def reset_engine() -> None:
    global _engine
    _engine = None


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/api/path")
def api_path(
    team: str = Query(...),
    wildcards: str = Query("3A,3B,3C,3D,3E,3F,3G,3H"),
    collapse_wildcards: bool = Query(True),
    view: str = Query("top"),
    refresh: str = Query("manual", description="'manual' (default) or 'auto' to re-fetch when stale"),
) -> JSONResponse:
    if view not in ("top", "full"):
        return JSONResponse(status_code=400,
                            content={"error": f"Invalid view '{view}'. Use 'top' or 'full'."})
    wc = [w.strip() for w in wildcards.split(",") if w.strip()]
    for d in ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]:
        if d not in wc and len(wc) < 8:
            wc.append(d)

    # Auto-refresh: re-fetch when data is older than REFRESH_TTL_SECONDS.
    if refresh == "auto":
        from path_builder import REFRESH_TTL_SECONDS
        engine = get_engine()
        if engine.state.age_seconds() > REFRESH_TTL_SECONDS:
            try:
                state, r32_overrides = fetch_and_store()
                engine.state = state
                engine._rebuild_lookups()
                engine.refresh_r32_overrides(r32_overrides)
            except FetchError as exc:
                # Log but don't fail — serve the cached state.
                import logging as _logging
                _logging.getLogger(__name__).warning(
                    "Auto-refresh failed, serving cached state: %s", exc
                )

    return JSONResponse(build_path_data(team, wc, get_engine(),
                                        collapse_wildcards=collapse_wildcards, view=view))

@app.get("/api/teams")
def api_teams() -> JSONResponse:
    engine = get_engine()
    st = engine.state
    groups = []
    for grp, teams in engine.group_standings.items():
        detail = []
        for i, t in enumerate(teams):
            s = st.standing_for(t)
            info: dict = {"name": t, "flag": _flag(t), "seed": f"{i + 1}{grp}"}
            if s and s.played > 0:
                info.update({"played": s.played, "points": s.points,
                              "goal_difference": s.goal_difference,
                              "goals_for": s.goals_for, "goals_against": s.goals_against})
            info["eliminated"] = not engine.is_team_alive(t, st)
            detail.append(info)
        groups.append({"group": grp, "teams": detail})
    return JSONResponse({
        "groups": groups,
        "data_age_seconds": st.age_seconds(), "data_age_display": st.age_display(),
        "data_source": st.source, "snapshot_id": st.snapshot_id,
    })


@app.get("/api/rankings")
def api_rankings() -> JSONResponse:
    return JSONResponse(get_engine().team_rank)


@app.get("/api/refresh")
def api_refresh() -> JSONResponse:
    """Fetch live ESPN data, write a new snapshot, hot-swap the engine state."""
    try:
        state, r32_overrides = fetch_and_store()
    except FetchError as exc:
        return JSONResponse(status_code=503, content={
            "error": str(exc), "type": "fetch_failed",
            "message": "Live fetch failed. Last known state still available via /api/teams.",
        })
    engine = get_engine()
    engine.state = state
    engine._rebuild_lookups()
    engine.refresh_r32_overrides(r32_overrides)
    return JSONResponse({
        "ok": True, "snapshot_id": state.snapshot_id, "source": state.source,
        "data_age_display": state.age_display(),
        "groups_loaded": len(state.groups), "results_loaded": len(state.results),
        "r32_overrides": len(r32_overrides),
    })


@app.get("/api/history")
def api_history(limit: int = Query(20, ge=1, le=100)) -> JSONResponse:
    from db import list_snapshots
    snapshots = list_snapshots(limit=limit, db_path=_DB_PATH)
    return JSONResponse({"snapshots": snapshots, "count": len(snapshots)})


@app.get("/api/diff")
def api_diff(
    old: int = Query(..., description="Older snapshot id"),
    new: int = Query(..., description="Newer snapshot id"),
) -> JSONResponse:
    from db import diff_snapshots
    try:
        return JSONResponse(diff_snapshots(old, new, db_path=_DB_PATH))
    except Exception as exc:
        return JSONResponse(status_code=400,
                            content={"error": f"Could not diff {old}↔{new}: {exc}"})


@app.get("/api/staleness")
def api_staleness() -> JSONResponse:
    from path_builder import REFRESH_TTL_SECONDS
    engine = get_engine()
    st = engine.state
    return JSONResponse({
        "snapshot_id": st.snapshot_id, "source": st.source,
        "fetched_at": st.fetched_at.isoformat(),
        "age_seconds": st.age_seconds(), "age_display": st.age_display(),
        "is_live": st.is_live, "results_count": len(st.results),
        "wildcard_combos_remaining": engine.wildcard_combos_remaining(st),
        "refresh_ttl_seconds": REFRESH_TTL_SECONDS,
        "refresh_cadence": f"background every {REFRESH_TTL_SECONDS}s; manual via /api/refresh",
    })


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((_STATIC / "index.html").read_text(encoding="utf-8"))
