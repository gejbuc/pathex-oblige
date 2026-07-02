"""
path_builder.py — Assembles a team's full knockout-path response dict.

Extracted from api.py so route handlers stay thin. build_path_data() is
the single public function; it is also called by engine.resolve_path().

Nothing here does I/O — it receives an engine and an optional state object
and returns a plain dict.

Refresh cadence (Phase 1.5)
----------------------------
Default: manual-only.  The caller may pass refresh=True to trigger a live
ESPN fetch before building the path.  The API route also accepts
?refresh=auto, which re-fetches when state.age_seconds() > REFRESH_TTL_SECONDS.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from flags import get_flag as _flag
from models import TournamentState

_DEFAULT_WILDCARDS = ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]

# Opt-in auto-refresh TTL: re-fetch when data is older than this many seconds.
REFRESH_TTL_SECONDS = 300  # 5 minutes


def build_path_data(
    team: str,
    wildcards: List[str],
    engine,  # FIFA2026BracketEngine — typed as Any to avoid circular
    collapse_wildcards: bool = True,
    view: str = "top",
    state: Optional[TournamentState] = None,
    lookups: Optional[Dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build the full path response dict for `team`.

    Parameters
    ----------
    team              : team name, alias, or seed (e.g. "Portugal", "2K")
    wildcards         : 8 qualified 3rd-place seeds
    engine            : FIFA2026BracketEngine instance
    collapse_wildcards: show 1X partner at R32 instead of 3X wildcard
    view              : "top" or "full" (controls UI default display)
    state             : explicit TournamentState; defaults to engine.state

    Returns a dict suitable for JSONResponse, or {"error": ...} on failure.
    """
    st = state or engine.state
    # Per-call lookup overrides let resolve_path be pure (no self mutation).
    seed_to_team = (lookups or {}).get("seed_to_team") or engine.seed_to_team
    group_standings = (lookups or {}).get("group_standings") or engine.group_standings

    seed = engine.resolve_team_to_seed(team)
    if not seed:
        return {"error": f"Unknown team: '{team}'"}

    team_name = seed_to_team.get(seed, seed)

    if not engine.is_team_alive(team, st):
        # Determine which round the team was eliminated in, if applicable.
        eliminated_in_round = _find_elimination_round(team_name, st)
        eliminated_by, elimination_score = _find_eliminator(team_name, st)
        payload: dict = {
            "error": f"{team_name} has been eliminated from the tournament.",
            "team": team_name,
            "seed": seed,
            "eliminated": True,
        }
        if eliminated_in_round:
            payload["eliminated_in_round"] = eliminated_in_round
        if eliminated_by:
            payload["eliminated_by"] = eliminated_by
        if elimination_score:
            payload["elimination_score"] = elimination_score
        return payload

    # When 8+ groups are finished, the wildcard set is determined: use the
    # actual 3rd-place teams instead of the 3A..3H placeholder names so the
    # path renders concrete opponents from the live standings.
    if engine.is_wildcard_resolved(st):
        wildcard_map = engine.actual_wildcard_map(st)
    else:
        wildcard_map = engine.get_wildcard_allocation(wildcards)

    r32_match_id = engine.find_match_for_seed(seed)
    if r32_match_id is None:
        for wc_slot, wc_seed in wildcard_map.items():
            if wc_seed == seed:
                r32_match_id = engine.find_match_for_seed(wc_slot)
                break

    if r32_match_id is None:
        return {"error": f"{team_name} did not qualify for the knockout stage."}

    rounds = _build_rounds(
        seed,
        team_name,
        r32_match_id,
        wildcard_map,
        engine,
        st,
        collapse_wildcards,
        seed_to_team,
        group_standings,
    )

    group = seed[1]
    pos = int(seed[0])
    group_teams = group_standings.get(group, [])
    current_pos = (
        (group_teams.index(team_name) + 1) if team_name in group_teams else pos
    )

    return {
        "team": team_name,
        "seed": seed,
        "flag": _flag(team_name),
        "group": group,
        "current_position": current_pos,
        "current_standing": engine.current_standing(team_name, st),
        "is_alive": True,
        "view": view,
        "wildcards_collapsed": collapse_wildcards,
        "wildcard_combos_remaining": engine.wildcard_combos_remaining(st),
        "data_age_seconds": st.age_seconds(),
        "data_age_display": st.age_display(),
        "data_source": st.source,
        "snapshot_id": st.snapshot_id,
        "rounds": rounds,
    }


