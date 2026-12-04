# SJTU Room Scout

Find free classrooms on the Shanghai Jiao Tong University campus, today.

The data comes from the university's building-information site
(`ids.sjtu.edu.cn`). The site only publishes the current day, has no CORS and is
not meant to be called from a browser. Room Scout reads it on the server, turns
the two upstream responses into one day of room states, and exposes a small
read-only API plus a browser app and a CLI.

## What it answers

- Which rooms are free for a chosen window (15 minutes to 8 hours)?
- How long will they stay free, and what happens next — a class or a closure?
- Which rooms are officially registered self-study rooms?
- How many people are in the room right now, and how many seats does it have?
- What does one building's full 14-section day look like?

## Behavior worth knowing

- **Today only.** The upstream `dayinweek` parameter is ignored, so the server
  always reads today's snapshot. Courses are still filtered by the current
  teaching week and weekday because a building can list a course that does not
  meet this week.
- **Sections, not hours.** The university publishes 14 sections from 08:00 to
  22:00. Section 13 is 20 minutes and there is a 55-minute gap before section
  14. Breaks are their own state; a break never counts as a class. A window
  outside 08:00–22:00 is still answered but carries a warning: the published
  timetable has no data there.
- **"Free" means free for the whole window.** A room must be free for every
  section that overlaps the window, not just at the start minute.
- **Free until the next class or closure.** The result shows the end of that
  free block, the minutes left after the requested window, and what comes next.
- **Closures win.** A room closed for a section is closed even if no course is
  scheduled there.
- **"Ends with a class" is a heuristic, not a promise.** By default a plain
  room must have a later class, which makes an early lock less likely.
  Registered self-study rooms are exempt when nothing follows because they are
  meant to stay open; a later closure still rejects any room.
- **Unknown stays unknown.** Occupancy is the university's live estimate and is
  sometimes missing; it is never replaced with zero. A room with unknown
  occupancy is excluded when an occupancy cap is set. Seats come from a
  separate per-room endpoint with a per-room 30-day timestamp; a room with
  unknown seats is excluded when a seat minimum is set. Only rooms that pass
  the other filters and are missing or stale are looked up. A candidate-only
  refresh merges into the building cache without evicting or re-blessing seats
  already known.
- **A source gap is not availability.** Buildings without course rows are never
  offered as "free"; they are reported instead.
- **Source failure is not an empty result.** The API returns an `error` field
  and the UI says that the source is unavailable. A successful empty result
  looks different.
- **Failures are cached briefly.** A failed directory, week or day read is
  retried after 5 seconds; a failed seat lookup for one building is retried
  after 10 seconds. Each building read has a 20-second budget; availability and
  board have 45-second budgets. A timeout returns `code: "source_timeout"`.
  Client disconnects cancel the server-side read.

## Quick start

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+ and
pnpm.

```bash
uv sync
pnpm --dir web install
pnpm --dir web build
uv run room-scout serve
# open http://127.0.0.1:8000
```

The server serves the built SPA from `web/dist` when it exists. For frontend
development, run the API and Vite separately:

```bash
uv run room-scout serve --port 8000
pnpm --dir web dev          # http://127.0.0.1:5173, proxies /api to :8000
```

To serve on a network, bind another address:

```bash
uv run room-scout serve --host 0.0.0.0 --port 8000
```

There is no authentication and no per-user state. Put it behind your own HTTPS
proxy and access control if you run it for more than yourself. Run a single
worker: the directory, snapshot, seat and failure caches plus the single-flight
locks are all per process. A multi-worker deployment would duplicate upstream
traffic and bypass those locks. Add rate limiting at the proxy; the application
does not implement its own limiter.

Application warnings for upstream failures go through Python logging under the
`room_scout.*` logger names; uvicorn access logs remain separate.

The first search may take a few seconds while the server reads the selected
buildings. A search with a seat minimum may take longer because only the candidate rooms
are read room by room; the result is cached.

## CLI

```bash
# All campuses, next 2 hours, rooms that have a class afterwards
uv run room-scout free

# One campus, one building, a specific window
uv run room-scout free --campus 3 --building 126 --start 16:00 --minutes 120

# Quietest rooms with at least 100 seats, as JSON
uv run room-scout free --min-seats 100 --max-occupancy 10 --json

# The full day matrix for one building
uv run room-scout board --building 126

# List campuses and building ids
uv run room-scout directory
```

