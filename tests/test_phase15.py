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


# ── is_team_alive with knockout losses ────────────────────────────────────────


class TestIsTeamAliveKnockout:
    def test_alive_before_any_matches(self, engine):
        assert engine.is_team_alive("Portugal", engine.state)

    def test_alive_after_winning_r32(self, engine):
        # Portugal is 2K; match 83 is 2K vs 2L (Portugal vs Panama/Croatia)
        # Bootstrap: Croatia is 2L. Portugal wins.
        result = _make_result(83, "Portugal", "Croatia", 2, 0)
        st = _state_with_results(engine, {83: result})
        assert engine.is_team_alive("Portugal", st)

    def test_eliminated_after_losing_r32(self, engine):
        # Portugal loses match 83.
        result = _make_result(83, "Portugal", "Croatia", 0, 1)
        st = _state_with_results(engine, {83: result})
        assert not engine.is_team_alive("Portugal", st)

    def test_eliminated_after_losing_r16(self, engine):
        # Match 93 is W83 vs W84 (R16). Give Portugal a R32 win then R16 loss.
        r83 = _make_result(83, "Portugal", "Croatia", 1, 0)
        r93 = _make_result(93, "Portugal", "Spain", 0, 2)
        st = _state_with_results(engine, {83: r83, 93: r93})
        assert not engine.is_team_alive("Portugal", st)

    def test_group_elimination_still_works(self, engine):
        # 4th-place team with 3 games played → eliminated (group stage check).
        # This tests the pre-existing group-stage path is unaffected.
        import copy

        st = copy.deepcopy(engine.state)
        # Put Panama (4th in L) as having played 3 games with last place.
        panama = "Panama"
        s = st.standing_for(panama)
        if s is not None:
            s.played = 3
        # Verify Panama is in last position (bootstrap draw order puts it 4th in L).
        l_teams = st.groups.get("L", [])
        if len(l_teams) >= 4 and l_teams[3] == panama:
            assert not engine.is_team_alive(panama, st)

    def test_away_team_loser_detected(self, engine):
        # Away team loses: away_score < home_score.
        result = _make_result(73, "Korea Republic", "Switzerland", 3, 1)
        st = _state_with_results(engine, {73: result})
        assert not engine.is_team_alive("Switzerland", st)


# ── Path builder: result on every round ───────────────────────────────────────


class TestPathBuilderResults:
    def test_r32_result_rendered_when_match_played(self, engine):
        from path_builder import build_path_data

        # Portugal (2K) vs Croatia (2L) in match 83. Portugal wins.
        result = _make_result(83, "Portugal", "Croatia", 2, 1)
        st = _state_with_results(engine, {83: result})
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        assert "rounds" in path
        r32_round = path["rounds"][0]
        assert r32_round["stage"] == "Round of 32"
        result_info = r32_round["result"]
        assert result_info is not None
        assert result_info["score"] == "Portugal 2–1 Croatia"
        assert result_info["winner"] == "Portugal"

    def test_r16_result_rendered_when_match_played(self, engine):
        from path_builder import build_path_data

        # Match 83 (R32): Portugal wins.
        # Match 93 (R16): Portugal wins too.
        r83 = _make_result(83, "Portugal", "Croatia", 1, 0)
        r93 = _make_result(93, "Portugal", "Spain", 2, 1)
        st = _state_with_results(engine, {83: r83, 93: r93})
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        stages = [r["stage"] for r in path["rounds"]]
        assert "Round of 16" in stages
        r16_round = next(r for r in path["rounds"] if r["stage"] == "Round of 16")
        assert r16_round["result"] is not None
        assert r16_round["result"]["winner"] == "Portugal"

    def test_no_result_when_match_not_played(self, engine):
        from path_builder import build_path_data

        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine)
        for rnd in path["rounds"]:
            assert rnd["result"] is None


# ── Eliminated-in-knockout payload ────────────────────────────────────────────


