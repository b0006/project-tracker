---
phase: 09-ticket-dependencies
plan: 06
subsystem: ui
tags: [dependencies, ticket-page, tree, rtk-query, antd, fsd]
status: complete

requires:
  - phase: 09-ticket-dependencies
    provides: "09-02: PUT/DELETE /tickets/{ref}/dependencies/{dep_ref}, GET …/dependencies/tree, the dependencies block on single answers, the error codes"
  - phase: 09-ticket-dependencies
    provides: "09-05: ReadinessTag (full, titles), NeedStateIcon, WontFixTag, the dependency types and the 'TicketDeps' tag"
provides:
  - addDependency / removeDependency (single-link PUT / DELETE) and getDependencyTree in entities/Ticket
  - MAX_NEEDS, DEPENDENCIES_FORBIDDEN / UNKNOWN / GENERIC, NEEDS_CAP_LINE and dependencyErrorParts in entities/Ticket
  - the presentational DependencyTree and treeKeys in entities/Ticket
  - the global dependency_self, dependency_cycle and too_many_dependencies lines
  - features/EditTicketDependencies, the ticket page Dependencies card, mounted between the sidebar and the ТЗ card
affects: [09-08 docs, end-of-phase UAT]

actuals:
  tokens: 20800
  tasks: 3
  commits: 5
plan_head_before: a7816821ea4901da66b92edfb8e6e4cf6a664628
plan_head_after: 73e822127bf9a5690a755fbd2dc146bcf27d79fc

tech-stack:
  added: []
  patterns:
    - "Focus after a remove is a pending target id applied in an effect after the render that re-enables the controls; controls are found by a data-dep-control attribute in the card body (callback refs passed through props trip the React Compiler refs lint)"
    - "A picker that must stay open after a single-select pick ignores the Select's one delayed close (keepOpen ref) while keeping `open` controlled"

key-files:
  created:
    - ui/src/entities/Ticket/lib/dependencies.ts
    - ui/src/entities/Ticket/lib/dependencies.test.ts
    - ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx
    - ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.css
    - ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.test.tsx
    - ui/src/entities/Ticket/ui/DependencyTree/treeData.ts
    - ui/src/entities/Ticket/ui/DependencyTree/index.ts
    - ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx
    - ui/src/features/EditTicketDependencies/EditTicketDependencies.test.tsx
    - ui/src/features/EditTicketDependencies/DependencyPicker.tsx
    - ui/src/features/EditTicketDependencies/pickerOptions.ts
    - ui/src/features/EditTicketDependencies/pickerOptions.test.ts
    - ui/src/features/EditTicketDependencies/useDebouncedValue.ts
    - ui/src/features/EditTicketDependencies/index.ts
  modified:
    - ui/src/entities/Ticket/api/ticketApi.ts
    - ui/src/entities/Ticket/api/ticketApi.test.ts
    - ui/src/entities/Ticket/index.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/pages/TicketPage/TicketPage.tsx
    - ui/src/pages/TicketPage/TicketPage.test.tsx

key-decisions:
  - "The barrel exports the tree answer type as DependencyTreeAnswer, because the component takes the name DependencyTree; the model interface keeps the server's name"
  - "The tree CSS does not copy DocsTree's shrink-to-column rules: the tree is max-content wide and scrolls inside its region, and each title ellipsizes at its own 240px"
  - "Codes with an existing global line (network_error, rate_limited, not_found, invalid_ticket_key and the new three) keep it on the card; only a code without a line reads the generic dependency line"

requirements-completed: []

duration: 14min
completed: 2026-11-13
---

# Phase 9 Plan 06: Ticket page Dependencies card and dependency tree Summary

**The ticket page has a Dependencies card. It shows the ticket's readiness with the full Blocked by list, Needs with ✓/✗ and status (or won't fix), and Blocks. A lead or sub-lead adds a link from either side in two clicks and removes one in one click, with single-link PUT/DELETE. Anyone can open the transitive tree in either direction, with path keys, `(see above)` repeats and the truncation notice.**

## Performance

- **Duration:** about 14 min
- **Completed:** 2026-11-13T03:50Z
- **Tasks:** 3 (one tracer, two TDD tasks)
- **Files:** 21 changed (14 created, 7 modified)

## Accomplishments

- **Entity:**
  - `addDependency` and `removeDependency` each send one link. Each invalidates both tickets, the needing ticket's history, `TicketDeps`, `Phase`, `cycles` and the list. RTK also applies these on a failure, so a refused change resyncs the card.
  - `getDependencyTree` provides `TicketDeps` and the ticket's own tag.
  - The card's error lines and `dependencyErrorParts` live in `ui/src/entities/Ticket/lib/dependencies.ts`. A loop path or the unknown keys are added only when they are string lists, and are rendered as React text.
- **Card (`features/EditTicketDependencies`):**
  - The first line is the readiness, with every open need as a link named `UL-7: title`. A closed ticket shows no readiness line.
  - Needs and Blocks are real lists, open first, then closed, each by key number.
  - Status tags come from `STATUS_COLOR`, with `WontFixTag` replacing `WONTFIX`. Titles are links clamped to 2 lines.
  - **+ Needs** / **+ Blocks** swap into a focused, open search picker:
    - The search is debounced by 250 ms and limited to 20 hits.
    - It leaves out the ticket itself and every key already in Needs or Blocks.
    - Before typing it shows a hint, then a spin while searching, "No ticket matches." with no hits, or "Couldn't search. Try again." on a failure.
    - It stays open and cleared after a pick. It folds back on blur with an empty search, or on Esc, which returns focus to the + button.
  - × sends DELETE on the right pair. Focus then moves to the next row's ×, or to the + button after the last row.
  - One in-flight guard covers the whole card:
    - a double click sends one request;
    - the clicked × shows loading and the other controls are disabled;
    - the body has `aria-busy`.
  - On `forbidden` the card toasts its own line and reads `/auth/me` once, so a demoted sub-lead drops to the read-only card.
  - At 30 needs, **+ Needs** is disabled and the cap line shows under it.
  - Plain members see the rows only.
