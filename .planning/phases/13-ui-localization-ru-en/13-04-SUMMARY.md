---
phase: 13-ui-localization-ru-en
plan: 04
subsystem: ui
tags: [i18n, localization, react, antd, board, kanban, lists, filters, quick-open, bulk]
commits: 3
plan_head_before: 66a7451e26d6a2da6b9f044c203db5fd4624a227
plan_head_after: 429ce1fc86d6f8c3b6a7a0d4d54f9c8f0e4f6f4d

# Dependency graph
requires:
  - phase: 13-ui-localization-ru-en
    provides: the i18n foundation (flat en.ts/ru.ts dictionaries, useLanguageContext().t, translate(language, key, params)) and the language-context test mock
provides:
  - A Russian-by-default Kanban board and Board page (columns, WIP/review lines, empty states, saved toast, local week-join note, WIP warning lines)
  - A language-aware shared list view, filter bar, cycle-filter helpers, load alerts and Quick open palette
  - Localized Active/Backlog/Archive/My backlog page titles
  - Language-aware ticket list actions: Create, Take, Copy branch and Bulk edits, with Russian plural nouns via counted()
affects:
  - 13-15 (getErrorCode localization) — list load alerts still render the mapped server error message via shared/api errorMessage
  - any future surface reusing TicketList, TicketFilterBar, QuickOpen, CreateTicketModal, TakeButton, CopyBranchButton or BulkActions

# Actuals (#2632)
actuals:
  tokens: 21000
  tasks: 3
  commits: 3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Component pattern: components call const { t } = useLanguageContext() and render t('key', params)"
    - "Pure-helper pattern: cycleTagLabel/cycleListEmptyText/weekJoinNote take an optional trailing language = 'en' and route prose through translate(language, key, params)"
    - "Plural pattern: shared counted(count, language, forms) in shared/lib/i18n/plural.ts; English delegates to plural() so the English wording cannot drift, Russian picks the numeral form"

key-files:
  created:
    - ui/src/shared/lib/i18n/plural.ts
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/shared/lib/i18n/index.ts
    - ui/src/pages/BoardPage/BoardPage.tsx
    - ui/src/pages/BoardPage/BoardPage.test.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
    - ui/src/entities/Cycle/lib/weekJoinNote.ts
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/widgets/TicketList/TicketList.test.tsx
    - ui/src/widgets/TicketListView/TicketListView.tsx
    - ui/src/widgets/TicketListView/TicketListView.test.tsx
    - ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx
    - ui/src/widgets/TicketFilterBar/TicketFilterBar.test.tsx
    - ui/src/widgets/TicketFilterBar/TicketLoadAlert.tsx
    - ui/src/widgets/TicketFilterBar/TicketLoadAlert.test.tsx
    - ui/src/widgets/TicketFilterBar/cycleFilter.ts
    - ui/src/widgets/QuickOpen/QuickOpen.tsx
    - ui/src/widgets/QuickOpen/QuickOpen.test.tsx
    - ui/src/pages/ActivePage/ActivePage.tsx
    - ui/src/pages/ArchivePage/ArchivePage.tsx
    - ui/src/pages/BacklogPage/BacklogPage.tsx
    - ui/src/pages/MyBacklogPage/MyBacklogPage.tsx
    - ui/src/pages/MyBacklogPage/MyBacklogPage.test.tsx
    - ui/src/features/CreateTicket/CreateTicketModal.tsx
    - ui/src/features/CreateTicket/CreateTicketModal.test.tsx
    - ui/src/features/TakeTicket/TakeButton.tsx
    - ui/src/features/TakeTicket/TakeButton.test.tsx
    - ui/src/features/CopyBranch/CopyBranchButton.tsx
    - ui/src/features/CopyBranch/CopyBranchButton.test.tsx
    - ui/src/widgets/BulkActions/BulkActions.tsx
    - ui/src/widgets/BulkActions/BulkActions.test.tsx

key-decisions:
  - "The board.*, list.*, quickOpen.* and ticketAction.* key groups carry every string, added to both en.ts and ru.ts so the ru dictionary stays complete."
  - "Shared counted(count, language, forms) (shared/lib/i18n/plural.ts) is the one plural helper: English delegates to shared plural(), Russian picks 1/2-4/5+ forms; used for board ticket counts and bulk toasts/aria names."
  - "Pure helpers (cycleTagLabel, cycleListEmptyText, weekJoinNote) take an optional trailing language = 'en' so existing callers and tests keep working while components pass the active language."
  - "weekJoinNote gained cycle.addedThisWeek / cycle.addedMidCycle keys (Rule 2) so the mid-cycle toast is localized rather than appended in English."
  - "CreateTicketModal reuses list.col.* for the field labels (Title/Type/Area/Status/Priority/Assignees) and ticketAction.* for the rest, keeping the form labels in sync with the table headers."
  - "Ticket keys, titles, usernames, cycle keys, status/priority/area/type tech values and the server-generated feat/UL-n branch name stay verbatim; only surrounding copy is translated."

