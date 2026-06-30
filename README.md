# 2026 World Cup Bracket Explorer

Pick any team and see their full road to the final — who they'd face, which city, which date.

The 2026 World Cup is the first with 48 teams and a new knockout format. For any team, the path through the bracket isn't obvious: it depends on who wins the groups, which eight third-place teams qualify, and how those slots get allocated. This tool answers that question using the real official FIFA schedule.

---

## Try It

### In your browser

```
uvicorn src.api:app --port 8000
```

Open `http://localhost:8000`, pick a team from the dropdown, and explore the path. Each round shows the opponent, the city, the date, and a link to the next match.

### In your terminal

```
python src/cli.py Portugal
```

Works with a team name (`Portugal`), a group seed (`1A`), or an alias (`Iran`, `USA`):

```
python src/cli.py Mexico
python src/cli.py 1K
python src/cli.py USA
```

**Interactive mode** — you pick the winner at each round, and the bracket updates:

```
python src/cli.py France --interactive
```

**Refresh the data first** — pull the latest live standings and match results before showing the path:

```
python src/cli.py Mexico --refresh
```

---

## How It Works

- **Before the tournament** — every team is alive, the 495 possible wildcard allocations are all open, and the path shows the most likely opponent at each round.
- **Once matches are played** — standings update, teams get eliminated, and the wildcard space collapses. The path automatically reflects this.
- **At all times** — the response shows how fresh the data is, where it came from, and which teams have been knocked out. The web dropdown hides teams that are mathematically eliminated and tells you how many it hid; the CLI prints a clear elimination message instead of a path.

The 495 valid 8-of-12 third-place combinations are precomputed. As group matches finish, the engine reports how many combinations are still in play — once it's small enough, you can see them all.

---

## The 2026 Groups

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

Each team gets a seed based on how they finish in their group:

- `1A` — Group A winner
- `2A` — Group A runner-up
- `3A` — Group A third place (only eight of the twelve qualify for the knockouts)

You can use either the seed (`1K`) or the team name (`Portugal`) — both work.

---

## Top vs Full View

By default, the web UI shows a simplified path: each round surfaces the highest-ranked possible opponent (by FIFA ranking). The full set of possible opponents is always available — flip the view to see every team that could be there.

As you go deeper, the number of possible opponents grows:

- **Round of 32** — 1 team
- **Round of 16** — 2 teams
- **Quarter-final** — 4 teams
- **Semi-final** — 8 teams
- **Final** — 16 teams

Use the toggle below the path, or the URL: `?view=top` (default) or `?view=full`.

---

## Where the Data Comes From

Live standings and match results — including R32 through Final scores — are
pulled from ESPN's public API during the tournament. Before kickoff, the data
comes from the official Dec 5 2025 draw.

If the live fetch fails, the app tells you — it never silently shows stale data
as if it were current. The last successful snapshot is still available, clearly
marked as old.

**Refresh cadence:** manual by default. Use `/api/refresh` to trigger an
on-demand pull. Add `?refresh=auto` to `/api/path` for TTL-based auto-refresh
(re-fetches when data is older than 5 minutes). Background timers are not
enabled by default.

---

## For Developers

Run the tests:

```
pytest
```

The full file layout:

```
data/
  teams.json              Pre-tournament draw (48 teams, 12 groups)
  tournament.db           Live snapshots and match results (created on first run)
  wildcards_2026.json     Precomputed 3rd-place allocations (495 entries)
  fifa_rankings.json      FIFA men's ranking snapshot

src/
  api.py                  Web server (FastAPI)
  cli.py                  Terminal interface
  engine.py               Bracket resolver
  path_builder.py         Path-dict assembly
  models.py               Tournament state, standings, match results
  db.py                   SQLite persistence
  fetcher.py              ESPN HTTP client
  espn_parser.py          ESPN response parsers
  wildcards.py            Wildcard slot logic
  labels.py               Opponent labels
  schedule.py             Official FIFA 2026 match schedule
  flags.py                Country flag emojis

scripts/
  generate_wildcards.py   Regenerate wildcard allocations
  fetch_rankings.py       Refresh FIFA ranking snapshot

static/
  index.html              Web UI
```

API endpoints:

- `GET /api/path?team=<name>&view=top|full&refresh=manual|auto` — full knockout path; `refresh=auto` re-fetches when data is older than 5 min
- `GET /api/teams` — current standings for all 12 groups
- `GET /api/rankings` — FIFA ranking map
- `GET /api/staleness` — how fresh the data is (includes `refresh_ttl_seconds`)
- `GET /api/history` — recent snapshot list
- `GET /api/diff?old=<id>&new=<id>` — what changed between two snapshots
- `GET /api/refresh` — pull the latest from ESPN (returns 503 on failure)

When a team is eliminated, `/api/path` returns `eliminated: true` and
`eliminated_in_round: "Round of 32"` (or the relevant stage). When matches
have been played, each round in `rounds` includes a `result` object with
`score` and `winner`.
