---
phase: 02-weekly-cycles-and-ticket-keys
plan: 05
subsystem: ui
status: complete
tags: [cycles, react, antd, rtk-query, fsd, plan-mode, take, close-cycle, history]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: "generated cycle hooks (useGetCycleQuery, useListCyclesQuery, useCycleHistoryQuery, useCycleUnassignedQuery, usePlanCycleMutation, useCloseCycleMutation, useTakeTicketMutation) and the cycle error codes (02-03, 02-04); TicketKey, parseTicketRef, getRouteTicket by key (02-02)"
provides:
  - "entities/Cycle: entity names for the generated cycle types and hooks, cacheTags (enhanceEndpoints), formatCycleRange, useCycleLabels, planSkipReasonCopy"
  - "features/TakeTicket (TakeButton), features/PlanCycle (usePlanMode, PlanBar, PlanCandidates, PlanReviewModal), features/CloseCycle (CloseCycleButton)"
  - "widgets/CycleTicketTable (with Plan-mode Remove / Undo), widgets/UnassignedPanel, widgets/CycleHistory"
  - "pages/CyclesPage at /cycles and /cycles/:key; sidebar item Cycles; getRouteCycles / getRouteCycle"
  - "Ticket.cycle_key / added_mid_cycle / carry_count and TicketListParams.cycle; 'cycles' invalidation on ticket writes"
  - "Error copy for already_taken, ticket_closed, invalid_cycle_key, cycle_read_only, cycle_not_active"
  - "shared/lib/plural"
affects: [02-06, phase-3-report]

actuals:
  tokens: 34200
  tasks: 4
  commits: 7
plan_head_before: 022a4ba46bd201d64b846c55254b83e3faddd786
plan_head_after: 7543f3a24c187061770ccd0394d3785b9577f8ee

tech-stack:
  added: []
  patterns:
    - "Generated-hook entity barrel: entities/Cycle re-exports the generated cycle hooks and imports its cacheTags for the side effect, so every consumer gets the cross-entity invalidation"
    - "URL-owned feature state: usePlanMode keeps Plan mode and its picks in ?plan=1&add=&remove= with replace, gated by selectIsLead"
    - "Preview then apply with one mutation: the page sends apply: false, the review modal sends the identical refs with apply: true"
    - "Per-button in-flight guard: a useRef stops a double click before the loading state renders"
    - "Slots across features: the page composes TakeButton (via a widget), PlanCycle and CloseCycle; no feature imports another"

key-files:
  created:
    - ui/src/entities/Cycle/index.ts
    - ui/src/entities/Cycle/model/types.ts
    - ui/src/entities/Cycle/api/cacheTags.ts
    - ui/src/entities/Cycle/lib/formatCycleRange.ts
    - ui/src/entities/Cycle/lib/formatCycleRange.test.ts
    - ui/src/entities/Cycle/lib/useCycleLabels.ts
    - ui/src/entities/Cycle/lib/planSkipReasonCopy.ts
    - ui/src/features/TakeTicket/TakeButton.tsx
    - ui/src/features/TakeTicket/TakeButton.test.tsx
    - ui/src/features/PlanCycle/usePlanMode.ts
    - ui/src/features/PlanCycle/PlanBar.tsx
    - ui/src/features/PlanCycle/PlanCandidates.tsx
    - ui/src/features/PlanCycle/PlanReviewModal.tsx
    - ui/src/features/PlanCycle/PlanCycle.test.tsx
    - ui/src/features/CloseCycle/CloseCycleButton.tsx
    - ui/src/features/CloseCycle/CloseCycleButton.test.tsx
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
    - ui/src/widgets/CycleTicketTable/sortTickets.ts
    - ui/src/widgets/UnassignedPanel/UnassignedPanel.tsx
    - ui/src/widgets/CycleHistory/CycleHistory.tsx
    - ui/src/widgets/CycleHistory/CycleHistory.test.tsx
    - ui/src/pages/CyclesPage/CyclesPage.tsx
    - ui/src/pages/CyclesPage/CyclesPage.test.tsx
    - ui/src/shared/lib/plural.ts
  modified:
    - ui/src/entities/Ticket/model/types.ts
    - ui/src/entities/Ticket/api/ticketApi.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - CHANGELOG.md

