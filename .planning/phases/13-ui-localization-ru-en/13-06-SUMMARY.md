---
phase: 13-ui-localization-ru-en
plan: 06
subsystem: ui
tags: [i18n, react, antd, vitest, russian, friday-report]

requires:
  - phase: 13-ui-localization-ru-en
    provides: "plans 13-01..13-05: the language context + t(), flat en/ru dictionaries, counted() plurals, the entity-helper language-parameter pattern, the existing key groups"
provides:
  - "report.* key group in en.ts/ru.ts (~110 keys: status copy, my-report page, editor, submit modal, team-report page, post/copy/drafts actions, week selector)"
  - "Language-aware reportStatusCopy(status, language) and ReportStatusTag; the My work report card passes the context language"
  - "A Russian-by-default Friday report surface: /report page + editor + submit, /report/team page + Post/Copy/Create-drafts + the week selector"
affects: [ui-localization-ru-en, error-map-plan-13-16, cycles-page]

actuals:
  tokens: 23837
  tasks: 3
  commits: 3
plan_head_before: 20b4a8cf
plan_head_after: af2b064c

tech-stack:
  added: []
  patterns:
    - "Module-level COPY tables become per-call translate(language, key) lookups with the static look (icon/color/primary) kept as a plain Record"
    - "counted(n, language, forms) with per-sentence genitive/nominative form sets (person: человек/человека/человек vs после «для»: человека/человек/человек)"
    - "Sentences embedding a <strong> React node keep prefix/default/suffix keys so English renders byte-identical"

key-files:
  created:
    - ui/src/entities/Report/lib/reportStatusCopy.test.ts
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Report/lib/reportStatusCopy.ts
    - ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx
    - ui/src/widgets/MyWork/ReportStatusCard.tsx
    - ui/src/pages/ReportPage/ReportPage.tsx
    - ui/src/features/EditReport/{ReportAlerts,ReportEditor,SubmitReportModal}.tsx
    - ui/src/pages/TeamReportPage/TeamReportPage.tsx
    - ui/src/features/PostTeamReport/{PostTeamReportButton,PostTeamReportModal}.tsx
    - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
    - ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx
    - ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx

key-decisions:
  - "The report section headings «Что сделано»/«Что планируем»/«Сложности» and every «Еженедельные отчёты» mention became report.* keys whose EN value is the Russian literal — the shipped English UI rendered them in Russian, so en stays byte-identical while the wording is now routed through the dictionary"
  - "reportStatusCopy keeps the `language: Language = 'en'` trailing default (the established helper pattern); the submitted-sentence quirk `Submitted .` for a missing timestamp is preserved via the {timestamp} param defaulting to ''"
  - "Person/message counts use counted() per sentence with the case the sentence governs (nominative after «Не отправили: N …», genitive after «для N …»); English output stays exactly plural()'s"
  - "Error-map lines (stale_draft, unknown_ticket_keys, problems_required, report_too_long, nothing_to_post, cycle_read_only) still come from shared/api errorMessage — plan 13-16 owns that map; this plan localized only the components' own copy"
  - "The same wording repeated across surfaces got one key (report.checkConnection, report.showThisWeek, report.invalidWeek, report.copyMyText, report.copyFailed, report.buttonOpen reused by the team page's link) instead of per-file duplicates"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "The Report entity status copy and tag are language-aware; en byte-identical, ru complete"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: "src/entities/Report/lib/reportStatusCopy.test.ts (4 tests: en literals, default en, ru wording, stable look)"
        status: pass
      - kind: unit
        ref: "src/features/EditReport/EditReport.test.tsx#ReportStatusTag and reportStatusCopy"
        status: pass
    human_judgment: false
  - id: D2
    description: "The my-report page, editor, alerts and submit modal read Russian/English"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: "src/pages/ReportPage/ReportPage.test.tsx src/features/EditReport/EditReport.test.tsx (53 tests)"
        status: pass
    human_judgment: true
    rationale: "English-asserting tests prove the copy pipeline; whether the RU phrasing of the editor, rebuild confirm and submit modal reads well for the team is the lead's call at phase UAT"
  - id: D3
    description: "The team-report page, Post/Copy/Create-drafts actions, the post modal and the week selector read Russian/English"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: "src/pages/TeamReportPage/TeamReportPage.test.tsx src/features/PostTeamReport/PostTeamReport.test.tsx src/features/CopyTeamReport/CopyTeamReportButton.test.tsx src/features/GenerateDrafts/CreateMissingDraftsButton.test.tsx src/widgets/ReportWeekSelector/ReportWeekSelector.test.tsx (77 tests)"
        status: pass
    human_judgment: true
    rationale: "Same as D2 — RU wording quality (posted line, part labels, chat-name fallback) needs the lead's eyes; the byte-identical English is machine-proven"

