---
phase: 09-ticket-dependencies
plan: 07
subsystem: ui
tags: [dependencies, phase-graph, roadmap, rtk-query, fsd, segmented]
status: complete

requires:
  - phase: 09-ticket-dependencies
    provides: "09-02: GET /phases/{num}/graph and the generated getPhaseGraph, PhaseGraph types"
  - phase: 09-ticket-dependencies
    provides: "09-05: ReadinessTag, NeedStateIcon, WontFixTag, TicketKey and the 'TicketDeps' tag"
provides:
  - getPhaseGraph cache entry [{type 'Phase', id num}, 'TicketDeps'] in entities/Phase/api/cacheTags.ts
  - PhaseGraph, PhaseGraphTicket, PhaseGraphOutside types and useGetPhaseGraphQuery from @/entities/Phase
  - widgets/PhaseDependencyGraph (levels by depth, readiness, Needs chips with the jump, Outside this phase, md columns, stacked phone levels, skeleton, error Alert)
  - the Table | Graph switch on /roadmap/:num, kept in the URL as ?view=graph (replace)
affects: [09-08 docs]

actuals:
  tokens: 11000
  tasks: 3
  commits: 5
plan_head_before: e8c394437566aa3b03037ef8d15192c1fa83fca9
plan_head_after: 06e0c38de3a82fa37958c405adead3b3b624571b

tech-stack:
  added: []
  patterns:
    - "The page composes two widgets in ticketsSlot (TicketsSlot in PhasePage), so no widget imports another"
    - "A chip jump: scrollIntoView (smooth unless reduced motion), focus({preventScroll}), a state highlight cleared by a timer that a new jump resets and unmount clears"
    - "Hover/focus underline for a text-colored link button lives in a small co-located CSS file (the SectionsCard.css / PhaseParts.css precedent)"

key-files:
  created:
    - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.tsx
    - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.css
    - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.test.tsx
    - ui/src/widgets/PhaseDependencyGraph/index.ts
  modified:
    - ui/src/entities/Phase/api/cacheTags.ts
    - ui/src/entities/Phase/model/types.ts
    - ui/src/entities/Phase/index.ts
    - ui/src/pages/PhasePage/PhasePage.tsx
    - ui/src/pages/PhasePage/PhasePage.test.tsx

key-decisions:
  - "Only the exact ?view=graph picks the graph (?view=GRAPH is the table); Table removes the param; both writes use replace"
  - "The graph widget mounts only while Graph is selected, so the graph request is sent only then"
  - "A key in a ticket's needs that is not on the graph is drawn as an outside link, so a chip never jumps to a missing card"
  - "The chip focuses its target with preventScroll, so the scrollIntoView call (smooth or auto) is the only scroll"
  - "The error Alert renders only with no data and no request in flight; Reload graph shows the skeleton while it refetches"

requirements-completed: []

duration: 8min
completed: 2026-11-13
---

# Phase 9 Plan 07: Phase dependency graph Summary

**The phase page now has a Table | Graph switch, kept in the URL as `?view=graph`. Graph lays the phase's tickets out by dependency depth. Each card shows its readiness and Needs chips. An in-phase chip jumps to and outlines the ticket it names; an outside chip links to that ticket. An Outside this phase section lists the tickets beyond the phase in both directions. From md up the levels are 240 px columns in a region that scrolls sideways; below md they stack. No graph library is used.**

## Performance

- **Duration:** about 8 min
- **Started:** 2026-11-13T03:52:59Z
- **Completed:** 2026-11-13T04:00:53Z
- **Tasks:** 3 (one tracer, two TDD tasks)
- **Files:** 9 changed (4 created, 5 modified)

## Accomplishments

- `getPhaseGraph` has its own cache entry, `[{type: 'Phase', id: num}, 'TicketDeps']`, so any phase write or any ticket or link write refetches it. The types and `useGetPhaseGraphQuery` are exported from `@/entities/Phase`.
- `PhasePage` builds `ticketsSlot` itself as a `Segmented` (`aria-label="Show tickets as"`, Table with `TableOutlined`, Graph with `ApartmentOutlined`) above either `CycleTicketTable` or `PhaseDependencyGraph`.
  - A phase with no tickets gets no switch.
  - The graph uses the phase query's refetch flags.
