---
phase: 13-ui-localization-ru-en
plan: 05
subsystem: ui
tags: [i18n, react, antd, vitest, russian, ticket-page]

requires:
  - phase: 13-ui-localization-ru-en
    provides: "plans 13-01..13-04: the language context + t(), flat en/ru dictionaries, counted() plurals, the describeEvent language parameter, the list/board/team/ticketAction key groups"
provides:
  - "ticket.*, ticketDeps.*, ticketTz.*, comment.* and attachment.* key groups in en.ts/ru.ts"
  - "Language-aware Ticket entity helpers: assigneesForbidden/selfAssignStale/selfAssignStaleBulk and dependencyErrorParts(error, language) replace the old English constants"
  - "A Russian-by-default ticket detail surface: page, sidebar, Dependencies card + picker + tree, ТЗ card, Docs card, comments, attachments, activity, development"
  - "useCycleLabels labels This/Next week in the reader's language"
affects: [ui-localization-ru-en, cycles-page, roadmap-page, docs-pages]

actuals:
  tokens: 33000
  tasks: 3
  commits: 3
plan_head_before: f929463f
plan_head_after: f412aa71

tech-stack:
  added: []
  patterns:
    - "Entity string constants become (language: Language = 'en') => translate(language, key) functions; components consume them with the context language"
    - "counted() with a CountForms object for Russian 1/2-4/5+ agreement inside composed sentences (Carried over {times})"
    - "vi.mock('@/shared/lib/language') with an 'en' translate-backed t() for English-asserting suites"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Ticket/lib/assignees.ts
    - ui/src/entities/Ticket/lib/dependencies.ts
    - ui/src/entities/Ticket/ui/{TicketBadges,ReadinessTag,DependencyMarks,DependencyTree}
    - ui/src/entities/Cycle/lib/useCycleLabels.ts
    - ui/src/pages/TicketPage/{TicketPage.tsx,ui/TicketCycleRow.tsx}
    - ui/src/features/EditTicket/{TicketSidebar.tsx,TitleAndBody.tsx}
    - ui/src/features/EditTicketDependencies/{EditTicketDependencies.tsx,DependencyPicker.tsx}
    - ui/src/features/EditTicketTz/EditTicketTz.tsx
    - ui/src/widgets/{TicketDocLinks,CommentsFeed,AttachmentsPanel,ActivityTimeline,RecentActivityPanel,DevelopmentPanel}
    - ui/src/features/CommentForm/CommentForm.tsx

key-decisions:
  - "Dependencies card sections render as «Нужны»/«Блокирует» in RU (matching the bodies' own «Зависимости. Нужны:» language); the two shipped ru notifications lines «добавил … в Needs» were retargeted to «в Нужны» so the RU UI names one section consistently"
  - "ASSIGNEES_*/DEPENDENCIES_*/NEEDS_CAP_LINE constants were replaced by language-taking functions (not kept alongside), so no raw-English prose helper survives; all call sites and tests were updated"
  - "The blocked-by readiness tag reads «Ждёт UL-7, UL-8» in RU — short, and it never collides with the filled red BLOCKED status tag"
  - "Global error-map lines (shared/api errorMessage) stay English for now; dependencyErrorParts only localizes the card's own forbidden/unknown/generic lines, as the plan assigned"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "Ticket entity helpers and badges are language-aware (en byte-identical, ru complete)"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: "src/entities/Ticket/lib/dependencies.test.ts#the card lines are language-aware and keep their English under en"
        status: pass
      - kind: unit
        ref: "src/entities/Ticket/ui/{ReadinessTag,DependencyMarks,DependencyTree,TicketBadges,TicketKey} suites"
        status: pass
    human_judgment: false
  - id: D2
    description: "The ticket page and its edit/dependencies/ТЗ/docs sidebars read Russian/English"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: "src/pages/TicketPage/TicketPage.test.tsx src/features/EditTicket/TicketSidebar.test.tsx src/features/EditTicketDependencies/EditTicketDependencies.test.tsx src/features/EditTicketTz/EditTicketTz.test.tsx src/widgets/TicketDocLinks/TicketDocLinks.test.tsx"
        status: pass
    human_judgment: true
    rationale: "English-asserting tests prove the copy pipeline, not that the Russian wording reads well for the team — the lead judges the RU phrasing at phase UAT"
  - id: D3
    description: "Comments, attachments, activity and development panels read Russian/English; describeEvent gets the context language"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: "src/widgets/{CommentsFeed,AttachmentsPanel,ActivityTimeline,RecentActivityPanel,DevelopmentPanel} + src/features/CommentForm suites"
        status: pass
    human_judgment: false

duration: 28min
completed: 2026-12-13
status: complete
---

# Phase 13 Plan 05: Ticket Detail Localization Summary