patterns-established:
  - "When a component-local count needs Russian numeral forms, import counted() from shared/lib/i18n and pass a shared CountForms constant rather than re-deriving mod10/mod100 inline."

requirements-completed: [L10N-02, L10N-03, L10N-04]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "The Board page and Kanban board read English under `en`: title, New ticket, column aria, WIP/review lines, empty states, saved toast."
    requirement: L10N-02
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/BoardPage/BoardPage.test.tsx, ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx"
        status: pass
    human_judgment: false
  - id: D2
    description: "The shared list view, filter bar, load alerts, cycle-filter helpers and Quick open palette read English under `en`, with the four list pages titled consistently."
    requirement: L10N-03
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/TicketList/TicketList.test.tsx, TicketListView.test.tsx, TicketFilterBar.test.tsx, TicketLoadAlert.test.tsx, QuickOpen.test.tsx, ui/src/pages/MyBacklogPage/MyBacklogPage.test.tsx"
        status: pass
    human_judgment: false
  - id: D3
    description: "Create, Take, Copy branch and Bulk actions read English under `en`; Russian plural nouns go through counted()."
    requirement: L10N-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/CreateTicket/CreateTicketModal.test.tsx, TakeTicket/TakeButton.test.tsx, CopyBranch/CopyBranchButton.test.tsx, ui/src/widgets/BulkActions/BulkActions.test.tsx"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every surface above renders Russian under `ru` (the default language)."
    requirement: L10N-04
    verification: []
    human_judgment: true
    rationale: "No automated test asserts the Russian rendering (the test mock pins language to 'en' and asserts exact English); the Russian copy must be verified visually by a person."

# Metrics
duration: 45min
completed: 2026-12-13
status: complete
---

# Phase 13 Plan 04: Board and list surfaces localization Summary

**The Kanban board, shared ticket list/filter bar, Quick open palette, four list pages and the Create/Take/Copy-branch/Bulk actions localized to Russian/English, with a shared language-aware `counted()` plural helper and unchanged English wording.**

## Performance

- **Duration:** ~45 min
- **Tasks:** 3
- **Files modified:** 32 (1 created, 31 modified)