- **Tree:**
  - **Show tree** / **Hide tree** has `aria-expanded` and `aria-controls`, and appears only when a list has a row.
  - A Needs | Blocks Segmented starts on Needs when the ticket needs anything.
  - Level 1 is expanded on every load and on a direction change. **Expand all** / **Collapse all** work over the whole tree.
  - It shows "Loading the tree…" while loading, and an error Alert with **Try again** on a failure.
  - Nodes use path keys. Repeats are leaves marked `(see above)`, with one notice explaining them. Truncation shows the InfoCircle notice.
  - The tree sits in a focusable `region` named "Dependency tree" with `overflowX: auto` and no `height` prop.
- **Ticket page:** the card renders between `TicketSidebar` and `EditTicketTz`, from the ticket answer alone, with no `/dependencies` request.

## Task Commits

1. **Task 1 (tracer): add a need in two clicks** `b57b5f88` (feat)
2. **Task 2: the complete card**: RED `086a48e4` (test), GREEN `500aeb85` (feat)
3. **Task 3: the dependency tree**: RED `d6ea7cdc` (test), GREEN `73e82212` (feat)

## Decisions Made

See the `key-decisions` list in the frontmatter.

## Deviations from Plan

**1. [Rule 3 - Blocking] The tree answer type is exported as `DependencyTreeAnswer`**
- **Found during:** Task 3.
- **Issue:** the plan names both the 09-05 type and the new component `DependencyTree`. The barrel cannot export both under one name (TS2300).
- **Fix:** the barrel exports the type as `DependencyTree as DependencyTreeAnswer`, and the model interface keeps the server's name. Nothing outside the entity used the type.
- **Commit:** `73e82212`

**2. [Rule 3 - Blocking] `treeKeys` and the tree-data builder moved to `ui/src/entities/Ticket/ui/DependencyTree/treeData.ts`**
- **Issue:** `react-refresh/only-export-components` refuses a component file that also exports a function.
- **Commit:** `73e82212`

**3. [Rule 1 - Bug avoided] The tree CSS does not copy DocsTree's shrink rules**
- **Issue:** with DocsTree's `width: 100%; min-width: 0` on nodes, a 23-level tree would squeeze its titles to nothing instead of scrolling sideways, which goes against UI-SPEC Contract 3.
- **Fix:** the tree is `max-content` wide inside its `overflow-x: auto` region, and each title ellipsizes at `maxWidth: 240`.
- **Commit:** `73e82212`

**4. [Minor] The picker is its own file, `DependencyPicker.tsx`, in the feature slice**
- This keeps the card readable. The slice and its public surface are unchanged.

**5. [Minor] Focus targets use `data-dep-control` attributes, not callback refs**
- Callback refs passed through row props tripped the React Compiler `react-hooks/refs` lint. The effect now finds the control in the card body instead.

**Total deviations:** 3 blocking or bug fixes and 2 structural choices, with no change in scope.

## TDD Gate Compliance

- Task 2: RED `086a48e4` failed 27 tests: the missing lib, `pickerOptions`, the error lines, `removeDependency` and the card behaviours. GREEN is `500aeb85`.
- Task 3: RED `d6ea7cdc` failed 11 tests: the missing `DependencyTree` / `treeKeys` and the card's tree section. GREEN is `73e82212`.

## Verification

- Targeted runs per task passed: `EditTicketDependencies`, `pickerOptions`, `dependencies`, `ticketApi`, `TicketPage`, `getErrorCode` and `DependencyTree`.
- Full UI run before this summary:
  - `npx vitest run`: 157 files and 3223 tests passed.
  - `npx tsc -b` is clean.
  - `npx eslint .` is clean.
  - `npm run build` built.
- Acceptance greps:
  - The PUT URL and hook exports are in the entity.
  - The card element sits after `<TicketSidebar` and before `<EditTicketTz`.
  - `features/EditTicket` and `features/EditTicketTz` do not import the new feature.
  - No `patchTicket` appears in the card.
  - `aria-busy`, `selectCanAssignOthers` and `useLazyMeQuery` are present.
  - There is no `height=` in `DependencyTree.tsx`, and `(see above)` is present.
  - There is no `dangerouslySetInnerHTML` in the touched slices (T-09-27).
- **Human check left for end-of-phase UAT:** the 320 px pass on a ticket with 10 needs, 15 blocks and a 23-level tree (UI-SPEC backstop "Deep tree at 320px").

## Known Stubs

None.

## Next Phase Readiness

- 09-08 (docs) can describe the card: readiness line, Needs/Blocks, two-click add, one-click remove, member read-only view and the tree, plus the three new error lines.

## Self-Check: PASSED

- All 14 created files exist.
- Commits `b57b5f88`, `086a48e4`, `500aeb85`, `d6ea7cdc` and `73e82212` are ancestors of HEAD.
