---
phase: 13-ui-localization-ru-en
plan: 13
subsystem: ui
tags: [i18n, react, antd, daily, vitest]

requires:
  - phase: 13-ui-localization-ru-en (plans 13-01…13-12)
    provides: the shared/lib/language context, translate()/TranslationKey dictionaries, the en-pinned test mock pattern, myWork.*/nav.*/team.* key groups
provides:
  - daily.* key group (58 keys) covering the Daily entity body/status line, the Daily page + post form and the day view, history and day navigator widgets
  - DailyPostBody, DailyStatusLine and formatDayShort are language-aware; every Daily-surface component reads copy through t()/translate()
affects: [13-16 shared sweep (errorMessage map, formatTeamDay day words), UAT of the Daily surface in Russian]

actuals:
  tokens: 13525    # chars/4 over the realized diff (54,101 chars, measured 2c9c278f..e426abaf)
  tasks: 3
  commits: 3       # measured from the plan ledger (2c9c278f..HEAD)

plan_head_before: 2c9c278fb90b8dac185ad640e3659df42dc2a2cf
plan_head_after: e426abaf1410d5e849e86515d4d50af269a3a188

tech-stack:
  added: []
  patterns:
    - "Component pattern (useLanguageContext t()) applied to the whole Daily surface"
    - "Pure-helper pattern: formatDayShort gained a trailing language: Language = 'en' parameter and switches its Intl locale (en-US/ru-RU), the same rule plan 13-16 applies to the shared date helpers"
    - "sectionsOf(language) factory keeps the form's section specs code-clean while SECTIONS-as-a-constant disappears (labels translate, Russian example placeholders stay data)"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Daily/ui/DailyPostBody.tsx
    - ui/src/entities/Daily/ui/DailyStatusLine.tsx
    - ui/src/entities/Daily/lib/teamTime.ts
    - ui/src/entities/Daily/lib/teamTime.test.ts
    - ui/src/pages/DailyPage/DailyPage.tsx
    - ui/src/pages/DailyPage/DailyPage.test.tsx
    - ui/src/features/PostDaily/PostDailyForm.tsx
    - ui/src/features/PostDaily/PostDaily.test.tsx
    - ui/src/widgets/DailyFeed/DailyDayView.tsx
    - ui/src/widgets/DailyFeed/DailyHistory.tsx
    - ui/src/widgets/DailyFeed/DayNavigator.tsx
    - ui/src/widgets/DailyFeed/DailyFeed.test.tsx

