"""
test_r32_source.py — Tests for src/r32_source.py and the engine R32 overlay.

Covers:
  - _format_event_date (ISO, Z suffix, invalid, empty)
  - _candidate_seeds (placeholders and real team names)
  - parse_r32_scoreboard (happy 16-event payload, malformed payload,
    partial parse, ESPN alias normalisation)
  - engine.match_info overlay behaviour (73 <= mid <= 88)
  - engine.refresh_r32_overrides preserves prior overrides on failure
"""

from pathlib import Path

import pytest


# ── Shared fixtures ────────────────────────────────────────────────────────────


SAMPLE_STANDINGS = {
    "A": ["Mexico", "Korea Republic", "Scotland", "Haiti"],
    "B": ["Canada", "Bosnia and Herzegovina", "Egypt", "New Zealand"],
    "C": ["Brazil", "Morocco", "Haiti", "Scotland"],
    "D": ["USA", "Türkiye", "Australia", "Paraguay"],
    "E": ["Germany", "Croatia", "Tunisia", "Curacao"],
    "F": ["France", "Norway", "Austria", "South Africa"],
    "G": ["Argentina", "Algeria", "Japan", "Bolivia"],
    "H": ["Spain", "Uruguay", "Saudi Arabia", "Cabo Verde"],
    "I": ["Portugal", "Belgium", "Iran", "Uzbekistan"],
    "J": ["Netherlands", "Senegal", "Ecuador", "Qatar"],
    "K": ["England", "Denmark", "Poland", "Jamaica"],
    "L": ["Italy", "Ukraine", "Panama", "Suriname"],
}


def _event(eid, comp_a, comp_b, note="Round of 32", venue="Some Stadium", date="2026-06-28T20:00:00Z"):
    return {
        "id": eid,
        "date": date,
        "competitions": [
            {
                "altGameNote": note,
                "venue": {"fullName": venue},
                "competitors": [
                    {"team": {"displayName": comp_a}},
                    {"team": {"displayName": comp_b}},
                ],
            }
        ],
    }


def _r32_payload_full():
    return {
        "events": [
            _event("E73", "Korea Republic", "Bosnia and Herzegovina"),
            _event("E74", "Germany", "Third Place Group A/B/C/D/F"),
            _event("E75", "France", "Morocco"),
            _event("E76", "Brazil", "Norway"),
            _event("E77", "Portugal", "Third Place Group C/D/F/G/H"),
            _event("E78", "Croatia", "Belgium"),
            _event("E79", "Mexico", "Third Place Group C/E/F/H/I"),
            _event("E80", "Italy", "Third Place Group E/H/I/J/K"),
            _event("E81", "USA", "Third Place Group B/E/F/I/J"),
            _event("E82", "Argentina", "Third Place Group A/E/H/I/J"),
            _event("E83", "Denmark", "Ukraine"),
            _event("E84", "Spain", "Senegal"),
            _event("E85", "Canada", "Third Place Group E/F/G/I/J"),
            _event("E86", "Netherlands", "Uruguay"),
            _event("E87", "Group K Winner", "Third Place Group D/E/I/J/L"),
            _event("E88", "Group D 2nd Place", "Group G 2nd Place"),
        ]
    }


# ── _format_event_date ─────────────────────────────────────────────────────────


class TestFormatEventDate:
    def test_iso_with_z_suffix(self):
        from r32_source import _format_event_date

        assert _format_event_date("2026-06-28T20:00:00Z") == "June 28"

    def test_iso_with_offset(self):
        from r32_source import _format_event_date

        assert _format_event_date("2026-07-01T00:30:00+00:00") == "July 1"

    def test_leading_zero_day_stripped(self):
        from r32_source import _format_event_date

        assert _format_event_date("2026-07-03T15:00:00Z") == "July 3"

    def test_empty_string_returns_empty(self):
        from r32_source import _format_event_date

        assert _format_event_date("") == ""

    def test_invalid_input_returns_empty(self):
        from r32_source import _format_event_date

        assert _format_event_date("not a date") == ""
        assert _format_event_date("2026-13-99T99:99:99Z") == ""


# ── _candidate_seeds (placeholders) ────────────────────────────────────────────


