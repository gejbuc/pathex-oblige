"""
test_engine.py — Tests for the bracket engine core.

Focus areas:
  - Seed resolution (name, alias, seed shorthand)
  - Wildcard allocation: every valid 8-of-12 combination must produce a
    complete, unique 8-slot mapping
  - Path tracing: walks the bracket from R32 to the Final and returns
    sane round structure for a variety of seed positions
"""

from itertools import combinations

import pytest

from engine import FIFA2026BracketEngine
from schedule import load_fixed_matches


@pytest.fixture(scope="module")
def engine() -> FIFA2026BracketEngine:
    """Engine loaded from the pre-tournament draw snapshot.

    We construct it explicitly from data/teams.json so the test is independent
    of whatever live data happens to be in data/tournament.db.
    """
    from pathlib import Path

    from db import bootstrap_state

    project_root = Path(__file__).parent.parent
    test_db = project_root / "data" / "_test_engine_bootstrap.db"
    state = bootstrap_state(
        teams_json_path=project_root / "data" / "teams.json",
        db_path=test_db,
    )
    return FIFA2026BracketEngine(state=state)


# ── Seed resolution ────────────────────────────────────────────────────────────


def test_resolve_by_canonical_name(engine):
    assert engine.resolve_team_to_seed("Portugal") == "2K"
    assert engine.resolve_team_to_seed("Brazil") == "1C"
    assert engine.resolve_team_to_seed("Mexico") == "1A"


def test_resolve_by_alias(engine):
    assert (
        engine.resolve_team_to_seed("South Korea") == "2A"
    )  # alias for Korea Republic
    assert engine.resolve_team_to_seed("USA") == "1D"
    assert engine.resolve_team_to_seed("United States") == "1D"
    assert engine.resolve_team_to_seed("Iran") == "2G"  # alias for IR Iran
    assert engine.resolve_team_to_seed("Turkey") == "4D"  # alias for Türkiye


def test_resolve_by_seed_shorthand(engine):
    assert engine.resolve_team_to_seed("2K") == "2K"
    assert engine.resolve_team_to_seed("1a") == "1A"  # case-insensitive group letter


def test_resolve_unknown_returns_none(engine):
    assert engine.resolve_team_to_seed("Atlantis") is None
    assert engine.resolve_team_to_seed("") is None
    assert engine.resolve_team_to_seed("9Z") is None  # out of range


def test_seed_to_team_inverse(engine):
    """Every team in groups should round-trip through the seed."""
    for group_letter, teams in engine.group_standings.items():
        for pos, team in enumerate(teams):
            seed = f"{pos + 1}{group_letter}"
            assert engine.seed_to_team[seed] == team


# ── Wildcard allocation: the key thing that was broken before ─────────────────


GROUPS = "ABCDEFGHIJKL"


def test_default_wildcard_allocation_is_complete(engine):
    m = engine.get_wildcard_allocation(["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"])
    assert len(m) == 8
    # All 8 qualified seeds must appear exactly once
    assert set(m.values()) == {"3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"}


def test_all_495_combinations_produce_complete_unique_allocation(engine):
    """This is the regression test for the old greedy bug that returned 6 slots."""
    all_combos = list(combinations(GROUPS, 8))
    assert len(all_combos) == 495

    failures = []
    for combo in all_combos:
        seeds = ["3" + g for g in combo]
        m = engine.get_wildcard_allocation(seeds)
        if len(m) != 8:
            failures.append((combo, "short", m))
            continue
        expected = set(seeds)
        actual = set(m.values())
        if actual != expected:
            failures.append((combo, "wrong-set", m))
            continue
        if len(set(m.values())) != 8:
            failures.append((combo, "duplicates", m))

    assert not failures, f"{len(failures)} combinations failed: {failures[:3]}"


