"""
cli.py — Command-line interface for the 2026 World Cup Path Explorer.

Usage:
    python src/cli.py <team> [--interactive] [3A 3B ...]

Examples:
    python src/cli.py Portugal
    python src/cli.py France --interactive
    python src/cli.py Mexico 3A 3B 3C 3D 3E 3F 3G 3H
"""

from __future__ import annotations

import sys
from typing import Dict, List, Tuple

from engine import FIFA2026BracketEngine
from flags import get_flag, ROUND_STYLE

_DEFAULT_WILDCARDS = ["3A", "3B", "3C", "3D", "3E", "3F", "3G", "3H"]


def trace_team_path(
    engine: FIFA2026BracketEngine,
    seed_or_name: str,
    qualified_wildcards: List[str],
    interactive: bool = False,
) -> None:
    seed = engine.resolve_team_to_seed(seed_or_name)
    if not seed:
        print(f"\n  ✗  Unknown team: '{seed_or_name}'")
        print("     Try a name like 'Portugal' or a seed like '2K'.\n")
        sys.exit(1)

    team_name = engine.seed_to_team.get(seed, seed)
    flag = get_flag(team_name)
    wildcard_map = engine.get_wildcard_allocation(qualified_wildcards)

    # ── Header ────────────────────────────────────────────────────────────────
    width = 58
    print()
    print("┌" + "─" * width + "┐")
    title = f"  {flag}  {team_name.upper()}  —  ROAD TO THE FINAL"
    print(f"│{title:<{width}}│")
    print("├" + "─" * width + "┤")

    # ── Find R32 match ────────────────────────────────────────────────────────
    r32_match_id = engine.find_match_for_seed(seed)
    if r32_match_id is None:
        for wc_slot, wc_seed in wildcard_map.items():
            if wc_seed == seed:
                r32_match_id = engine.find_match_for_seed(wc_slot)
                break

    if r32_match_id is None:
        print(f"│  {team_name} did not qualify for the knockout stage      │")
        print("└" + "─" * width + "┘")
        return

    current_winner_slot = f"W{r32_match_id}"
    rows: List[Tuple[str, str, str, str, str]] = []  # (short_label, emoji, opp_label, city, date)

    # ── Walk the bracket ──────────────────────────────────────────────────────
    for round_num in range(6):
        match_id = r32_match_id if round_num == 0 else engine.find_match_for_winner(current_winner_slot)
        if match_id is None:
            break

        match = engine.matches_2026[match_id]
        stage = match.get("stage", "")
        s1, s2 = match["slots"]

        # Identify opponent slot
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

        opp_label = engine.rich_opponent_label(opp_slot, wildcard_map)
        short_label, emoji = ROUND_STYLE.get(stage, (stage[:4], "  "))
        rows.append((short_label, emoji, opp_label, match["city"], match["date"]))

        # Interactive mode: ask who wins each subsequent match
        if interactive and round_num > 0:
            print(f"│  {emoji}{short_label}  vs  {opp_label[:40]:<40}│")
            while True:
                choice = input(f"\n  Who wins?  [1] {team_name}   [2] {opp_label.split('  ')[0]}: ").strip()
                if choice in ("1", "2"):
                    break
            if choice == "2":
                opp_display = opp_label.split("  ")[0].strip()
                print(f"\n  {flag} {team_name} eliminated by {opp_display}. What a run.\n")
                return

        current_winner_slot = f"W{match_id}"
        if stage == "Final":
            break

    # ── Print all rows (non-interactive) ─────────────────────────────────────
    if not interactive:
        for short_label, emoji, opp_label, city, date in rows:
            opp_clean = opp_label.split("  (")[0].strip()
            if len(opp_clean) > 36:
                opp_clean = opp_clean[:33].rstrip() + "…"
            print(f"│  {emoji}{short_label}  vs  {opp_clean}")
            print(f"│       📍 {city}  ·  {date}")
            if short_label.strip() != "FINAL":
                print("│")

    # ── Footer ────────────────────────────────────────────────────────────────
    print("├" + "─" * width + "┤")
    if rows:
        _, _, final_opp, _, _ = rows[-1]
        final_opp_clean = final_opp.split("  (")[0].split("  or  ")[0].strip()
        final_opp_clean = final_opp_clean.replace("/", " or ").strip()
        print(f"│  🏆  Best case: {flag} {team_name}  vs  {final_opp_clean}")
        print(f"│      in New York  ·  July 19, 2026")
    print("└" + "─" * width + "┘")
    print()


def _parse_args(argv: List[str]):
    interactive = False
    team_input = None
    wildcard_args: List[str] = []

    for arg in argv[1:]:
        if arg in ("--interactive", "-i"):
            interactive = True
        elif team_input is None:
            team_input = arg
        else:
            wildcard_args.append(arg)

    return team_input, interactive, wildcard_args


def main() -> None:
    team_input, interactive, wildcard_args = _parse_args(sys.argv)

    if not team_input:
        print("\nUsage: python src/cli.py <team> [--interactive] [3A 3B ...]")
        print("  examples:  Portugal    Mexico    'Korea Republic'    2K    1A\n")
        sys.exit(1)

    # Pad wildcard list to 8 using alphabetical defaults
    wildcards = list(wildcard_args) if wildcard_args else list(_DEFAULT_WILDCARDS)
    for wc in _DEFAULT_WILDCARDS:
        if wc not in wildcards and len(wildcards) < 8:
            wildcards.append(wc)

    engine = FIFA2026BracketEngine()
    trace_team_path(engine, team_input, wildcards, interactive)


if __name__ == "__main__":
    main()