def _build_rounds(
    seed: str,
    team_name: str,
    r32_match_id: int,
    wildcard_map: dict,
    engine,
    st: TournamentState,
    collapse_wildcards: bool,
    seed_to_team: Optional[Dict[str, str]] = None,
    group_standings: Optional[Dict[str, List[str]]] = None,
) -> list:
    rounds = []
    current_winner_slot = f"W{r32_match_id}"
    _seed_to_team = seed_to_team or engine.seed_to_team
    _group_standings = group_standings or engine.group_standings

    for round_num in range(6):
        match_id = (
            r32_match_id
            if round_num == 0
            else engine.find_match_for_winner(current_winner_slot)
        )
        if match_id is None:
            break

        match = engine.match_info(match_id)
        stage = match.get("stage", "")
        s1, s2 = match["slots"]

        opp_slot = _find_opponent_slot(
            round_num, seed, s1, s2, wildcard_map, current_winner_slot
        )

        options = engine.enumerate_opponent_options(
            opp_slot, wildcard_map, _seed_to_team
        )
        sanitized = ["__SELF__" if o == team_name else o for o in options]
        default_name = _pick_default(engine, options, seed, team_name)

        opp_label = engine.rich_opponent_label(
            opp_slot,
            wildcard_map,
            collapse_wildcards=collapse_wildcards,
            user_seed=seed,
            seed_to_team=_seed_to_team,
            group_standings=_group_standings,
        )

        result_info = _find_match_result(
            round_num, match_id, opp_slot, team_name, engine, st, _seed_to_team
        )

        round_entry = {
            "stage": stage,
            "match_id": match_id,
            "city": match.get("city", ""),
            "venue": match.get("venue", ""),
            "date": match["date"],
            "region": match["region"],
            "source": match.get("source", "hardcoded"),
            "opponent": {
                "type": "certain" if len(options) == 1 else "either",
                "options": sanitized,
                "default": "__SELF__"
                if default_name == team_name
                else default_name,
                "label": opp_label,
                "count": len(options),
            },
            "result": result_info,
        }
        rounds.append(round_entry)

        # If this team lost this match, truncate the path here.
        if result_info and result_info.get("winner") and result_info["winner"] != team_name:
            break

        current_winner_slot = f"W{match_id}"
        if stage == "Final":
            break

    return rounds


def _find_opponent_slot(
    round_num: int,
    seed: str,
    s1: str,
    s2: str,
    wildcard_map: dict,
    current_winner_slot: str,
) -> str:
    if round_num == 0:
        for ms in (s1, s2):
            if ms == seed:
                return s2 if ms == s1 else s1
            if ms.startswith("3_") and wildcard_map.get(ms) == seed:
                return s2 if ms == s1 else s1
        return s2 if s1 == seed else s1
    return s2 if s1 == current_winner_slot else s1


def next_opponent_slot(
    round_num: int,
    seed: str,
    s1: str,
    s2: str,
    wildcard_map: dict,
    current_winner_slot: str,
) -> str:
    """Public wrapper around _find_opponent_slot.

    Used by the CLI for round-by-round walking where it needs to compute the
    opponent slot at each step (including the interactive prompt flow).
    """
    return _find_opponent_slot(
        round_num, seed, s1, s2, wildcard_map, current_winner_slot
    )


def _pick_default(engine, options: list, user_seed: str, team_name: str) -> str:
    name = engine.default_opponent(options, user_seed=user_seed)
    if name == team_name:
        name = next((o for o in options if o != team_name), "TBD")
    return name


def _find_match_result(
    round_num: int,
    match_id: int,
    opp_slot: str,
    team_name: str,
    engine,
    st: TournamentState,
    seed_to_team: Optional[Dict[str, str]] = None,
):
    """Return a result dict for a knockout match, or None if not yet played.

    Handles two cases:
    - R32 (round_num == 0): look up the result by team-pair (either order).
      The opponent may be a concrete seed in seed_to_team or a W-slot whose
      team is now known from st.results.
    - R16 and beyond: look up the result directly by FIFA match id in
      st.results (keyed 73–104 for knockout matches).

    Only emits a result for rounds the team has mathematically reached.
    Returns None if the match hasn't been played yet.
    """
    _seed_to_team = seed_to_team or engine.seed_to_team

    # Direct lookup by match_id works for all knockout rounds once results
    # are loaded by parse_knockout_results (keyed by FIFA match id).
    result = st.results.get(match_id)
    if result is not None:
        pair = {result.home_team, result.away_team}
        if team_name in pair:
            return {"score": result.score_line(), "winner": result.winner}
        # Match played but team not in it — only happens if result is
        # keyed by the right match_id but teams differ (data anomaly).
        return None

    # Fallback: for R32, try the old team-pair scan (handles group-stage
    # matches that were stored with ESPN event ids, not FIFA match ids).
    if round_num == 0 and opp_slot in _seed_to_team:
        opp_name = _seed_to_team[opp_slot]
        r = st.result_for_teams(team_name, opp_name)
        if r:
            return {"score": r.score_line(), "winner": r.winner}

    return None


def _find_elimination_round(team_name: str, st: TournamentState) -> Optional[str]:
    """Return the stage name in which *team_name* was knocked out, or None.

    Scans knockout results (FIFA match_id 73–104) for a loss by this team.
    ESPN group-stage event IDs (760xxx range) are explicitly excluded.
    """
    from schedule import load_fixed_matches
    schedule = load_fixed_matches()
    for result in st.results.values():
        if 73 <= result.match_id <= 104 and result.loser == team_name:
            stage = schedule.get(result.match_id, {}).get("stage")
            return stage
    return None


def _find_eliminator(
    team_name: str, st: TournamentState
) -> tuple[Optional[str], Optional[str]]:
    """Return (eliminator_name, score_line) for a knocked-out team, or (None, None).

    Scans knockout results (FIFA match_id 73–104) for the match in which
    *team_name* appears as the loser.  Returns the winner's name and the
    formatted score.  ESPN group-stage event IDs (760xxx range) are excluded.
    """
    for result in st.results.values():
        if 73 <= result.match_id <= 104 and result.loser == team_name:
            return result.winner, result.score_line()
    return None, None