**The whole ticket detail surface — entity helpers, badges and readiness/dependency prose, the page, sidebar, Dependencies card + tree + picker, ТЗ card, Docs card, comments, attachments, activity and development panels — now reads Russian by default and English under `en`, with the `ASSIGNEES_*`/`DEPENDENCIES_*` English constants replaced by language-taking helper functions.**

## Performance

- **Duration:** ~28 min
- **Started:** 2026-12-13T14:45:44+07:00
- **Completed:** 2026-12-13T15:13:28+07:00
- **Tasks:** 3
- **Files modified:** 49

## Accomplishments
- New key groups in `en.ts`/`ru.ts`: `ticket.*` (readiness tags, badges, tree prose, assignee lines, page/sidebar copy), `ticketDeps.*` (card title, sections, error lines, picker), `ticketTz.*`, `comment.*`, `attachment.*` — Russian covers every key (typed `Record<keyof typeof en, string>`).
- `entities/Ticket/lib/assignees.ts` and `dependencies.ts` helpers are language-aware functions (`assigneesForbidden(language)`, `dependencyErrorParts(error, language)`, `needsCapLine(language)`); the exported English string constants are gone, and every call site (BulkActions, CreateTicketModal, TicketSidebar, EditTicketDependencies) passes the context language.
- TicketBadges uses `counted()` for the Russian «раз/раза/раз» carried-over aria; `useCycleLabels` labels This/Next week in the reader's language (shared by the sidebar's Cycle row and the page meta line).
- The ticket page, sidebar, TitleAndBody editor, Dependencies card (rows, aria names, tree section, DependencyPicker), ТЗ card, Docs card (TicketDocLinks/DocLinkRow), CommentsFeed, CommentForm, AttachmentsPanel, ActivityTimeline, RecentActivityPanel and DevelopmentPanel all render through `t()`; `describeEvent` receives the context language.
- English stays verbatim: every existing English-asserting test passes unchanged (253 task-scope tests; full suite 167/167 files, `tsc -b` and `eslint .` clean).

## Task Commits

Each task was committed atomically:

1. **Task 1: Translate the Ticket entity helpers and badges** — `4baebade` (feat)
2. **Task 2: Translate the ticket page and its edit/dependencies/ТЗ/docs sidebars** — `a3f7cad5` (feat)
3. **Task 3: Translate comments, attachments, activity and development panels** — `f412aa71` (feat)

## Files Created/Modified
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — the five new key groups (~120 keys; ru complete, en verbatim)
- `ui/src/entities/Ticket/lib/{assignees,dependencies}.ts` — constants → `(language) => translate(...)` functions; `dependencyErrorParts(error, language)`
- `ui/src/entities/Ticket/ui/TicketBadges|ReadinessTag|DependencyMarks|DependencyTree` — badge/tag/tree components call `t()`
- `ui/src/entities/Ticket/index.ts` — re-exports renamed helpers
- `ui/src/entities/Cycle/lib/useCycleLabels.ts` — `labelOf` uses `t('list.filter.thisWeek'/'nextWeek')`
- `ui/src/pages/TicketPage/TicketPage.tsx`, `ui/TicketCycleRow.tsx` — page chrome, empty states, cycle links
- `ui/src/features/EditTicket/{TicketSidebar,TitleAndBody}.tsx` — sidebar fields/toasts, title editor
- `ui/src/features/EditTicketDependencies/{EditTicketDependencies,DependencyPicker}.tsx` — card, tree section, picker
- `ui/src/features/EditTicketTz/EditTicketTz.tsx` — ТЗ card
- `ui/src/widgets/TicketDocLinks/{TicketDocLinks,DocLinkRow}.tsx` — Docs card
- `ui/src/widgets/{CommentsFeed,AttachmentsPanel,ActivityTimeline,RecentActivityPanel,DevelopmentPanel}` + `ui/src/features/CommentForm/CommentForm.tsx` — panel copy, `describeEvent(e, nameOf, language)`
- Test suites touched: the plan-listed in-plan tests (language mocks) plus out-of-plan suites listed under Deviations.

## Decisions Made
- RU Dependencies sections: «Нужны» / «Блокирует» (the ticket bodies already use «Зависимости. Нужны:»); the two shipped ru `notifications.*Needs` lines were retargeted «в Needs» → «в Нужны» so one RU word names the section everywhere.
- «Ждёт UL-7, UL-8» for the blocked-by readiness tag; «Блокирует {count}» for the blocks tag — keeps the tags sentence-case and distinct from the BLOCKED status value, which stays verbatim.
- Helper functions keep the `language: Language = 'en'` default parameter (the pattern established by `cycleTagLabel`/`commandHint`), so pure callers and tests may omit it.
- Filenames, PR numbers/links, `UL-n` keys, `spec:*`/`size:*` labels, ТЗ codes, status/area/type enum values and timestamps stay verbatim everywhere (plan rule).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Updated out-of-plan call sites of the renamed assignee helpers**
- **Found during:** Task 1 (entity helper translation)
- **Issue:** `ASSIGNEES_FORBIDDEN` / `SELF_ASSIGN_STALE(_BULK)` are consumed outside the plan's file list (`CreateTicketModal.tsx`, `BulkActions.tsx` and their tests); converting the helpers to language-aware functions (the plan's stated design for `assignees.ts`) breaks them.
- **Fix:** Updated those four files to call the functions with the context language / explicit `'en'`.
- **Files modified:** `ui/src/features/CreateTicket/CreateTicketModal.tsx(.test.tsx)`, `ui/src/widgets/BulkActions/BulkActions.tsx(.test.tsx)`
- **Verification:** Both suites pass; `tsc -b` clean.
- **Committed in:** `4baebade` (Task 1 commit)

