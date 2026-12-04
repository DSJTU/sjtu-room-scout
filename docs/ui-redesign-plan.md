# Web UI Redesign Plan

Status: in progress. Scope is `web/` only; the Python API and the generated
contract stay unchanged.

## Goals

- Make the search view answer one question first: which rooms are usable in the
  chosen window today.
- Reduce duplicate chrome and move low-frequency filters behind progressive
  disclosure.
- Fix the late-evening default window, expose result truncation, and replace
  raw upstream errors with actionable states.
- Keep the section clock as a single compact status line.
- Keep both views, every existing filter, local preferences, dark mode, and the
  existing polling intervals.

## Decisions

- **Section clock**: keep it. Remove the current duplicate render and show one
  instance in the page context line instead of the masthead.
- **Preferences**: save the last applied search automatically. Remove the
  "保存为默认" button; offer "恢复默认" under advanced filters.
- **Result cap**: request the API maximum of 200 and state truncation plainly.
  No server pagination in this change.
- **Time control**: use a controlled 24-hour `HH:mm` field instead of the native
  time input so the UI never falls back to an AM/PM locale rendering.
- **Day bounds**: the browser restricts searches to 08:00-22:00 and shows an
  ended state after 22:00. The API still accepts out-of-range windows.
- **Navigation**: use a segmented navigation control with `aria-current`
  instead of an incomplete tablist.
- **No new dependencies**: React, TanStack Query, and Tailwind only.

## Acceptance Criteria

- [ ] Default search after 20:50 ends by 22:00; after 22:00 a clear ended state
      replaces an invalid request.
- [ ] At 390x844 the default search panel is roughly half its previous height
      and the result heading or first group is visible in the first screen.
- [ ] Results are grouped by campus and building; each row shows free-until and
      the next arrangement exactly once.
- [ ] A 298-match query shows up to 200 rows with explicit truncation copy.
- [ ] Source failure, empty result, missing-course-data, and truncation states
      are visually distinct and actionable.
- [ ] The board table scrolls inside its card on mobile and keeps the header and
      room column readable.
- [ ] Interactive targets meet 36px desktop / 44px touch guidance, and keyboard
      focus is visible.
- [ ] `./check` passes with updated frontend tests and a production build.

## Phases

### Phase 1: Foundations and shell

- [x] Design tokens, compact masthead, context line, and status component.
- [x] Remove the duplicate section-clock render while keeping one instance.
- [x] Update shell tests and verify typecheck/test/build.

Notes: the single section-clock lives in the page context line. `PageStatus`
now supports warning/info states and an optional retry action. Verified with
`pnpm --dir web typecheck`, `pnpm --dir web test` (22 tests), and
`pnpm --dir web build` on 2026-12-04.

### Phase 2: Search panel and safe defaults

- [x] Add 08:00-22:00 bounds, `defaultWindow`, and late-day ended state.
- [x] Replace the native time input with a 24-hour field.
- [x] Collapse buildings and advanced filters; remove the save button.
- [x] Autosave the applied query and update draft/search tests.

Notes: the default window is shortened to an available duration (for example,
20:50 + 120 minutes becomes 60 minutes ending at 21:50). After 21:45 there are
fewer than 15 minutes left and the find view shows the ended state instead of
querying. `TimeField` is a controlled HH:mm text field; the native time input is
gone. Verified with `pnpm --dir web typecheck`, `pnpm --dir web test` (26
tests), and `pnpm --dir web build` on 2026-12-04.

### Phase 3: Results

- [x] Group rooms by campus and building with counts and board links.
- [x] Rebuild row semantics around free-until and `nextLabel`.
- [x] Raise the request limit to 200 and distinguish truncation, partial data,
      source failure, and empty results.
- [x] Add result helpers/tests and update App tests.

Notes: the results view now asks for 200 rows, groups by campus/building, uses
`nextLabel` plus the course name, labels unknown occupancy/seats explicitly, and
offers empty-result actions. `ApiError` carries the server error code, and
`friendlySourceError`/`friendlyError` keep source failures separate from empty
results. Verified with `pnpm --dir web typecheck`, `pnpm --dir web test` (36
tests), and `pnpm --dir web build` on 2026-12-04.

### Phase 4: Building board

- [x] Grouped building selector, clearer stats, and refresh copy.
- [x] Free-forward matrix colors, sticky table header/room column, larger cells.
- [x] Mobile horizontal scroll hint and compact course details.
- [x] Update board tests and verify at 1440/390 in light and dark mode.

Notes: the matrix now uses a green free state, muted class cells, and a hatch for
closed sections. The table lives in a bounded scroll card with a sticky header
and room column. Stats read as `人数 46/58 间` and `座位 58/58 间`, the refresh
button says `刷新人数/座位`, and source failures expose a retry. Verified with
`pnpm --dir web typecheck`, `pnpm --dir web test` (37 tests), and
`pnpm --dir web build`; reviewed at 1440 and 390 widths on 2026-12-04.

### Phase 5: Polish and documentation

- [ ] Contrast, focus, target sizes, reduced motion, and dead-code cleanup.
- [ ] Update README for the UI behavior changes.
- [ ] Run the full `./check` suite and a production-build walkthrough.

## Verification

Each phase runs the targeted frontend checks before its commit. The final phase
runs `./check`, which includes Ruff, mypy, pytest, the contract check, web
typecheck, web tests, and the production build.

## Notes

- The server sort (`match_rooms`) is intentional: self-study rooms first, then
  known and lower occupancy, then longer free windows. The UI explains this
  rather than changing it.
- Live upstream data varies; assertions use fixtures, not live room counts.
