---
phase: 02-weekly-cycles-and-ticket-keys
plan: 07
subsystem: ui
tags: [react, antd, table, accessibility, aria-label, flexbox, vitest, gap-closure]
gap_closure: true
gap_ids: [G-02-13, G-02-14, G-02-18]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: "02-06: TicketKey, CycleTicketTable, PlanCandidates, TicketList with row selection"
provides:
  - "TicketKey that never wraps or shrinks (white-space: nowrap, flex-shrink: 0)"
  - "Board card header that wraps the type/priority tags under the key"
  - "CycleTicketTable Title floor of 260px through a derived scroll.x (808 / 920 in Plan mode), wrapping title + badge cell"
  - "Named row checkboxes: 'Add UL-n to the plan' (Plan-mode candidates), 'Select UL-n' (list bulk selection)"
  - "UI-SPEC lines for the three contract changes"
affects: [phase-02-verification, cycles-page, board, list-pages]

actuals:
  tokens: 4900
  tasks: 2
  commits: 2
plan_head_before: 21bc9552dce7ef160a8091c08e282dff8034285e
plan_head_after: 5424c4be3246e55078b7cb724ca0db61cc82167f

tech-stack:
  added: []
  patterns:
    - "Fixed-layout AntD tables with an ellipsis column: reserve the flexible column's floor via scroll.x = floor + sum(numeric column widths), not via column minWidth (ignored in table-layout: fixed)"
    - "Naming AntD row-selection checkboxes: getCheckboxProps returning a module-local LabelledCheckbox type (CheckboxProps partial & { 'aria-label'?: string })"
    - "Layout tests read the rendered <table>/<col> inline styles, not the column props"

key-files:
  created:
    - ui/src/entities/Ticket/ui/TicketKey/TicketKey.test.tsx
  modified:
    - ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx
    - ui/src/features/PlanCycle/PlanCandidates.tsx
    - ui/src/features/PlanCycle/PlanCycle.test.tsx
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/widgets/TicketList/TicketList.test.tsx
    - .planning/phases/02-weekly-cycles-and-ticket-keys/02-UI-SPEC.md

key-decisions:
  - "Cycles table Title floor is enforced by scroll.x = 260 + fixed column widths (derived from the columns array), because the Title ellipsis forces table-layout: fixed where AntD minWidth is ignored (G-02-14)"
  - "Row-selection checkboxes are named after their ticket via getCheckboxProps with a widened local LabelledCheckbox return type instead of a type assertion (G-02-18)"

patterns-established:
  - "scroll.x derivation: TITLE_MIN_WIDTH + columns.reduce(numeric widths) keeps the floor correct when a column (e.g. Plan's Remove) is added"

requirements-completed: [KEY-01, CYC-02]

coverage:
  - id: D1
    description: "G-02-13: TicketKey renders with white-space: nowrap and flex-shrink: 0 everywhere it is drawn"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/entities/Ticket/ui/TicketKey/TicketKey.test.tsx#falls back to UL-{id} and stays on one line without shrinking"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Ticket/ui/TicketKey/TicketKey.test.tsx#renders the server key with the same style"
        status: pass
    human_judgment: false
  - id: D2
    description: "G-02-13: the board card header is a wrapping flex row with TicketKey as its direct child"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx#the card header wraps its tags under the key instead of squeezing it (G-02-13)"
        status: pass
    human_judgment: false
  - id: D3
    description: "G-02-14: Cycles tickets table is 808px (920px in Plan mode) in fixed layout, leaving exactly 260px for the width-less Title column; the title cell wraps"
    requirement: CYC-02
    verification:
      - kind: unit
        ref: "ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx#reserves 260px for Title: the table is 808px wide and scrolls on narrow screens"
        status: pass
      - kind: unit
        ref: "ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx#in Plan mode the Remove column widens the table to 920px and Title still keeps 260px"
        status: pass
      - kind: unit
        ref: "ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx#the title cell wraps, so the badges and \"Will remove\" drop under the title"
        status: pass
    human_judgment: false
  - id: D4
    description: "G-02-18: Plan-mode candidate checkboxes are named 'Add UL-n to the plan'; list bulk checkboxes 'Select UL-n'; every checkbox has an accessible name"
    requirement: CYC-02
    verification:
      - kind: unit
        ref: "ui/src/features/PlanCycle/PlanCycle.test.tsx#names every candidate checkbox after its ticket (G-02-18)"
        status: pass
      - kind: unit
        ref: "ui/src/widgets/TicketList/TicketList.test.tsx#names every bulk-selection checkbox after its ticket (G-02-18)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Browser backstop: at 1024px the board's TODO-column cards show the key on one line; at 768px with the sidebar open /cycles in Plan mode shows readable titles, scrolls sideways and shows the Carried badge in full"
    verification: []
    human_judgment: true
    rationale: "Real browser layout at 1024px / 768px cannot be proven in jsdom (no layout engine); the plan marks these truths as backstop for the orchestrator's verify step"

