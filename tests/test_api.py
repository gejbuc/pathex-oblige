"""
test_api.py — Tests for the FastAPI layer.

Uses FastAPI's TestClient to exercise the routes without binding a port.
These tests guard the public API contract: shape of responses, error
behaviour for bad input, and end-to-end path generation.
"""

import pytest
from fastapi.testclient import TestClient

from api import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


# ── Happy paths ────────────────────────────────────────────────────────────────


def test_index_returns_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Path Explorer" in r.text


def test_api_teams_returns_all_12_groups(client):
    r = client.get("/api/teams")
    assert r.status_code == 200
    data = r.json()
    assert "groups" in data
    assert len(data["groups"]) == 12
    total_teams = sum(len(g["teams"]) for g in data["groups"])
    assert total_teams == 48
    # Each team should have name, flag, seed
    for g in data["groups"]:
        for t in g["teams"]:
            assert "name" in t and "flag" in t and "seed" in t


def test_api_path_by_name(client):
    r = client.get("/api/path", params={"team": "Portugal"})
    assert r.status_code == 200
    data = r.json()
    assert data["team"] == "Portugal"
    assert data["seed"] == "2K"
    assert data["group"] == "K"
    # Should have 5 rounds: R32, R16, QF, SF, Final
    assert len(data["rounds"]) == 5
    assert [r["stage"] for r in data["rounds"]] == [
        "Round of 32",
        "Round of 16",
        "Quarter-final",
        "Semi-final",
        "Final",
    ]


def test_api_path_by_seed_shorthand(client):
    r = client.get("/api/path", params={"team": "2K"})
    assert r.status_code == 200
    data = r.json()
    assert data["team"] == "Portugal"


def test_api_path_by_alias(client):
    """Aliases like 'South Korea' (alias for 'Korea Republic') should resolve
    to a canonical name. The test accepts either a successful path or a
    well-formed "did not qualify" error — both prove the alias was resolved.
    """
    r = client.get("/api/path", params={"team": "South Korea"})
    assert r.status_code == 200
    data = r.json()
    if "error" in data:
        # Eliminated / did-not-qualify path. The error message must name the
        # canonical team the alias resolved to, proving the alias worked.
        assert "Korea Republic" in data["error"]
    else:
        assert data["team"] in ("Korea Republic", "South Korea")


def test_api_path_round_structure_has_required_fields(client):
    r = client.get("/api/path", params={"team": "Brazil"})
    assert r.status_code == 200
    data = r.json()
    for round_data in data["rounds"]:
        assert "stage" in round_data
        assert "match_id" in round_data
        assert "city" in round_data
        assert "date" in round_data
        assert "region" in round_data
        assert "opponent" in round_data
        opp = round_data["opponent"]
        assert opp["type"] in ("certain", "either")
        if opp["type"] == "certain":
            assert "label" in opp
        else:
            assert "options" in opp and len(opp["options"]) >= 2


def test_api_path_final_is_match_104(client):
    r = client.get("/api/path", params={"team": "Argentina"})
    assert r.status_code == 200
    data = r.json()
    final = data["rounds"][-1]
    assert final["stage"] == "Final"
    assert final["match_id"] == 104
    assert final["city"] == "New York/New Jersey"
    assert "July 19" in final["date"]


# ── Custom wildcards ───────────────────────────────────────────────────────────


def test_api_path_accepts_custom_wildcards(client):
    r = client.get(
        "/api/path",
        params={
            "team": "Portugal",
            "wildcards": "3A,3B,3C,3D,3E,3F,3G,3I",  # I instead of H
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["team"] == "Portugal"
    assert len(data["rounds"]) == 5


def test_api_path_pads_short_wildcard_list(client):
    """Supplying 4 wildcards should still produce a valid response."""
    r = client.get(
        "/api/path",
        params={"team": "Mexico", "wildcards": "3A,3B,3C,3D"},
    )
    assert r.status_code == 200


# ── Error handling ────────────────────────────────────────────────────────────


def test_api_path_unknown_team_returns_error(client):
    r = client.get("/api/path", params={"team": "Atlantis"})
    assert r.status_code == 200  # API returns 200 with error payload
    data = r.json()
    assert "error" in data
    assert "Atlantis" in data["error"]


def test_api_path_missing_team_param_returns_422(client):
    r = client.get("/api/path")
    assert r.status_code == 422  # FastAPI validation error
