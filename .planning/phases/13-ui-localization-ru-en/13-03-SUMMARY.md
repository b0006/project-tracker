---
phase: 13-ui-localization-ru-en
plan: 03
subsystem: ui
tags: [i18n, localization, react, antd, team, wip, specs]
commits: 2
plan_head_before: 6bc101160d20c1d424cd9b292cae99cdc00ea7c3
plan_head_after: 7e53290b2f1afa66a457d88a6ec1c8036924a414

# Dependency graph
requires:
  - phase: 13-ui-localization-ru-en
    provides: the i18n foundation and the component/pure-helper translation patterns (useLanguageContext().t, translate(language, key, params), flat en.ts/ru.ts dictionaries)
provides:
  - A Russian-by-default Team page (heading, daily count, load errors) localized via team.* keys
  - Language-aware TeamView widgets (person cards, spec progress, stuck feed, waiting-for-review list)
  - Language-aware Team entity (CycleProgressCard, StuckTag, DailyBlockerTag, StuckReasonTags, blockerDayLabel)
  - Shared Team plural helpers (daysWord, ticketsWord) exported from entities/Team
affects:
  - 13-15 (getErrorCode localization) — Team load errors are localized through team.loadError/team.specsLoadError, field-level server errors still go through shared/api/getErrorCode
  - any future Team/My work surface that reuses CycleProgressCard, daysWord or ticketsWord

# Actuals (#2632)
actuals:
  tokens: 6200
  tasks: 2
  commits: 2

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Component pattern: components call const { t } = useLanguageContext() and render t('key', params)"
    - "Pure-helper pattern: blockerDayLabel(day, today, language = 'en') routes prose through translate(language, key, params); relativeDay stays language-free"
    - "Plural pattern: lib/words.ts owns the Russian day/ticket forms; English delegates to shared plural() so the English wording cannot drift"

key-files:
  created:
    - ui/src/entities/Team/lib/words.ts
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Team/lib/stuckReasons.ts
    - ui/src/entities/Team/lib/stuckReasons.test.ts
    - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
    - ui/src/entities/Team/ui/DailyBlockerTag/DailyBlockerTag.tsx
    - ui/src/entities/Team/ui/StuckReasonTags/StuckReasonTags.tsx
    - ui/src/entities/Team/ui/StuckTag/StuckTag.tsx
    - ui/src/entities/Team/Team.test.tsx
    - ui/src/entities/Team/index.ts
    - ui/src/pages/TeamPage/TeamPage.tsx
    - ui/src/widgets/TeamView/PersonCard.tsx
    - ui/src/widgets/TeamView/SpecProgressPanel.tsx
    - ui/src/widgets/TeamView/StuckPanel.tsx
    - ui/src/widgets/TeamView/WaitingForReviewPanel.tsx

key-decisions:
  - "The team.* key group carries every Team string (title, daily count, card labels, stuck wording, spec progress, waiting-for-review), added to both en.ts and ru.ts so the ru dictionary stays complete."
  - "Russian plural forms live in entities/Team/lib/words.ts (daysWord, ticketsWord); English reuses the existing shared plural() helper, so no English string changed."
  - "blockerDayLabel takes an optional language and translates only the relative words (today/yesterday); a concrete day keeps formatTeamDay's server formatting, and formatTeamDay itself stays English-marker based."
  - "CycleProgressCard keeps its title prop override (My work passes myWork.cycleProgress) and defaults to t('team.thisWeek')."
  - "Person names, UL-n keys, cycle keys, day names, status values, spec:* labels and PR titles stay verbatim; only surrounding copy is translated."

patterns-established:
  - "Widget-level plural need inside one entity: add the forms to the entity's own lib/words.ts and export them from the entity barrel rather than duplicating Russian forms per widget."

requirements-completed: [L10N-02, L10N-03, L10N-04]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "The Team page and its widgets read English under `en`: heading, daily count, load error, person card labels, stuck and waiting-for-review panels, spec progress."
    requirement: L10N-02
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/TeamPage/TeamPage.test.tsx, ui/src/widgets/TeamView/TeamView.test.tsx"
        status: pass
    human_judgment: false
  - id: D2
    description: "Stuck reasons, tags and cycle progress are language-aware with no English wording drift."
    requirement: L10N-03
    verification:
      - kind: automated_ui
        ref: "ui/src/entities/Team/Team.test.tsx, ui/src/entities/Team/lib/stuckReasons.test.ts"
        status: pass
    human_judgment: false
  - id: D3
    description: "The Team page and its widgets render Russian under `ru` (default)."
    requirement: L10N-04
    verification: []
    human_judgment: true
    rationale: "No automated test asserts the Russian rendering (the test mock pins language to 'en' and asserts exact English); the Russian copy must be verified visually by a person."