duration: 5min
completed: 2026-11-07
status: complete
---

# Phase 2 Plan 07: UAT gap closure (key wrap, Cycles table titles, checkbox names) Summary

**The UL-n key no longer wraps or shrinks (nowrap + flex-shrink 0, with the board card header wrapping its tags). The Cycles tickets table keeps a 260px Title through a derived `scroll.x` (808 / 920px). Every row checkbox is named after its ticket ("Add UL-n to the plan", "Select UL-n").**

## Performance

- **Duration:** about 5 min
- **Started:** 2026-11-07T12:35:10Z
- **Completed:** 2026-11-07T12:39:41Z
- **Tasks:** 2
- **Files modified:** 11 (1 created, 10 modified)

## Accomplishments

- **G-02-13:** `TicketKey` renders with `white-space: nowrap; flex-shrink: 0`. The board card header (`display: flex`) gets `flexWrap: 'wrap'` and `gap: 4`, so on a narrow card the type and priority tags drop under the key instead of squeezing it.
- **G-02-14:** `CycleTicketTable` computes `scrollX = TITLE_MIN_WIDTH (260) + the sum of the numeric column widths`: 808px normally, 920px with the Plan column. The width-less Title column always gets at least 260px in the fixed layout, and narrow screens scroll sideways. The title + badge `Flex` now wraps, so Mid-cycle, Carried ×N and Will remove drop under the title. The title link keeps its one-line ellipsis and native `title`.
- **G-02-18:** `PlanCandidates` sets `getCheckboxProps` to give each row `aria-label="Add UL-n to the plan"`. `TicketList` gives each row `aria-label="Select UL-n"`, falling back to `formatTicketKey(id)`. The header checkbox keeps AntD's "Select all".
- The UI-SPEC records all three contract changes: §8 accessibility, the Component Inventory TicketKey row, and the UI Considerations overflow row.
- Suite: 399 tests went to 407, all passing. `tsc -b` + vite build are green and ESLint reports 0 problems. No change to the API, the generated client, `package.json` or `package-lock.json` (`git diff --stat 7895a8a` on those paths is empty).

## Task Commits

1. **Task 1: the key stays on one line, and Cycles titles keep 260px (G-02-13, G-02-14)** - `bc4e8f4` (fix)
2. **Task 2: every row checkbox names its ticket, plus the UI-SPEC lines (G-02-18)** - `5424c4b` (fix)

**Plan metadata:** recorded in the docs commit that follows this SUMMARY.

## Files Created/Modified

- `ui/src/entities/Ticket/ui/TicketKey/TicketKey.tsx`: module-local `KEY_STYLE` (nowrap, flex-shrink 0), with a comment explaining why.
- `ui/src/entities/Ticket/ui/TicketKey/TicketKey.test.tsx` (new): `toHaveStyle` assertions for the fallback key and the server key.
- `ui/src/widgets/KanbanBoard/KanbanBoard.tsx`: card header gets `flexWrap: 'wrap', gap: 4`.
- `ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx`: runtime assertion that the key's parent header has `display: flex; flex-wrap: wrap` (plan-checker advisory 1).
- `ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx`: `TITLE_MIN_WIDTH = 260`, the derived `scrollX`, and `Flex wrap` in the Title cell.
- `ui/src/widgets/CycleTicketTable/CycleTicketTable.test.tsx`: a `renderTable` helper, a `geometry()` helper that reads the `<table>` and `colgroup > col` inline widths, the 808 and 920 layout cases (each with a 260 remainder and a width-less Title col), and the wrap case.
- `ui/src/features/PlanCycle/PlanCandidates.tsx`: `LabelledCheckbox` type and `candidateCheckbox`, wired as `getCheckboxProps`.
- `ui/src/features/PlanCycle/PlanCycle.test.tsx`: role+name queries, the click calls `onChange` with `['UL-7','UL-3']`, and every checkbox has an accessible name.
- `ui/src/widgets/TicketList/TicketList.tsx`: `LabelledCheckbox` type, `selectCheckbox`, and `getCheckboxProps`.
- `ui/src/widgets/TicketList/TicketList.test.tsx`: "Select UL-1"/"Select UL-2" queries, the click checks the box, and every checkbox has an accessible name.
- `.planning/phases/02-weekly-cycles-and-ticket-keys/02-UI-SPEC.md`: three lines, citing G-02-13, G-02-14 and G-02-18.