key-decisions:
  - "The page renders the cycle from RTK Query's currentData, so switching weeks shows the Spin instead of last week's tickets under the new title; a background refetch of the same key keeps the page (loading={isLoading} on tables)"
  - "A 404, a 422 invalid_cycle_key or a codeless schema 422 on /cycles/:key all show the 'Cycle not found' Result; any other error shows the 'Couldn't load this cycle.' Alert"
  - "The Unassigned card shows only on the active week with tickets, and hides in Plan mode so the Plan bar holds the only primary action; the empty state replaces both card and table at 0 tickets"
  - "usePlanMode normalizes valid refs to UL-n and keeps invalid ones as typed, so the server's invalid_ticket_key reaches the lead through the preview toast instead of the UI dropping picks silently"
  - "PlanCandidates uses rowKey='key' with controlled selectedRowKeys = the URL add list and preserveSelectedRowKeys, so picks hidden by the filter (or not among the 200 loaded rows) stay picked; AntD 6 deprecates onSelectAll"
  - "CloseCycleButton reads the carried count from summary.carried when the confirm races another close (already_closed), so the toast still names how many tickets moved"
  - "Assignees in the candidates and history tables render as joined names (no avatars): a feature or widget cannot import the CycleTicketTable widget's AssigneeList"
  - "Marked CYC-02 and CYC-03 complete. CYC-01 and CYC-05 were already complete; CYC-06 still needs the Carried xN badge from 02-06"

patterns-established:
  - "Cycle-aware page: useGetCycleQuery({cycle: key}) + currentData; kind = is_current / is_next / past decides title, selector, controls and body"
  - "Plan-mode UI contract: the bar count is aria-live polite, Remove / Undo carry aria-pressed and name the key and title"

requirements-completed: [CYC-02, CYC-03]

coverage:
  - id: D1
    description: "Sidebar Cycles item between Board and Active; /cycles, /cycles/next and /cycles/<key> with title, key and Mon-Fri range, status tag, pluralized count line, Segmented selection, role-specific empty copy, 404 Result and reload Alert; rows in status then priority order"
    requirement: CYC-01
    verification:
      - kind: integration
        ref: "ui/src/pages/CyclesPage/CyclesPage.test.tsx#CyclesPage: this week, next week, unknown keys; ui/src/widgets/Sidebar/Sidebar.test.tsx"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Cycle/lib/formatCycleRange.test.ts (Nov 9–13, Nov 30 – Dec 4, Dec 28 – Jan 1)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Unassigned in this cycle with one-click Take: success toast, row leaves the card, already_taken refetches before the warning, ticket_closed copy, in-flight guard, in-card error with Reload unassigned tickets"
    requirement: CYC-03
    verification:
      - kind: integration
        ref: "ui/src/features/TakeTicket/TakeButton.test.tsx; ui/src/pages/CyclesPage/CyclesPage.test.tsx#CyclesPage: Unassigned in this cycle"
        status: pass
    human_judgment: false
  - id: D3
    description: "Lead Plan mode: Plan cycle enters ?plan=1, candidates from cycle=none open statuses limit 200 with title / key filter, Remove / Undo toggles, Review changes sends apply: false, Apply plan sends the same refs with apply: true, toasts, late-skip warning, errors keep the picks, exit confirm, deep link, member ignores ?plan=1, demoted lead loses Plan mode"
    requirement: CYC-02
    verification:
      - kind: integration
        ref: "ui/src/features/PlanCycle/PlanCycle.test.tsx; ui/src/pages/CyclesPage/CyclesPage.test.tsx#CyclesPage: lead Plan mode"
        status: pass
    human_judgment: false
  - id: D4
    description: "Close cycle for a lead on the active week only: confirm: false preview, danger confirm with carry and finished counts (N = 0 variant), confirm: true from onOk, toast and navigate to /cycles, already-closed race shows success, mapped errors"
    requirement: CYC-05
    verification:
      - kind: integration
        ref: "ui/src/features/CloseCycle/CloseCycleButton.test.tsx; ui/src/pages/CyclesPage/CyclesPage.test.tsx#CyclesPage: Close cycle, past cycles and history"
        status: pass
    human_judgment: false
  - id: D5
    description: "Past cycles select (closed, newest first, at most 20, empty copy) and the read-only closed view: Closed {date} (· closed early), five tabs with counts, Carried to link, Removed date, per-tab empty copy, Reload history, no Plan / Close / Take"
    requirement: CYC-06
    verification:
      - kind: integration
        ref: "ui/src/widgets/CycleHistory/CycleHistory.test.tsx; ui/src/pages/CyclesPage/CyclesPage.test.tsx#CyclesPage: Close cycle, past cycles and history"
        status: pass
    human_judgment: false
  - id: D6
    description: "The Plan-mode Affix bar wraps to two lines and stays under the header without covering the first table row at 768px"
    verification: []
    human_judgment: true
    rationale: "Layout at a real viewport width; jsdom has no layout engine. Backstop truth in the plan; check visually at 768px."

