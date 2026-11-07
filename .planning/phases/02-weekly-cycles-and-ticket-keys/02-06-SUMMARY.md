---
phase: 02-weekly-cycles-and-ticket-keys
plan: 06
subsystem: ui
status: complete
tags: [cycles, react, antd, rtk-query, fsd, filters, badges, timeline]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: "useCycleLabels, formatCycleRange, TakeButton, Plan-mode deep links, CycleTicketTable (02-05); ?cycle= filter, cycle_key / added_mid_cycle / carry_count, invalid_cycle_key (02-04); TicketKey, TitleAndBody actions slot (02-02)"
provides:
  - "TicketFilterBar: Filters.cycle, showCycle, the All · This week · Next week Segmented and the unrecognised-value tag; TicketLoadAlert and cycleListEmptyText"
  - "?cycle= on /board, /active, /my-backlog, /backlog, /archive with empty, invalid and error states"
  - "entities/Ticket TicketBadges (Mid-cycle, Carried ×N) on board cards, list rows, the Cycles table and the ticket page"
  - "TitleAndBody.meta, TicketSidebar.cycleSlot / takeSlot, pages/TicketPage/ui/TicketCycleRow (+ TicketCycleLink)"
  - "Board auto-add toast"
  - "entities/Notification describeEvent, KIND_LABEL, SYSTEM_ACTOR; EventKind CYCLE_CHANGE"
  - "TakeButton.ariaLabel"
affects: [phase-3-report]

actuals:
  tokens: 29000
  tasks: 3
  commits: 5
plan_head_before: 813d45284f122a14a8c0c26113000716cf8af2f7
plan_head_after: f0001a655ac51036577ea25a33d47fde21707f3e

tech-stack:
  added: []
  patterns:
    - "URL-owned filter with an out-of-options value: the Segmented gets '' for a value it can't show (AntD 6.3.6 renders no selection) and a closable Tag explains it"
    - "One load-failure component for every ticket list: TicketLoadAlert switches on getErrorCode (invalid_cycle_key → warning + Show all tickets, else error + Reload tickets)"
    - "Cross-feature composition by slots: the ticket page fills TicketSidebar's cycleSlot and takeSlot and TitleAndBody's meta"
    - "One event-summary helper in the entity (describeEvent) for every event list"

key-files:
  created:
    - ui/src/widgets/TicketFilterBar/cycleFilter.ts
    - ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx
    - ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx
    - ui/src/pages/BoardPage/BoardPage.test.tsx
    - ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.tsx
    - ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.test.tsx
    - ui/src/entities/Ticket/ui/TicketBadges/index.ts
    - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
    - ui/src/widgets/TicketList/TicketList.test.tsx
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx
    - ui/src/pages/TicketPage/ui/TicketCycleRow.tsx
    - ui/src/entities/Notification/lib/describeEvent.ts
    - ui/src/entities/Notification/lib/describeEvent.test.ts
    - ui/src/widgets/ActivityTimeline/ActivityTimeline.test.tsx
    - ui/src/widgets/RecentActivityPanel/RecentActivityPanel.test.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx
  modified:
    - ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx
    - ui/src/widgets/TicketFilterBar/index.ts
    - ui/src/pages/BoardPage/BoardPage.tsx
    - ui/src/widgets/TicketListView/TicketListView.tsx
    - ui/src/pages/MyBacklogPage/MyBacklogPage.tsx
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/entities/Ticket/index.ts
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
    - ui/src/widgets/CycleTicketTable/sortTickets.ts
    - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
    - ui/src/features/EditTicket/TitleAndBody.tsx
    - ui/src/features/EditTicket/TicketSidebar.tsx
    - ui/src/features/TakeTicket/TakeButton.tsx
    - ui/src/pages/TicketPage/TicketPage.tsx
    - ui/src/pages/TicketPage/TicketPage.test.tsx
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/index.ts
    - ui/src/widgets/ActivityTimeline/ActivityTimeline.tsx
    - ui/src/widgets/RecentActivityPanel/RecentActivityPanel.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - docs/ARCHITECTURE.md
    - CHANGELOG.md

