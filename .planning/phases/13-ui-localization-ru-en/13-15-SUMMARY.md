---
phase: 13-ui-localization-ru-en
plan: 15
subsystem: ui
tags: [i18n, react, cycles, antd, vitest]

requires:
  - phase: 13-01
    provides: the useLanguageContext/translate foundation and en/ru dictionary pair
  - phase: 13-04
    provides: language-aware weekJoinNote and the list.*/cycle.* keys the Cycles surface reuses
provides:
  - Language-aware Cycle entity helpers: formatCycleRange(firstDay, lastDay, language), new formatCycleDate, planSkipReasonCopy(reason, language)
  - The `cycles.*` key group (~95 keys) covering the Cycles page, ticket table, history, unassigned panel, plan mode and close-cycle confirm
  - Russian renders of the week range (9–13 нояб.), the plan review skip reasons and the close-cycle carry sentence with counted numeral forms
affects: [13-16, cycles, localization sweep]

actuals:
  tokens: 48700    # chars/4 over the realized diff 03fa3df5..HEAD (includes one interleaved unrelated docs commit)
  tasks: 3
  commits: 4       # plan commits; git rev-list 03fa3df5..HEAD measures 5 because lead docs commit e874a7d2 interleaved
  plan_head_before: 03fa3df5bf1faabd769e75c8ea8d5f70804a5e32
  plan_head_after: 46a2a6d6

tech-stack:
  added: []
  patterns:
    - per-language Intl.DateTimeFormat records for month words (13-13 precedent) with connectors carried by i18n templates
    - dual params on count templates ({n} plain count, {tickets} counted noun) so English stays a byte-identical plain count

key-files:
  created: []
  modified:
    - ui/src/entities/Cycle/lib/formatCycleRange.ts
    - ui/src/entities/Cycle/lib/planSkipReasonCopy.ts
    - ui/src/entities/Cycle/index.ts
    - ui/src/pages/CyclesPage/CyclesPage.tsx
    - ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx
    - ui/src/widgets/CycleHistory/CycleHistory.tsx
    - ui/src/widgets/UnassignedPanel/UnassignedPanel.tsx
    - ui/src/features/PlanCycle/PlanBar.tsx
    - ui/src/features/PlanCycle/PlanCandidates.tsx
    - ui/src/features/PlanCycle/PlanReviewModal.tsx
    - ui/src/features/CloseCycle/CloseCycleButton.tsx
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts

key-decisions:
  - "Week range: the named days never move; only the month words (Intl per locale) and the connector templates follow the language, so ru reads `9–13 нояб.` where en reads `Nov 9–13`"
  - "The apply-toast parts keep the plain English count (`2 added`): en templates consume {n}, ru templates consume the counted-noun {tickets} param — no English drift"
  - "cycles.close.button serves both the trigger and the confirm OK (the wording is identical in both languages)"
  - "cycle keys (2026-W46), UL-n, IN_PROGRESS, YYYY-MM-DD dates and skip-reason codes stay verbatim in both languages"

patterns-established:
  - "Table widgets whose render callbacks use `t` as the record arg take `const { language }` and call translate(language, …) instead of shadowing the translator"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "Cycle entity helpers (range, closed date, skip-reason copy) are language-aware with English unchanged under en"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: "ui/src/entities/Cycle/lib/formatCycleRange.test.ts#reads the month after the day under ru, naming the same days"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Cycle/lib/formatCycleRange.test.ts#joins the days of one month with an en dash and no spaces"
        status: pass
    human_judgment: false
  - id: D2
    description: "The Cycles page, ticket table, cycle history and unassigned panel read Russian under ru and English under en"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: "src/pages/CyclesPage/CyclesPage.test.tsx (38 tests, en-pinned)"
        status: pass
      - kind: unit
        ref: "src/widgets/CycleTicketTable/CycleTicketTable.test.tsx (en-pinned)"
        status: pass
      - kind: unit
        ref: "src/widgets/CycleHistory/CycleHistory.test.tsx (en-pinned)"
        status: pass
    human_judgment: true
    rationale: "Automated tests pin the language to en and assert exact English; the Russian rendering (word order, numeral forms, the `9–13 нояб.` range) is verified by a person only, per the phase convention."
  - id: D3
    description: "Plan mode (bar, candidates, review modal) and the close-cycle confirm/toast read Russian under ru and English under en"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: "src/features/PlanCycle/PlanCycle.test.tsx (21 tests, en-pinned)"
        status: pass
      - kind: unit
        ref: "src/features/CloseCycle/CloseCycleButton.test.tsx (6 tests, en-pinned)"
        status: pass
    human_judgment: true
    rationale: "Same rule as D2 — the Russian copy (carry sentence with `будет перенесено`, plural skip warnings, discard dialog) needs a person to confirm wording."