duration: 19min
completed: 2026-11-07
---

# Phase 2 Plan 05: Cycles Page Summary

**The web UI now has its Cycles page. Everyone opens this week, next week or a past week from the sidebar and sees the key, the Monday–Friday dates, the status and a plain count line, with no metrics. Anyone takes an unassigned ticket of the week in one click, and a lost race refreshes the list and explains what happened. A lead plans this or next week inline: pick tickets to add and remove (kept in the URL), review the server's exact preview, then apply the same refs. A lead can close the active week early through a preview and a danger confirm. A closed week opens read-only as five history tabs.**

## Performance

- **Duration:** about 19 min
- **Completed:** 2026-11-07
- **Tasks:** 4 of 4
- **Files:** 40 changed (24 created), +3105 / -3
- **UI suite:** 196 → 266 passing. Build clean. Lint shows only the known TicketList warning. `npm run codegen` leaves `ui/src/shared/api/generated/` unchanged. The backend was not touched.

## Accomplishments

- **Task 1 (tracer): the page, the routes and the table.**
  - `entities/Cycle` names the generated types (`Cycle`, `CycleDetail`, `CycleHistory`, `CycleHistoryRow`, `PlanResult`, `PlanItem`, `CloseCycleResult`, plus `CycleCounts`, `CycleTicket`, `PlanRequest`, `CycleStatus`) and re-exports the seven generated cycle hooks.
  - `formatCycleRange` splits the server's `YYYY-MM-DD` strings and formats them in UTC. Unit tests cover `Nov 9–13`, `Nov 30 – Dec 4`, W53's `Dec 28 – Jan 1`, a first-of-month date and malformed input.
  - `useCycleLabels` gives `{ current, next, labelOf }` from the cached `current` / `next` queries.
  - Routes `/cycles` and `/cycles/:key`, and the sidebar item **Cycles** (`ScheduleOutlined`) between Board and Active, highlighted by prefix.
  - `CycleTicketTable` shows Key, Title link (ellipsis with a native title), Status, Priority and Assignees (`—` when none), sorted by `STATUSES` then URGENT → LOW, with no pagination and `scroll x 720`.
  - `CyclesPage` covers the first-load Spin, the 404 Result with **Go to this week**, the reload Alert, the title, meta and status tag, the pluralized count line (no "unassigned" for next week), the `Segmented aria-label="Cycle"` with range tooltips, and the member / lead empty copy.
  - The tracer gate was re-run after the commit (18 tests and the build passed) before expanding.
- **Task 2: Take.**
  - `TakeButton` posts `/tickets/UL-n/take`. It has per-button loading and a `useRef` guard, is `small` in tables from `md` up, and maps `already_taken` (it awaits `onConflict` first), `ticket_closed` and every other code.
  - `UnassignedPanel` has the count, the rows (key, title, priority, area, Take), the empty copy, a first-load Spin and an in-card error Alert. It uses `Flex` rows because AntD 6 deprecates `List`.
  - In `entities/Cycle/api/cacheTags.ts`, `planCycle`, `closeCycle` and `takeTicket` invalidate `cycles`, `Ticket`, the ticket list and the dashboard; `takeTicket` also invalidates the bell. The hand-written `createTicket`, `patchTicket` and `bulkPatchTickets` now invalidate `'cycles'`.
  - The `Ticket` type gains `cycle_key`, `added_mid_cycle` and `carry_count`, and `TicketListParams` gains `cycle`. There are five new error-copy entries.
