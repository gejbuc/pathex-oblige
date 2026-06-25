# 2026 World Cup Bracket Explorer

Ever wondered: *if Argentina wins their group, what cities do they travel to — and who do they face along the way?* That's exactly what this tool answers.

Pick any team and it maps out their entire potential knockout stage journey using the real official FIFA 2026 schedule — match dates, host cities, and opponents all included.

---

## Two Ways to Use It

### Web UI
Start the server and open it in your browser:

```
uvicorn src.api:app --reload --port 8000
```

Then visit `http://localhost:8000` — pick a team from the dropdown and explore their path. Shareable links included.

### CLI
You need Python installed. Then run:

```
python src/cli.py <team>
```

You can use a team name or a group seed — both work:

```
python src/cli.py Mexico
python src/cli.py Portugal
python src/cli.py 1A
```

**Simple mode** — shows the full path assuming top seeds win:
```
python src/cli.py France
```

**Interactive mode** — you pick the winner at each step:
```
python src/cli.py France --interactive
```

---

## The 2026 Groups

All 48 teams, 12 groups:

| Group | Teams |
|-------|-------|
| A | Mexico, Korea Republic, Czech Republic, South Africa |
| B | Canada, Switzerland, Bosnia and Herzegovina, Qatar |
| C | Brazil, Morocco, Scotland, Haiti |
| D | USA, Australia, Paraguay, Türkiye |
| E | Germany, Côte d'Ivoire, Ecuador, Curaçao |
| F | Netherlands, Japan, Sweden, Tunisia |
| G | Egypt, IR Iran, Belgium, New Zealand |
| H | Spain, Uruguay, Cape Verde, Saudi Arabia |
| I | France, Norway, Senegal, Iraq |
| J | Argentina, Austria, Algeria, Jordan |
| K | Colombia, Portugal, DR Congo, Uzbekistan |
| L | England, Ghana, Croatia, Panama |

---

## Seeds Explained

Each team gets a seed based on how they finish in their group:

- `1A` = Group A winner = Mexico
- `2A` = Group A runner-up
- `3A` = Group A third-place (may or may not qualify for knockouts)

You can use either the seed (`1K`) or the team name (`Portugal`) — the engine handles both.

---

## Keeping the Data Fresh

Team and group data lives in `data/teams.json`. To sync it with the latest live standings during the tournament, run:

```
python scripts/fetch_teams.py
```

Pulls from the ESPN public standings API — no key required. Falls back to the verified static data if the fetch fails.

The wildcard slot allocations (which 3rd-place team ends up in which R32 match) are precomputed for all 495 valid 8-of-12 combinations and stored in `data/wildcards_2026.json`. Regenerate with:

```
python scripts/generate_wildcards.py
```

---

## Running the Tests

The test suite covers the bracket engine, API contract, and error handling. From the project root:

```
pytest
```

53 tests run in under a second. The wildcard test exercises all 495 valid third-place combinations to guarantee a complete, unique slot allocation for every input.

---

## Default vs Full View

The web UI shows a **simplified path** by default: each round's opponent block
surfaces a single **top-FIFA-ranked** team from the full set of possible
opponents. The full set is always returned in the response (`opponent.options`),
so the UI can flip into a **full view** to show every possible team.

The number of possible opponents grows like this as you go deeper into the
bracket:

- **Round of 32** — 1 team (your concrete R32 opponent)
- **Round of 16** — 2 teams (one W-slot × two concrete slots)
- **Quarter-final** — 4 teams (two wildcard slots chain together)
- **Semi-final** — 8 teams
- **Final** — 16 teams

The top-rank default uses the official FIFA men's ranking (snapshot in
`data/fifa_rankings.json`). Refresh it with:

```
python scripts/fetch_rankings.py
```

Switch views from the toggle bar below the path, or from the URL:
`?view=full` (always expand all the option chips) or `?view=top` (the
default — show just the top-rank pick per round). The legacy `?full=1` is
still accepted.

API users can pick the view directly:

```
GET /api/path?team=Portugal&view=full
GET /api/path?team=Portugal&view=top     # default
```

The response includes a `view` field, a `wildcards_collapsed` boolean
(legacy, now equivalent to `view=top`), and a `team_rank` map at
`/api/rankings` for the chip rank badges.

---

## Files at a Glance

```
data/
  teams.json              → All 48 teams with group assignments + team aliases
  wildcards_2026.json     → Precomputed 3rd-place wildcard slot allocations (495 entries)
  fifa_rankings.json      → FIFA men's ranking snapshot (lower = stronger)
src/
  api.py                  → FastAPI backend (serves the web UI + JSON endpoints)
  engine.py               → Core bracket resolution and path tracing logic
  schedule.py             → Official FIFA 2026 match schedule (matches 73–104)
  flags.py                → Country flag emojis and round display metadata
  cli.py                  → Command-line interface
static/
  index.html              → Web UI
scripts/
  fetch_teams.py          → Sync teams.json from live standings (ESPN)
  fetch_rankings.py       → Refresh fifa_rankings.json from FIFA's rankings page
  generate_wildcards.py   → Generate wildcard allocations
tests/
  conftest.py             → Test setup (adds src/ to import path)
  test_engine.py          → Bracket engine + wildcard solver + ranking tests
  test_api.py             → FastAPI contract tests
  test_error_handling.py  → Data-file failure modes (503 responses)
```
