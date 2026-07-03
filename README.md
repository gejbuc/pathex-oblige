# 2026 World Cup Path Explorer

Pick any team and see their full road to the Final — every possible opponent, city, date, and result, updated live as the tournament progresses.

---

## Quick start

Double-click `run.bat` — it opens the backend and frontend in separate terminal windows and launches `http://localhost:3000` in your browser automatically.

First run only, install dependencies:
```bash
cd app/backend && npm install
cd app/frontend && npm install
```

Or run manually:

**Backend**
```bash
cd app/backend
npm run start
```

**Frontend** (in a separate terminal)
```bash
cd app/frontend
npm run dev
```

Open `http://localhost:3000`, pick a team, and explore the path.

The frontend proxies all `/api/*` requests to the backend at `http://localhost:8000` by default. To point at a different backend, set `BACKEND_URL` in your environment before running `next dev` or `next build`.

---

## What it shows

The path adapts to wherever the tournament is right now:

- **Before the group stage** — every team is alive, all wildcard slots are open, and the path shows the most likely opponent at each round based on FIFA rankings.
- **During the group stage** — standings update as matches are played, the wildcard space narrows, and eliminated teams are flagged.
- **Once wildcards are resolved** — each slot maps to a real team, and the bracket reflects the actual draw.
- **During the knockout rounds** — played results appear on the relevant round card, and eliminated teams show who knocked them out and in which round.

Each round card shows the opponent, city, date, and score if the match has been played. For future rounds it shows every possible opponent — one for R16, two for QF, four for SF, eight for the Final — with the highest-ranked option shown by default.

Eliminated teams stay in the team list so you can look up how far any team got and who knocked them out.

---

## Where the data comes from

Live standings and results are pulled from ESPN's public API (no key needed). Each successful fetch is written as a snapshot to a local SQLite database. If a live fetch fails, the app serves the last known state — it never silently shows stale data as current.

The backend refreshes data automatically in the background every 5 minutes. Hit `/api/refresh` to force an immediate pull.

---

## Stack

| Layer | Tech |
|---|---|
| Backend | Node.js + Express, TypeScript, `better-sqlite3` |
| Frontend | Next.js 14 (App Router), Tailwind CSS, Framer Motion |
| Shared types | `app/types/tournament.ts` |
| Data | SQLite snapshots in `data/tournament.db` |

---

## Project layout

```
app/
  backend/
    src/
      server.ts       Express routes
      engine.ts       Bracket resolver (pure-function)
      pathBuilder.ts  Path response assembly
      models.ts       TournamentState, standings, results
      db.ts           SQLite persistence (append-only snapshots)
      fetcher.ts      ESPN HTTP client + fetch-and-store
      espnParser.ts   ESPN response parsers
      r32Source.ts    R32 fixture overrides from ESPN scoreboard
      wildcards.ts    Wildcard slot logic and 495-combo solver
      schedule.ts     Fixed FIFA 2026 match schedule (match IDs 73–104)
      labels.ts       Opponent label formatters
      flags.ts        Country flag emojis
    tests/
      wildcards.test.ts   495-combination regression test
  frontend/
    src/app/
      page.tsx        Team selection + path view (single-page)
      layout.tsx      Root layout
  types/
    tournament.ts     Shared TypeScript interfaces

data/
  teams.json              Pre-tournament draw (48 teams, 12 groups)
  wildcards_2026.json     Precomputed 3rd-place allocations (495 combinations)
  fifa_rankings.json      FIFA ranking snapshot
  tournament.db           Live SQLite snapshots (created on first run)

src/                    Original Python/FastAPI backend — reference implementation.
                        Do not modify.

docs/
  RULES.md            2026 World Cup bracket rules
  ROUND32.md          Round of 32 structure
```

---

## API endpoints

| Endpoint | Description |
|---|---|
| `GET /api/path?team=<name>` | Full knockout path for a team |
| `GET /api/path?team=<name>&view=full` | Show all possible opponents per round |
| `GET /api/teams` | Current standings for all 12 groups |
| `GET /api/refresh` | Pull the latest from ESPN (503 on failure) |
| `GET /api/staleness` | Data age, source, and snapshot metadata |
| `GET /api/history` | Recent snapshot list |
| `GET /api/diff?old=<id>&new=<id>` | What changed between two snapshots |
| `GET /api/rankings` | FIFA ranking map |

---

## Running tests

```bash
cd app/backend
npm test
```

Runs the 495-combination wildcard regression test via Jest. All combinations must produce a complete, unique allocation.

---

## Reference backend (Python)

The original Python/FastAPI implementation lives in `src/` and remains the reference for API contract and logic correctness. To run it:

```bash
uvicorn src.api:app --port 8001
```

Use it to diff responses against the Express backend if you suspect a logic divergence.
