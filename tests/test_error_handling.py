"""
test_error_handling.py — Tests for graceful failure when data files are
missing or corrupt. The HTTP layer should return 503 with a clear message,
not a 500 with a stack trace.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
from engine import FIFA2026BracketEngine, _DataLoadError

DATA = Path(__file__).parent.parent / "data"


@pytest.fixture
def fresh_client(monkeypatch, tmp_path):
    """Point the engine at a temp data dir, give a TestClient that always
    starts with an empty engine singleton."""
    # Copy real data files into tmp
    for name in ("teams.json", "wildcards_2026.json"):
        (tmp_path / name).write_bytes((DATA / name).read_bytes())
    monkeypatch.setattr(api, "_ROOT", tmp_path.parent if False else tmp_path)
    # The engine uses _ROOT from its own module; patch that too
    import engine

    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    yield TestClient(api.app)
    api.reset_engine()


# ── Missing files ──────────────────────────────────────────────────────────────


def test_missing_teams_json_raises_data_load_error(tmp_path, monkeypatch):
    import engine

    # _ROOT is the project root; the engine looks under _ROOT / "data"
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "wildcards_2026.json").write_text("[]")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    with pytest.raises(_DataLoadError) as exc_info:
        FIFA2026BracketEngine()
    assert "teams.json" in str(exc_info.value)
    assert "not found" in str(exc_info.value)


def test_missing_wildcards_json_raises_data_load_error(tmp_path, monkeypatch):
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "teams.json").write_text(json.dumps({"groups": {}, "team_aliases": {}}))
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    with pytest.raises(_DataLoadError) as exc_info:
        FIFA2026BracketEngine()
    assert "wildcards_2026.json" in str(exc_info.value)


# ── Corrupt files ──────────────────────────────────────────────────────────────


def test_corrupt_teams_json_raises_data_load_error(tmp_path, monkeypatch):
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "teams.json").write_text("not valid json {{{")
    (data_dir / "wildcards_2026.json").write_text("[]")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    with pytest.raises(_DataLoadError) as exc_info:
        FIFA2026BracketEngine()
    assert "not valid JSON" in str(exc_info.value)


def test_teams_json_missing_groups_key(tmp_path, monkeypatch):
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "teams.json").write_text(json.dumps({"team_aliases": {}}))
    (data_dir / "wildcards_2026.json").write_text("[]")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    with pytest.raises(_DataLoadError) as exc_info:
        FIFA2026BracketEngine()
    assert "'groups' key" in str(exc_info.value)


# ── HTTP layer returns 503 ─────────────────────────────────────────────────────


def test_api_returns_503_when_teams_json_missing(tmp_path, monkeypatch):
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    # Only wildcards file present; teams file missing
    (data_dir / "wildcards_2026.json").write_text("[]")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    client = TestClient(api.app, raise_server_exceptions=False)
    r = client.get("/api/teams")
    assert r.status_code == 503
    body = r.json()
    assert body["type"] == "data_unavailable"
    assert "teams.json" in body["error"]


def test_api_returns_503_when_wildcards_json_corrupt(tmp_path, monkeypatch):
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "teams.json").write_text(json.dumps({"groups": {}, "team_aliases": {}}))
    (data_dir / "wildcards_2026.json").write_text("{ not valid")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    client = TestClient(api.app, raise_server_exceptions=False)
    r = client.get("/api/teams")
    assert r.status_code == 503


def test_api_recovers_after_data_file_repaired(tmp_path, monkeypatch):
    """Once the data file is fixed, the next request should succeed."""
    import engine

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    # Start broken
    (data_dir / "teams.json").write_text("corrupt")
    (data_dir / "wildcards_2026.json").write_text("[]")
    monkeypatch.setattr(engine, "_ROOT", tmp_path)
    api.reset_engine()
    client = TestClient(api.app, raise_server_exceptions=False)
    assert client.get("/api/teams").status_code == 503

    # Repair the file
    real_teams = (DATA / "teams.json").read_text(encoding="utf-8")
    (data_dir / "teams.json").write_text(real_teams, encoding="utf-8")
    # Singleton should have been reset by the exception handler
    assert api._engine is None

    r = client.get("/api/teams")
    assert r.status_code == 200
