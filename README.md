# 2026 World Cup Path Explorer

Pick any team and see their full road to the Final — every possible opponent, city, date, and result, updated live as the tournament progresses.

---

## Quick start

```
uvicorn src.api:app --port 8000
```

Open `http://localhost:8000`, pick a team, and explore the path.

### In your terminal

```
python src/cli.py Portugal
python src/cli.py France --refresh
python src/cli.py USA --interactive
```

`--refresh` pulls the latest results from ESPN before showing the path. `--interactive` lets you pick the winner at each round.

---

## What it shows

The path adapts to wherever the tournament is right now:

- **Before the group stage** — every team is alive, all wildcard slots are open, and the path shows the most likely opponent at each round based on FIFA rankings.
- **During the group stage** — standings update as matches are played, the wildcard space narrows, and eliminated teams are flagged.
- **Once wildcards are resolved** — each slot maps to a real team, and the bracket reflects the actual draw.
- **During the knockout rounds** — played results appear on the relevant round card, and eliminated teams show who knocked them out and in which round.

Each round card shows the opponent, city, date, and score if the match has been played. For future rounds, it shows every possible opponent — one for R16, two for QF, four for SF, eight for the Final — with the highest-ranked option shown by default. Toggle to see the full set.

---

## Where the data comes from

Live standings and results are pulled from ESPN's public API (no key needed). Each successful fetch is written as a snapshot to a local SQLite database. If a live fetch fails, the app serves the last known state and tells you — it never silently shows stale data as current.

Refresh is manual by default. Hit the Refresh button in the UI or pass `--refresh` in the CLI to pull the latest.

---

## For developers

```
pytest
uvicorn src.api:app --reload --port 8000
```

File layout:

```
src/
  api.py          Web server (FastAPI)
  cli.py          Terminal interface
  engine.py       Bracket resolver
  path_builder.py Path response assembly
  models.py       TournamentState, standings, results
  db.py           SQLite persistence (append-only snapshots)
  fetcher.py      ESPN HTTP client + fetch-and-store
  espn_parser.py  ESPN response parsers
  r32_source.py   R32 fixture overrides from ESPN scoreboard
  wildcards.py    Wildcard slot logic and precomputed lookup
  schedule.py     Fixed FIFA 2026 match schedule (match ids 73–104)
  labels.py       Opponent label formatters
  flags.py        Country flag emojis

data/
  teams.json          Pre-tournament draw (48 teams, 12 groups)
  tournament.db       Live snapshots (created on first run)
  wildcards_2026.json Precomputed 3rd-place allocations (495 combinations)
  fifa_rankings.json  FIFA ranking snapshot
```

API endpoints:

- `GET /api/path?team=<name>` — full knockout path for a team
- `GET /api/path?team=<name>&view=full` — show all possible opponents per round
- `GET /api/teams` — current standings for all 12 groups
- `GET /api/refresh` — pull the latest from ESPN (returns 503 on failure)
- `GET /api/staleness` — data age and source
- `GET /api/history` — recent snapshot list
- `GET /api/diff?old=<id>&new=<id>` — what changed between two snapshots
- `GET /api/rankings` — FIFA ranking map