def test_wildcard_allocation_respects_slot_eligibility(engine):
    """For every assignment, each slot must be filled by an eligible group."""
    slot_eligible = {
        "3_ABCDF": set("ABCDF"),
        "3_CDFGH": set("CDFGH"),
        "3_CEFHI": set("CEFHI"),
        "3_EHIJK": set("EHIJK"),
        "3_BEFIJ": set("BEFIJ"),
        "3_AEHIJ": set("AEHIJ"),
        "3_EFGIJ": set("EFGIJ"),
        "3_DEIJL": set("DEIJL"),
    }
    # Test a handful of representative combinations
    for combo in [
        "ABCDEFGH",
        "ABCDEFIJ",
        "ABCEFGIK",
        "ABDEFIJK",
        "CDEFGHIJ",
    ]:
        seeds = ["3" + g for g in combo]
        m = engine.get_wildcard_allocation(seeds)
        assert len(m) == 8, f"{combo}: incomplete allocation {m}"
        for slot, seed in m.items():
            group = seed[1]
            assert group in slot_eligible[slot], (
                f"{combo}: slot {slot} filled by {group} "
                f"which is not in eligible set {slot_eligible[slot]}"
            )


def test_wildcard_allocation_is_deterministic(engine):
    """Same input must always produce the same output."""
    seeds = ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3I"]
    m1 = engine.get_wildcard_allocation(seeds)
    m2 = engine.get_wildcard_allocation(list(reversed(seeds)))  # order shouldn't matter
    assert m1 == m2


# ── Path tracing ───────────────────────────────────────────────────────────────


def test_path_for_top_seed_includes_all_rounds(engine):
    """A 1st-place team's path should walk R32 → R16 → QF → SF → Final."""
    rounds = engine.matches_2026
    # Brazil is 1C, plays in match 76
    assert 76 in rounds
    # Find a 1st-place team and trace
    seed = engine.resolve_team_to_seed("Brazil")
    r32 = engine.find_match_for_seed(seed)
    assert r32 is not None
    # Walk to the final
    current = f"W{r32}"
    visited = [r32]
    for _ in range(4):  # R16, QF, SF, Final = 4 more rounds
        nxt = engine.find_match_for_winner(current)
        assert nxt is not None, f"Path broke at {current}"
        visited.append(nxt)
        current = f"W{nxt}"
    assert len(visited) == 5
    assert visited[-1] == 104  # The Final


def test_find_match_for_winner_walks_correct_bracket(engine):
    """W73 (winner of match 73) should feed into a Round of 16 match."""
    nxt = engine.find_match_for_winner("W73")
    assert nxt is not None
    match = engine.matches_2026[nxt]
    assert match["stage"] == "Round of 16"
    assert "W73" in match["slots"]