Useful flags: `--kind any|study|plain`, `--margin 20`,
`--no-require-class-after`, `--limit 40`, `--state PATH`, `--base-url URL`.
`--state :memory:` keeps the cache in memory only.

## HTTP API

All endpoints are read-only and return JSON.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Liveness |
| `GET /api/clock` | Date, teaching week, timezone, 14 sections |
| `GET /api/directory` | Campuses and buildings |
| `GET /api/availability` | Room search |
| `GET /api/board?building=126` | One building's full matrix |

Availability parameters (all optional):

| Parameter | Default | Meaning |
| --- | --- | --- |
| `campuses` | all | Comma-separated campus ids |
| `buildings` | all in scope | Comma-separated building ids; wins over campuses |
| `start` | now | `HH:mm` in Asia/Shanghai |
| `minutes` | `120` | Window length, 15–480 |
| `minFreeAfter` | `20` | Free minutes required after the window, 0–240 |
| `requireClassAfter` | `1` | Require a later class (self-study rooms exempt at day's end) |
| `maxOccupancy` | none | Current people at most, 0–500 |
| `minSeats` | none | Seat capacity at least, 0–1000 |
| `roomKind` | `any` | `any`, `study` or `plain` |
| `limit` | `40` | Rows returned, 1–200 |

Examples:

```bash
curl 'http://127.0.0.1:8000/api/availability?campuses=3&start=16:00&minutes=120'
curl 'http://127.0.0.1:8000/api/board?building=126'
```

A source failure is HTTP 200 with a non-null `error` and `code`
(`source_unavailable`); an empty result has neither. Bad parameters are HTTP
400 with `code: "invalid_query"`; an unknown building is HTTP 404 with
`code: "not_found"`; an unexpected failure is HTTP 500 with
`code: "internal_error"`. Every API JSON response is `Cache-Control: no-store`.

The browser contract is generated from the Python wire types. After changing a
payload, run:

```bash
uv run python scripts/generate_contract.py
```

`./check` rejects a stale `web/src/contract.ts`.

## Preferences and privacy

Filter defaults are stored in the browser's `localStorage`; there are no
accounts and the server keeps no user data. The server's only persistent state
is a local SQLite cache of room seat counts, in
`~/.cache/sjtu-room-scout/state.db` by default (or
`$XDG_CACHE_HOME/sjtu-room-scout/state.db` when set). Nothing is sent anywhere except
the campus information site.

## Tests and checks

```bash
./check
```

`./check` runs Ruff (lint and formatting), mypy, pytest, and the web typecheck,
tests and production build. The individual commands are:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
pnpm --dir web typecheck
pnpm --dir web test
pnpm --dir web build
```

## Layout

```text
src/room_scout/
  sections.py    14-section clock and break/class boundaries
  rooms.py       upstream response normalization, filtering, board payload
  capacity.py    seat detail parsing, merge rules, 30-day freshness
  store.py       tiny SQLite/Memory key-value cache
  campus.py      upstream client, TTL caches, session and capacity handling
  search.py      building selection and concurrent day reads
  contract.py    typed JSON wire contract (source of browser types)
  payloads.py    camelCase payload builders
  coerce.py      tolerant integer/text parsing for upstream JSON
  contract_gen.py generated TypeScript emitter and --check mode
  query.py       validated query parameters and typed request errors
  scout.py       availability/board/directory/clock orchestration
  api.py         Starlette API and SPA static serving
  cli.py         serve / free / board / directory / sections
scripts/
  generate_contract.py  write or check web/src/contract.ts
web/
  src/           React app: find view, full board, filter draft, API client
tests/           pytest suites for the domain, client, service and API
```

## Caveats

This is an unofficial read of a public campus system. It can break when the
upstream format changes, and it cannot know about locks, exams, cleaning or
events that the building system does not publish. Use it as a hint, not as a
reservation. Be gentle with the upstream service; the server caches snapshots
for 90 seconds and seats for 30 days for that reason.
