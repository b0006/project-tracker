---
phase: 13-ui-localization-ru-en
plan: 07
subsystem: ui-localization
tags: [i18n, roadmap, phases, localization, react]
requires:
  - plan: 13-01 (i18n foundation: translate/counted, language context, dictionaries)
  - plan: 13-06 (report localization — last completed sibling before this run)
provides:
  - "roadmap.* and phase.* translation key groups (en.ts / ru.ts)"
  - "Language-aware Phase entity helpers: phaseStatusWord, trackWord, trackLine"
  - "Localized roadmap page/overview/timeline, phase page/detail/graph, phase editor and roadmap import dialog"
affects:
  - ui/src/entities/Phase
  - ui/src/pages/RoadmapPage, ui/src/pages/PhasePage
  - ui/src/widgets/RoadmapOverview, RoadmapTimeline, PhaseDetail, PhaseDependencyGraph
  - ui/src/features/EditPhase, ui/src/features/ImportRoadmap
tech-stack:
  added: []
  patterns:
    - "pure helpers gained a trailing `language: Language = 'en'` parameter routing prose through translate()"
    - "English fallback maps (PHASE_STATUS_WORD, TRACK_WORD) now derive from translate('en', key) — no drift"
    - "counted(count, language, forms) for RU numeral forms on all counted nouns"
key-files:
  created:
    - ui/src/entities/Phase/lib/countForms.ts
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Phase/lib/statusWord.ts
    - ui/src/entities/Phase/lib/track.ts
    - ui/src/entities/Phase/ui/PhaseParts.tsx
    - ui/src/entities/Phase/ui/PhaseProgress.tsx
    - ui/src/entities/Phase/ui/PhaseReadiness.tsx
    - ui/src/entities/Phase/ui/PhaseTrack.tsx
    - ui/src/pages/RoadmapPage/RoadmapPage.tsx
    - ui/src/pages/PhasePage/PhasePage.tsx
    - ui/src/widgets/RoadmapOverview/RoadmapOverview.tsx
    - ui/src/widgets/RoadmapOverview/BacklogPanel.tsx
    - ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx
    - ui/src/widgets/RoadmapOverview/ProjectProgress.tsx
    - ui/src/widgets/RoadmapOverview/RecentlyClosedCard.tsx
    - ui/src/widgets/RoadmapTimeline/RoadmapTimeline.tsx
    - ui/src/widgets/RoadmapTimeline/timelineLines.ts
    - ui/src/widgets/PhaseDetail/PhaseDetail.tsx
    - ui/src/widgets/PhaseDependencyGraph/PhaseDependencyGraph.tsx
    - ui/src/features/EditPhase/PhaseEditor.tsx
    - ui/src/features/EditPhase/CriteriaListEditor.tsx
    - ui/src/features/EditPhase/DeletePhaseAction.tsx
    - ui/src/features/EditPhase/MarkdownField.tsx
    - ui/src/features/EditPhase/PhaseStatusSelect.tsx
    - ui/src/features/EditPhase/phaseForm.ts
    - ui/src/features/EditPhase/markDoneConfirm.ts
    - ui/src/features/ImportRoadmap/ImportRoadmapModal.tsx
    - ui/src/features/ImportRoadmap/ImportPreview.tsx
    - ui/src/features/ImportRoadmap/importReport.ts
key-decisions:
  - "Reused existing keys where wording already matched: nav.roadmap, nav.backlog, ticket.ready, ticketDeps.title/needs/blocks, list.col.area, list.col.title, list.col.status, ticket.reloadPhases, report.tagNotStarted"
  - "PHASE_STATUS_WORD / TRACK_WORD kept exported but derived from translate('en', …) so the English source of truth lives only in en.ts"
  - "phaseForm COPY became COPY_KEYS + copyOf(language); validatePhaseForm/numError/criterionError/loopMessage take language='en'"
  - "Dates (formatPhaseDay/Dates), phase numbers, UL-n keys, TODO/IN_PROGRESS/DONE as data and spec:* labels stay verbatim"
  - "Document titles (Roadmap · app, Phase {num} · Roadmap · app) localized through nav.roadmap/phase.crumbPhase"
status: complete
metrics:
  duration: 34m
  tasks: 3
  commits: 3
  files-changed: 42
completed: 2026-12-13
plan_head_before: 6ea42aae680dcabad8c897c1c7548cd501116ae4
plan_head_after: 58f5e9a87d9b82690679f4f520e7e0f725b83482
actuals:
  tokens: 51316
  tasks: 3
  commits: 3
---

# Phase 13 Plan 07: Roadmap & phase localization Summary

Translated every roadmap and phase surface — the Phase entity helpers/tags, the roadmap page + overview + timeline, the phase page + detail + dependency graph, and the phase editor + roadmap import dialog — through the established `useLanguageContext()` / `translate()` foundation. English is byte-identical under `en` (all pre-existing assertions kept), Russian reads naturally under `ru`, and the counted nouns use RU numeral forms via `counted()`.

## Tasks executed

| Task | Name | Commit | Files |
| --- | ---- | ------ | ----- |
| 1 | Translate the Phase entity string helpers and tags | 4a5957ed | statusWord.ts, track.ts, countForms.ts (new), PhaseParts/PhaseProgress/PhaseReadiness/PhaseTrack.tsx, track.test.ts, en/ru dictionaries; TzCoverage test mocks |
| 2 | Translate the roadmap page, overview, timeline and phase page | 4b6c2cac | RoadmapPage.tsx, RoadmapOverview.tsx, BacklogPanel/OpenPhaseRow/ProjectProgress/RecentlyClosedCard.tsx, RoadmapTimeline.tsx, timelineLines.ts, PhasePage.tsx, PhaseDetail.tsx, PhaseDependencyGraph.tsx + 5 test mocks, en/ru dictionaries |
| 3 | Translate the phase editor and the roadmap import dialog | 58f5e9a8 | PhaseEditor.tsx, CriteriaListEditor/DeletePhaseAction/MarkdownField/PhaseStatusSelect.tsx, phaseForm.ts, markDoneConfirm.ts, ImportRoadmapModal.tsx, ImportPreview.tsx, importReport.ts + 3 test mocks, en/ru dictionaries |