- **Task 3: Plan mode.**
  - `usePlanMode` handles `?plan=1&add=&remove=` with replace. It is lead-only through `selectIsLead`, normalizes refs and drops duplicates.
  - `PlanBar`:
    - `Affix` at `HEADER_HEIGHT + 8` around a `Card size="small"` on `colorBgLayout`;
    - "Planning {key}", the range and the `aria-live` count;
    - **Exit plan mode**, which asks "Discard your plan changes?" when there are picks;
    - **Review changes**, disabled at 0 and loading while it runs;
    - the helper line.
  - `PlanCandidates` loads `GET /tickets?cycle=none&status=<open>&limit=200` only in Plan mode. It has a title / exact-key filter, checkbox adds with **Will add** tags, the two empty copies and **Reload tickets**.
  - `PlanReviewModal` shows Will add / Will remove / Skipped, with the reason copy and the all-skipped state. Apply sends `apply: true`. The toast drops the zero part, a late-skip warning appears when needed, and an error keeps the modal open.
  - `CycleTicketTable` gains the Remove / Undo column with `aria-pressed` and a neutral **Will remove** tag. The page hides the header buttons in Plan mode.
- **Task 4: Close and history.**
  - `CloseCycleButton` previews with `confirm: false`, then opens `modal.confirm`:
    - the UI-SPEC copy, including the N = 0 variant and singular/plural agreement;
    - a danger **Close cycle** button and **Keep it open**;
    - `onOk` returns the `confirm: true` promise, then the toast and `navigate('/cycles', { replace: true })`.
  - `CycleHistory` has five tabs with counts, **Status now**, **Carried to** links, a **Removed** date, one empty copy per tab and **Reload history**.
  - The page adds the **Past cycles** `Select` (`HistoryOutlined`, closed, newest first, 20, "No past cycles yet."). A closed week shows "Closed {date}" (plus " · closed early") and the history, with no controls.
  - `CHANGELOG.md` 0.8.0 gets the Cycles page bullet.

## Task Commits

1. **Task 1 (tracer): Cycles page, routes, sidebar, table.** `133be64` (feat)
2. **Task 2: Unassigned + Take.** RED `dd713a5` (test), GREEN `aa46d2d` (feat)
3. **Task 3: Plan mode.** RED `9be7875` (test), GREEN `da64b94` (feat)
4. **Task 4: Close cycle, past cycles, history.** RED `0d94caa` (test), GREEN `7543f3a` (feat)

## TDD Gate Compliance

- **Task 2:** `dd713a5` was committed with 8 failing tests: the TakeButton file could not import, the Unassigned card was missing, and five error-copy entries were missing. GREEN came in `aa46d2d`.
- **Task 3:** `9be7875` was committed with the PlanCycle file failing to import and 6 failing page tests. GREEN came in `da64b94`.
  - The member-ignores-`?plan=1` page test already passed at RED. It locks an absence: no Plan UI existed yet.
- **Task 4:** `0d94caa` was committed with CloseCycleButton and CycleHistory failing to import and 6 failing page tests. GREEN came in `7543f3a`.
  - The "member sees no Plan or Close" and "next week has no Close cycle" assertions lock absences.
- The GREEN commits of Tasks 3 and 4 also adjust test plumbing, never the asserted behaviour:
  - a fresh `Response` per fetch call (a body can be read only once);
  - acting on the newest `modal.confirm`, because closed confirms linger in jsdom without animation end;
  - tolerating AntD's duplicated confirm-title and select-option text.
- Task 1 is `type="tracer"`, not TDD. Its tests were written with the code in one `feat` commit.
- No REFACTOR commits were needed.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- The page renders from `currentData`, and a missing or invalid key shows the 404 Result.
- The Unassigned card shows only on the active week with tickets, outside Plan mode.
- Invalid refs reach the server so its error copy shows.
- Candidates use a controlled, preserved selection keyed by ticket key.
- The already-closed toast uses `summary.carried`.
- Assignee names are plain text outside `CycleTicketTable`.
- Only CYC-02 and CYC-03 are newly marked complete.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] `shared/lib/plural.ts`**
- **Found during:** Task 1
- **Issue:** The plan says "Pluralize every count", but the UI had no helper. The count line, the Plan-mode confirm, the Close confirm and the toasts all need one.
- **Fix:** A one-line `plural(n, one, many?)` in `shared/lib`. It is not in the plan's file list.
- **Commit:** `133be64`

**2. [Rule 3 - Blocking] `widgets/CycleTicketTable/sortTickets.ts`**
- **Found during:** Task 1
- **Issue:** Exporting the sort function and row type from the `.tsx` next to components trips `react-refresh/only-export-components`, and new lint warnings are not allowed.
- **Fix:** The sort function and `CycleTableTicket` live in `sortTickets.ts`, and the barrel re-exports the type.
- **Commit:** `133be64`

