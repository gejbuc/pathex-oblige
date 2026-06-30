"""
test_phase15.py — Phase 1.5 tests.

Covers:
  - engine.resolve_winner_slot / resolve_loser_slot
  - engine.live_seed_to_team
  - engine.is_team_alive with knockout loss in state.results
  - path_builder: result rendered on every round (R32 + R16)
  - path_builder: eliminated-in-knockout payload (eliminated_in_round)
  - path_builder: rounds truncated after a knockout loss
  - api /api/path: refresh=auto query param (TTL check, no live fetch needed)
  - api /api/staleness: exposes refresh_ttl_seconds
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from models import MatchResult, TeamStanding, TournamentState


# ── Helpers ────────────────────────────────────────────────────────────────────


def _bootstrap_engine():
    from db import bootstrap_state
    from engine import FIFA2026BracketEngine

    root = Path(__file__).parent.parent
    state = bootstrap_state(
        teams_json_path=root / "data" / "teams.json",
        db_path=root / "data" / "_test_phase15.db",
    )
    return FIFA2026BracketEngine(state=state)


def _make_result(mid, home, away, home_score, away_score):
    return MatchResult(
        match_id=mid,
        home_team=home,
        away_team=away,
        home_score=home_score,
        away_score=away_score,
        played_at=datetime(2026, 7, 4, 18, 0, 0, tzinfo=timezone.utc),
    )


def _state_with_results(engine, results: dict) -> TournamentState:
    """Return a copy of engine.state with the given results merged in."""
    import copy

    st = copy.deepcopy(engine.state)
    st.results = {**st.results, **results}
    return st


# ── Fixtures ───────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def engine():
    return _bootstrap_engine()


# ── resolve_winner_slot / resolve_loser_slot / live_seed_to_team ──────────────


class TestWinnerLoserSlotResolution:
    def test_w_slot_returns_none_before_match_played(self, engine):
        st = engine.state  # bootstrap: no results
        assert engine.resolve_winner_slot("W73", st) is None
        assert engine.resolve_loser_slot("W73", st) is None

    def test_w_slot_resolves_to_winner_after_match_played(self, engine):
        # Match 73: 2A (Korea Republic) vs 2B (Switzerland)
        result = _make_result(73, "Korea Republic", "Switzerland", 2, 0)
        st = _state_with_results(engine, {73: result})
        assert engine.resolve_winner_slot("W73", st) == "Korea Republic"
        assert engine.resolve_loser_slot("W73", st) == "Switzerland"

    def test_l_slot_resolves_to_loser(self, engine):
        result = _make_result(73, "Korea Republic", "Switzerland", 1, 2)
        st = _state_with_results(engine, {73: result})
        assert engine.resolve_winner_slot("W73", st) == "Switzerland"
        assert engine.resolve_loser_slot("W73", st) == "Korea Republic"

    def test_regular_seed_falls_through_to_live_state(self, engine):
        # "1A" → Mexico in the bootstrap state.
        assert engine.live_seed_to_team("1A", engine.state) == "Mexico"

    def test_invalid_w_slot_returns_none(self, engine):
        assert engine.live_seed_to_team("W999", engine.state) is None

    def test_malformed_slot_returns_none(self, engine):
        assert engine.live_seed_to_team("Wnotanumber", engine.state) is None

    def test_draw_winner_is_none(self, engine):
        # Draws in knockout shouldn't happen in practice, but the model supports them.
        result = _make_result(73, "Korea Republic", "Switzerland", 1, 1)
        st = _state_with_results(engine, {73: result})
        assert engine.resolve_winner_slot("W73", st) is None
        assert engine.resolve_loser_slot("W73", st) is None