## Accomplishments
- Added the `board.*`, `list.*`, `quickOpen.*` and `ticketAction.*` key groups to both `en.ts` and `ru.ts`, plus `cycle.addedThisWeek` / `cycle.addedMidCycle`.
- Added `shared/lib/i18n/plural.ts` with `counted(count, language, forms)` and re-exported it (`counted`, `CountForms`) from the i18n barrel; English delegates to `plural()` so no English string moved.
- Localized the Board page (`EMPTY_COPY` now holds `TranslationKey`s, `board.title`, `board.newTicket`) and `KanbanBoard` (column aria, review/progress lines with `counted`, saved toast, `weekJoinNote(..., language)`, `wipWarningLines(..., language)`); made `weekJoinNote` language-aware.
- Localized `TicketList` (column titles, `Select {key}` aria), `TicketListView` (New ticket, cycle empty text), `TicketFilterBar` (placeholders, Cycle Segmented aria/options, cycle tag), `TicketLoadAlert` (titles/descriptions/buttons), `cycleFilter.ts` (`cycleTagLabel`/`cycleListEmptyText` take `language`), `QuickOpen` (placeholder, groups, New/Open ticket, not-exist/no-match/search-failed, comment prefix, search aria) and the Active/Archive/Backlog/My backlog page titles.
- Localized `CreateTicketModal`, `TakeButton`, `CopyBranchButton` and `BulkActions`, using `counted()` for Russian ticket/selected-ticket forms in toasts, delete confirm and aria names.
- Renamed map/render params that shadowed the new `t` translator (CreateTicketModal's option maps, QuickOpen's ticket row, TicketList's row renders) so no translator call reads as a ticket.
- English assertions in all twelve in-scope test files pass unchanged (128 tests together; Task 1 43, Task 2 49, Task 3 36), `npx tsc -b` and `npm --prefix ui run lint` both clean.

## Task Commits

Each task was committed atomically:

1. **Task 1: Translate the Board page and Kanban board** - `d18f1fa7` (feat)
2. **Task 2: Translate the shared list view, filter bar and the four list pages** - `66ca8932` (feat)
3. **Task 3: Translate the ticket list actions (Create, Take, Copy branch, Bulk)** - `429ce1fc` (feat)

## Files Created/Modified
- `ui/src/shared/lib/i18n/plural.ts` (new) - `counted()` and `CountForms`, re-exported from `i18n/index.ts`
- `ui/src/shared/lib/i18n/en.ts`, `ru.ts` - the `board.*`/`list.*`/`quickOpen.*`/`ticketAction.*` groups and `cycle.added*`
- `ui/src/pages/BoardPage/BoardPage.tsx`, `ui/src/widgets/KanbanBoard/KanbanBoard.tsx` - board title/button, column aria, WIP/review lines, saved toast, language-aware helpers
- `ui/src/entities/Cycle/lib/weekJoinNote.ts` - optional `language` parameter and the localized join lines
- `ui/src/widgets/TicketList/TicketList.tsx`, `TicketListView.tsx`, `TicketFilterBar/TicketFilterBar.tsx`, `TicketFilterBar/TicketLoadAlert.tsx`, `TicketFilterBar/cycleFilter.ts` - columns, placeholders, alerts, cycle filter copy
- `ui/src/widgets/QuickOpen/QuickOpen.tsx` - palette copy and aria
- `ui/src/pages/ActivePage/ActivePage.tsx`, `ArchivePage/ArchivePage.tsx`, `BacklogPage/BacklogPage.tsx`, `MyBacklogPage/MyBacklogPage.tsx` - page titles and New ticket
- `ui/src/features/CreateTicket/CreateTicketModal.tsx`, `TakeTicket/TakeButton.tsx`, `CopyBranch/CopyBranchButton.tsx`, `ui/src/widgets/BulkActions/BulkActions.tsx` - the actions' copy and Russian plurals
- The matching `*.test.tsx` files - the language-context mock (`language: 'en'`)

## Decisions Made
- `counted()` is the one plural helper; `CountForms` constants (`TICKET_FORMS`, `SELECTED_TICKET_FORMS`) live beside the components that use them.
- Pure helpers keep a trailing `language = 'en'` parameter so direct-call tests and existing callers are untouched while components pass the active language.
- `CreateTicketModal` reuses `list.col.*` for its field labels so the form and table headers share one translation.
- `weekJoinNote`'s mid-cycle wording became locale-aware keys instead of an appended English sentence (Rule 2).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Renamed variables shadowed by the new `t` translator.**
- **Found during:** Task 2/3 review.
- **Issue:** `TicketList` row renders used `t` as the ticket param, `QuickOpen` used `t` for the fetched ticket, and `CreateTicketModal`'s option maps used `t`; adding `const { t } = useLanguageContext()` shadowed them.
- **Fix:** Renamed the params to `ticket` / `found` / `type`/`area`/`status`/`priority`.
- **Files modified:** `ui/src/widgets/TicketList/TicketList.tsx`, `ui/src/widgets/QuickOpen/QuickOpen.tsx`, `ui/src/features/CreateTicket/CreateTicketModal.tsx`.
- **Verification:** `tsc -b` and lint pass; tests green.
- **Committed in:** `66ca8932` (TicketList, QuickOpen), `429ce1fc` (CreateTicketModal).

**2. [Rule 2 - Missing Critical] Added `cycle.addedThisWeek` / `cycle.addedMidCycle` keys.**
- **Found during:** Task 1.
- **Issue:** `weekJoinNote` appended an English sentence after a move; localizing the board's toast required the sentence in both languages.
- **Fix:** Added the two keys to `en.ts`/`ru.ts` and made `weekJoinNote` take a `language`.
- **Files modified:** `ui/src/entities/Cycle/lib/weekJoinNote.ts`, `en.ts`, `ru.ts`.
- **Verification:** `KanbanBoard.test.tsx` passes.
- **Committed in:** `d18f1fa7`.

**3. [Rule 1 - Bug] Narrowed `cycle` after the segment guard in `cycleTagLabel`.**
- **Found during:** final `npx tsc -b`.
- **Issue:** `translate(..., { cycle })` rejected `string | undefined` even though the guard proved it defined.
- **Fix:** Added `!cycle` to the early return so TypeScript narrows to `string`.
- **Files modified:** `ui/src/widgets/TicketFilterBar/cycleFilter.ts`.
- **Verification:** `npx tsc -b` passes.
- **Committed in:** `429ce1fc`.

---

**Total deviations:** 3 auto-fixed (2 bugs, 1 missing-critical)
**Impact on plan:** No scope creep: the extra keys exist because the mid-cycle sentence had to switch language, and the rest are TypeScript/shadowing corrections.

## Issues Encountered
- None beyond the deviations above; all in-scope suites pass alone and together.

## Known Stubs
None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- The board, lists, filters, Quick open and the four list actions are fully localized and type-checked, with `en.ts` as the source of truth and a complete Russian dictionary.
- `counted()` and `CountForms` are available for any later surface that needs a language-aware count.
- Plan 13-15 can localize `getErrorCode`, which still serves the mapped server error message in these alerts.

## Self-Check: PASSED

- Files exist: `ui/src/shared/lib/i18n/plural.ts`, `ui/src/widgets/TicketFilterBar/cycleFilter.ts`, `ui/src/features/CreateTicket/CreateTicketModal.tsx`, `ui/src/widgets/BulkActions/BulkActions.tsx`
- Commits exist: `d18f1fa7`, `66ca8932`, `429ce1fc` (all ancestors of HEAD)

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
