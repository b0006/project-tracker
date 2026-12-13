---
phase: 13-ui-localization-ru-en
plan: 08
subsystem: ui-localization
tags: [i18n, tz, localization, react]
requires:
  - plan: 13-01 (i18n foundation: translate/counted, language context, dictionaries)
  - plan: 13-07 (roadmap localization — its roadmap.import.* keys are reused by the ТЗ import dialog)
provides:
  - "tz.* and tz.import.* translation key groups (en.ts / ru.ts)"
  - "Language-aware TzItem entity: tzStatusWord(status, language), TZ_STATUS_WORD derived from en"
  - "Localized ТЗ page, coverage cards (tiles/sections/uncovered/items), status Select and Import ТЗ dialog"
affects:
  - ui/src/entities/TzItem
  - ui/src/pages/TzPage
  - ui/src/widgets/TzCoverage
  - ui/src/features/SetTzStatus, ui/src/features/ImportTz
tech-stack:
  added: []
  patterns:
    - "pure helpers gained a trailing `language: Language = 'en'` parameter routing prose through translate()"
    - "the English fallback map TZ_STATUS_WORD now derives from translate('en', key) — no drift"
    - "counted(count, language, forms) for RU numeral forms on all counted nouns (item, section, uncovered item, status, link, ticket, warning)"
    - "a sibling dialog with word-for-word shared copy reuses the other group's keys (tz dialog → roadmap.import.*) instead of duplicating them"
key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/TzItem/lib/statusWord.ts
    - ui/src/entities/TzItem/ui/TzParts.tsx
    - ui/src/entities/TzItem/TzItem.test.tsx
    - ui/src/pages/TzPage/TzPage.tsx
    - ui/src/widgets/TzCoverage/TzCoverage.tsx
    - ui/src/widgets/TzCoverage/CountTitle.tsx
    - ui/src/widgets/TzCoverage/ItemRow.tsx
    - ui/src/widgets/TzCoverage/SectionsCard.tsx
    - ui/src/widgets/TzCoverage/UncoveredCard.tsx
    - ui/src/widgets/TzCoverage/ItemsCard.tsx
    - ui/src/features/SetTzStatus/TzStatusSelect.tsx
    - ui/src/features/SetTzStatus/AcceptSuggestionButton.tsx
    - ui/src/features/SetTzStatus/statusChange.ts
    - ui/src/features/SetTzStatus/SetTzStatus.test.tsx
    - ui/src/features/ImportTz/ImportTzModal.tsx
    - ui/src/features/ImportTz/ImportTzPreview.tsx
    - ui/src/features/ImportTz/importTzReport.ts
    - ui/src/features/ImportTz/ImportTz.test.tsx
key-decisions:
  - "Reused existing keys where wording matched: the ТЗ import dialog's file-pick/cancel/apply/preview/problems copy is word-for-word the roadmap importer's, so it reads roadmap.import.* keys (chooseFile, dropHint, cancel, checking, apply*, nothingChanged, tooLarge, invalidJson, anotherFile, checkFailedTitle, preview, ticketsLabel, nothingNew, toCreate, unchanged, differsKept, toAdd, differsIn, andMore, warningsNote, nothingNewPlain, fixProblems, problemsAria, firstProblems, field.optional)"
  - "TZ_STATUS_WORD kept exported but derived from translate('en', …) so the English source of truth lives only in en.ts"
  - "countLine(s, language) and applyErrorLine(code, t) are the two pure-string seams; SummaryLine parts get their words through a passed t"
  - "statusChange helpers take a trailing language='en' — the is-now toast interpolates the translated status word ({code} is now {word}. / {code} теперь «{word}.»)"
  - "Document title stays `ТЗ · <app>` — the word ТЗ itself is never translated; TZ-<SECTION>-<nn> codes, Russian item texts, section titles, spec line numbers, enum status data and WONTFIX tags stay verbatim"
requirements-completed: [L10N-02, L10N-03, L10N-04]
status: complete
metrics:
  duration: 24m
  tasks: 3
  commits: 5
  files-changed: 20
completed: 2026-12-13
plan_head_before: a6ba708b6fcf19f1603ee52f94305daf5e708092
plan_head_after: bc4829e202a28b5dbb3855d58c8bd5f5adaf7c97
actuals:
  tokens: 20499
  tasks: 3
  commits: 5