duration: 20min
completed: 2026-12-13
status: complete
---

# Phase 13 Plan 06: Friday Report Surface Localization Summary

**The whole weekly-report surface — the Report entity's status copy (`reportStatusCopy(status, language)`, the tag and tooltip), the /report page with its editor, stale/unknown-keys alerts and submit preview modal, and the /report/team page with Post-to-team-chat, Copy, Create-missing-drafts and the week selector — now reads Russian by default and stays byte-identical under `en`, through a new ~110-key `report.*` group in both dictionaries.**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-12-13T15:21:14Z
- **Completed:** 2026-12-13T15:42:00Z
- **Tasks:** 3
- **Files modified:** 23 (1 created)

## Accomplishments
- New `report.*` key group in `en.ts`/`ru.ts`: the four status tag/note/sentence/button strings plus tooltip, the my-report page (title, week link/selector labels, read-only and empty states, the leave-with-unsaved confirm), the editor (section helpers/placeholders, autosave lines, toasts, the rebuild confirm, hint-section headings, total counter), the submit modal, the team-report page (cards, submitted count, missing-member list, Posted line, empty states), the post/copy/drafts buttons and modals, and the week selector — Russian covers every key (typed `Record<keyof typeof en, string>`).
- `reportStatusCopy` keeps its shape but resolves all prose through `translate(language, …)` with the static look (icon/color/primary) unchanged; `ReportStatusTag` reads the language context and `MyWork/ReportStatusCard` passes `language` — My work's report card no longer stays English under `ru`.
- `counted()` drives Russian numeral agreement in four sentences (missing people, created drafts, posted messages, "in N messages"); English output is exactly what `plural()` produced, byte for byte.
- The Posted line keeps its `<strong>` chat title with prefix/default/suffix keys, so the markup-safety test (`Posted to <img…> at …` with a `<strong>` node and no `img` element) still passes verbatim.
- English-asserting suites (5+53+77 task-scope tests; full UI suite 168 files / 3394 tests, `tsc -b` and ESLint clean) prove no drift on any existing string.

## Task Commits

Each task was committed atomically:

1. **Task 1: Translate the Report entity status copy and tag** — `83a5ca82` (feat)
2. **Task 2: Translate the my report page, editor and submit modal** — `b62fbcf6` (feat)
3. **Task 3: Translate the team report page and posting actions** — `af2b064c` (feat)

## Files Created/Modified
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — the new `report.*` group (status copy in task 1, page/editor/submit in task 2, team/post/copy/drafts/selector in task 3)
- `ui/src/entities/Report/lib/reportStatusCopy.ts` — COPY table → `LOOK` table + per-language `translate()` lookups; `(status, language = 'en')`
- `ui/src/entities/Report/lib/reportStatusCopy.test.ts` — created: en/ru copy + stable-look tests
- `ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx` — context language for the copy, `t('report.editedTooltip')` replaces EDITED_TOOLTIP
- `ui/src/widgets/MyWork/ReportStatusCard.tsx` — passes `language` to the helper
- `ui/src/pages/ReportPage/ReportPage.tsx` — title, read-only week, invalid/future/load/empty states, the leave-with-unsaved confirm
- `ui/src/features/EditReport/{ReportAlerts,ReportEditor,SubmitReportModal}.tsx` — stale-draft buttons, sections (via `reportSectionsSpecs(t)`), save/status lines, toasts, rebuild confirm, submit preview modal
- `ui/src/pages/TeamReportPage/TeamReportPage.tsx` — page/card titles, submissions count, missing list, helper sentence with counted(), Posted line, empty/error states
- `ui/src/features/PostTeamReport/{PostTeamReportButton,PostTeamReportModal}.tsx` — button/tooltip/modal copy, part labels, already-posted alerts, counted() message forms
- `ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx`, `ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx`, `ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx` — t() copy, counted() person forms
- Tests: language-context mocks in `ReportPage.test.tsx`, `EditReport.test.tsx`, `TeamReportPage.test.tsx`, `PostTeamReport.test.tsx`, `CopyTeamReportButton.test.tsx`, `CreateMissingDraftsButton.test.tsx`, `ReportWeekSelector.test.tsx`