# Metrics
duration: 30min
completed: 2026-12-13
status: complete
---

# Phase 13 Plan 03: Team page localization Summary

**The Team page, its TeamView widgets and the Team entity localized to Russian/English, with the stuck-reason helper and the Team plural forms made language-aware and English wording unchanged.**

## Performance

- **Duration:** ~30 min
- **Started:** 2026-12-13T03:50:00+07:00
- **Completed:** 2026-12-13T04:20:00+07:00
- **Tasks:** 2
- **Files modified:** 16 (15 modified, 1 created)

## Accomplishments
- Added the `team.*` key group (~48 keys) to both `en.ts` and `ru.ts`: page title, daily count, load errors, cycle-progress line, person-card labels (`You`, `Free`, `In progress`, `In review`, `Blocked`, `Open PRs`, suggested next), activity line, stuck wording, waiting-for-review wording, spec-progress copy and every aria-label.
- Made the Team entity language-aware: `blockerDayLabel` takes a `language` argument and routes `today`/`yesterday` through `translate`; `CycleProgressCard`, `StuckTag`, `DailyBlockerTag` and `StuckReasonTags` read `t()` (and `language` for the day span).
- Added `entities/Team/lib/words.ts` with `daysWord` and `ticketsWord` (Russian `день/дня/дней`, `тикета/тикетов`; English via `plural()`), exported from the entity barrel so `StuckPanel` and `WaitingForReviewPanel` share the same forms.
- Translated `TeamPage`, `PersonCard`, `SpecProgressPanel`, `StuckPanel` and `WaitingForReviewPanel` end to end, keeping names, `UL-n` keys, cycle keys, day names, status values, `spec:*` labels and PR titles verbatim. `TeamTicketRow` needed no change (it renders data only).
- English assertions in `Team.test.tsx`, `stuckReasons.test.ts`, `TeamPage.test.tsx` and `TeamView.test.tsx` all pass unchanged (85 tests across the four files), and a new `stuckReasons` case covers the Russian words.
- `npx tsc -b` and `npm --prefix ui run lint` both pass.

## Task Commits

Each task was committed atomically:

1. **Task 1: Translate the Team entity strings** - `276f6615` (feat)
2. **Task 2: Translate the Team page and its widgets** - `7e53290b` (feat)

## Files Created/Modified
- `ui/src/shared/lib/i18n/en.ts`, `ru.ts` - the new `team.*` key group (English source of truth and complete Russian coverage)
- `ui/src/entities/Team/lib/words.ts` (new) - `daysWord` / `ticketsWord` plural helpers
- `ui/src/entities/Team/lib/stuckReasons.ts` - `blockerDayLabel(day, today, language = 'en')`, `relativeDay` split out; `lib/stuckReasons.test.ts` gains a Russian case
- `ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx`, `StuckTag/StuckTag.tsx`, `DailyBlockerTag/DailyBlockerTag.tsx`, `StuckReasonTags/StuckReasonTags.tsx` - localized copy, tag aria-labels and tooltips
- `ui/src/entities/Team/index.ts` - barrel exports `daysWord` and `ticketsWord`
- `ui/src/pages/TeamPage/TeamPage.tsx` - title row, daily count, load error and the loading skeletons' card titles
- `ui/src/widgets/TeamView/PersonCard.tsx` - You/Free tags, group labels, Open PRs, Suggested next, the no-unassigned line and `activityLine`
- `ui/src/widgets/TeamView/SpecProgressPanel.tsx` - title, empty copy, count line, architecture link and every aria-label
- `ui/src/widgets/TeamView/StuckPanel.tsx`, `WaitingForReviewPanel.tsx` - titles, subtitles, empty states, row meta and `Unassigned`

