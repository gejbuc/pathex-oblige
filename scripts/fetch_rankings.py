"""
fetch_rankings.py — Refresh data/fifa_rankings.json from FIFA's public rankings page.

Source: https://inside.fifa.com/fifa-world-ranking/men

This is best-effort. The FIFA page is server-rendered React and the team order
is embedded in the HTML, so we parse the public page directly. On failure we
log a warning and leave the existing file untouched.

Run:
    python scripts/fetch_rankings.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

_RANKINGS_URL = "https://inside.fifa.com/fifa-world-ranking/men"
_HERE = Path(__file__).parent
_PROJECT_ROOT = _HERE.parent
_OUT = _PROJECT_ROOT / "data" / "fifa_rankings.json"


def _http_get(url: str, timeout: float = 15.0) -> str:
    """Plain stdlib GET — no extra dependency."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; fifa-path-explorer/1.0)",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def _parse_rankings_html(html: str) -> dict[str, int]:
    """Extract {team_name: rank} from the FIFA rankings page.

    The page is React-rendered but the static fallback HTML still contains
    a list of `<a class="fi-ranking__team" data-team-id="..." ><span>Country</span></a>`
    blocks, each followed by a rank. We tolerate the exact structure changing
    by trying a handful of common patterns.
    """
    teams: dict[str, int] = {}

    # Pattern 1: explicit rank + team name in a known shape
    # e.g. <td class="fi-table__rank">1</td> ... <a ...>Argentina</a>
    pat1 = re.compile(
        r'class="fi-table__rank"[^>]*>\s*(\d+)\s*</td>.*?class="fi-table__team"[^>]*>\s*([^<]+?)\s*</',
        re.DOTALL,
    )
    for rank, name in pat1.findall(html):
        teams[name.strip()] = int(rank)

    if teams:
        return teams

    # Pattern 2: data-rank attribute + team name
    pat2 = re.compile(
        r'data-rank="(\d+)"[^>]*>\s*<[^>]+>\s*([^<]{2,40}?)\s*<',
        re.DOTALL,
    )
    for rank, name in pat2.findall(html):
        teams[name.strip()] = int(rank)

    if teams:
        return teams

    # Pattern 3: ranking card list - "1 Argentina", "2 France", etc.
    pat3 = re.compile(
        r">\s*(\d+)\s*</[a-z]+>\s*<[^>]+>\s*<[^>]+>\s*([A-Z][A-Za-z\u00C0-\u017F\s.&-]{2,40}?)\s*<",
    )
    for rank, name in pat3.findall(html):
        n = name.strip()
        if n not in teams:
            teams[n] = int(rank)

    return teams


def _normalize(name: str) -> str:
    """Match a FIFA-page name to our canonical team names where they differ."""
    overrides = {
        "USA": "USA",
        "United States": "USA",
        "IR Iran": "IR Iran",
        "Iran": "IR Iran",
        "Korea Republic": "Korea Republic",
        "South Korea": "Korea Republic",
        "Türkiye": "Türkiye",
        "Turkey": "Türkiye",
        "Côte d'Ivoire": "Côte d'Ivoire",
        "Ivory Coast": "Côte d'Ivoire",
        "DR Congo": "DR Congo",
        "Congo DR": "DR Congo",
        "Bosnia and Herzegovina": "Bosnia and Herzegovina",
        "Bosnia & Herzegovina": "Bosnia and Herzegovina",
        "Czechia": "Czech Republic",
        "Czech Republic": "Czech Republic",
    }
    return overrides.get(name, name)


def main() -> int:
    print(f"Fetching rankings from {_RANKINGS_URL}…")
    try:
        html = _http_get(_RANKINGS_URL)
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"  ✗ Network error: {exc}", file=sys.stderr)
        print("  Leaving existing rankings file in place.", file=sys.stderr)
        return 1

    raw = _parse_rankings_html(html)
    if not raw:
        print(
            "  ✗ Could not parse rankings from the page (layout may have changed).",
            file=sys.stderr,
        )
        print("  Leaving existing rankings file in place.", file=sys.stderr)
        return 1

    normalized = {_normalize(n): r for n, r in raw.items()}
    payload = {
        "_source": _RANKINGS_URL,
        "_last_updated": date.today().isoformat(),
        "_note": "Lower = stronger. Refresh with: python scripts/fetch_rankings.py",
        **normalized,
    }
    _OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  ✓ Wrote {len(normalized)} teams to {_OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