key-decisions:
  - "The shared errorMessage() copy (daily_empty/daily_too_long/stale_daily/invalid_day lines) stays untouched — deferred item #1 and plan 13-16 task 1 own the error-copy map; the form/page widgets now have language in scope so 13-16 only threads the parameter"
  - "formatDayShort switches the Intl locale per language (Wed, Nov 11 → ср, 11 нояб.); day digits, YYYY-MM-DD keys, the 13:00 team times, zone labels (Moscow, New York) and UL-n keys stay verbatim data"
  - "Existing keys reused instead of duplicating: nav.daily (page/breadcrumb/Team-line label), team.you (You tag), myWork.yourDaily/dailyLoadError/reloadDaily/dailyDue/dailyNotPostedDue/posted (form card, load error and status lines)"
  - "dayHeading keeps formatTeamDay's Today/Yesterday words — the shared helper is deferred item #2 (plan 13-16); the RU day name arrives with that sweep through the same seam"
  - "The Russian example placeholders (Прогресс: UL-41 — …) are keyed with identical text in both dictionaries (D-13: the team writes its dailies in Russian); only the section labels/helpers translate"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "The Daily entity body labels and the Team card's daily status line are language-aware"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/entities/Daily/lib/teamTime.test.ts (34 tests, en + ru cases) + useMinuteClock.test.ts (en-pinned)
        status: pass
      - kind: unit
        ref: ui/src/widgets/TeamView/TeamView.test.tsx daily-line block (en mock)
        status: pass
    human_judgment: true
    rationale: "Tests pin language to en and assert exact English; the Russian line (Дейли · опубликовано 10:42) is verified by a person only"
  - id: D2
    description: "The Daily page, the post form (Progress/Blocker/Help, due line, toasts, alerts) read Russian under ru and English under en with no English drift"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/pages/DailyPage/DailyPage.test.tsx + ui/src/features/PostDaily/PostDaily.test.tsx (66 tests, en-pinned)
        status: pass
      - kind: unit
        ref: ui/src/widgets/MyWork/MyWork.test.tsx (en-pinned) — cross-consumer of DailyPostBody
        status: pass
    human_judgment: true
    rationale: "Russian wording of the form/status lines (including the new-day Alert and toasts) needs human eyes"
  - id: D3
    description: "The day view, history and day navigator widgets localize counts, empty states, errors, aria-labels and navigation"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: ui/src/widgets/DailyFeed/DailyFeed.test.tsx (46 tests, en-pinned)
        status: pass
      - kind: automated_ui
        ref: "npm --prefix ui test — full UI suite 168 files / 3401 tests passed; npx tsc -b and npm --prefix ui run lint clean"
        status: pass
    human_judgment: true
    rationale: "The RU day names (ср, 11 нояб.) and sentence shapes are a human visual check; tests pin en"
  - id: D4
    description: "Data stays verbatim on every surface: YYYY-MM-DD day keys, TEAM_TZ/IANA zone names, the 13:00 due time and HH:mm post times, UL-n keys, usernames and the daily text people wrote"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/features/PostDaily/PostDaily.test.tsx time/placeholder cases + DailyFeed.test.tsx Russian post bodies rendered as text (en-pinned)
        status: pass
    human_judgment: false

metrics:
  duration: 17min
  completed: 2026-12-13
status: complete
---

# Phase 13 Plan 13: Daily Surface Localization (RU/EN) Summary

**The whole async-daily surface — the Daily entity's post body, status line and team-time day label, the `/daily` page with its post form (Progress/Blocker/Help), the day view, person history and day navigator — now reads Russian by default and English on switch, with a new 58-key `daily.*` group and English copy byte-identical under `en`.**

## Performance

- **Duration:** ~17 min (12:17:05Z → 12:33:37Z, including the full-suite run and the flake re-run)
- **Tasks:** 3/3
- **Files modified:** 14

## Accomplishments