## Decisions Made
- The Russian day and ticket forms live in one entity-level helper (`lib/words.ts`) instead of being repeated in each widget; English keeps delegating to `plural()` so no English string moved.
- `blockerDayLabel` translates only the relative markers; a concrete day keeps `formatTeamDay`'s output, and `formatTeamDay` itself still returns the English markers `today`/`yesterday` that callers compare against.
- Spec progress aria-labels (`{label}: N of M closed`, `Architecture for {label}: {title}`, `Create an architecture page for {label}`) go through `t()` as well, so screen readers switch language with the UI.
- `PersonCard`'s group list now stores `team.*` keys rather than English labels.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The plan's `files_modified` paths are flattened; the real files live in subfolders.**
- **Found during:** Task 1 file discovery.
- **Issue:** The plan lists e.g. `ui/src/entities/Team/stuckReasons.ts` and `ui/src/entities/Team/CycleProgressCard.tsx`; the repository keeps them at `ui/src/entities/Team/lib/stuckReasons.ts` and `ui/src/entities/Team/ui/<Component>/<Component>.tsx`.
- **Fix:** Edited the real paths and updated the verify commands to the real test paths.
- **Files modified:** none beyond the task files.
- **Committed in:** `276f6615`, `7e53290b`.

**2. [Rule 2 - Missing Critical] Added `entities/Team/lib/words.ts` for the Russian day/ticket forms.**
- **Found during:** Task 1.
- **Issue:** `StuckTag`, `StuckPanel` and `WaitingForReviewPanel` word a span of team days and a ticket count; `shared/lib/plural.ts` is English-only (ADR 0009), so a Russian UI would have printed `5 days`.
- **Fix:** Added `daysWord` / `ticketsWord` (English delegates to `plural`) and exported them from the entity barrel.
- **Files modified:** `ui/src/entities/Team/lib/words.ts`, `ui/src/entities/Team/index.ts`.
- **Verification:** `Team.test.tsx`, `TeamView.test.tsx` pass; `tsc -b` and lint clean.
- **Committed in:** `276f6615` (`words.ts`), `7e53290b` (barrel export used by the widgets).

**3. [Rule 3 - Blocking] Two test files the plan asked to update already had the language mock.**
- **Found during:** Task 2.
- **Issue:** `TeamPage.test.tsx` and `TeamView.test.tsx` already mock `@/shared/lib/language` with `language: 'en'` (added in plan 13-02), so no edit was needed; `Team.test.tsx` did need it and got the same mock instead of `'en'` arguments.
- **Fix:** Left the two files untouched; added the mock to `Team.test.tsx` (the plan allowed either the mock or explicit `'en'` arguments).
- **Files modified:** `ui/src/entities/Team/Team.test.tsx`.
- **Committed in:** `276f6615`.

**4. [Rule 1 - Bug] Renamed variables shadowed by the new `t` translator.**
- **Found during:** Task 2 review.
- **Issue:** `TeamPage` and `PersonCard` already used `t` as a ticket/ticket-list callback parameter; adding `const { t } = useLanguageContext()` shadowed it, which reads as a translator call but is a ticket.
- **Fix:** Renamed the callbacks' parameters to `ticket` / `item`.
- **Files modified:** `ui/src/pages/TeamPage/TeamPage.tsx`, `ui/src/widgets/TeamView/PersonCard.tsx`, `ui/src/widgets/TeamView/StuckPanel.tsx`.
- **Verification:** `tsc -b` and `npm --prefix ui run lint` pass.
- **Committed in:** `7e53290b`.

---

**Total deviations:** 4 auto-fixed (2 blocking, 1 missing-critical, 1 bug)
**Impact on plan:** No scope creep: the extra helper exists because Russian plurals cannot come from the English-only `plural()`, and the rest are path/mock corrections.

## Issues Encountered
- The full UI suite run shows pre-existing flaky failures in suites unrelated to this plan (`TzPage`, `QuickOpen`, `RegisterAccount`, `EditMeeting`, `CyclesPage`, `UserAdminActions`, `ReportPage`, `PhasePage`, `SettingsPage`, `EditPhase`) with long `waitFor` timeouts under parallel load; each of the ones re-run in isolation or in a small batch passes (152/152, 82/82). They render no Team component.
- The four in-scope test files pass both alone and together (85 tests).

## Known Stubs
None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- The Team page, its widgets and the Team entity are fully localized and type-checked, with `en.ts` as the source of truth and a complete Russian dictionary.
- `daysWord` / `ticketsWord` are available for any later surface that needs a language-aware team-day or ticket count.
- Plan 13-15 can localize `getErrorCode`, which still serves field-level server errors for these pages.

## Self-Check: PASSED

- Files exist: `ui/src/entities/Team/lib/words.ts`, `ui/src/entities/Team/lib/stuckReasons.ts`, `ui/src/pages/TeamPage/TeamPage.tsx`, `ui/src/widgets/TeamView/SpecProgressPanel.tsx`
- Commits exist: `276f6615`, `7e53290b` (both ancestors of HEAD)

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