---

# Phase 13 Plan 08: ТЗ coverage localization Summary

Translated the whole ТЗ coverage surface — the TzItem entity status words and parts, the ТЗ page with its tiles/Sections/Uncovered/Items cards and filters, the lead's status Select with its is-now toast, and the Import ТЗ dialog with its preview and result steps — through the established `useLanguageContext()` / `translate()` foundation. English is byte-identical under `en` (every pre-existing assertion kept, most of them now proven through dictionary keys), Russian reads naturally under `ru` with `counted()` numeral forms, and the import dialog reuses the roadmap importer's keys wherever the wording was word-for-word shared.

## Tasks executed

| Task | Name | Commit | Files |
| --- | ---- | ------ | ----- |
| 1 | Translate the TzItem entity status words and parts | 0ac4f276 | statusWord.ts, TzParts.tsx, TzItem.test.tsx (en mock), en/ru dictionaries |
| 2 | Translate the ТЗ page and its coverage cards | bc5d56b2 | TzPage.tsx, TzCoverage.tsx, CountTitle.tsx, ItemRow.tsx, SectionsCard.tsx, UncoveredCard.tsx, ItemsCard.tsx, en/ru dictionaries |
| 3 | Translate the ТЗ status and import features | 542932e6 | TzStatusSelect.tsx, AcceptSuggestionButton.tsx, statusChange.ts, ImportTzModal.tsx, ImportTzPreview.tsx, importTzReport.ts + en mocks in SetTzStatus/ImportTz tests, en/ru dictionaries |

Follow-up commits: `af3c5497` (fix: drop an unused language read in TzCoverage — tsc TS6133 gate), `bc4829e2` (style: wrap over-long translated lines).

## Verification results

- `npm --prefix ui test -- src/entities/TzItem/TzItem.test.tsx` → 28 passed
- Task-2 verify set (TzPage + TzCoverage + ItemsCard tests) → 99 passed; all six plan files together → 189 passed
- Task-3 verify set (SetTzStatus + ImportTz tests) → 62 passed
- Full UI suite: 168 files / 3394 tests — 167 files green; 2 failures were the known parallel-load timing flake in `TzPage.test.tsx` (file took 148 s under 8-worker load vs its 2 s asyncUtilTimeout), which passed 63/63 re-run alone and in the combined targeted runs
- `npx tsc -b` (from ui/) → exit 0; `npm --prefix ui run lint` → exit 0
- English identity: every `tz.*` en value is exercised by at least one passing assertion under the `'en'` language mock, so `en` output is byte-identical to the pre-plan literals

## Files Created/Modified

- `ui/src/entities/TzItem/lib/statusWord.ts` — `tzStatusWord(status, language = 'en')` via `tz.status*` keys; `TZ_STATUS_WORD` derived from `translate('en', …)`
- `ui/src/entities/TzItem/ui/TzParts.tsx` — `TzStatusTag` reads the language; `TzStatusBar` names its counts through `tz.barAria`
- `ui/src/pages/TzPage/TzPage.tsx` — title, intro, scope switch + hint, both Alerts and Reload via `tz.*`; the doc title `ТЗ · <app>` stays
- `ui/src/widgets/TzCoverage/TzCoverage.tsx` — tiles (title keys + translated footers with counted items), empty state, skeleton card titles
- `ui/src/widgets/TzCoverage/CountTitle.tsx` — takes `CountForms` and names the bare count via `counted()`
- `ui/src/widgets/TzCoverage/SectionsCard.tsx` — `countLine(s, language)` from translated parts joined by ` · `; `Show items in {code}:`, bar label `Section {code}`, card title/aria
- `ui/src/widgets/TzCoverage/UncoveredCard.tsx` — hint, empty line, list aria, `Show all {count} uncovered items`
- `ui/src/widgets/TzCoverage/ItemRow.tsx` — `Tickets suggest`, `Tickets:`, `No tickets linked.`
- `ui/src/widgets/TzCoverage/ItemsCard.tsx` — filter bar (search/section/status/checkboxes/clear), differs hint (one/many via `counted` statuses), `?item=` single view, load error, items title/unit
- `ui/src/features/SetTzStatus/{TzStatusSelect,AcceptSuggestionButton,statusChange}.ts(x)` — option labels, `Status of {code}` aria, the is-now toast and the not_found/fallback error lines translate
- `ui/src/features/ImportTz/{ImportTzModal,ImportTzPreview,importTzReport}.ts(x)` — dialog steps, summary lines (`Items/Links/Tickets`), rule line, result lines, problems step; file-cap/button wording reuses `roadmap.import.*`
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — the new `tz.*` + `tz.import.*` groups
- Test files: `TzItem.test.tsx`, `SetTzStatus.test.tsx`, `ImportTz.test.tsx` gained the standard `'en'` language-context mock; `TzPage/TzCoverage/ItemsCard` tests already had it and pass unchanged

