---
phase: 09-ticket-dependencies
plan: 05
subsystem: ui
tags: [readiness, dependencies, table, activity, rtk-query, fsd]
status: complete

requires:
  - phase: 09-ticket-dependencies
    provides: "09-02: readiness on every TicketResponse row, dependencies on single answers, DependencyTree in api/openapi.json (not generated)"
provides:
  - hand-written TicketReadiness, DependencyRef, TicketDependencies, DependencyTreeNode, DependencyTree in entities/Ticket; optional depends_on, readiness, dependencies on Ticket
  - readinessView (pure rule), isReadinessEmpty, READY_STATUSES
  - ReadinessTag (Ready / Blocked by with 3 keys + focusable +n / Blocks n; full lists all)
  - NeedStateIcon (Closed / Closed, won't fix / Open) and WontFixTag
  - the 'TicketDeps' RTK tag type, invalidated by createTicket, patchTicket, deleteTicket, bulkPatchTickets
  - the Readiness column (200px, after Status) in widgets/CycleTicketTable, so on the phase page and the Cycles page
  - the DEPENDENCY_CHANGE history line in describeEvent
affects: [09-06 ticket card, 09-07 phase graph, 09-08 docs]

actuals:
  tokens: 10100
  tasks: 3
  commits: 5
plan_head_before: 6e28ad02202ae9ad124519750219a9d6f11e7d28
plan_head_after: 512dc8dbad71f0c0b12facee54c055f73107bf82

tech-stack:
  added: []
  patterns:
    - "A pure rule (readinessView) decides which tags apply; the component only draws them, and the table uses the same rule to choose the dash"
    - "Hand-written mirrors keep the generated optionality (TicketReadiness fields optional) so generated PhaseDetail rows and hand-written Ticket rows both satisfy CycleTableTicket without a cast"

key-files:
  created:
    - ui/src/entities/Ticket/lib/readiness.ts
    - ui/src/entities/Ticket/lib/readiness.test.ts
    - ui/src/entities/Ticket/ui/ReadinessTag/ReadinessTag.tsx
    - ui/src/entities/Ticket/ui/ReadinessTag/ReadinessTag.test.tsx
    - ui/src/entities/Ticket/ui/ReadinessTag/index.ts
    - ui/src/entities/Ticket/ui/DependencyMarks/DependencyMarks.tsx
    - ui/src/entities/Ticket/ui/DependencyMarks/DependencyMarks.test.tsx
    - ui/src/entities/Ticket/ui/DependencyMarks/index.ts
  modified:
    - ui/src/entities/Ticket/model/types.ts
    - ui/src/entities/Ticket/index.ts
    - ui/src/entities/Ticket/api/ticketApi.ts
    - ui/src/shared/api/rtkApi.ts
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
    - ui/src/widgets/CycleTicketTable/sortTickets.ts
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx
    - ui/src/pages/PhasePage/PhasePage.test.tsx
    - ui/src/pages/CyclesPage/CyclesPage.test.tsx
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/lib/describeEvent.ts
    - ui/src/entities/Notification/lib/describeEvent.test.ts

key-decisions:
  - "The hand-written TicketReadiness keeps the generated type's optional fields; readinessView treats a missing or malformed blocked_by as [] and blocks_count as 0"
  - "Ready is derived from an empty blocked_by plus an IDEA/BACKLOG/TODO status, not from readiness.ready, so the tag and the key list cannot disagree"
  - "describeEvent's 3-shown helper is renamed shortList (from tzCodeList) and shared by the ТЗ and the dependency lines"

requirements-completed: []

duration: 6min
completed: 2026-11-13
---

# Phase 9 Plan 05: Readiness column, readiness pieces and the dependency history line Summary

**The phase page and Cycles page tickets tables show a Readiness column (Ready, Blocked by UL-x with links and a +n overflow, Blocks n) from each server row. The shared ReadinessTag, NeedStateIcon and WontFixTag are in `entities/Ticket`. A `'TicketDeps'` cache tag is in place, and the history reads `added UL-7 to Needs and removed UL-9`.**

## Performance

- **Duration:** about 6 min
- **Completed:** 2026-11-13T03:33Z
- **Tasks:** 3 (one tracer, two TDD tasks)
- **Files:** 20 changed (8 created, 12 modified)

## Accomplishments

- `readinessView(status, readiness)` implements the UI-SPEC rule table:
  - a closed ticket shows nothing;
  - `Ready` shows only before the ticket starts;
  - `Blocked by` shows for any open status with open needs;
  - `Blocks n` comes after the first tag on any open ticket;
  - a row without readiness shows nothing.
- `ReadinessTag` draws outlined tags with icons and sentence-case words.
  - Icons are `aria-hidden`, and colours come only from tokens and presets (no raw hex).
  - Keys are nowrap `Link`s to `/tickets/UL-n`. A key link is named `UL-7: title` when titles are given.
  - Tables show 3 keys and a focusable `+n`. Its Tooltip opens on hover and on focus, and its `aria-label` reads `2 more: UL-10, UL-11`. `full` lists every key.
- `NeedStateIcon` and `WontFixTag` are ready for the ticket card (09-06) and the graph (09-07).
- The Readiness column in `CycleTicketTable`:
  - It is 200 px wide, after Status and before Priority.
  - Its width counts into `scroll.x`: 1112 px, or 1224 px in plan mode.
  - A cell with no tag shows a secondary `—`.
- `'TicketDeps'` is now in `tagTypes`, and the four ticket write mutations invalidate it.
- `DEPENDENCY_CHANGE` is added to `EventKind`. `describeEvent` gives the added, removed and both wordings, cuts each side at 3 keys with "and {m} more", joins cut sides with `; `, and falls back to `dependencies`.

## Task Commits

1. **Task 1 (tracer): the Readiness column** `76aa6307` (feat)
2. **Task 2: overflow, marks, cache tag**: RED `ddcae91b` (test), GREEN `571f760a` (feat)
3. **Task 3: the history line**: RED `ef727cd7` (test), GREEN `512dc8db` (feat)

## Decisions Made

See the `key-decisions` list in the frontmatter.

## Deviations from Plan

**1. [Rule 1 - Test baseline] Updated the table geometry tests for the wider table**
- **Found during:** Task 1.
- **What changed:** two existing `CycleTicketTable` tests asserted 912 px and 1024 px widths. The new 200 px column makes these 1112 px and 1224 px, as the plan intended, so I updated the assertions.
- **Commit:** `76aa6307`

**2. [Minor] Added `isReadinessEmpty` to the barrel next to `readinessView`**
- The table chooses its `—` with the same rule that draws the tag, so the cell logic is not written twice.

**3. [Minor] Renamed `tzCodeList` / `TZ_CODES_SHOWN` to `shortList` / `LIST_SHOWN` in `describeEvent.ts`**
- These are now shared by two lines. No behaviour changed; the ТЗ tests still pass.

**Total deviations:** 1 test-baseline update and 2 small refactors, with no change in scope.

## TDD Gate Compliance

- Task 2: RED `ddcae91b`. Seven tests failed: the overflow test and the missing `NeedStateIcon` / `WontFixTag` exports. GREEN is `571f760a`.
- Task 3: RED `ef727cd7`. Seven `DEPENDENCY_CHANGE` tests failed. GREEN is `512dc8db`.

## Verification

- Targeted runs during each task: `CycleTicketTable`, `PhasePage`, `readiness`, `ReadinessTag`, `DependencyMarks`, `CyclesPage`, `ticketApi`, `describeEvent` and `ActivityTimeline` all pass.
- Full UI run before this summary:
  - `npx vitest run`: 153 files and 3175 tests passed.
  - `npx tsc -b` is clean.
  - `npx eslint .` is clean.
- No `dangerouslySetInnerHTML` in the touched slices (T-09-24). No raw hex in `ReadinessTag/`.
- The 320 px wrap check is left for end-of-phase UAT (UI-SPEC backstop).

## Known Stubs

None.

## Next Phase Readiness

- 09-06 can use `ReadinessTag` with `full` and `titles`, `NeedStateIcon`, `WontFixTag`, the `DependencyTree` types and the `'TicketDeps'` tag.
- 09-07 can use `ReadinessTag` without `full` on graph cards, and `'TicketDeps'` for the graph's cache entry.

## Self-Check: PASSED
