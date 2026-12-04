# SJTU Room Scout

Find free classrooms on the Shanghai Jiao Tong University campus, today.

The data comes from the public building-information site (`ids.sjtu.edu.cn`).
It only publishes today, has no CORS and is not meant to be called from a
browser. Room Scout reads it on the server and exposes a small read-only API,
a browser app and a CLI.

## Run

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+ and
pnpm.

```bash
uv sync
pnpm --dir web install
pnpm --dir web build
uv run room-scout serve          # http://127.0.0.1:8000
```

For frontend development:

```bash
uv run room-scout serve --port 8000
pnpm --dir web dev               # http://127.0.0.1:5173, proxies /api
```

### Windows

Native Windows 10/11 uses the same install commands from PowerShell. The cache
defaults to `%LOCALAPPDATA%\sjtu-room-scout\state.db`.

```powershell
uv sync
pnpm --dir web install
pnpm --dir web build
uv run room-scout serve
```

Run the full check with `.\check.ps1` from PowerShell, or `check.cmd` from
`cmd.exe`. Redirected CLI output is encoded as UTF-8 on Windows. For a network
bind, `--host 0.0.0.0` may trigger a Windows Firewall prompt. WSL can continue
to use the Bash instructions.

To serve on a network, bind another address with `--host 0.0.0.0`. There is no
authentication and no per-user server state. Run a single worker: caches and
single-flight locks are process-local. Put TLS, access control and rate
limiting at a reverse proxy.

## Behavior

- **Today only.** The upstream `dayinweek` parameter is ignored; courses are
  still filtered by the current teaching week and weekday.
- **14 sections, 08:00–22:00.** A room must be free for every section that
  overlaps the window. Breaks are a separate state; closures win over courses.
- Results show free-until, extra free minutes and the next class or closure.
  "Ends with a class" is a heuristic for plain rooms; registered self-study
  rooms are exempt at the end of the day.
- **Unknown stays unknown.** Missing occupancy or seats are not treated as
  zero, and are excluded when the corresponding filter is set. Seats have a
  per-room 30-day cache; only missing or stale candidate rooms are fetched.
- **Source gaps and failures are not availability.** They are reported with a
  warning or `error`; a successful empty result looks different.
- Failed reads use a 5-second negative cache (10 seconds for seats). Building
  reads have a 20-second budget; availability and board have 45-second budgets.
  An overall timeout returns `source_timeout`; a single building timeout is
  reported in the warning/status fields. Client disconnects cancel the read.
- The browser restricts searches to 08:00–22:00 and shortens the default
  window late in the day; after 22:00 it shows an ended state. The API still
  answers an out-of-range window with a warning.
- The browser requests up to 200 rows, groups them by campus and building, and
  states when the list is truncated. The server's `limit` default remains 40.
- The board highlights the current class section and offers a "现在" action that
  scrolls that column into view. When a search window has ended, the results
  stop auto-refreshing and offer "按现在重新查找".

## CLI

```bash
uv run room-scout free                    # all campuses, next 2 hours
uv run room-scout free --campus 3 --building 126 --start 16:00 --minutes 120
uv run room-scout free --min-seats 100 --max-occupancy 10 --json
uv run room-scout board --building 126
uv run room-scout directory
```

Useful flags: `--kind any|study|plain`, `--margin 20`,
`--no-require-class-after`, `--limit 40`, `--state PATH`, `--base-url URL`.
`--state :memory:` keeps the cache in memory only.

## API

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
payload, run `uv run python -m room_scout.contract_gen`; `./check` (or
`.\check.ps1`) rejects a stale `web/src/contract.ts`.

## Development

```bash
./check
```

On Windows use `.\check.ps1` from PowerShell or `check.cmd` from `cmd.exe`.
All entry points run Ruff (lint and formatting), mypy, pytest, the contract
check, and the web typecheck, tests and production build. CI runs the same check
on Ubuntu and Windows. Individual commands:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
pnpm --dir web typecheck
pnpm --dir web test
pnpm --dir web build
```

```text
src/room_scout/  sections, rooms, capacity, campus client, query/scout, API, CLI
tests/           pytest suites for the domain, client, service and API
web/             React app: compact search, grouped results, full board, API client
```

## Notes

The last applied filter preferences (everything except the start time) persist
in the browser's `localStorage`; there are no accounts. `恢复默认` restores the
built-in filters.
The server's only persistent state is a local SQLite seat cache. On POSIX it
defaults to `~/.cache/sjtu-room-scout/state.db` (or
`$XDG_CACHE_HOME/sjtu-room-scout/state.db`); on Windows it defaults to
`%LOCALAPPDATA%\sjtu-room-scout\state.db`. `--state` overrides either, and
`XDG_CACHE_HOME` still wins when set. Nothing is sent anywhere except the
campus information site. Run one worker and add rate limiting at the proxy;
upstream failures are logged under `room_scout.*`.

This is an unofficial read of a public campus system. It can break when the
upstream format changes and cannot know about locks, exams, cleaning or events
the building system does not publish. Use it as a hint, not a reservation.