## Decisions Made

- The ТЗ import dialog and the roadmap import dialog share a dozen word-for-word lines (they read the same roadmap file); those resolve the `roadmap.import.*` keys rather than duplicating strings — Russian for both dialogs can only ever move together, which is the intent of that copy.
- `tz.*` group naming mirrors the phase's existing groups; status words live with the entity (`tz.status*`), so the tag, the two Selects, the differs hint and the toast cannot drift apart.
- The section count line is assembled from per-part keys (`tz.countsDone` … `tz.countsDropped`) joined by the neutral ` · ` separator, so RU word order per part is free while every number stays the server's.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing coverage] statusChange.ts localized with the status features**
- **Found during:** Task 3 (Translate the ТЗ status and import features)
- **Issue:** the task action names the "now X" toast and the error lines, but those strings live in `features/SetTzStatus/statusChange.ts`, which the plan's file list omitted; leaving it English would keep half-translated toasts on a Russian page.
- **Fix:** `statusChangedMessage(code, status, language = 'en')` composes `tz.statusToast` with the translated status word; `statusChangeError(error, language = 'en')` answers `tz.itemGone` / `tz.statusChangeFailed` (the `errorMessage(code)` shared map stays as-is — its own later scope).
- **Files modified:** ui/src/features/SetTzStatus/statusChange.ts
- **Commit:** 542932e6

**2. [Rule 2 - Missing coverage] importTzReport.ts localized with the preview**
- **Found during:** Task 3
- **Issue:** the preview summary words (`to create`, `already there`, `gets links`, …) and the `fieldWord` map live in the pure module `importTzReport.ts`, not in the two listed component files; the 13-07 ImportRoadmap precedent moved its wording through this seam.
- **Fix:** `itemParts/linkParts/ticketParts(r, t)` take the component's `t`; `fieldWord(field, language = 'en')` routes through keys (reusing `roadmap.import.field.optional`); English values stay the exact old literals.
- **Files modified:** ui/src/features/ImportTz/importTzReport.ts
- **Commit:** 542932e6

**3. [Rule 1 - Bug] unused language read in TzCoverage**
- **Found during:** the plan's `npx tsc -b` verification
- **Issue:** TS6133 — the `t` bound in the outer `TzCoverage` component was dead (tiles translate inside `TileCard`).
- **Fix:** removed the line; `af3c5497`.

---

**Total deviations:** 3 auto-fixed (2 missing coverage, 1 type-check cleanup). No scope creep — both Rule 2 files were named by the tasks' own actions.
**Impact on plan:** none to plan goals; the two extra files are required for the surfaces the plan asked to translate.

## Issues Encountered

- The full-suite run flagged 2 timing failures in `TzPage.test.tsx` under parallel load — the file's documented pre-existing flake; re-run alone it is 63/63 green and the same file passed in every targeted run of this plan.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The ТЗ coverage surface is Russian-by-default with all lead controls language-aware; remaining phase-13 surfaces (any not yet covered) can follow the same pattern with the `tz.*` groups already complete.
- `shared/api` `errorMessage()` code copy is intentionally untouched (its own later scope), matching 13-07's note.
- `ROADMAP`/`STATE` updates are owned by the orchestrator, not this plan.

## Threat surface

None new — UI copy only; the plan's threat model (T-13-SC: no npm installs) holds, no dependency was added. ТЗ item texts, section titles, imported-file echoes and problem messages continue to render as React text, never markup (the untrusted-text assertions in TzPage/ImportTz tests still pass).

## Self-Check: PASSED

All 17 claimed source/dictionary files and the SUMMARY exist on disk; all five commits (0ac4f276, bc5d56b2, 542932e6, af3c5497, bc4829e2) are ancestors of HEAD.
