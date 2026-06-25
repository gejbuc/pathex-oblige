"""
api.py — FastAPI backend for the 2026 World Cup Path Explorer.

Run:
    uvicorn src.api:app --reload --port 8000
Then open:
    http://localhost:8000
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Make sure the src directory is on the path so engine and flags import cleanly
sys.path.insert(0, str(Path(__file__).parent))

from engine import FIFA2026BracketEngine, _DataLoadError
from flags import get_flag as _flag

_ROOT = Path(__file__).parent.parent

app = FastAPI(title="2026 World Cup Path Explorer", version="1.0.0")


@app.exception_handler(_DataLoadError)
async def _data_load_error_handler(request, exc: _DataLoadError):
    """Return 503 (not 500) when a data file is missing or corrupt.

    Reset the engine so the next request retries the load — useful when
    scripts/fetch_teams.py has just rewritten teams.json.
    """
    reset_engine()
    return JSONResponse(
        status_code=503,
        content={"error": str(exc), "type": "data_unavailable"},
    )


# Mount static files (index.html etc.)
_STATIC = _ROOT / "static"
_STATIC.mkdir(exist_ok=True)


# ── Engine singleton ───────────────────────────────────────────────────────────

_engine: FIFA2026BracketEngine | None = None


def get_engine() -> FIFA2026BracketEngine:
    global _engine
    if _engine is None:
        _engine = FIFA2026BracketEngine()
    return _engine


def reset_engine() -> None:
    """Clear the cached engine. Useful for tests and after a data reload."""
    global _engine
    _engine = None


# ── Helper: build the path data as structured JSON ────────────────────────────


def build_path_data(
    team: str,
    wildcards: list[str],
    collapse_wildcards: bool = True,
    view: str = "top",
) -> dict[str, Any]:
    engine = get_engine()

    seed = engine.resolve_team_to_seed(team)
    if not seed:
        return {"error": f"Unknown team: '{team}'"}

    team_name = engine.seed_to_team.get(seed, seed)
    wildcard_map = engine.get_wildcard_allocation(wildcards)

    # Find R32 match
    r32_match_id = engine.find_match_for_seed(seed)
    if r32_match_id is None:
        for wc_slot, wc_seed in wildcard_map.items():
            if wc_seed == seed:
                r32_match_id = engine.find_match_for_seed(wc_slot)
                break

    if r32_match_id is None:
        return {"error": f"{team_name} did not qualify for the knockout stage."}

    rounds = []
    current_winner_slot = f"W{r32_match_id}"

    for round_num in range(6):
        match_id = (
            r32_match_id
            if round_num == 0
            else engine.find_match_for_winner(current_winner_slot)
        )
        if match_id is None:
            break

        match = engine.matches_2026[match_id]
        stage = match.get("stage", "")
        s1, s2 = match["slots"]

        # Find opponent slot
        if round_num == 0:
            opp_slot = None
            for ms in (s1, s2):
                if ms == seed:
                    opp_slot = s2 if ms == s1 else s1
                    break
                if ms.startswith("3_") and wildcard_map.get(ms) == seed:
                    opp_slot = s2 if ms == s1 else s1
                    break
            if opp_slot is None:
                opp_slot = s2 if s1 == seed else s1
        else:
            opp_slot = s2 if s1 == current_winner_slot else s1

        # Build the structured opponent: full list of possible teams, a
        # FIFA-rank-based default, and the legacy short label. The UI uses
        # the options + default; the CLI can keep using the label.
        options = engine.enumerate_opponent_options(opp_slot, wildcard_map)
        # If the user is in the options, replace them with a special
        # marker so the frontend can show "(you)" instead of "vs <themselves>".
        sanitized_options = ["__SELF__" if o == team_name else o for o in options]
        default_name = engine.default_opponent(options, user_seed=seed)
        # Honour the user_seed guard here too.
        if default_name == team_name:
            default_name = options[0] if options else "TBD"
            if default_name == team_name and len(options) > 1:
                default_name = options[1] if options[1] != team_name else "TBD"

        # Legacy rich label — kept for the CLI and the final-tagline summary.
        opp_label = engine.rich_opponent_label(
            opp_slot,
            wildcard_map,
            collapse_wildcards=collapse_wildcards,
            user_seed=seed,
        )

        opponent = {
            "type": "set",
            "options": sanitized_options,  # concrete team names (or "__SELF__")
            "default": "__SELF__" if default_name == team_name else default_name,
            "label": opp_label,  # legacy recursive label
            "count": len(options),
        }
        if len(options) == 1:
            opponent["type"] = "certain"
        else:
            opponent["type"] = "either"

        rounds.append(
            {
                "stage": stage,
                "match_id": match_id,
                "city": match["city"],
                "date": match["date"],
                "region": match["region"],
                "opponent": opponent,
            }
        )

        current_winner_slot = f"W{match_id}"
        if stage == "Final":
            break

    # Current group standing for the header
    group = seed[1]
    pos = int(seed[0])
    group_teams = engine.group_standings.get(group, [])
    current_pos = (
        (group_teams.index(team_name) + 1) if team_name in group_teams else pos
    )

    return {
        "team": team_name,
        "seed": seed,
        "flag": _flag(team_name),
        "group": group,
        "current_position": current_pos,
        # `view` describes how the UI should display the opponent: "top"
        # shows the highest-FIFA-ranked option by default; "full" shows the
        # complete "X or Y or Z..." list at all times.
        "view": view,
        "wildcards_collapsed": collapse_wildcards,
        "rounds": rounds,
    }


# ── Routes ─────────────────────────────────────────────────────────────────────


@app.get("/api/path")
def api_path(
    team: str = Query(..., description="Team name or seed, e.g. 'Portugal' or '2K'"),
    wildcards: str = Query(
        "3A,3B,3C,3D,3E,3F,3G,3H", description="Comma-separated 8 wildcard seeds"
    ),
    collapse_wildcards: bool = Query(
        True,
        description=(
            "DEPRECATED — use `view` instead. If true, the R32 opponent label "
            "shows the 1X seed (assumed winner) instead of the concrete 3X."
        ),
    ),
    view: str = Query(
        "top",
        description=(
            "Display mode for opponent lists. 'top' = show the highest-FIFA-"
            "ranked option as the default; 'full' = show every possible "
            "opponent. The full set is always returned in `opponent.options`."
        ),
    ),
) -> JSONResponse:
    if view not in ("top", "full"):
        return JSONResponse(
            status_code=400,
            content={"error": f"Invalid view '{view}'. Use 'top' or 'full'."},
        )
    wc_list = [w.strip() for w in wildcards.split(",") if w.strip()]
    # Pad to 8 if fewer provided
    defaults = ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    for d in defaults:
        if d not in wc_list and len(wc_list) < 8:
            wc_list.append(d)
    data = build_path_data(
        team, wc_list, collapse_wildcards=collapse_wildcards, view=view
    )
    return JSONResponse(data)


@app.get("/api/teams")
def api_teams() -> JSONResponse:
    engine = get_engine()
    groups = []
    for group_letter, teams in engine.group_standings.items():
        groups.append(
            {
                "group": group_letter,
                "teams": [
                    {"name": t, "flag": _flag(t), "seed": f"{i + 1}{group_letter}"}
                    for i, t in enumerate(teams)
                ],
            }
        )
    return JSONResponse({"groups": groups})


@app.get("/api/rankings")
def api_rankings() -> JSONResponse:
    """Expose the FIFA rankings map to the frontend for chip rank numbers.

    Returns {team_name: rank} (lower = stronger). Mirrors the engine's
    `team_rank` dict so the UI can render rank badges on each option chip.
    """
    return JSONResponse(get_engine().team_rank)


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = _STATIC / "index.html"
    return HTMLResponse(html_file.read_text(encoding="utf-8"))