## Verification results

- `npm --prefix ui test -- src/entities/Phase/lib/track.test.ts src/entities/Phase/lib/phaseNum.test.ts` → 34 passed
- Task-2 verify set (RoadmapPage/RoadmapOverview/RoadmapTimeline/PhasePage/PhaseDetail/PhaseDependencyGraph tests) → 114 passed (incl. ProjectProgress.test.tsx)
- Task-3 verify set (EditPhase/PhaseEditor/ImportRoadmap tests) → 113 passed; phaseForm.test.ts → 26 passed
- Full UI suite: **168 files / 3394 tests passed** (one first-run failure in SetTzStatus.test.tsx was a parallel-load timing flake in an out-of-scope file that imports nothing this plan touched; passed alone and on the clean full re-run)
- `npx tsc -b` (from ui/) → exit 0
- `npm --prefix ui run lint` → exit 0

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing coverage] timelineLines.ts translated with the timeline**
- **Found during:** Task 2
- **Issue:** `overallLine`/`attentionLine` carry the timeline's summary sentences; leaving them English would keep the timeline half-translated, breaking the plan's own truth ("the timeline … read Russian under ru").
- **Fix:** both helpers take `language: Language = 'en'` and route prose through `translate()`; RoadmapTimeline passes the context language. RoadmapTimeline.test.tsx direct calls (default `'en'`) keep English assertions passing.
- **Files modified:** ui/src/widgets/RoadmapTimeline/timelineLines.ts
- **Commit:** 4b6c2cac

**2. [Rule 2 - Missing coverage] phaseForm.ts, markDoneConfirm.ts and importReport.ts translated with the editor/dialog**
- **Found during:** Task 3
- **Issue:** the plan's task-3 action names "validation messages" and "confirm dialogs", but the strings live in these three pure modules (COPY map, markDoneConfirm copy, FIELD_WORD), not in the listed .tsx files.
- **Fix:** `COPY` → `COPY_KEYS` i18n keys + `copyOf(language)`; `validatePhaseForm`/`numError`/`criterionError`/`loopMessage`/`markDoneConfirm`/`fieldWord` take a trailing `language = 'en'`; PhaseEditor `INVALID_FIELD` maps to keys resolved through `t` at error time. English literals unchanged, so phaseForm.test.ts needed no edit.
- **Files modified:** ui/src/features/EditPhase/phaseForm.ts, markDoneConfirm.ts, ui/src/features/ImportRoadmap/importReport.ts
- **Commit:** 58f5e9a8

**3. [Rule 3 - Blocking] language-context mocks added to tests outside the plan's list**
- **Found during:** Task 1 (verified while running the affected-widget tests)
- **Issue:** `OptionalTag` (entities/Phase, used by widgets/TzCoverage) now reads the language context; `src/widgets/TzCoverage/ItemsCard.test.tsx` and `TzCoverage.test.tsx` rendered it without a provider and failed (22 tests).
- **Fix:** added the standard `@/shared/lib/language` "en" mock to both files.
- **Files modified:** ui/src/widgets/TzCoverage/ItemsCard.test.tsx, ui/src/widgets/TzCoverage/TzCoverage.test.tsx
- **Commit:** 4a5957ed

## How to read the result

- English dictionary is the source of truth: `PHASE_STATUS_WORD`, `TRACK_WORD` and the default-`'en'` helper paths all resolve through `translate('en', key)`, so the `en.ts` values are the exact old literals ("To do", "In progress", "plan: 7 of 10 done by today · 2 days left", "Show all 12 done phases", "Created 15 phases, 13 backlog items, 23 dependencies and 118 tickets." …).
- RU numeral forms via `counted()`: open tickets, days left/late, tickets, open/done phases, backlog items, dependencies, warnings.
- Kept verbatim: phase numbers (`5.2`, `999.13`), `UL-n` keys, enum data (`TODO`/`IN_PROGRESS`/`DONE`/`WONTFIX` on tags and tooltips), `YYYY-MM-DD` dates and `Nov 9 – Nov 20` day formatting, IANA zone names, `spec:*` labels, `W3–W4` example schedule text, and imported titles/bodies (rendered as React text).
- Reused keys: `nav.roadmap`, `nav.backlog`, `ticket.ready`, `ticketDeps.title/needs/blocks`, `list.col.area/title/status`, `ticket.reloadPhases`, `report.tagNotStarted`.

## Threat surface

None new — UI copy only; the plan's threat model (T-13-SC: no npm installs) holds, no dependency was added. Imported file text, server report strings and phase titles continue to render as React text, never markup (existing assertions in ImportRoadmap.test.tsx / RoadmapOverview.test.tsx still pass).

## Notes for the next plans

- `shared/api` `errorMessage()` code copy is intentionally untouched (its own later scope); the roadmap/phase error toasts route through it unchanged.
- `ROADMAP`/`STATE` updates are owned by the orchestrator, not this plan.

## Self-Check: PASSED

All key files exist on disk; all three task commits (4a5957ed, 4b6c2cac, 58f5e9a8) are ancestors of HEAD.