---

# Phase 13 Plan 15: Cycles Surface Localization Summary

**RU/EN Cycles surface: language-aware `formatCycleRange`/`formatCycleDate`/`planSkipReasonCopy` plus a `cycles.*` key group that moves the Cycles page, ticket table, history, unassigned panel, Plan mode and the close-cycle confirm through `t()` — English byte-identical, Russian by default.**

## Performance

- **Duration:** ~35 min (13:14Z → 13:49Z)
- **Started:** 2026-12-13T13:14:05Z
- **Completed:** 2026-12-13T13:49:00Z
- **Tasks:** 3
- **Files modified:** 15 (+2 test files gained the language mock)

## Accomplishments
- All three tasks landed; each verification (`formatCycleRange.test`, the three page/widget suites, the two feature suites) is green, plus `npx tsc -b`, `npm --prefix ui run lint` and the full UI suite (167/168 files, 3402 tests; the single TzPage failure is the known timing flake and passed 63/63 when re-run alone).
- Cycle range labels localize the month word and connector order (`Nov 9–13` ↔ `9–13 нояб.`, `Dec 28 – Jan 1` ↔ `28 дек. – 1 янв.`) while the ISO key, dates and the named days stay verbatim; the Monday→Monday window wording was untouched.
- Plan skip reasons, the review modal, the plan bar (including the discard dialog and the ignored-picks warning), candidates list, history tabs/empty copy, unassigned card and the close-cycle confirm/toast are all `t()`/`counted()`-driven; ru uses true three-form numeral agreement.

## Task Commits

1. **Task 1: Translate the Cycle entity string helpers** — `418236af` (feat)
2. **Task 2: Translate the Cycles page, ticket table, history and unassigned panel** — `24e1883c` (feat)
3. **Task 3: Translate the plan and close cycle features** — `14b30f26` (feat), plus `46a2a6d6` (fix: two unused bindings caught by `tsc -b`)

_Note: lead's unrelated docs commit `e874a7d2` (README/DEPLOYMENT/MIGRATIONS Russian) interleaved into this window; it touches no UI source._

## Files Created/Modified
- `ui/src/entities/Cycle/lib/formatCycleRange.ts` — `language` trailing param; per-language Intl month-word records; new exported `formatCycleDate` (browser-zone `Nov 5, 2026` / `5 нояб. 2026 г.`)
- `ui/src/entities/Cycle/lib/planSkipReasonCopy.ts` — reason code → `cycles.skip.*` key map, translated with the language param; unknown reasons still read `cycles.skipped`
- `ui/src/entities/Cycle/index.ts` — barrel export of `formatCycleDate`
- `ui/src/pages/CyclesPage/CyclesPage.tsx` — headings, status tags, count line, closed line, empty states, 404 result, reload alert, Segmented/Select labels and tooltips
- `ui/src/widgets/CycleTicketTable/CycleTicketTable.tsx` — column headers (reusing `list.col.*`), Remove/Undo toggle + aria labels, `Will remove` tag
- `ui/src/widgets/CycleHistory/CycleHistory.tsx` — five tabs with counts, per-tab empty copy, own column headers, error/reload alert, Removed-date column
- `ui/src/widgets/UnassignedPanel/UnassignedPanel.tsx` — card title, error/reload, empty copy
- `ui/src/features/PlanCycle/PlanBar.tsx` — bar title/range/count text, exit/review buttons, hint, discard dialog, ignored-picks warning; pure helpers take `language`
- `ui/src/features/PlanCycle/PlanCandidates.tsx` — title, columns (reusing `list.col.*`), filter placeholder, `Will add` tag, checkbox aria, empty/no-match copies, error alert (reusing `list.alert.reload`)
- `ui/src/features/PlanCycle/PlanReviewModal.tsx` — title, section labels, buttons, nothing-to-apply line, apply toast and late-skip warning; passes `language` to `planSkipReasonCopy`
- `ui/src/features/CloseCycle/CloseCycleButton.tsx` — confirm title/content (carry, no-carry, finished one/many, reopen line), OK/cancel labels, success toasts
- `ui/src/entities/Cycle/lib/formatCycleRange.test.ts` — explicit `'en'` args + a `ru` case + a default-is-English case
- `ui/src/widgets/CycleHistory/CycleHistory.test.tsx`, `ui/src/features/PlanCycle/PlanCycle.test.tsx`, `ui/src/features/CloseCycle/CloseCycleButton.test.tsx` — canonical `@/shared/lib/language` en mock added
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — ~95 new `cycles.*` keys with exact parity (tsc proves ru covers every en key)