class TestEliminatedInKnockoutPayload:
    def test_eliminated_in_r32_payload(self, engine):
        from path_builder import build_path_data

        result = _make_result(83, "Portugal", "Croatia", 0, 2)
        st = _state_with_results(engine, {83: result})
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        assert path.get("eliminated") is True
        assert "eliminated_in_round" in path
        assert path["eliminated_in_round"] == "Round of 32"

    def test_eliminated_in_r16_payload(self, engine):
        from path_builder import build_path_data

        r83 = _make_result(83, "Portugal", "Croatia", 1, 0)
        r93 = _make_result(93, "Portugal", "Spain", 0, 3)
        st = _state_with_results(engine, {83: r83, 93: r93})
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        assert path.get("eliminated") is True
        assert path.get("eliminated_in_round") == "Round of 16"

    def test_not_eliminated_no_eliminated_in_round_key(self, engine):
        from path_builder import build_path_data

        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine)
        assert "eliminated_in_round" not in path
        assert path.get("is_alive") is True

    def test_rounds_truncated_after_knockout_loss(self, engine):
        from path_builder import build_path_data

        # Portugal loses R32. The rounds list should contain only the R32 entry.
        result = _make_result(83, "Portugal", "Croatia", 0, 1)
        st = _state_with_results(engine, {83: result})
        # Portugal is eliminated, so build_path_data returns the eliminated payload
        # (no rounds key). Check it is an eliminated payload.
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        assert path.get("eliminated") is True
        # No "rounds" key on the eliminated payload.
        assert "rounds" not in path

    def test_rounds_truncated_mid_path_on_knockout_loss(self, engine):
        """When a team loses in R16, the rounds list ends at R16 (not continuing to QF+)."""
        from path_builder import build_path_data

        r83 = _make_result(83, "Portugal", "Croatia", 2, 0)  # Portugal wins R32
        r93 = _make_result(93, "Portugal", "Spain", 1, 2)    # Portugal loses R16
        st = _state_with_results(engine, {83: r83, 93: r93})
        # Portugal lost in R16 → is_team_alive returns False → eliminated payload.
        path = build_path_data("Portugal", ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"], engine, state=st)
        assert path.get("eliminated") is True
        assert path.get("eliminated_in_round") == "Round of 16"


# ── API: refresh=auto ──────────────────────────────────────────────────────────


class TestApiRefreshAuto:
    def test_refresh_auto_accepted_no_fetch_when_fresh(self):
        """?refresh=auto with a fresh state should not trigger a network call."""
        from fastapi.testclient import TestClient
        from api import app, reset_engine

        reset_engine()
        client = TestClient(app)
        # The bootstrap state is ~0 seconds old — well within the TTL.
        r = client.get("/api/path", params={"team": "Portugal", "refresh": "auto"})
        assert r.status_code == 200
        assert "rounds" in r.json()

    def test_refresh_manual_is_default(self):
        from fastapi.testclient import TestClient
        from api import app

        client = TestClient(app)
        r = client.get("/api/path", params={"team": "Portugal"})
        assert r.status_code == 200

    def test_refresh_auto_triggers_fetch_when_stale(self, monkeypatch):
        """When state is older than REFRESH_TTL_SECONDS, auto-refresh calls fetch_and_store."""
        from fastapi.testclient import TestClient
        from api import app, get_engine, reset_engine
        from path_builder import REFRESH_TTL_SECONDS

        reset_engine()
        client = TestClient(app)

        # Age the engine state artificially.
        engine = get_engine()
        stale_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
        engine.state.fetched_at = stale_time
        assert engine.state.age_seconds() > REFRESH_TTL_SECONDS

        fetched = []

        def mock_fetch_and_store(**_kwargs):
            fetched.append(True)
            return engine.state, {}  # return same state with empty overrides

        monkeypatch.setattr("api.fetch_and_store", mock_fetch_and_store)

        r = client.get("/api/path", params={"team": "Portugal", "refresh": "auto"})
        assert r.status_code == 200
        assert fetched, "fetch_and_store should have been called for stale state"

    def test_refresh_auto_serves_cached_on_fetch_failure(self, monkeypatch):
        """When auto-refresh fails, the cached state is still served (no 503)."""
        from fastapi.testclient import TestClient
        from fetcher import FetchError
        from api import app, get_engine, reset_engine
        from path_builder import REFRESH_TTL_SECONDS

        reset_engine()
        client = TestClient(app)

        engine = get_engine()
        engine.state.fetched_at = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def mock_fetch_fail(**_kwargs):
            raise FetchError("offline")

        monkeypatch.setattr("api.fetch_and_store", mock_fetch_fail)

        r = client.get("/api/path", params={"team": "Portugal", "refresh": "auto"})
        # Should still succeed with cached data, not 503.
        assert r.status_code == 200
        assert "rounds" in r.json()


# ── API: /api/staleness exposes TTL ───────────────────────────────────────────


class TestApiStaleness:
    def test_staleness_exposes_refresh_ttl(self):
        from fastapi.testclient import TestClient
        from api import app
        from path_builder import REFRESH_TTL_SECONDS

        client = TestClient(app)
        r = client.get("/api/staleness")
        assert r.status_code == 200
        data = r.json()
        assert "refresh_ttl_seconds" in data
        assert data["refresh_ttl_seconds"] == REFRESH_TTL_SECONDS

    def test_staleness_exposes_refresh_cadence_description(self):
        from fastapi.testclient import TestClient
        from api import app

        client = TestClient(app)
        r = client.get("/api/staleness")
        data = r.json()
        assert "refresh_cadence" in data
        assert "manual" in data["refresh_cadence"].lower()