**3. [Rule 3 - Blocking] AntD 6 deprecations: `List` and `rowSelection.onSelectAll`**
- **Found during:** Tasks 2 and 3
- **Issue:** AntD 6.3.6 warns that `List` is deprecated and marks `onSelectAll` for removal.
- **Fix:**
  - `UnassignedPanel` renders rows with `Flex`.
  - `PlanCandidates` uses a controlled `selectedRowKeys` with `rowKey="key"` and `preserveSelectedRowKeys`, so the header checkbox still selects every visible row and hidden picks survive. The plan said `rowKey="id"`.
- **Commits:** `aa46d2d`, `da64b94`

**4. [Rule 1 - Bug, test] Test plumbing in GREEN commits**
- **Found during:** Tasks 3 and 4
- **Issue:**
  - `mockResolvedValue(new Response(...))` reuses one body across calls, and the assignee `/users` query consumed it.
  - jsdom keeps closed `modal.confirm` nodes, so the text appears twice.
  - AntD renders select option text twice (a11y list).
- **Fix:**
  - A fresh `Response` per call.
  - Act on the newest confirm button.
  - Assert on `.ant-select-item-option`.
  - A 15 s timeout for the long exit-confirm flow, which is about 5 s of role queries over a large AntD DOM.
- **Commits:** `da64b94`, `7543f3a`

### Notes (no rule needed)
- `entities/Cycle` exports a few more type names than the plan lists (`CycleCounts`, `CycleTicket`, `PlanRequest`, `CycleStatus`), and `usePlanMode` also returns `setRemove`. The extras are additive.
- `useCycleLabels` reads `GET /cycles/next`, and the server's `resolve_cycle('next')` creates next week's `planned` row on that read. That is existing 02-03 behaviour, and the plan's `useCycleLabels` design depends on it.

---

**Total deviations:** 4 auto-fixed (1 missing helper, 2 blocking lint/deprecation, 1 test plumbing) plus 2 notes. No architectural changes. No package was added.

## Issues Encountered

- A timing probe of the slow exit-confirm test printed nothing under vitest's reporter. The test passes reliably at about 5 s, so it was left with a 15 s timeout.

## Known Stubs

None blocking. `CycleTicketTable` shows titles without the Mid-cycle / Carried ×N badges. That is by design: plan 02-06 adds `TicketBadges` to this table (see the plan's "Flagged assumptions").

## Threat Flags

None beyond the plan's `<threat_model>`:
- **T-02-22:** Plan, Close and Plan mode are hidden for members. `usePlanMode` ignores `?plan=1` for members. A `forbidden` preview toasts "Only a lead can do that.", and Plan mode disappears when `selectIsLead` flips. Tests cover each case, and the server stays the guard.
- **T-02-23:** URL picks go to the server as refs only. Invalid ones are not dropped, so the server's `invalid_ticket_key` shows. The review modal shows exactly what applies.
- **T-02-24:** Titles and keys render as React text only.
- **T-02-SC:** `ui/package-lock.json` is unchanged.

## User Setup Required

None. There is no backend change, no migration and no deploy.

## Next Phase Readiness

- **02-06:**
  - add `TicketBadges` to the title cell of `CycleTicketTable` (the comment marks the spot);
  - reuse `TakeButton` (`@/features/TakeTicket`, props `ticket`, `block`, `onConflict`) through the ticket-sidebar slot;
  - use `useCycleLabels().labelOf` for the ticket-page cycle link and the filter tooltips;
  - deep-link lead actions with `getRouteCycles()` / `getRouteCycle('next')` + `?plan=1&add=UL-n` (or `remove=`). `usePlanMode` reads both.
- **Backstop to verify visually:** the Plan-mode Affix bar at 768px (D6).

## Self-Check: PASSED

- Key files exist: entities/Cycle/index.ts, TakeButton.tsx, PlanCycle/index.ts, CloseCycleButton.tsx, CycleHistory.tsx, CyclesPage.tsx, shared/lib/plural.ts, CycleTicketTable/sortTickets.ts.
- Commits 133be64, dd713a5, aa46d2d, 9be7875, da64b94, 0d94caa and 7543f3a are ancestors of HEAD.
- Gates: UI 266 passed, build clean, lint only the known TicketList warning, codegen leaves no diff.
