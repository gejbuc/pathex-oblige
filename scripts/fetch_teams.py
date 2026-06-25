#!/usr/bin/env python3
"""
fetch_teams.py — Sync teams.json with live 2026 World Cup standings.

Data source: ESPN public API (no key, no paywall)
  GET https://site.api.espn.com/apis/v2/sports/soccer/fifa.world/standings
  Returns all 12 groups with live rank order — updates after every match.

Usage
-----
    python scripts/fetch_teams.py             # fetch + write data/teams.json
    python scripts/fetch_teams.py --dry-run   # print result without writing
"""

import json
import sys
import urllib.request
import urllib.error
from datetime import date
from pathlib import Path

# ── Config ─────────────────────────────────────────────────────────────────────
ESPN_URL    = "https://site.api.espn.com/apis/v2/sports/soccer/fifa.world/standings"
OUTPUT_FILE = Path(__file__).parent.parent / "data" / "teams.json"

# ESPN uses different names for some teams — map to our canonical set
ESPN_NAME_MAP: dict[str, str] = {
    "Ivory Coast":    "Côte d'Ivoire",
    "Iran":           "IR Iran",
    "South Korea":    "Korea Republic",
    "Bosnia-Herzegovina": "Bosnia and Herzegovina",
    "Congo DR":       "DR Congo",
    "United States":  "USA",
    "Czechia":        "Czech Republic",
}

# Aliases used by the bracket engine for team-name lookups
TEAM_ALIASES: dict[str, list[str]] = {
    "USA":                    ["United States", "United States of America", "US"],
    "Korea Republic":         ["South Korea"],
    "Czech Republic":         ["Czechia"],
    "Bosnia and Herzegovina": ["Bosnia-Herzegovina", "Bosnia & Herzegovina", "Bosnia"],
    "Côte d'Ivoire":          ["Ivory Coast"],
    "IR Iran":                ["Iran"],
    "Türkiye":                ["Turkey"],
    "DR Congo":               ["Democratic Republic of Congo", "Congo DR", "DRC"],
}

# Verified static fallback — official FIFA draw Dec 5 2025, confirmed vs live data
STATIC_FALLBACK = {
    "_source": "Static fallback — official FIFA draw Dec 5 2025, verified June 2026",
    "_last_updated": "2026-06-24",
    "groups": {
        "A": ["Mexico",      "Korea Republic",         "Czech Republic",        "South Africa"],
        "B": ["Canada",      "Switzerland",             "Bosnia and Herzegovina", "Qatar"],
        "C": ["Brazil",      "Morocco",                 "Scotland",              "Haiti"],
        "D": ["USA",         "Australia",               "Paraguay",              "Türkiye"],
        "E": ["Germany",     "Côte d'Ivoire",           "Curaçao",               "Ecuador"],
        "F": ["Netherlands", "Japan",                   "Sweden",                "Tunisia"],
        "G": ["Egypt",       "IR Iran",                 "Belgium",               "New Zealand"],
        "H": ["Spain",       "Uruguay",                 "Cape Verde",            "Saudi Arabia"],
        "I": ["France",      "Norway",                  "Senegal",               "Iraq"],
        "J": ["Argentina",   "Austria",                 "Algeria",               "Jordan"],
        "K": ["Colombia",    "Portugal",                "DR Congo",              "Uzbekistan"],
        "L": ["England",     "Ghana",                   "Croatia",               "Panama"],
    },
    "team_aliases": TEAM_ALIASES,
}

# ── Fetch ───────────────────────────────────────────────────────────────────────

def fetch_groups() -> dict[str, list[str]]:
    """
    Pull all 12 groups from the ESPN standings API.
    Returns {"A": ["Mexico", "Korea Republic", ...], ...}
    sorted by current live rank (1st → 4th).
    """
    req = urllib.request.Request(
        ESPN_URL,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())

    groups: dict[str, list[str]] = {}

    for child in data["children"]:
        # "Group A" → "A"
        group_label = child["name"].replace("Group ", "").strip()
        entries = child["standings"]["entries"]

        # Each entry has a stats list; find the "rank" stat
        def get_rank(entry: dict) -> int:
            for stat in entry.get("stats", []):
                if stat.get("name") == "rank":
                    return int(stat["value"])
            return 99

        ranked = sorted(entries, key=get_rank)

        teams = []
        for entry in ranked:
            raw_name = entry["team"]["displayName"]
            canonical = ESPN_NAME_MAP.get(raw_name, raw_name)
            teams.append(canonical)

        groups[group_label] = teams

    return groups


# ── Main ────────────────────────────────────────────────────────────────────────

def main() -> None:
    dry_run = "--dry-run" in sys.argv

    print("Fetching live standings from ESPN (no key required)…")
    try:
        groups = fetch_groups()

        total = sum(len(v) for v in groups.values())
        print(f"  ✓ Fetched {len(groups)} groups, {total} teams")

        if total != 48:
            print(f"  ⚠  Expected 48 teams, got {total} — check the response!")

        # Print a quick preview
        for g, teams in sorted(groups.items()):
            print(f"  {g}: {', '.join(teams)}")

        teams_data = {
            "_source": "ESPN public standings API (site.api.espn.com) — no key required",
            "_last_updated": date.today().isoformat(),
            "groups": groups,
            "team_aliases": TEAM_ALIASES,
        }

    except Exception as exc:
        print(f"  ✗ Fetch failed: {exc}")
        print("  → Using verified static fallback.")
        teams_data = STATIC_FALLBACK

    output = json.dumps(teams_data, ensure_ascii=False, indent=2)

    if dry_run:
        print("\n── teams.json preview (dry-run, not written) ──")
        print(output)
    else:
        OUTPUT_FILE.write_text(output, encoding="utf-8")
        print(f"\n✓ Written to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