## Decisions Made
- Month words come from `Intl` per locale and the connector order from `cycles.rangeSameMonth`/`cycles.rangeAcrossMonths` templates — the same day set is always named; only language moves (the 13-13 per-Intl-record precedent).
- `appliedText`/`lateSkipText` style: en templates consume plain `{n}`; ru templates consume `{tickets}`/counted forms, so no English noun was added anywhere.
- `cycles.status.*` (tag words) kept separate from `cycles.history.tab*` (plural tab labels) because the Russian forms differ.
- The close-cycle successor fallback is its own key (`cycles.close.nextWeek`, ru in accusative) so the sentence stays grammatical when the server returns no successor key.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Barrel-exported `formatCycleDate` and touched `entities/Cycle/index.ts`**
- **Found during:** Task 2 (Cycles page / history dates)
- **Issue:** `CyclesPage` and `CycleHistory` need a shared closed/removed-date formatter, and FSD allows importing the entity only through its `index.ts` — which the plan did not list.
- **Fix:** Exported the formatter from `formatCycleRange.ts` through the entity barrel.
- **Files modified:** `ui/src/entities/Cycle/index.ts`
- **Committed in:** `418236af` (Task 1 commit)

**2. [Rule 1 - Bug] English drift in the apply toast caught by verification**
- **Found during:** Task 3 (PlanReviewModal verification)
- **Issue:** Routing `{n}` through `counted` made en read `Plan applied: 1 ticket added.` instead of the original `Plan applied: 1 added.`
- **Fix:** Pass both params — en templates keep the plain count, ru templates use the counted noun; test re-green before the task commit.
- **Files modified:** `ui/src/features/PlanCycle/PlanReviewModal.tsx`, `en.ts`, `ru.ts`
- **Committed in:** `14b30f26` (Task 3 commit)

**3. [Scope] `weekJoinNote.ts` and `useCycleLabels.ts` needed no change**
- Both were already language-aware from plans 13-04/13-05 (`weekJoinNote` takes the trailing `language`, `useCycleLabels` reads `useLanguageContext`). Verified, left untouched.

**4. [Deferred to 13-16] `formatCycleRange` callers outside the plan's file list keep the `'en'` default**
- `TeamReportPage`, `TeamPage`, `ReportPage`, `MyWorkPage`, `entities/Team/CycleProgressCard`, `ReportWeekSelector`, `TicketFilterBar` render `key · Nov 9–13` in their own (already-translated) surfaces; the range month word stays English there under `ru` until those call sites pass `language`.
- Not fixed here: those files belong to earlier waves and the phase ledger routes leftovers to 13-16 (shared date-helper sweep). Recorded in `.planning/WINDOWS.md` as a deviation.

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug), 2 documented scope notes.
**Impact on plan:** No English drift anywhere in this plan's surfaces (all en-pinned tests assert exact original strings); no scope creep.

## Issues Encountered
- `tsc -b` caught two unused bindings (`language` param in `countText`, `translate` import in `PlanReviewModal`) after the parameterization — removed in `46a2a6d6` (mirrors 13-11's same fix pattern).
- Full-suite run showed the known `TzPage.test.tsx` timing flake; re-run alone: 63/63 pass — not a regression.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Cycles surface is RU-by-default; `13-16` (shared/final sweep) owns: the seven out-of-scope `formatCycleRange` call sites above, the shared weekday/month tables (deferred #2), the error-copy map (deferred #1) and the DocHistory restore-note lead decision (deferred #3).
- Human UAT owed: open `/cycles` in Russian — check the count line, Plan-mode discard dialog, review modal and the close-cycle confirm read naturally; then switch to English and confirm nothing moved.

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*

## Self-Check: PASSED
- All 11 key files present on disk (verified after writing this summary).
- All four task commits reachable from HEAD: `418236af`, `24e1883c`, `14b30f26`, `46a2a6d6`.
- `commits:` notes the interleaved unrelated lead docs commit `e874a7d2` inside the measured window (rev-list reports 5; 4 belong to this plan).

