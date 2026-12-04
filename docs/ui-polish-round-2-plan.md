# Web UI Polish Round 2 Plan

Status: complete. Scope is `web/` only; the Python API and the generated
contract stay unchanged.

## Goals

- Highlight the current class section in the building board and let users jump
  to it, especially on narrow screens.
- Make the 14-column board keyboard-accessible and keep the current column
  readable in light and dark mode.
- Stop polling a search window after it has ended and offer an explicit
  "search now" action.
- Tighten loading/feedback states and update the browser documentation.

## Decisions

- **Current section source**: compute from the board's own `data.sections` and a
  `now` value supplied by `App`; do not depend on the `clock` query succeeding.
- **Clock cadence**: change `App`'s ticker from 60s to 15s so section boundaries
  and the day-end guard are accurate.
- **Highlight**: only a class section is current. Breaks and the end of day have
  no highlighted column; the existing `SectionClock` explains those states.
- **Current-column treatment**: accent header plus a subtle accent column tint.
  Free/class/closed cell colors remain unchanged.
- **Navigation**: an explicit "现在 · 第 N 节" button scrolls the current column
  into view. Do not auto-scroll on board load.
- **Stale search**: show a warning and stop polling the expired window; do not
  rewrite the query automatically. The user must choose "按现在重新查找".
- **Saved duration**: keep `preferredMinutes` when re-centering a stale search.
- **No new dependencies** and no new filtering features in this round.

## Acceptance Criteria

- [x] At 21:20 the board highlights section 14 with `aria-current="time"` and a
      visible "现在 · 第 14 节" action.
- [x] At a break (20:30) no column is marked current; at 22:00 no column is
      marked either.
- [x] Clicking the current action scrolls the column into view on mobile without
      an unexpected page jump.
- [x] The current tint does not hide free, class, or closed states.
- [x] The board scroll region is focusable, named, and scrollable with the
      keyboard.
- [x] A finished search window shows a stale notice, stops auto-refresh, and can
      be re-centred on now while preserving the saved duration.
- [x] Loading and refresh states expose `aria-busy` without collapsing existing
      content.
- [x] `./check` passes with tests for current section, break, stale window, and
      the board region.

## Phases

### Phase 1: Current section in the board

- [x] Add a `currentSection` helper and tests.
- [x] Tick `App` every 15s and pass `now` into the board.
- [x] Highlight the current header/column with `aria-current` and a jump button.
- [x] Update App tests for the current section and break states.

Notes: the board derives the current section from its own `data.sections` and
the `now` prop, so it does not depend on the clock request. The current header
gets `aria-current="time"`, `data-current-section`, and an accent tint; the
"现在 · 第 N 节" button is present but scrolling is verified in phase 2.
Verified with `pnpm --dir web typecheck`, `pnpm --dir web test` (41 tests), and
`pnpm --dir web build`.

### Phase 2: Board keyboard and scroll polish

- [x] Make the matrix scroll container a focusable, labelled region.
- [x] Add stable scrollbar/overscroll styles and verify sticky layers.
- [x] Test the region and the scroll-into-view action.

Notes: the scroll card now has `role="region"`, `tabIndex={0}`, an accessible
name and a mobile hint. It uses stable scrollbar gutters and contained
horizontal overscroll. The "现在" action scrolls only the board container with
`scrollTo`, so the page itself does not shift; jsdom gets a scrollTo shim in the
test setup. Verified with typecheck, 42 tests, and the production build.

### Phase 3: Stale search window

- [x] Add `isWindowStale` and tests.
- [x] Stop polling expired windows and pass stale state/action to results.
- [x] Render the stale notice with a "search now" action that preserves the
      preferred duration.
- [x] Update README and tests.

Notes: `isWindowStale` compares the server's returned window end with the
campus clock. `App` stops the 90-second refresh for an expired applied window,
while `CampusResults` shows a warning and a "按现在重新查找" action. The action
uses `defaultWindow` and `preferredMinutes`, so a late-day clamp does not erase
the user's saved duration. Verified with typecheck and 45 tests; README updated.

### Phase 4: Loading and finish

- [x] Add `aria-busy` and a lightweight initial result skeleton.
- [x] Keep board content visible during refresh.
- [x] Fix the section-clock title copy and update docs.
- [x] Run the full `./check` suite and responsive walkthrough.

Notes: the initial find request renders a reduced-motion-aware skeleton and
announces the loading state; existing results and board content stay mounted
during refresh with `aria-busy`. The board page now has a focusable scroll
region, sticky header/room column, and a container-only "现在" scroll action.
`SectionClock` uses the neutral "节次状态" title. Verified with the full
`./check` suite, the production build, and 1440/390 light/dark walkthroughs.

## Verification

Each phase runs `pnpm --dir web typecheck`, `pnpm --dir web test`, and
`pnpm --dir web build`. The final phase runs `./check` and reviews 1440x900,
768x1024, and 390x844 in light and dark mode.