def test_rich_opponent_label_resolves_known_seed(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # 2K = Portugal; an opponent slot pointing at 1E should resolve
    label = engine.rich_opponent_label("1E", wm)
    assert "Germany" in label  # Group E, position 1


def test_rich_opponent_label_resolves_wildcard_via_lookup(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # 3_ABCDF maps to one of the 3rd-place qualifiers
    wm_slot = next(iter(wm))
    label = engine.rich_opponent_label(wm_slot, wm)
    # Should contain a 3rd-place marker
    assert "3rd" in label or "TBD" in label


def test_path_trace_for_third_place_team_uses_wildcard_slot(engine):
    """A 3rd-place team in a group should map to a wildcard slot, not a direct R32 match."""
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # Find which slot maps to group A's 3rd place
    a_slot = next(slot for slot, seed in wm.items() if seed == "3A")
    r32 = engine.find_match_for_seed(a_slot)
    assert r32 is not None
    # The match's slots should include our wildcard slot
    assert a_slot in engine.matches_2026[r32]["slots"]


# ── Data integrity ─────────────────────────────────────────────────────────────


def test_all_48_teams_loaded(engine):
    total = sum(len(v) for v in engine.group_standings.values())
    assert total == 48
    assert len(engine.group_standings) == 12


def test_all_knockout_matches_loaded():
    matches = load_fixed_matches()
    assert len(matches) == 32  # matches 73-104 inclusive
    assert set(matches.keys()) == set(range(73, 105))


def test_wildcard_lookup_table_covers_all_495(engine):
    """The precomputed lookup should have exactly 495 entries."""
    assert len(engine._wildcard_lookup) == 495


# ── Wildcard simplification (the "1X beats 3rd" heuristic) ─────────────────────


def test_wildcard_to_top_seed_mapping_covers_all_eight_slots(engine):
    """Every wildcard slot should have a 1X opponent mapped."""
    assert len(engine._wildcard_to_top_seed) == 8
    # Sanity: the RULES.md set: A, B, D, E, G, I, K, L are the 1X winners
    # paired with wildcard 3rd-place opponents.
    assert set(engine._wildcard_to_top_seed.values()) == {
        "1A",
        "1B",
        "1D",
        "1E",
        "1G",
        "1I",
        "1K",
        "1L",
    }


def test_collapse_wildcard_resolves_to_top_seed(engine):
    """Without user_seed context, a collapsed wildcard resolves to its 1X."""
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # 3_ABCDF is paired with 1E (Germany) in match 74
    collapsed = engine.rich_opponent_label("3_ABCDF", wm, collapse_wildcards=True)
    full = engine.rich_opponent_label("3_ABCDF", wm, collapse_wildcards=False)
    assert "Germany" in collapsed
    assert "3rd" in full  # full view shows "(3rd, Group X)" suffix
    assert "3rd" not in collapsed


def test_collapse_keeps_concrete_3x_when_user_is_the_1x(engine):
    """A 1X asking their own path should see the 3X wildcard opponent,
    not a 'vs <themselves>' label.
    """
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # Germany is 1E — its R32 wildcard slot is 3_ABCDF. Collapsed, this
    # should fall back to the concrete 3X resolution (Scotland in this combo).
    label = engine.rich_opponent_label(
        "3_ABCDF", wm, collapse_wildcards=True, user_seed="1E"
    )
    assert "Germany" not in label
    assert "3rd" in label  # the 3X fallback renders the "(3rd, Group X)" suffix


def test_collapse_does_not_duplicate_same_team_in_w_slot(engine):
    """When a 1X and the wildcard it beats both resolve to the same team,
    the W-slot rendering should not produce 'X or X'.

    In the new design, `collapse_wildcards` only affects depth-0 R32
    opponents. Inside W-slot recursion, the wildcard always materializes as
    its concrete 3X, so W77 (1I vs 3_CDFGH) renders as
    "France or <3X team>" — not just "France". The de-duplication guard
    in rich_opponent_label still suppresses the case where both sides
    happen to resolve to the *same* concrete team.
    """
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    label = engine.rich_opponent_label("W77", wm, collapse_wildcards=True)
    assert "France" in label
    # Should not produce a literal "France or France" duplication.
    assert "France  or  France" not in label


def test_collapse_preserves_genuine_2v2_uncertainty(engine):
    """Matches without wildcards should still show 'or' branches when collapsed."""
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # W73 is 2A vs 2B — a genuine 2v2 match with no wildcard involved.
    label_full = engine.rich_opponent_label("W73", wm, collapse_wildcards=False)
    label_simp = engine.rich_opponent_label("W73", wm, collapse_wildcards=True)
    assert "  or  " in label_full
    assert "  or  " in label_simp  # unchanged by simplification


def test_collapse_only_affects_depth_zero(engine):
    """`collapse_wildcards` should fire at the immediate R32 slot but NOT
    propagate into W-slot recursion. A 1X's R32 (1X vs 3_XXXXX) is
    collapsed to just the 1X; the deeper R16/QF/etc. should still show
    the full "X or Y" tree so the user can see the 4 / 8 / 16-option growth.
    """
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # Germany's R32 (match 74) is 1E vs 3_ABCDF. With collapse, the
    # opponent should resolve to "Germany" — but the user_seed guard kicks
    # in (Germany is the user), so we get the 3X concrete name instead.
    ger_label = engine.rich_opponent_label(
        "3_ABCDF", wm, collapse_wildcards=True, user_seed="1E"
    )
    assert "Germany" not in ger_label
    assert "3rd" in ger_label  # the 3X fallback

    # USA's R32 (match 81) is 1D vs 3_BEFIJ. From USA's perspective,
    # the collapse target is themselves — so the 3X fallback fires.
    # From a *different* user's perspective, the same slot collapses to
    # USA. Either way, the *opponent* the other team sees is just USA.
    usa_label = engine.rich_opponent_label(
        "3_BEFIJ", wm, collapse_wildcards=True, user_seed="1D"
    )
    assert "USA" not in usa_label  # user_seed guard
    assert "3rd" in usa_label

    # From a non-involved user (e.g. Portugal = 2K), the same slot
    # collapses to USA. No 'or' chain.
    usa_label_for_portugal = engine.rich_opponent_label(
        "3_BEFIJ", wm, collapse_wildcards=True, user_seed="2K"
    )
    assert "USA" in usa_label_for_portugal
    assert "  or  " not in usa_label_for_portugal

    # W84 is on the R16 path for 2K; it's a 1H vs 2J match (no wildcard),
    # so it shows a genuine 2-option chain regardless of collapse.
    w84_label = engine.rich_opponent_label(
        "W84", wm, collapse_wildcards=True, user_seed="2K"
    )
    assert "  or  " in w84_label


def test_collapse_full_mode_differs_on_wildcard_match(engine):
    """End-to-end: the API's `view` param should switch the response shape
    and the per-round `default` / `options` fields. The engine always
    returns the full options list; `view=top` is the new default that
    surfaces the top-FIFA-ranked team as `default`.
    """
    from path_builder import build_path_data

    top = build_path_data(
        "Portugal",
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"],
        engine,
        view="top",
    )
    full = build_path_data(
        "Portugal",
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"],
        engine,
        view="full",
    )
    assert top["view"] == "top"
    assert full["view"] == "full"

    # The structured options are the same in both modes — `view` only
    # controls the UI, not the engine. The difference shows up in
    # `default` (always a single name) and the response metadata.
    for t, f in zip(top["rounds"], full["rounds"]):
        assert set(t["opponent"]["options"]) == set(f["opponent"]["options"])
        # The default is one of the options in both modes.
        assert t["opponent"]["default"] in t["opponent"]["options"]
        assert f["opponent"]["default"] in f["opponent"]["options"]


def test_api_path_collapse_wildcards_query_param():
    """The API should accept collapse_wildcards and surface the result."""
    from fastapi.testclient import TestClient

    from api import app

    client = TestClient(app)
    r1 = client.get(
        "/api/path", params={"team": "Portugal", "collapse_wildcards": "true"}
    )
    r2 = client.get(
        "/api/path", params={"team": "Portugal", "collapse_wildcards": "false"}
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["wildcards_collapsed"] is True
    assert r2.json()["wildcards_collapsed"] is False


# ── Structured opponent options (the 1, 2, 4, 8, 16 pattern) ────────────────────


def test_enumerate_options_concrete_seed_returns_single_team(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # 1E = Germany
    opts = engine.enumerate_opponent_options("1E", wm)
    assert opts == ["Germany"]


def test_enumerate_options_wildcard_returns_resolved_3x(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # 3_ABCDF → one of A/B/C/D/F's 3rd-place teams. We don't hardcode which
    # group fills it (the solver is deterministic but couples to the slot
    # eligibility map); we just assert the resolved team is in the eligible
    # set and matches the wildcard map.
    slot = "3_ABCDF"
    resolved_seed = wm[slot]  # e.g. "3C"
    opts = engine.enumerate_opponent_options(slot, wm)
    assert len(opts) == 1
    expected_name = engine.seed_to_team[resolved_seed]
    assert opts[0] == expected_name
    # The resolved team's group must be in the slot's eligibility set.
    assert resolved_seed[1] in set("ABCDF")


def test_enumerate_options_w_slot_is_union_of_both_sides(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # W73 = 2A vs 2B → Korea Republic or Switzerland
    opts = engine.enumerate_opponent_options("W73", wm)
    assert set(opts) == {"Korea Republic", "Switzerland"}


def test_portugal_path_grows_1_2_4_8_16(engine):
    """Portugal's knockout path fans out: 1, 2, 4, 8, 16 possible opponents.

    This is the contract the UI relies on. R32 is a concrete 2v2 (1 option);
    R16 is a 2v2 (2 options); QF chains two W-slots with one wildcard each
    (4 options); SF doubles again (8); Final doubles again (16).
    """
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    seed = engine.resolve_team_to_seed("Portugal")
    r32 = engine.find_match_for_seed(seed)
    # First, the R32 match itself: count the *opponent* of seed in match 83.
    r32_match = engine.matches_2026[r32]
    r32_opp = (
        r32_match["slots"][1]
        if r32_match["slots"][0] == seed
        else r32_match["slots"][0]
    )
    assert len(engine.enumerate_opponent_options(r32_opp, wm)) == 1

    # Then the rest of the path: each round's opponent is the W-slot *not*
    # containing the user's previous-round winner.
    current = f"W{r32}"
    expected_counts = [2, 4, 8, 16]
    for expected in expected_counts:
        match_id = engine.find_match_for_winner(current)
        assert match_id is not None
        match = engine.matches_2026[match_id]
        s1, s2 = match["slots"]
        opp_slot = s2 if s1 == current else s1
        opts = engine.enumerate_opponent_options(opp_slot, wm)
        assert len(opts) == expected, (
            f"Expected {expected} options at {match['stage']} for Portugal, "
            f"got {len(opts)}: {opts}"
        )
        current = f"W{match_id}"


def test_default_opponent_picks_highest_fifa_rank(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # Portugal's QF opponent set: USA, Bosnia and Herzegovina, Egypt,
    # Czech Republic. The FIFA ranking default should be USA (rank 11)
    # over Egypt (30), Czech Republic (36), Bosnia (44).
    opts = engine.enumerate_opponent_options("W94", wm)
    default = engine.default_opponent(opts, user_seed="2K")
    assert default == "USA"


def test_default_opponent_excludes_user_themselves(engine):
    wm = engine.get_wildcard_allocation(
        ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]
    )
    # From USA's perspective, USA itself shouldn't be the default.
    # Even if USA is in the option set (it shouldn't be in practice for
    # Portugal's QF, but let's verify the guard works for a synthetic case).
    default = engine.default_opponent(["USA", "Brazil", "France"], user_seed="1D")
    assert default != "USA"
    # The highest-ranked non-USA team in our snapshot is Argentina (1),
    # then France (2), then Brazil (5). France < Brazil, so default is France.
    assert default == "France"


def test_default_opponent_falls_back_when_user_is_only_option(engine):
    # Edge case: only one option and it's the user. Return it (caller
    # is responsible for swapping in a "__SELF__" marker).
    default = engine.default_opponent(["Germany"], user_seed="1E")
    assert default == "Germany"


def test_api_path_view_query_param_switches_default_visibility():
    from fastapi.testclient import TestClient

    from api import app

    client = TestClient(app)
    r_top = client.get("/api/path", params={"team": "Portugal", "view": "top"})
    r_full = client.get("/api/path", params={"team": "Portugal", "view": "full"})
    assert r_top.status_code == 200
    assert r_full.status_code == 200
    assert r_top.json()["view"] == "top"
    assert r_full.json()["view"] == "full"
    # R32 is always a single certain opponent. The remaining rounds have
    # 1+ options in view=full, with counts varying by live state: in the
    # pre-tournament case it's [1, 2, 4, 8, 16], and after the group stage
    # the wildcard set has resolved so the counts collapse accordingly.
    rounds = r_full.json()["rounds"]
    counts = [r["opponent"]["count"] for r in rounds]
    assert counts[0] == 1
    assert all(c >= 1 for c in counts)
    # Rounds beyond R32 must be either "certain" (count==1) or genuinely
    # uncertain (count>1). Never zero.
    assert all(c >= 1 for c in counts)
    # Sanity: with 5 rounds, we should always have at least 5 entries.
    assert len(counts) == 5


def test_api_path_invalid_view_returns_400():
    from fastapi.testclient import TestClient

    from api import app

    client = TestClient(app)
    r = client.get("/api/path", params={"team": "Portugal", "view": "bogus"})
    assert r.status_code == 400
    assert "view" in r.json()["error"]


def test_api_rankings_endpoint_returns_team_ranks():
    from fastapi.testclient import TestClient

    from api import app

    client = TestClient(app)
    r = client.get("/api/rankings")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, dict)
    # Should have at least the 48 qualified teams
    assert len(data) >= 48
    # Argentina is the top-ranked team in our snapshot.
    assert data["Argentina"] == 1
    # Lower number = stronger. Brazil (5) is stronger than USA (11).
    assert data["Brazil"] < data["USA"]