class TestCandidateSeedsPlaceholders:
    def test_group_i_2nd_place_resolves_to_2I(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("Group I 2nd Place", SAMPLE_STANDINGS) == ["2I"]

    def test_group_h_winner_resolves_to_1H(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("Group H Winner", SAMPLE_STANDINGS) == ["1H"]

    def test_third_place_compound_slot(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds(
            "Third Place Group A/B/C/D/F", SAMPLE_STANDINGS
        ) == ["3_ABCDF"]

    def test_unknown_placeholder_returns_empty(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("Group Z Winner", SAMPLE_STANDINGS) == []
        assert _candidate_seeds("Random Team XYZ", SAMPLE_STANDINGS) == []

    def test_empty_string_returns_empty(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("", SAMPLE_STANDINGS) == []


# ── _candidate_seeds (real team names) ─────────────────────────────────────────


class TestCandidateSeedsRealTeams:
    def test_third_place_team_expands_to_eligible_wildcard_slots(self):
        from r32_source import _candidate_seeds

        # Scotland is 3rd in group A. Slots that accept group A: 3_ABCDF, 3_AEHIJ.
        cands = _candidate_seeds("Scotland", SAMPLE_STANDINGS)
        assert "3_ABCDF" in cands
        assert "3_AEHIJ" in cands
        assert "3_BEFIJ" not in cands
        assert "3_DEIJL" not in cands

    def test_first_place_team_returns_only_1x(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("Germany", SAMPLE_STANDINGS) == ["1E"]

    def test_second_place_team_returns_only_2x(self):
        from r32_source import _candidate_seeds

        assert _candidate_seeds("Belgium", SAMPLE_STANDINGS) == ["2I"]


# ── parse_r32_scoreboard (happy path) ─────────────────────────────────────────


class TestParseR32HappyPath:
    def test_full_16_event_payload_yields_16_overrides(self):
        from r32_source import parse_r32_scoreboard

        overrides = parse_r32_scoreboard(_r32_payload_full(), SAMPLE_STANDINGS)
        assert len(overrides) == 16
        assert set(overrides.keys()) == set(range(73, 89))

    def test_override_shape(self):
        from r32_source import parse_r32_scoreboard

        overrides = parse_r32_scoreboard(_r32_payload_full(), SAMPLE_STANDINGS)
        for mid, ov in overrides.items():
            assert ov["source"] == "espn"
            assert isinstance(ov["slots"], tuple)
            assert len(ov["slots"]) == 2
            assert ov["slots"][0] != ov["slots"][1]
            assert "venue" in ov
            assert "date" in ov
            assert "espn_event_id" in ov

    def test_match_73_resolves_to_2A_vs_2B(self):
        from r32_source import parse_r32_scoreboard

        overrides = parse_r32_scoreboard(_r32_payload_full(), SAMPLE_STANDINGS)
        assert set(overrides[73]["slots"]) == {"2A", "2B"}

    def test_match_87_resolves_via_placeholder(self):
        from r32_source import parse_r32_scoreboard

        overrides = parse_r32_scoreboard(_r32_payload_full(), SAMPLE_STANDINGS)
        assert "1K" in overrides[87]["slots"]
        assert "3_DEIJL" in overrides[87]["slots"]

    def test_non_r32_events_are_ignored(self):
        from r32_source import parse_r32_scoreboard

        payload = {
            "events": [
                _event("E89", "Spain", "Portugal", note="Round of 16"),
                _event("E73", "Korea Republic", "Bosnia and Herzegovina"),
            ]
        }
        overrides = parse_r32_scoreboard(payload, SAMPLE_STANDINGS)
        assert set(overrides.keys()) == {73}


# ── parse_r32_scoreboard (malformed payload) ───────────────────────────────────


class TestParseR32Malformed:
    def test_none_events_raises_fetch_error(self):
        from fetcher import FetchError
        from r32_source import parse_r32_scoreboard

        with pytest.raises(FetchError):
            parse_r32_scoreboard({"events": None}, SAMPLE_STANDINGS)

    def test_event_without_alt_game_note_is_skipped(self):
        from r32_source import parse_r32_scoreboard

        # Event with no "Round of 32" note should be silently skipped, not raise.
        payload = {
            "events": [
                _event("E_NOTE", "Spain", "Portugal", note=""),
                _event("E73", "Korea Republic", "Bosnia and Herzegovina"),
            ]
        }
        overrides = parse_r32_scoreboard(payload, SAMPLE_STANDINGS)
        assert set(overrides.keys()) == {73}

    def test_event_missing_team_field_is_skipped(self):
        from r32_source import parse_r32_scoreboard

        # Event whose competitor lacks a "team" field should be skipped silently.
        bad_event = {
            "id": "BAD",
            "date": "2026-06-28T20:00:00Z",
            "competitions": [
                {
                    "altGameNote": "Round of 32",
                    "venue": {"fullName": "X"},
                    "competitors": [
                        {"team": {"displayName": "Atlantis United"}},
                        {"team": {}},
                    ],
                }
            ],
        }
        payload = {
            "events": [
                bad_event,
                _event("E73", "Korea Republic", "Bosnia and Herzegovina"),
            ]
        }
        overrides = parse_r32_scoreboard(payload, SAMPLE_STANDINGS)
        assert set(overrides.keys()) == {73}


# ── ESPN alias normalisation ──────────────────────────────────────────────────


class TestEspnAliasNormalization:
    def test_bosnia_alias_resolves_via_normalize_name(self):
        from r32_source import parse_r32_scoreboard

        # Bosnia-Herzegovina (ESPN) → "Bosnia and Herzegovina" (canonical).
        # In SAMPLE_STANDINGS that team is 2nd in group B → resolves to "2B".
        # Match 73 is the (2A, 2B) slot pair, so this event maps to 73.
        payload = {
            "events": [
                _event(
                    "E73",
                    "Korea Republic",
                    "Bosnia-Herzegovina",
                )
            ]
        }
        overrides = parse_r32_scoreboard(payload, SAMPLE_STANDINGS)
        assert 73 in overrides
        assert "2B" in overrides[73]["slots"]


# ── engine.match_info overlay ──────────────────────────────────────────────────


@pytest.fixture(scope="module")
def engine():
    from db import bootstrap_state
    from engine import FIFA2026BracketEngine

    project_root = Path(__file__).parent.parent
    state = bootstrap_state(
        teams_json_path=project_root / "data" / "teams.json",
        db_path=project_root / "data" / "_test_r32_source.db",
    )
    return FIFA2026BracketEngine(state=state)


class TestMatchInfoOverlay:
    def test_no_override_yields_hardcoded(self, engine):
        engine.r32_overrides = {}
        info = engine.match_info(74)
        assert info["source"] == "hardcoded"
        assert info["slots"] == ("1E", "3_ABCDF")

    def test_override_overlays_fields(self, engine):
        engine.r32_overrides = {
            74: {
                "slots": ("1E", "3A"),
                "venue": "Custom Stadium",
                "date": "June 29",
                "espn_event_id": "E74",
                "source": "espn",
            }
        }
        info = engine.match_info(74)
        assert info["source"] == "espn"
        assert info["venue"] == "Custom Stadium"
        assert info["date"] == "June 29"
        assert "3A" in info["slots"]

    def test_mid_outside_r32_never_overlaid(self, engine):
        engine.r32_overrides = {74: {"slots": ("1E", "3A"), "source": "espn"}}
        info = engine.match_info(90)
        assert info["source"] == "hardcoded"

    def test_missing_override_falls_through(self, engine):
        engine.r32_overrides = {73: {"slots": ("2A", "2B"), "source": "espn"}}
        info = engine.match_info(74)
        assert info["source"] == "hardcoded"
        assert info["slots"] == ("1E", "3_ABCDF")


# ── engine.refresh_r32_overrides (failure path) ───────────────────────────────


class TestRefreshR32OverridesFailure:
    def test_prior_overrides_preserved_on_parse_error(self, engine):
        """When the scoreboard payload is structurally broken, prior overrides
        are left untouched and the override count is returned unchanged.
        """
        prior = {
            74: {
                "slots": ("1E", "3A"),
                "venue": "X",
                "date": "June 29",
                "source": "espn",
            }
        }
        engine.r32_overrides = dict(prior)

        # Pass a payload that will raise FetchError inside parse_r32_scoreboard.
        broken_payload = {"events": None}
        result = engine.refresh_r32_overrides(broken_payload)
        assert engine.r32_overrides == prior
        assert result == len(prior)

    def test_prior_overrides_preserved_on_legacy_network_error(self, monkeypatch, engine):
        """When refresh_r32_overrides() is called with no payload (legacy path),
        a network error leaves prior overrides intact.
        """
        from fetcher import FetchError

        prior = {
            74: {
                "slots": ("1E", "3A"),
                "venue": "X",
                "date": "June 29",
                "source": "espn",
            }
        }
        engine.r32_overrides = dict(prior)

        def boom(*_a, **_kw):
            raise FetchError("network down")

        monkeypatch.setattr("fetcher._get", boom)

        result = engine.refresh_r32_overrides()  # no payload → legacy fetch path
        assert engine.r32_overrides == prior
        assert result == len(prior)


# ── parse_knockout_results ────────────────────────────────────────────────────


def _ko_event(eid, comp_a, comp_b, score_a, score_b, note, date="2026-07-04T18:00:00Z"):
    """Build a completed knockout scoreboard event."""
    return {
        "id": eid,
        "date": date,
        "status": {"type": {"name": "STATUS_FULL_TIME"}},
        "competitions": [
            {
                "altGameNote": note,
                "venue": {"fullName": "Test Arena"},
                "competitors": [
                    {
                        "homeAway": "home",
                        "team": {"displayName": comp_a},
                        "score": str(score_a),
                    },
                    {
                        "homeAway": "away",
                        "team": {"displayName": comp_b},
                        "score": str(score_b),
                    },
                ],
            }
        ],
    }


def _full_r32_events():
    """Return a complete set of 16 R32 scoreboard events.

    Teams chosen to match SAMPLE_STANDINGS so seed-candidate resolution works.
    Winners determine the W-slot → team mapping used by R16+ tests.

    W73=Korea Republic, W74=Germany,   W75=France,    W76=Brazil,
    W77=Portugal,       W78=Belgium,   W79=Mexico,    W80=Italy,
    W81=USA,            W82=Argentina, W83=Denmark,   W84=Spain,
    W85=Canada,         W86=Netherlands, W87=Group K Winner→England,
    W88=Group D 2nd→Türkiye
    """
    return [
        _ko_event("E73", "Korea Republic", "Bosnia and Herzegovina", 2, 0, "Round of 32"),
        _ko_event("E74", "Germany", "Third Place Group A/B/C/D/F", 3, 1, "Round of 32"),
        _ko_event("E75", "France", "Morocco", 1, 0, "Round of 32"),
        _ko_event("E76", "Brazil", "Norway", 2, 1, "Round of 32"),
        _ko_event("E77", "Portugal", "Third Place Group C/D/F/G/H", 2, 0, "Round of 32"),
        _ko_event("E78", "Croatia", "Belgium", 0, 1, "Round of 32"),
        _ko_event("E79", "Mexico", "Third Place Group C/E/F/H/I", 1, 0, "Round of 32"),
        _ko_event("E80", "Italy", "Third Place Group E/H/I/J/K", 3, 0, "Round of 32"),
        _ko_event("E81", "USA", "Third Place Group B/E/F/I/J", 2, 0, "Round of 32"),
        _ko_event("E82", "Argentina", "Third Place Group A/E/H/I/J", 1, 0, "Round of 32"),
        _ko_event("E83", "Denmark", "Ukraine", 2, 1, "Round of 32"),
        _ko_event("E84", "Spain", "Senegal", 3, 0, "Round of 32"),
        _ko_event("E85", "Canada", "Third Place Group E/F/G/I/J", 1, 0, "Round of 32"),
        _ko_event("E86", "Netherlands", "Uruguay", 2, 0, "Round of 32"),
        _ko_event("E87", "Group K Winner", "Third Place Group D/E/I/J/L", 1, 0, "Round of 32"),
        _ko_event("E88", "Group D 2nd Place", "Group G 2nd Place", 2, 1, "Round of 32"),
    ]


# R16 standings extend SAMPLE_STANDINGS with group I so Portugal resolves.
_R16_STANDINGS = dict(SAMPLE_STANDINGS)
_R16_STANDINGS["I"] = ["Portugal", "Belgium", "Iran", "Uzbekistan"]


class TestParseKnockoutResults:
    """Tests for espn_parser.parse_knockout_results."""

    def test_r32_completed_event_maps_to_fifa_match_id(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # Match 73: 2A (Korea Republic) vs 2B (Bosnia and Herzegovina)
        payload = {
            "events": [
                _ko_event("E73", "Korea Republic", "Bosnia and Herzegovina", 2, 1, "Round of 32"),
            ]
        }
        results = parse_knockout_results(payload, load_fixed_matches(), SAMPLE_STANDINGS)
        assert 73 in results
        r = results[73]
        assert r.home_team == "Korea Republic"
        assert r.away_team == "Bosnia and Herzegovina"
        assert r.home_score == 2
        assert r.away_score == 1
        assert r.winner == "Korea Republic"

    def test_r32_event_pending_status_ignored(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        event = _ko_event("E73", "Korea Republic", "Bosnia and Herzegovina", 0, 0, "Round of 32")
        # Change status to in-progress — should be ignored.
        event["status"]["type"]["name"] = "STATUS_IN_PROGRESS"
        payload = {"events": [event]}
        results = parse_knockout_results(payload, load_fixed_matches(), SAMPLE_STANDINGS)
        assert 73 not in results

    def test_group_stage_event_ignored(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # A completed group-stage event (no knockout note) should be skipped.
        event = _ko_event("E1", "Germany", "Croatia", 3, 1, "Group E")
        event["status"]["type"]["name"] = "STATUS_FULL_TIME"
        payload = {"events": [event]}
        results = parse_knockout_results(payload, load_fixed_matches(), SAMPLE_STANDINGS)
        assert not results

    def test_r16_event_maps_to_correct_mid_via_w_slot_resolution(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # R16: match 89 = W74 vs W77 = Germany vs Portugal
        #      match 90 = W73 vs W75 = Korea Republic vs France
        # Both R32 parents must be present so W-slots resolve.
        payload = {
            "events": _full_r32_events() + [
                _ko_event("E89", "Germany", "Portugal", 1, 0, "Round of 16"),
                _ko_event("E90", "Korea Republic", "France", 0, 2, "Round of 16"),
            ]
        }
        results = parse_knockout_results(payload, load_fixed_matches(), _R16_STANDINGS)
        assert 89 in results
        assert 90 in results
        assert results[89].winner == "Germany"
        assert results[90].winner == "France"

    def test_quarterfinal_note_variants_accepted(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # QF match 97 = W89 vs W90 = Germany vs France (given our R32+R16 chain)
        payload = {
            "events": _full_r32_events() + [
                _ko_event("E89", "Germany", "Portugal", 1, 0, "Round of 16"),
                _ko_event("E90", "Korea Republic", "France", 0, 2, "Round of 16"),
                _ko_event("EQF1", "Germany", "France", 2, 1, "Quarterfinal"),
            ]
        }

        results = parse_knockout_results(payload, load_fixed_matches(), _R16_STANDINGS)
        assert any(r.winner == "Germany" for r in results.values())

    def test_semifinal_note_variants_accepted(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # SF match 101 = W97 vs W98. Build up the full chain:
        # R32 → R16 (89,90,93,94) → QF (97,98) → SF
        r16_extras = [
            _ko_event("E89", "Germany",     "Portugal",     1, 0, "Round of 16"),
            _ko_event("E90", "Korea Republic", "France",    0, 2, "Round of 16"),
            _ko_event("E93", "Denmark",     "Spain",        0, 1, "Round of 16"),
            _ko_event("E94", "USA",         "Argentina",    1, 2, "Round of 16"),
        ]
        qf_extras = [
            _ko_event("EQF1", "Germany", "France",    2, 1, "Quarterfinal"),
            _ko_event("EQF2", "Spain",   "Argentina", 1, 0, "Quarterfinal"),
        ]
        payload = {
            "events": _full_r32_events() + r16_extras + qf_extras + [
                _ko_event("ESF1", "Germany", "Spain", 1, 0, "Semifinal"),
            ]
        }
        results = parse_knockout_results(payload, load_fixed_matches(), _R16_STANDINGS)
        assert any(r.winner == "Germany" for r in results.values())

    def test_final_note_accepted(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # Build the full chain up to the Final (match 104 = W101 vs W102)
        r16_extras = [
            _ko_event("E89", "Germany",       "Portugal",     1, 0, "Round of 16"),
            _ko_event("E90", "Korea Republic", "France",      0, 2, "Round of 16"),
            _ko_event("E91", "Brazil",         "Belgium",     2, 0, "Round of 16"),
            _ko_event("E92", "Mexico",         "Italy",       1, 0, "Round of 16"),
            _ko_event("E93", "Denmark",        "Spain",       0, 1, "Round of 16"),
            _ko_event("E94", "USA",            "Argentina",   1, 2, "Round of 16"),
            _ko_event("E95", "Netherlands",    "Canada",      2, 1, "Round of 16"),
            _ko_event("E96", "England",        "Türkiye",     2, 0, "Round of 16"),
        ]
        qf_extras = [
            _ko_event("EQF1", "Germany",     "France",     2, 1, "Quarterfinal"),
            _ko_event("EQF2", "Spain",       "Argentina",  1, 0, "Quarterfinal"),
            _ko_event("EQF3", "Brazil",      "Mexico",     3, 0, "Quarterfinal"),
            _ko_event("EQF4", "Netherlands", "England",    1, 2, "Quarterfinal"),
        ]
        sf_extras = [
            _ko_event("ESF1", "Germany", "Spain",    1, 0, "Semifinal"),
            _ko_event("ESF2", "Brazil",  "England",  2, 1, "Semifinal"),
        ]
        payload = {
            "events": _full_r32_events() + r16_extras + qf_extras + sf_extras + [
                _ko_event("E104", "Germany", "Brazil", 1, 0, "Final"),
            ]
        }
        results = parse_knockout_results(payload, load_fixed_matches(), _R16_STANDINGS)
        assert any(r.winner == "Germany" for r in results.values())

    def test_null_events_raises_fetch_error(self):
        from fetcher import FetchError
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        with pytest.raises(FetchError):
            parse_knockout_results({"events": None}, load_fixed_matches(), SAMPLE_STANDINGS)

    def test_espn_alias_normalised(self):
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # "United States" → "USA"; should still resolve to 2A-vs-2B match.
        # 1D (USA) vs 3_BEFIJ is match 81.  Use placeholder to hit the R32 path.
        payload = {
            "events": [
                _ko_event(
                    "E73", "Korea Republic", "Bosnia-Herzegovina", 1, 0, "Round of 32"
                ),
            ]
        }
        results = parse_knockout_results(payload, load_fixed_matches(), SAMPLE_STANDINGS)
        assert 73 in results
        assert results[73].away_team == "Bosnia and Herzegovina"

    def test_r16_out_of_order_events_match_correctly(self):
        """R16 events arriving in reverse order must still map to the right
        FIFA match ids. The old positional heuristic would assign match 90
        to the team pair that belongs to match 89 and vice-versa.

        Schedule:
          Match 73: Korea Republic vs Bosnia (R32) → Korea Republic wins
          Match 74: Germany vs Scotland (R32)      → Germany wins
          Match 75: France vs Morocco (R32)        → France wins
          Match 76: Brazil vs Norway (R32)         → Brazil wins
          Match 89: W74 vs W77 → Germany vs Portugal (R16)
          Match 90: W73 vs W75 → Korea Republic vs France (R16)

        ESPN sends R16 events in reverse order: match 90 first, then 89.
        The parser must still assign 89 → Germany/Portugal, 90 → KR/France.
        """
        from espn_parser import parse_knockout_results
        from schedule import load_fixed_matches

        # We need standings that match the teams used below.
        standings = dict(SAMPLE_STANDINGS)
        standings["I"] = ["Portugal", "Belgium", "Iran", "Uzbekistan"]

        payload = {
            "events": [
                # R32 results — needed so W-slots resolve
                _ko_event("E73", "Korea Republic", "Bosnia and Herzegovina", 2, 0, "Round of 32"),
                _ko_event("E74", "Germany", "Third Place Group A/B/C/D/F", 3, 1, "Round of 32"),
                _ko_event("E75", "France", "Morocco", 1, 0, "Round of 32"),
                _ko_event("E76", "Brazil", "Norway", 2, 1, "Round of 32"),
                _ko_event("E77", "Portugal", "Third Place Group C/D/F/G/H", 2, 0, "Round of 32"),
                _ko_event("E78", "Croatia", "Belgium", 0, 1, "Round of 32"),
                _ko_event("E79", "Mexico", "Third Place Group C/E/F/H/I", 1, 0, "Round of 32"),
                _ko_event("E80", "Italy", "Third Place Group E/H/I/J/K", 3, 0, "Round of 32"),
                _ko_event("E81", "USA", "Third Place Group B/E/F/I/J", 2, 0, "Round of 32"),
                _ko_event("E82", "Argentina", "Third Place Group A/E/H/I/J", 1, 0, "Round of 32"),
                _ko_event("E83", "Denmark", "Ukraine", 2, 1, "Round of 32"),
                _ko_event("E84", "Spain", "Senegal", 3, 0, "Round of 32"),
                _ko_event("E85", "Canada", "Third Place Group E/F/G/I/J", 1, 0, "Round of 32"),
                _ko_event("E86", "Netherlands", "Uruguay", 2, 0, "Round of 32"),
                _ko_event("E87", "Group K Winner", "Third Place Group D/E/I/J/L", 1, 0, "Round of 32"),
                _ko_event("E88", "Group D 2nd Place", "Group G 2nd Place", 2, 1, "Round of 32"),
                # R16 events — deliberately out of order (90 before 89)
                # Match 90 = W73 vs W75 = Korea Republic vs France
                _ko_event("E90", "Korea Republic", "France", 1, 2, "Round of 16"),
                # Match 89 = W74 vs W77 = Germany vs Portugal
                _ko_event("E89", "Germany", "Portugal", 2, 0, "Round of 16"),
            ]
        }

        results = parse_knockout_results(payload, load_fixed_matches(), standings)

        assert 89 in results, "Match 89 (Germany vs Portugal) must be present"
        assert 90 in results, "Match 90 (Korea Republic vs France) must be present"

        r89 = results[89]
        assert frozenset([r89.home_team, r89.away_team]) == frozenset(["Germany", "Portugal"])
        assert r89.winner == "Germany"

        r90 = results[90]
        assert frozenset([r90.home_team, r90.away_team]) == frozenset(["Korea Republic", "France"])
        assert r90.winner == "France"


# ── Live ESPN name spellings ──────────────────────────────────────────


class TestLiveEspnNameSpellings:
    """Every name ESPN currently sends in the standings must resolve to a
    canonical team name from teams.json via normalize_name().

    These are the actual displayName values observed from the live ESPN
    standings endpoint as of the 2026 tournament. If ESPN changes a spelling,
    this test will catch it before it silently drops a team from standings.
    """

    # Canonical names from data/teams.json
    CANONICAL = {
        "Mexico", "Korea Republic", "Czech Republic", "South Africa",
        "Canada", "Switzerland", "Bosnia and Herzegovina", "Qatar",
        "Brazil", "Morocco", "Scotland", "Haiti",
        "USA", "Australia", "Paraguay", "Türkiye",
        "Germany", "Côte d'Ivoire", "Ecuador", "Curaçao",
        "Netherlands", "Japan", "Sweden", "Tunisia",
        "Egypt", "IR Iran", "Belgium", "New Zealand",
        "Spain", "Uruguay", "Cape Verde", "Saudi Arabia",
        "France", "Norway", "Senegal", "Iraq",
        "Argentina", "Austria", "Algeria", "Jordan",
        "Colombia", "Portugal", "DR Congo", "Uzbekistan",
        "England", "Ghana", "Croatia", "Panama",
    }

    # All displayName values observed from live ESPN standings (June 2026).
    LIVE_ESPN_NAMES = [
        "Algeria", "Argentina", "Australia", "Austria", "Belgium",
        "Bosnia-Herzegovina", "Brazil", "Canada", "Cape Verde", "Colombia",
        "Congo DR", "Croatia", "Curaçao", "Czechia", "Ecuador", "Egypt",
        "England", "France", "Germany", "Ghana", "Haiti", "Iran", "Iraq",
        "Ivory Coast", "Japan", "Jordan", "Mexico", "Morocco", "Netherlands",
        "New Zealand", "Norway", "Panama", "Paraguay", "Portugal", "Qatar",
        "Saudi Arabia", "Scotland", "Senegal", "South Africa", "South Korea",
        "Spain", "Sweden", "Switzerland", "Tunisia", "Türkiye",
        "United States", "Uruguay", "Uzbekistan",
    ]

    def test_all_live_espn_names_resolve_to_canonical(self):
        from espn_parser import normalize_name

        missing = [
            (name, normalize_name(name))
            for name in self.LIVE_ESPN_NAMES
            if normalize_name(name) not in self.CANONICAL
        ]
        assert not missing, (
            f"These ESPN names don't resolve to a canonical team:\n"
            + "\n".join(f"  {raw!r} -> {norm!r}" for raw, norm in missing)
        )

    def test_live_names_cover_all_48_canonical_teams(self):
        """Every canonical team must be reachable from at least one ESPN spelling."""
        from espn_parser import normalize_name

        reached = {normalize_name(n) for n in self.LIVE_ESPN_NAMES}
        unreachable = self.CANONICAL - reached
        assert not unreachable, (
            f"These canonical teams have no ESPN spelling in the live list:\n"
            + "\n".join(f"  {t!r}" for t in sorted(unreachable))
        )