## Decisions Made
- Section-heading keys carry the Russian literals in BOTH dictionaries (`report.sectionDone` = 'Что сделано' everywhere) because the shipped English UI rendered them in Russian — translating them to "What was done" would have been drift and would mislabel the text the lead pastes into the Russian channel form.
- `report.sentenceSubmitted`/`report.sentenceSubmittedEdited` interpolate `{timestamp}` with the caller defaulting it to `''`, preserving the original `` `Submitted ${timestamp ?? ''}.` `` spacing quirk exactly.
- Reused wording gets one key: `report.checkConnection`, `report.showThisWeek`, `report.invalidWeek`, `report.copyMyText`, `report.copyFailed`, and the team page's «Open my report» link reuses `report.buttonOpen`.
- The GitHub hint link's ` (opens GitHub in a new tab)` suffix reuses the existing `ticket.devOpensGithub` key (same wording including the leading space).
- `fmt()` keeps `toLocaleString('en-US')` digit grouping (counts verbatim, per the plan).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Actual entity paths + the task-1 test file did not exist**
- **Found during:** Task 1
- **Issue:** The plan lists `ui/src/entities/Report/reportStatusCopy.ts` and `ui/src/entities/Report/ui/ReportStatusTag.tsx`; the files live at `lib/reportStatusCopy.ts` and `ui/ReportStatusTag/ReportStatusTag.tsx`. Its verify command runs `src/entities/Report/lib/reportStatusCopy.test.ts`, which did not exist (the assertions sat inside `EditReport.test.tsx`), so vitest would have exited on "no test files found".
- **Fix:** Edited the real files; created `reportStatusCopy.test.ts` pinning the en literals, the ru wording, the default-`en` behaviour and the stable icon/color/primary look. The old assertions in `EditReport.test.tsx` were left passing (they exercise the default parameter).
- **Files modified:** `ui/src/entities/Report/lib/reportStatusCopy.test.ts` (created)
- **Committed in:** `83a5ca82` (Task 1 commit)

**2. [Rule 3 - Blocking] Out-of-plan caller `widgets/MyWork/ReportStatusCard.tsx` updated**
- **Found during:** Task 1
- **Issue:** The card calls `reportStatusCopy(status)` for the My work sentence/button; after the signature change it would compile against the `'en'` default and keep rendering English status copy under `ru` — breaking the plan's must-have truth on the surface that consumes the entity.
- **Fix:** The card already reads `useLanguageContext`; it now takes `language` from it and passes it through.
- **Files modified:** `ui/src/widgets/MyWork/ReportStatusCard.tsx`
- **Verification:** The MyWork suites already mock the language context at `'en'`; full suite green.
- **Committed in:** `83a5ca82` (Task 1 commit)

**3. [Rule 3 - Blocking] Language-context mock added to `EditReport.test.tsx` one task early**
- **Found during:** Task 1
- **Issue:** The plan schedules the mock for Task 2, but Task 1 makes `ReportStatusTag` (rendered by `EditReport.test.tsx`'s tag describe) throw outside a provider.
- **Fix:** Added the standard `vi.mock('@/shared/lib/language')` ('en') block in the Task 1 commit; Task 2 changed nothing further in it except component updates.
- **Files modified:** `ui/src/features/EditReport/EditReport.test.tsx`
- **Committed in:** `83a5ca82` (Task 1 commit)

**4. [Rule 3 - Blocking] Language-context mock added to out-of-plan `ReportWeekSelector.test.tsx`**
- **Found during:** Task 3
- **Issue:** The selector is a Task 3 file but its own suite is not in the plan's file list; after it began calling `t()` every test in that suite crashed without the mock.
- **Fix:** Added the standard 'en' mock; its English assertions ('This week', 'Past weeks', aria names) pass unchanged.
- **Files modified:** `ui/src/widgets/ReportWeekSelector/ReportWeekSelector.test.tsx`
- **Committed in:** `af2b064c` (Task 3 commit)

---

**Total deviations:** 4 auto-fixed (2 blocking path/caller corrections, 2 mock placements moved to the commit that needs them / added to an unlisted suite)
**Impact on plan:** None of the plan's scope was dropped or extended; the deviations were required to keep every atomic commit green.

## Known Stubs / Deferred Items
- None. No placeholder or hardcoded-language fallback was introduced; every extracted string routes through the dictionaries. (The shared `errorMessage()` error map deliberately remains English — plan 13-16 owns it; that is plan scope, not a stub.)

## Issues Encountered
- `reportSectionsSpecs(t)` initially collided with the `sectionsOf` helper imported from `useReportAutosave` (same module scope), producing `sections.map is not a function` at runtime; renamed before the task-2 commit. No other surprises.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The Friday report flow (member and lead sides, My work status card included) is RU by default; report pages close one of the weekly-critical surfaces.
- Remaining English on this surface: the `shared/api/getErrorCode` error-map lines shown inside report alerts (stale_draft, unknown_ticket_keys, problems_required, report_too_long, nothing_to_post, cycle_read_only) — plan 13-16 localizes the map.
- Full UI suite green on `main` (168 files / 3394 tests), so `npm --prefix ui test` stays a reliable gate for the remaining plans.

## Self-Check: PASSED
- `reportStatusCopy.test.ts` and all modified components verified present on disk.
- Task commits `83a5ca82`, `b62fbcf6`, `af2b064c` verified as ancestors of HEAD.