- **Task 1 — Daily entity:** `DailyPostBody` renders its three section labels through `t('daily.section*')` (the section text stays the author's data); `DailyStatusLine` composes `nav.daily` + `daily.postedLink`/`daily.notPosted` (`Daily · posted 10:42` → `Дейли · опубликовано 10:42`); `formatDayShort` gained a trailing `language: Language = 'en'` and switches its Intl locale (`Wed, Nov 11` / `ср, 11 нояб.`), keeping the digits and year data. `teamTime.test.ts` passes `'en'` explicitly and pins the ru words; the en mock landed in `DailyFeed.test.tsx` (first suite rendering the changed components).
- **Task 2 — Daily page + post form:** page title and document title (`nav.daily`), the `Wed, Nov 11 · due 13:00 Moscow time` row (`daily.dueLineZone`, zone label verbatim), the intro, the Person history Select, and the whole `PostDailyForm` — section labels/helpers/Russian example placeholders, the posted/due status line (`myWork.dailyDue`/`dailyNotPostedDue`/`posted` reused), Save/Post buttons, toasts, the stale/new-day/unknown-keys Alerts and their buttons — all through `daily.*`. The shared `errorMessage()` lines stay English (deferred #1 → plan 13-16); the en mocks landed in `DailyPage.test.tsx` and `PostDaily.test.tsx`.
- **Task 3 — Daily feed widgets:** `DailyDayView` (team count, list aria-name, edited tooltip, empty/error lines, You tags), `DailyHistory` (breadcrumb, `{name}'s dailies`, posted/no-daily rows, older windows, 404 Result, errors) and `DayNavigator` (Previous/Next/Back to today, hidden Day label) localized; `formatDayShort` reads the language in the day rows.
- Key parity: 58 `daily.*` keys in each dictionary, every one referenced (scripted grep audit, no orphans); total dictionary parity is enforced by `ru: Record<keyof typeof en, string>` and `tsc -b`.

## Task Commits

1. **Task 1: Translate the Daily entity body, status line and team-time helpers** — `ddbe5062` (feat)
2. **Task 2: Translate the Daily page and the post form** — `37a576c1` (feat)
3. **Task 3: Translate the daily feed widgets (day view, history, navigator)** — `e426abaf` (feat)

## Files Created/Modified

- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — new `daily.*` group (entity, page, form, feed; appended under one section comment per dictionary)
- `ui/src/entities/Daily/ui/DailyPostBody.tsx` — t()-driven section labels
- `ui/src/entities/Daily/ui/DailyStatusLine.tsx` — translated `Daily ·` line and posted/not-posted copy
- `ui/src/entities/Daily/lib/teamTime.ts` — `formatDayShort(day, today?, language)` with per-language Intl formatters
- `ui/src/entities/Daily/lib/teamTime.test.ts` — explicit `'en'` args + ru assertions
- `ui/src/pages/DailyPage/DailyPage.tsx` — title, due row, intro, Person history Select localized
- `ui/src/features/PostDaily/PostDailyForm.tsx` — full form localized; `sectionsOf(language)` factory
- `ui/src/widgets/DailyFeed/DailyDayView.tsx` / `DailyHistory.tsx` / `DayNavigator.tsx` — feed widgets localized
- `ui/src/pages/DailyPage/DailyPage.test.tsx`, `ui/src/features/PostDaily/PostDaily.test.tsx`, `ui/src/widgets/DailyFeed/DailyFeed.test.tsx` — en language-context mocks

## Decisions Made

- `daily.*` wording follows the existing RU daily vocabulary (дейли, дедлайн, ещё не опубликовано, Опубликовано {time}) taken from `myWork.*`/`team.*`/`nav.daily` so the same concept reads identically across My work, Team and Daily.
- The status line reuses `myWork.dailyDue` / `myWork.dailyNotPostedDue` / `myWork.posted` (word-for-word identical copy) instead of duplicating keys; `myWork.dailyLoadError` / `myWork.reloadDaily` / `myWork.yourDaily` likewise for the load error and card title.
- The counter stays `toLocaleString('en-US')` (`0 / 2,000`): digit grouping is number formatting, not UI prose, and the tests pin it; a shared number-locale helper would be plan 13-16's territory if it ever comes up.
- `daily.noneOnDay` RU is `{day} — дейли нет.` (dash shape) rather than a literal "No dailies on" calque, matching `team.dailyCount`'s terse RU style.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Deferred-ledger scoping] Shared error-copy lines (`daily_empty`, `daily_too_long`, `stale_daily`, `invalid_day`) kept via `errorMessage()`**
- **Found during:** Task 2 (Daily page and post form)
- **Issue:** the plan text asked to translate the validation messages via `t('daily.*')`, but phase deferred item #1 assigns the `errorMessage()`/`getErrorCode` map to plan 13-16 (prompt constraint: do not re-solve ledger items). Duplicating those lines under `daily.*` would collide with 13-16's `error.*` keys.
- **Fix:** all `errorMessage(...)` call sites kept as-is; every component calling them now has `language`/`t` in scope, so 13-16 only threads the parameter. The form-local copy that is NOT in the shared map (unknown-keys line, new-day Alert, toasts, buttons) was translated as planned.
- **Committed in:** `37a576c1`, `e426abaf`

**2. [Rule 3 - Blocking] `DailyFeed.test.tsx` en mock landed in Task 1, not Task 3**
- **Found during:** Task 1 (Translate the Daily entity)
- **Issue:** Task 1 changes `DailyPostBody`, which `DailyFeed.test.tsx` renders; `useLanguageContext` throws outside a provider, so that suite would break at the Task 1 commit before Task 3 exists.
- **Fix:** added the standard en-pinned `vi.mock('@/shared/lib/language', …)` block in the Task 1 commit (the plan's Task 1 action — "Add the language-context mock where components render" — covers it); Task 3 then needed no test-file change.
- **Committed in:** `ddbe5062`

**3. [Rule 2 - Data preservation] Russian example placeholders keyed with identical text in both dictionaries**
- **Found during:** Task 2
- **Issue:** the form's placeholders (`Прогресс: UL-41 — PR #23 на ревью…`, `Блокер: …`, `Помощь: …`) are deliberate Russian format examples (D-13) even under `en`; the plan says placeholders "become `t('daily.*')`".
- **Fix:** `daily.*Placeholder` keys carry the same Russian string in both dictionaries — English stays byte-identical, `ru` keeps the team's actual writing format; the section LABELS and helpers are the translatable part.
- **Committed in:** `37a576c1`

---

**Total deviations:** 3 documented (1 deferred-ledger scoping, 1 blocking mock placement, 1 data-preservation keying)
**Impact on plan:** none change scope or files beyond the plan's lists; 13-16's ownership of the error map and date-helper sweep is respected.

## Issues Encountered

- One edit dropped the trailing `}` of `action={…}` in the form's load-error Alert; esbuild flagged `PostDailyForm.tsx:500` immediately and the test run caught it before commit — fixed within the Task 2 work (no separate commit needed, caught pre-commit).
- Known pre-existing timing flakes (`TzPage.test.tsx`): the full-suite run failed one ТЗ-items list case at 172 s of parallel load; re-running the suite alone passed **63/63, exit 0** — the documented flake, not a regression (TzPage imports nothing from the daily surface).

## Verification (all run post-plan)

- `npm --prefix ui test -- src/entities/Daily/lib/teamTime.test.ts src/entities/Daily/lib/useMinuteClock.test.ts` → 29/29 (Task 1 gate)
- `npm --prefix ui test -- src/pages/DailyPage/DailyPage.test.tsx src/features/PostDaily/PostDaily.test.tsx` → 66/66 (Task 2 gate)
- `npm --prefix ui test -- src/widgets/DailyFeed/DailyFeed.test.tsx` → 46/46 (Task 3 gate); DailyPage re-run post-Task-3 → 29/29
- Cross-consumers: `TeamView + MyWork + DailyFeed` → 123/123 after Task 1
- `npx tsc -b` (ui) → exit 0
- `npm --prefix ui run lint` → exit 0
- Full UI suite → **168 files, 3401 tests passed** (the single `TzPage.test.tsx` failure under load is the known timing flake — re-run alone: 63/63, exit 0)

## User Setup Required

None — UI copy only.

## Next Phase Readiness

- The Daily surface joins the phase's human UAT list (Russian rendering of the status line, day names, form and feed).
- Plan 13-16 still owns: the `errorMessage` map (covers the four daily error lines used here), `formatTeamDay`'s Today/Yesterday words behind `dayHeading`, and the shared weekday/month tables; this plan's files now carry `language` in scope for that sweep.
- No stubs introduced; no threat surface added (UI copy only, per plan threat model; no npm installs).

---

## Self-Check: PASSED

All 14 claimed files exist; task commits `ddbe5062`, `37a576c1`, `e426abaf` verified ancestors of HEAD; measured plan commits from ledger `2c9c278f..HEAD` = 3; key audit: 58 `daily.*` keys per dictionary, all 58 referenced in source (no orphans).

---

*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