key-decisions:
  - "The Segmented's 'no selection' for ?cycle=2026-W45 / none is value '' outside the options. AntD 6.3.6 shows no selected item for it (asserted in tests), so no controlled wrapper was needed (the plan's flagged assumption holds)"
  - "The board's empty-cycle state and the ticket page's lead Add / Remove actions are react-router Links (accent link style), not Buttons inside Links, so there is no nested interactive element and the href is the Plan-mode deep link"
  - "The auto-add toast fires only for a move into IN_PROGRESS whose response cycle_key is non-null, differs from the card's previous cycle_key and equals the cached current cycle key (or the current key isn't loaded yet). 'as mid-cycle work' only when the server says added_mid_cycle"
  - "describeEvent keeps the timeline's wording where the three old copies disagreed (status X → Y, assignee changed), and CREATE reads 'created: {title}' when the payload has a title (the dashboard's wording, so the panel keeps the title), else 'created the ticket'"
  - "The notifications drawer and the dashboard panel now show the actor (bold) before the summary, like the timeline, because the CYCLE_CHANGE sentences ('added it to …', 'carried it over …') need a subject and U19 names Tracker in the notifications"
  - "Remove from cycle shows for a lead on any ticket in the active or next cycle, regardless of status; Add links only for open (not DONE / WONTFIX) tickets with no cycle. The server's plan preview stays the judge"

patterns-established:
  - "Ticket list page contract: read every filter (cycle included) from the URL, delete the same key list on change, reset page=1, render TicketLoadAlert on error and pass cycleListEmptyText to TicketList"

requirements-completed: [CYC-03, CYC-04, CYC-06, CYC-07]

coverage:
  - id: D1
    description: "Cycle Segmented first in TicketFilterBar (aria-label Cycle), ?cycle=current/next, All writes no param, unrecognised values show no selection plus a closable Cycle: {key} / Not in a cycle tag, tooltips from useCycleLabels omitted while loading; board and the four lists read and write it and reset page"
    requirement: CYC-07
    verification:
      - kind: integration
        ref: "ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx; ui/src/pages/BoardPage/BoardPage.test.tsx#BoardPage: the cycle filter"
        status: pass
    human_judgment: false
  - id: D2
    description: "Board: first-load Spin, cycle Empty with the lead's Plan this week / Plan next week link, invalid_cycle_key warning with Show all tickets, other failures with Reload tickets; lists: cycle emptyText and the same Alerts"
    requirement: CYC-07
    verification:
      - kind: integration
        ref: "ui/src/pages/BoardPage/BoardPage.test.tsx#BoardPage: empty, invalid and error states; ui/src/widgets/TicketList/TicketList.test.tsx (emptyText)"
        status: pass
    human_judgment: false
  - id: D3
    description: "TicketBadges Mid-cycle / Carried ×N with text, icon, colour, tooltip and aria-label, null when neither; on board cards (row only when a badge applies), list rows, the Cycles table and the ticket page meta row"
    requirement: CYC-06
    verification:
      - kind: unit
        ref: "ui/src/entities/Ticket/ui/TicketBadges/TicketBadges.test.tsx"
        status: pass
      - kind: integration
        ref: "ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx#badges; ui/src/widgets/TicketList/TicketList.test.tsx; ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx; ui/src/pages/TicketPage/TicketPage.test.tsx"
        status: pass
    human_judgment: false
  - id: D4
    description: "Board auto-add toast: mid-cycle, plain 'Added to this week.', and no claim when the cycle did not change"
    requirement: CYC-04
    verification:
      - kind: integration
        ref: "ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx#the auto-add toast"
        status: pass
    human_judgment: false
  - id: D5
    description: "Ticket page: sidebar Cycle row (This week / Next week / past key / Not in a cycle), lead-only Add to this week / Add to next week / Remove from cycle Plan-mode links, block Take (aria-label Take UL-42) for open unassigned tickets that disappears after a take"
    requirement: CYC-03
    verification:
      - kind: integration
        ref: "ui/src/pages/TicketPage/TicketPage.test.tsx#TicketPage: cycle, badges, plan links and Take"
        status: pass
    human_judgment: false
  - id: D6
    description: "describeEvent with the CYCLE_CHANGE table, the fallback, Tracker for a null actor and every existing kind; used by the timeline, the notifications drawer and the dashboard panel"
    requirement: CYC-04
    verification:
      - kind: unit
        ref: "ui/src/entities/Notification/lib/describeEvent.test.ts"
        status: pass
      - kind: integration
        ref: "ui/src/widgets/ActivityTimeline/ActivityTimeline.test.tsx; ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx; ui/src/widgets/RecentActivityPanel/RecentActivityPanel.test.tsx"
        status: pass
    human_judgment: false
  - id: D7
    description: "'Carried ×12' + 'Mid-cycle' wrap inside a board card without overflowing at 1280px and 1024px"
    verification: []
    human_judgment: true
    rationale: "Layout at a real viewport width; jsdom has no layout engine. Backstop truth; recorded open in .planning/WINDOWS.md"
  - id: D8
    description: "The board filter round-trips through the URL and survives a real browser reload"
    requirement: CYC-07
    verification:
      - kind: integration
        ref: "ui/src/pages/BoardPage/BoardPage.test.tsx (render with ?cycle=next selects Next week)"
        status: pass
    human_judgment: true
    rationale: "The test proves the URL → control direction with MemoryRouter; a real reload is a browser check. Recorded open in .planning/WINDOWS.md"