- `PhaseDependencyGraph`:
  - It shows the intro line, or the empty line when every ticket is on level 0 and nothing outside is named.
  - Each level has the heading `Level n` and a `plural` count, then a `role="list"` of cards in key-number order.
  - Each card (`id="graph-UL-n"`, `tabIndex=-1`) shows the key, the status tag, the title link (2-line clamp, `overflowWrap: anywhere`) and the `ReadinessTag`, which is empty for closed tickets.
  - When the ticket needs anything, a Needs line follows:
    - An in-phase chip is a text-colored link button with the Tooltip "Show in the graph". It scrolls the target into view, focuses it and outlines it in `colorPrimary` for 2 s.
    - An outside chip is a `Link` with `ExportOutlined` and the Tooltip "Outside this phase".
  - Outside this phase has two lists: Needed by tickets here (✓/✗, won't fix in place of WONTFIX, `for UL-…`) and Waiting on tickets here (`needs UL-…`). An empty group is left out.
  - From md up the levels sit in a `role="region"`, `tabIndex=0`, `overflowX: auto` container of 240 px columns on `colorFillQuaternary`. Below md they stack with gap 24.
  - While loading it shows `Skeleton active paragraph={{ rows: 4 }}`. A failed load shows an error Alert with **Reload graph**.
  - Optional fields are guarded, so a partial answer still renders.

## Task Commits

1. **Task 1 (tracer): the Table | Graph switch and the levels**: `86e33954` (feat)
2. **Task 2: readiness, chips, jump, outside section, columns**: RED `faf2d586` (test), GREEN `5c4bb21c` (feat)
3. **Task 3: loading and error states**: RED `83655d27` (test), GREEN `06e0c38d` (feat)

## Decisions Made

See the `key-decisions` list in the frontmatter.

## Deviations from Plan

**1. [Minor] Added a co-located `PhaseDependencyGraph.css` for the chip underline.**
- **Why:** the UI-SPEC wants in-phase chips in `colorText` with an underline on hover and focus. Inline styles cannot express `:hover` or `:focus-visible`.
- **Fix:** the same pattern as `SectionsCard.css` and `PhaseParts.css`. The file is not in the plan's `files_modified`.
- **Commit:** `5c4bb21c`

**2. [Minor] `Needs` keys that are not on the graph are drawn as outside links.**
- **Why:** this guards against a jump to a card that is not there. With a consistent server answer it never triggers.

**Total deviations:** 2 minor, with no change in scope.

## TDD Gate Compliance

- Task 2: RED is `faf2d586`. Seven of the 11 new tests failed: readiness and chips, the jump, reduced motion, the outside lists, won't fix, the region and the empty line. GREEN is `5c4bb21c`.
- Task 3: RED is `83655d27`. Three tests failed: the skeleton, the error Alert with Reload graph, and the table after a failed graph. The partial-answer test already passed because Task 2's guards cover it. GREEN is `06e0c38d`.

## Verification

- Targeted runs: `PhaseDependencyGraph` (14 tests) and `PhasePage` (21 tests) pass.
- Full UI run before this summary:
  - `npx vitest run`: 158 files and 3244 tests passed.
  - `npx tsc -b` is clean.
  - `npx eslint .` is clean.
  - `npm run build` succeeds (only the existing chunk-size warning).
- `grep` for raw hex or `<svg` in the widget prints nothing.
- `grep -rn "@/widgets/" ui/src/widgets/PhaseDependencyGraph/` prints nothing.
- Human check, left for end-of-phase UAT: `/roadmap/3?view=graph` with 27 tickets and 7 levels. At md width the region should scroll sideways with readable headings. At 320 px the levels should stack and the page should not scroll sideways.

## Known Stubs

None.

## Threat Flags

None. Titles and keys are React text and `Link` children (T-09-31). Only the exact `graph` value selects the graph (T-09-32). No package was installed (T-09-SC).

## Next Phase Readiness

- 09-08 (docs) can describe the Graph view, `?view=graph` and the Outside this phase section.

## Self-Check: PASSED