## Decisions Made

- The Title floor uses `scroll.x` and not the column's `minWidth`, as the plan says: rc-table forces `table-layout: fixed` with ellipsis, and that layout ignores `minWidth`. `scrollX` is derived from the `columns` array, so adding or removing a fixed column keeps the 260px floor without a new magic number.
- `KEY_STYLE` is typed with `import type { CSSProperties } from 'react'`, matching `QuickOpen.tsx`, and not with the `React.` namespace.

## Deviations from Plan

### Scope additions (orchestrator directives)

**1. Plan-checker advisory 1: KanbanBoard header wrap assertion**
- **Found during:** Task 1
- **What:** Added a test to `ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx` (not in the plan's `files_modified`). It asserts that TicketKey's direct parent, the card header, has `display: flex; flex-wrap: wrap`, and that the key itself has nowrap and flex-shrink 0.
- **Committed in:** `bc4e8f4`

**2. Task 1 `type="tracer"` treated as `auto`**
- Per the orchestrator. The tracer verify re-ran end to end: the filtered run (3 files, 12 tests) and the full suite, build and lint all passed before Task 2 started.

### Process notes

**3. TDD (Task 2): RED was observed but not committed separately**
- The new tests failed first for the expected reason ("Unable to find role=checkbox and name 'Add UL-3 to the plan'" / "'Select UL-1'": 2 failed, 28 passed). The implementation went in next, and tests and implementation were committed together in `5424c4b`.
- Why: the orchestrator requires the full suite to be green before every commit, so a red-only `test(...)` commit was not allowed.

**4. Commits on `main`**
- Per the orchestrator's sequential-execution directive (main working tree, `branching_strategy: none`), both task commits are on `main`. Nothing was pushed, and the root-pin guard passed before each commit.

**Total deviations:** 0 auto-fixed bugs. There were 2 scope/process additions directed by the orchestrator, plus 2 process notes.
**Impact on plan:** None on behaviour. The extra Kanban assertion strengthens the G-02-13 proof.

## Issues Encountered

None.

## Known Stubs

None. The stub scan of the added lines found no TODO, FIXME or placeholder.

## User Setup Required

None. No external service configuration is required.

## Next Phase Readiness

- G-02-13, G-02-14 and G-02-18 are closed at the unit level.
- The orchestrator still needs to do the browser backstop re-check (UAT tests 13, 14 and 18):
  - the board at 1024px;
  - `/cycles` in Plan mode at 768px with the sidebar open;
  - the accessibility tree for the candidate checkboxes.
- The phase is not marked complete here.
- Flagged and out of scope: `PlanCandidates` still uses `scroll={{ x: 720 }}`, which leaves about 160px of title. If the 768px re-check finds it cramped, the same `TITLE_MIN_WIDTH` derivation applies.

---
*Phase: 02-weekly-cycles-and-ticket-keys*
*Completed: 2026-11-07*

## Self-Check: PASSED

- Files: TicketKey.test.tsx and 02-07-SUMMARY.md exist
- Commits: bc4e8f4 and 5424c4b are ancestors of HEAD
- Acceptance greps: nowrap and flexShrink in TicketKey, TITLE_MIN_WIDTH = 260 and x: scrollX in CycleTicketTable, getCheckboxProps in both PlanCandidates and TicketList; the UI-SPEC has 3 G-02-1[348] refs