duration: 16min
completed: 2026-11-07
---

# Phase 2 Plan 06: Cycles on Every Screen Summary

**The board and the four list pages filter to This week or Next week from a URL-driven Segmented, with their own empty, invalid-filter and load-error states. Board cards, list rows, the Cycles table and the ticket page show Mid-cycle and Carried ×N badges. The ticket page shows its cycle, gives anyone one-click Take and gives a lead Add / Remove links into Plan mode. A board move into IN_PROGRESS says when it joined the week, and one `describeEvent` explains every cycle move in the timeline, the notifications and the dashboard, crediting system moves to "Tracker".**

## Performance

- **Duration:** about 16 min
- **Completed:** 2026-11-07
- **Tasks:** 3 of 3
- **Files:** 38 changed (16 created), +1895 / -154
- **UI suite:** 266 → 335 passing. Build clean. Lint has 0 problems: the old TicketList `exhaustive-deps` warning is fixed. `npm run codegen` leaves `ui/src/shared/api/generated/` unchanged. Backend 673 passing; it was not touched.

## Accomplishments

- **Task 1 (tracer): the cycle filter.**
  - `TicketFilterBar` gains `Filters.cycle` and `showCycle` (default true). It renders `Segmented aria-label="Cycle"` first, with All / This week / Next week. All calls `set('cycle', undefined)`, so the URL gets no param.
  - Option tooltips are `2026-W46 · Nov 9–13` from `useCycleLabels`. They are left out while the cycle queries load, and the control still works.
  - `?cycle=2026-W45` / `?cycle=none` show no selection and a closable tag (`Cycle: 2026-W45` / `Not in a cycle`). Closing it returns to All.
  - `cycleFilter.ts` holds the value → segment / tag / emptyText mapping. `TicketLoadAlert` holds the two Alerts.
  - `BoardPage`, `TicketListView` (Active, Backlog, Archive) and `MyBacklogPage`:
    - read `cycle` from the URL and add it to the `updateFilters` key list;
    - pass it to `useListTicketsQuery`;
    - keep resetting `page=1` (lists).
  - The board now uses `isLoading` for the first Spin. It shows `TicketLoadAlert` on any error, which closes its missing error state, and the cycle `Empty` (with the lead's plan link) in place of the four columns.
  - The lists show `TicketLoadAlert` and pass `cycleListEmptyText` to the new `TicketList.emptyText`.
  - The tracer gate was re-run after the commit (17 tests and the build passed) before the next task.
- **Task 2: badges, the ticket page and the toast.**
  - `TicketBadges` in `entities/Ticket`:
    - outlined cyan **Mid-cycle** with `PlusCircleOutlined`, aria-label "Added mid-cycle" and the tooltip "Added to {key} after the cycle started.";
    - outlined magenta **Carried ×N** with `RetweetOutlined`, aria-label "Carried over N time(s)" and the 1 / N tooltip;
    - `Space size={4} wrap`, and null when neither applies.
  - Board cards render the badges in a 4px row under the title only when one applies. List rows and the Cycles table show them after the title link.
  - `changeStatus` on the board compares the PATCH response's `cycle_key` with the card's previous one and with `useCycleLabels().current`, then picks one of the three toasts.
  - `TitleAndBody.meta` (8px under the title row). `TicketSidebar.cycleSlot` is the Cycle row after Assignees at `token.fontSizeSM` secondary. `TicketSidebar.takeSlot` sits under Watch. `features/EditTicket` imports no other feature.
  - `pages/TicketPage/ui/TicketCycleRow.tsx` has two parts:
    - `TicketCycleLink`: "This week · K" → `/cycles`, "Next week · K" → `/cycles/next`, a past key → `/cycles/K`;
    - `TicketCycleRow`: that link or "Not in a cycle", plus the lead-only `?plan=1&add=UL-42` / `&remove=UL-42` links.
  - `TicketPage` fills the meta row (badges + cycle link), `cycleSlot` and `takeSlot`. The block `TakeButton` (`aria-label` "Take UL-42") shows only for an open ticket with no assignees.
- **Task 3: describeEvent and the docs.**
  - `describeEvent(event, nameOf) → { actor, summary }` merges the three `summarize` copies and adds the CYCLE_CHANGE table:
    - plan add / remove;
    - `auto_add`;
    - `carry_over`;
    - the `cycle {from ?? none} → {to ?? none}` fallback.
  - It also keeps `KIND_LABEL` (with `CYCLE_CHANGE: 'cycle change'`) as the fallback and returns `Tracker` for a null actor. `EventKind` gains `'CYCLE_CHANGE'`.
  - `ActivityTimeline`, `NotificationsPanel` and `RecentActivityPanel` call it. The timeline moves to `Timeline items[].content` and `token.fontSizeSM`.
  - `docs/ARCHITECTURE.md`: the UI component row names `entities/Cycle`, the Cycles page and its features, `TicketBadges`, the ticket-page slots, `describeEvent`, `QuickOpen` and the `?cycle=` URL filter. The generated-client row points cache-tag tweaks at each entity's `cacheTags.ts`.
  - `CHANGELOG.md`: the 0.8.0 "Cycles on every screen" bullet. The section title is now "(2026-11-07, not yet deployed)".

## Task Commits

1. **Task 1 (tracer): the cycle filter on the board and lists.** `06ccc5b` (feat)
2. **Task 2: badges, the ticket-page Cycle row, plan links, Take and the toast.** RED `a5da5fd` (test), GREEN `6751280` (feat)
3. **Task 3: describeEvent, CYCLE_CHANGE and the docs.** RED `014b026` (test), GREEN `f0001a6` (feat)

## TDD Gate Compliance

- **Task 2:** `a5da5fd` was committed with 18 failing tests:
  - TicketBadges could not import;
  - the board badges and the two auto-add toasts were missing;
  - the list and table badges were missing;
  - the ticket-page meta, Cycle row, lead links and Take were missing.
  - Nine tests passed at RED because they lock absences or existing behaviour: the unchanged-cycle toast, "no badge row", member and DONE cases with no links or Take, and the three original TicketPage tests. GREEN came in `6751280`.
  - In GREEN the badge test gained a `ResizeObserver` polyfill, because the Tooltip measures its trigger in jsdom. That is test plumbing; no assertion changed.
- **Task 3:** `014b026` was committed with 28 failing tests: `describeEvent` could not import, and the three widgets showed no CYCLE_CHANGE sentence and no Tracker. GREEN came in `f0001a6`.
- Task 1 is `type="tracer"`, not TDD. Its tests were written with the code in one `feat` commit.
- No REFACTOR commits were needed.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- An out-of-options value is "no selection" in AntD 6.3.6.
- The plan links are plain router Links.
- The toast needs a real cycle change into this week.
- `describeEvent` keeps the majority wording and keeps the CREATE title.
- The drawer and the dashboard now show the actor.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `cycleFilter.ts` and `TicketLoadAlert.tsx` in `widgets/TicketFilterBar`**
- **Found during:** Task 1
- **Issue:**
  - The board and both list views need the same two Alerts and the same value mapping.
  - Exporting non-components from `TicketFilterBar.tsx` trips `react-refresh/only-export-components`, and new lint warnings are not allowed.
- **Fix:** The mapping lives in `cycleFilter.ts` and the Alerts in `TicketLoadAlert.tsx`. Both are exported from the widget barrel. Neither file is in the plan's file list.
- **Commit:** `06ccc5b`

**2. [Rule 2 - Missing critical] `TakeButton.ariaLabel`**
- **Found during:** Task 2
- **Issue:** The plan wants `aria-label="Take UL-42"` on the ticket page, but `TakeButton` hard-codes `Take UL-42: {title}`.
- **Fix:** An optional `ariaLabel` prop. Other callers are unchanged. `features/TakeTicket/TakeButton.tsx` is not in the plan's file list.
- **Commit:** `6751280`

**3. [Rule 2 - Missing critical] Badge fields on `CycleTableTicket`**
- **Found during:** Task 2
- **Issue:** The Cycles table's row type had no badge fields.
- **Fix:** Optional `cycle_key` / `added_mid_cycle` / `carry_count` in `sortTickets.ts`. Both the generated and the hand-written ticket types satisfy them.
- **Commit:** `6751280`

**4. [Rule 1 - Bug, pre-existing] TicketList `react-hooks/exhaustive-deps` warning**
- **Found during:** Task 1, in a file this plan touches
- **Fix:** `orderFor` moves inside the `useMemo`. Lint is now at 0 problems.
- **Commit:** `06ccc5b`

**5. [Scope] Extra tests**
- Added `TicketList.test.tsx`, `CycleTicketTable.test.tsx` and the three widget tests for `describeEvent`. The plan lists only the BoardPage, TicketFilterBar, KanbanBoard, TicketBadges, TicketPage and describeEvent tests. The extras cover the plan's `<behavior>` lines for list rows, the cycle table and the three event surfaces.

### Notes (no rule needed)
- The CycleTicketTable title cell keeps its existing `Flex gap={8}` (with `minWidth: 0` for the ellipsis) rather than `Space size={8}`. The result is the same 8px gap.
- `TicketBadges` takes a structural `{added_mid_cycle?, carry_count?, cycle_key?}` rather than `Pick<Ticket, …>`, so the generated `TicketResponse` (optional fields) fits without a cast.
- `describeEvent.ts` also exports `KIND_LABEL` and `SYSTEM_ACTOR` for reuse.

---

**Total deviations:** 4 auto-fixed (2 missing critical, 1 blocking lint, 1 pre-existing warning) plus extra tests and 3 notes. No architectural changes. No package added. `ui/package-lock.json` is unchanged.

## Issues Encountered

- `KanbanBoard` needs `ThemeProvider` (`useThemeContext`), so the BoardPage and KanbanBoard tests wrap the tree in it.

## Known Stubs

None.

## Threat Flags

None beyond the plan's `<threat_model>`:
- **T-02-25:** `?cycle=` goes to the server as is. `invalid_cycle_key` shows the warning with **Show all tickets** (tested).
- **T-02-26:** `describeEvent` returns plain strings rendered as React text.
- **T-02-27:** the Add / Remove links render only for `selectIsLead` (member cases tested), and Plan mode plus `require_lead` stay the guard.
- **T-02-SC:** no package added.

## Open Backstops (browser, for the orchestrator's verify step)

Recorded as open `unrun-verify` entries in `.planning/WINDOWS.md`:
- 'Carried ×12' + 'Mid-cycle' wrap inside a board card at 1280px and 1024px.
- The board's `?cycle=current` survives a real browser reload.

The Plan-mode bar at 768px is still open from 02-05.

## User Setup Required

None. There is no backend change, no migration and no deploy.

## Next Phase Readiness

- Phase 2's UI is complete. The phase-gate human checks are listed in the plan's `<verification>` (Cycles page, Take, Plan and Close in a browser, the board filter at 1280/1024, the Plan bar at 768, and one MCP call each for `cycle_status` and the `plan_cycle` preview).
- Phase 3 (Friday report) can reuse `describeEvent` for any event text and `TicketBadges` for carried work.

## Self-Check: PASSED

- Key files exist: TicketFilterBar/cycleFilter.ts, TicketFilterBar/TicketLoadAlert.tsx, TicketBadges/TicketBadges.tsx, TicketPage/ui/TicketCycleRow.tsx, Notification/lib/describeEvent.ts, and the new tests.
- Commits 06ccc5b, a5da5fd, 6751280, 014b026 and f0001a6 are ancestors of HEAD.
- Gates: UI 335 passed, build clean, lint 0 problems, codegen leaves no diff, backend 673 passed.