**2. [Rule 3 - Blocking] Language-context mocks added to out-of-plan suites that render the localized entity components**
- **Found during:** Task 1
- **Issue:** `ReadinessTag`, `TicketBadges`, `NeedStateIcon`/`WontFixTag` and `DependencyTree` now call `useLanguageContext()`, which throws outside a provider; the suites rendering them (`CycleTicketTable`, `CyclesPage`, `PhasePage`, `PhaseDependencyGraph`, `TicketPage`, `TicketSidebar`, `EditTicketDependencies`) had no mock.
- **Fix:** Added the standard `vi.mock('@/shared/lib/language')` ('en') block to each.
- **Files modified:** the seven test files named above
- **Verification:** All seven suites pass (English assertions unchanged).
- **Committed in:** `4baebade`, `a3f7cad5`

**3. [Rule 2 - Missing Critical] Localized `useCycleLabels.labelOf`**
- **Found during:** Task 2 (TicketCycleRow)
- **Issue:** The ticket page's cycle link and sidebar Cycle row render through `labelOf`, which hard-coded "This week · …"/"Next week · …" — the Russian ticket page would have shown English there, breaking the plan's must-have truth.
- **Fix:** The hook reads the language context and translates via the existing `list.filter.thisWeek`/`list.filter.nextWeek` keys.
- **Files modified:** `ui/src/entities/Cycle/lib/useCycleLabels.ts`
- **Verification:** Full suite green (all consumers already mocked at 'en').
- **Committed in:** `a3f7cad5` (Task 2 commit)

**4. [Rule 1 - Broken baseline] Pre-existing 13-04 test gaps fixed in scope**
- **Found during:** Task 2/3 verification
- **Issue:** Plan 13-04 left `TicketPage.test.tsx` (22 failures) and `DevelopmentPanel.test.tsx` (3 failures) red — they render `CopyBranchButton`, which began requiring the language context, without a mock. This existed before 13-05 started.
- **Fix:** Added the language mock to both suites (both files are in this plan's task lists anyway).
- **Files modified:** `ui/src/pages/TicketPage/TicketPage.test.tsx`, `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.test.tsx`
- **Verification:** Full suite 167/167 files pass.
- **Committed in:** `4baebade`, `f412aa71`

**5. [Rule 3 - Blocking] `ready`/`TicketKey` files carried no prose**
- **Found during:** Task 1
- **Issue:** The plan lists `readiness.ts`, `TicketKey.tsx` and `TicketKeyLinks.tsx` as task-1 files, but they contain no user-facing strings (structure/data only).
- **Fix:** Left them unchanged; their suites are in the verification set and pass. No drift possible there.
- **Files modified:** —
- **Verification:** `readiness.test.ts`, `TicketKey.test.tsx` pass.
- **Committed in:** n/a (no change)

---

**Total deviations:** 5 auto-fixed (2 blocking call-site/mock updates, 1 missing-critical helper, 1 pre-existing baseline repair, 1 no-op file clarification)
**Impact on plan:** All changes were required to keep the suite and every commit green after the entity helper conversion; no plan scope was dropped. One RU copy retarget (notifications «в Нужны») aligns earlier-phase text with this plan's section names.

## Issues Encountered
- Plan 13-04 had left two suites red on `main` (see deviation 4); 13-05's verification surfaced and fixed them. No other surprises; the established `t()`/mock patterns applied cleanly.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Ticket detail (the most feature-dense surface) is RU by default; remaining English: the global `shared/api/getErrorCode` error-map lines (a later plan owns them) and surfaces outside this plan (Docs page, Meetings, Users, GitHub, Roadmap/ТЗ pages, Cycles page chrome).
- Later plans covering `entities/GitHub` tags (PrStateTag/ReviewTag/CiTag) or the Cycles/Roadmap pages can now reuse the `ticketDeps.*` section names and the renamed entity helpers.
- Full UI suite is green on `main` again, so `npm --prefix ui test` is a reliable gate for the remaining plans.

## Self-Check: PASSED
