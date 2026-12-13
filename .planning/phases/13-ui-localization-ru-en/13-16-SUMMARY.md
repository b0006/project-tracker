---
phase: 13-ui-localization-ru-en
plan: 16
subsystem: ui-localization
tags: [i18n, react, vitest, intl, plural-rules, error-codes]

requires:
  - phase: 13-ui-localization-ru-en (plans 01–15)
    provides: "useLanguageContext/translate/TranslationKey foundation, 2165-key en/ru dictionaries, counted() plurals, language in scope at every page/component touched by earlier plans"
provides:
  - "Language-aware API error copy: 113 stable codes + error.generic as `error.<code>` keys; errorMessage(code, language) and hasErrorCopy(code); codes stay English (L10N-05)"
  - "Translated shared chrome: AppErrorBoundary recovery screen, OneTimeSecret defaults, RequireLead 403, AppRouter lead-only routes, HealthPage"
  - "Language-aware shared date/age/plural/zone helpers: formatAge, formatTeamDay, formatTimestamp, plural (ruForm), timeZone WEEKDAYS_RU/MONTHS_RU + weekdayName/monthName, wallParts/formatDayKey/formatMeetingDate/formatWeekLabel/describeRepeat"
  - "2307 flat keys per dictionary, en↔ru exact parity, 0 orphans, 0 duplicates"
  - "shared/ui, shared/lib and app/providers carry no hardcoded user-facing English (L10N-03)"
affects: [phase-13-verification, future-ui-plans]

actuals:
  tokens: 71431
  tasks: 4
  commits: 5

tech-stack:
  added: []
  patterns:
    - "error.<stable code> keys: the code is the contract, the copy is translation — map keys never move when wording changes"
    - "hasErrorCopy(code) replaces `errorMessage(...) === GENERIC_ERROR` equality checks (those only worked while the UI was English-only)"
    - "One Russian numeral rule: ruForm() in shared/lib/plural, reused by counted() and every former inline copy"
    - "Fixed weekday/month tables per language (never ICU) + Intl locale switch en-US/ru-RU for date formatting"

key-files:
  created:
    - ui/src/shared/lib/plural.test.ts
  modified:
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/shared/lib/formatAge.ts
    - ui/src/shared/lib/formatTeamDay.ts
    - ui/src/shared/lib/formatTimestamp.ts
    - ui/src/shared/lib/plural.ts
    - ui/src/shared/lib/i18n/plural.ts
    - ui/src/shared/lib/timeZone.ts
    - ui/src/shared/ui/Markdown/AttachmentFile.tsx
    - ui/src/shared/ui/Markdown/MermaidBlock.tsx
    - ui/src/shared/ui/Markdown/Markdown.tsx
    - ui/src/shared/ui/OneTimeSecret/OneTimeSecret.tsx
    - ui/src/app/providers/ErrorBoundary/AppErrorBoundary.tsx
    - ui/src/app/providers/router/RequireLead.tsx
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/pages/HealthPage/HealthPage.tsx
    - ui/src/entities/Meeting/lib/formatMeetingTime.ts
    - ui/src/entities/Team/lib/stuckReasons.ts

key-decisions:
  - "error.* keys are literally `error.<code>` so the code→key map is mechanical and the codes stay English identifiers everywhere (L10N-05)"
  - "shared/lib/plural made language-aware with a trailing options object {ru, language} — accepted deviation from ADR 0009 'English only' (reversible: drop the options and the old behavior returns)"
  - "relativeDay/activityLine classify by day distance, not by comparing formatted labels to English 'today'/'yesterday' — labels are copy since this plan"
  - "OneTimeSecret's default copy reuses the existing users.copyPassword/passwordCopied/copyPasswordFailed keys (byte-identical English, no new keys)"

patterns-established:
  - "Machine-facing values (codes, zones, prefixes, enum values, endonyms) are never dictionary keys; only human copy is"
  - "English byte-identity of errorMessage/formatAge/formatTeamDay/formatTimestamp under 'en' is test-pinned"

requirements-completed: [L10N-02, L10N-03, L10N-04, L10N-05]

coverage:
  - id: D1
    description: "API error copy language-aware behind stable English codes (error.<code> keys, 113 codes + generic)"
    requirement: L10N-05
    verification:
      - kind: unit
        ref: "src/shared/api/getErrorCode.test.ts#errorMessage maps each code to the UI-SPEC copy"
        status: pass
      - kind: unit
        ref: "src/shared/api/getErrorCode.test.ts#reads the same code in Russian under `ru` and keeps the code English (L10N-05)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Shared UI chrome (recovery screen, one-time secret, lead-only guards, health page) reads Russian under ru"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: "src/app/providers + src/shared/ui/OneTimeSecret suites (51 tests, mocked 'en')"
        status: pass
    human_judgment: true
    rationale: "Tests pin 'en' and assert exact English, so the Russian rendering of the recovery screen and lead-only Results is verified by a person (same convention as the phase's other UAT rows)."
  - id: D3
    description: "Shared date/age/plural/zone helpers localize (formatAge, formatTeamDay, formatTimestamp, plural/ruForm, WEEKDAYS_RU/MONTHS_RU, wallParts)"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: "src/shared/lib/formatAge.test.ts#reads Russian under `ru`, with numeral agreement on the day count"
        status: pass
      - kind: unit
        ref: "src/shared/lib/formatTeamDay.test.ts + formatTimestamp.test.ts + timeZone.test.ts + plural.test.ts ru cases (66 tests)"
        status: pass
      - kind: unit
        ref: "src/entities/Meeting/lib/formatMeetingTime.test.ts#words the line in Russian under ru, times and zone labels verbatim (13-09, tables in 13-16)"
        status: pass
    human_judgment: true
    rationale: "The RU weekday/month strings (Intl ru-RU shapes like 'вт, 3 нояб.') read on real pages need a person's eye; tests pin 'en' except the explicit ru assertions."
  - id: D4
    description: "L10N-03 final sweep: no hardcoded user-facing English left in shared/ui, shared/lib, app/providers"
    requirement: L10N-03
    verification:
      - kind: other
        ref: "grep sweep over shared/ui, shared/lib, app/providers (rounds 1–3) — zero remaining copy strings; reported leftovers below"
        status: pass
      - kind: unit
        ref: "full vitest run: 169 files / 3414 tests green (TzPage's 2 timing flakes pass standalone)"
        status: pass
    human_judgment: true
    rationale: "A sweep is verified by inspection; the phase's standing human-UAT list already covers reading the app in Russian."
---

# Phase 13 Plan 16: Shared error copy, chrome and date/plural helpers Summary

**The last English sources went bilingual: 113 API error codes render through `error.<code>` keys with their codes untouched, the shared chrome (recovery screen, one-time secret, lead-only guards, health page) translates, and formatAge/formatTeamDay/formatTimestamp/plural/timeZone localize — 2307 keys, exact en↔ru parity, zero orphans, full suite green.**

## Performance

- **Duration:** ~53 min
- **Started:** 2026-12-13T13:35:59Z
- **Completed:** 2026-12-13T14:30:00Z
- **Tasks:** 3 planned + 1 final sweep (4 commits)
- **Files modified:** 121 (plan-wide diff incl. the orchestrator's interleaved ledger commit)

## Accomplishments

- **Task 1 — error-copy map (L10N-05).** `ERROR_COPY: Record<string,string>` became `ERROR_KEYS: Record<string, TranslationKey>` mapping every stable code to a flat `error.<code>` key; the human copy moved to `en.ts` (byte-identical) and `ru.ts` (113 codes + `error.generic`). `errorMessage(code, language='en')` resolves through `translate`; `GENERIC_ERROR` stays exported unchanged. `getErrorCode`/`getErrorKeys`/`getErrorExtra` and every code a route returns are untouched — codes remain English identifiers everywhere. All 118 non-test `errorMessage(` call sites across 60 files pass `language` (from `useLanguageContext` or the nearest `language` param); the 13 `=== GENERIC_ERROR` fallback comparisons were replaced with a new `hasErrorCopy(code)` check, which is the only way that branch works in a non-English UI.
- **Task 2 — shared UI chrome.** AppErrorBoundary recovery screen (`common.errorBoundaryTitle/Body`, `common.goToMyWork`, `common.reloadPage`), RequireLead's 403 (`common.leadsOnly`, `users.leadOnlySubTitle`, `common.goToMyWorkLower` — the USERS_SUBTITLE constant is gone), AppRouter's two lead-only route copies (`report.leadOnlySubTitle`, `report.goToMyReport`, `github.leadOnlySubTitle`), HealthPage (`common.apiHealth`, `common.apiUnreachable`), OneTimeSecret's defaults via the existing `users.copyPassword/passwordCopied/copyPasswordFailed` keys. Language mocks added to AppErrorBoundary/RequireLead/OneTimeSecret tests (AppRouter.test already had one). Secrets stay verbatim: the one-time value, `skut_` tokens, temp passwords, sign-in-link URLs, route paths.
- **Task 3 — shared date/age/plural/zone helpers.** `formatAge`, `formatTeamDay`, `formatTimestamp` take a trailing `language='en'` and route prose through `common.*` keys; their `Intl` display locales switch `en-US`/`ru-RU` (the `en-CA` day-comparison trick stays — it's data). `plural.ts` became language-aware with the single `ruForm()` rule (ADR 0009 deviation, see Decisions); four duplicated inline Russian-agreement copies (i18n `counted`, OverWipTag, MyWorkPage, wipWarningLines, Team/words `daysWord`) were reconciled onto it — the genitive-after-«из» `ticketsWord` stays its own rule because it is not the 1/2-4/5+ triplet. `timeZone.ts` (ledger #2) gained `WEEKDAYS_RU`/`MONTHS_RU` + `weekdayName`/`monthName`, `wallParts(..., language)`, and the meetings lib (`formatDayKey`, `formatMeetingDate`, `formatWeekLabel`, `describeRepeat`, `formatMeetingTime`) threads it through its ~20 caller sites. `formatAge` now lives on `counted`, so the English output stays exactly `4 s ago … 3 days ago`.
- **L10N-03 final sweep.** grep sweeps (quoted strings, JSX text, label/placeholder/title props) over `shared/ui`, `shared/lib`, `app/providers` and the router found and localized the last shared-layer copy: MermaidBlock's three failure lines + `Rendering diagram…` + `Diagram` aria-label + `Show source` (new `markdown.*` keys), and Markdown.tsx's external-image `Image: {name}` line. Remaining hits were all verified non-copy (developer throw messages, CSS/class names, `noopener noreferrer`, comments, `en-CA`/`en-US` locale tags, 'RU'/'EN' endonyms) — listed below.
- **Gates.** `npm --prefix ui test`: 169 files / 3414 tests — all pass (`TzPage.test.tsx` threw 2 timing flakes under parallel load, passed 63/63 standalone, both runs; known flake). `npm --prefix ui run lint`: clean. `npx tsc -b`: clean. `npm run build`: clean (chunk-size warning pre-existing).

## Task Commits

1. **Task 1: error-copy map + all callers** — `110a531a` (feat)
2. **Task 2: shared UI chrome + guards** — `9bc4dd74` (feat)
3. **Task 3: date/age/plural/zone helpers + caller sweep** — `bbb6ccaa` (feat)
4. **L10N-03 final sweep (markdown chrome)** — `20224ebc` (feat)

_Note: `c9df5c67 docs(13): attribute e874a7d2 to the lead in the phase ledger` is the orchestrator's .planning-only commit that interleaved into this window; it is counted in the measured `commits: 5` but is not executor work._

## Files Created/Modified

(full list: `git diff --name-only 2c5cfd25..20224ebc`)

- `ui/src/shared/api/getErrorCode.ts` + `.test.ts` — ERROR_KEYS map, `errorMessage(code, language)`, `hasErrorCopy`, en+ru cases
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — +142 keys each: 114 `error.*`, 15 `common.*` (chrome + dates), 2 `users/github/report`-adjacent route copies, 2 `report`/`github` subtitles & action, 7 `markdown.*`, 2 `attachment.*` → **2307 keys, exact parity**
- `ui/src/shared/lib/{formatAge,formatTeamDay,formatTimestamp,plural,TimeZone…}.ts` + their `.test.ts` — language params, ruForm, ru assertions
- `ui/src/shared/lib/timeZone.ts` / `timeZone.test.ts` — WEEKDAYS_RU/MONTHS_RU, weekdayName/monthName, wallParts language (zone names/offsets/abbreviations verbatim)
- `ui/src/shared/ui/Markdown/{AttachmentFile,MermaidBlock,Markdown}.tsx` + `Markdown.test.tsx`, `MermaidBlock.test.tsx` — last shared-layer copy + language mocks
- `ui/src/shared/ui/OneTimeSecret/*`, `ui/src/app/providers/**`, `ui/src/pages/HealthPage/HealthPage.tsx` — chrome translations + test mocks
- `ui/src/entities/Meeting/**` — table localization through formatMeetingTime helpers; `ui/src/features/**`, `ui/src/widgets/**`, `ui/src/pages/**` — `language` threading at call sites (mechanical, listed in each task commit)

## Decisions Made

- **`error.<code>` key naming** (plan-mandated): the map's keys equal the dictionary suffixes, so a re-wording never touches `getErrorCode.ts`.
- **ADR 0009 deviation (reversible):** `shared/lib/plural.ts` was "English only"; it is now language-aware via an optional `{ ru, language }` argument. This supersedes the ADR note for the UI (the phase goal is an English-free UI); reverting means deleting the options parameter and the four call sites' `ru` triplets — no data, no API, one file each. Recorded here per instructions; no ADR files were edited.
- **One rule for Russian agreement:** `ruForm()` in `shared/lib/plural.ts` is now the only mod-10/mod-100 implementation; `i18n.counted` and the former inline copies (OverWipTag, MyWorkPage, wipWarningLines, daysWord) delegate to it (ledger reconciliation, no duplication).
- **`relativeDay` re-implemented by day distance** instead of label equality against `'today'`/`'yesterday'` — once `formatTeamDay` localizes, the old check silently stops matching under `ru`; the sentinels returned are machine-facing and unchanged.
- **Two meetings test expectations updated** (describeRepeat and formatMeetingTime `ru` lines): they pinned the 13-09 rule "weekday/month stay English under ru", which 13-16 explicitly changes ("13-16 localises the tables themselves" was written in the source comment). Zone labels (`MSK`, `EST`), clocks and digits remain verbatim in the new expectations.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `relativeDay` + `activityLine` broke when day labels localized**
- **Found during:** Task 3 (caller sweep)
- **Issue:** both classified "is this today/yesterday" by comparing `formatTeamDay(...)`'s output to the English literals; under `ru` the comparison can never match, so the Russian team views would lose their `сегодня`/`вчера` wording and `Active today` lines.
- **Fix:** `relativeDay` measures the `YYYY-MM-DD` day distance directly (sentinels unchanged); `PersonCard.activityLine` consumes it and only formats the label for the dated branch.
- **Files modified:** `ui/src/entities/Team/lib/stuckReasons.ts`, `ui/src/widgets/TeamView/PersonCard.tsx`
- **Verification:** `stuckReasons.test.ts` (updated ru expectation: `пн, 9 нояб.`), TeamPage/UsersPage suites green.
- **Committed in:** `bbb6ccaa`

**2. [Rule 1 - Bug] `MyWorkPage.ticketWord` double-counted and my first reconciliation made it worse**
- **Found during:** Task 3 (full suite run)
- **Issue:** the `myWork.wipOverLimit` template carries `{count}` AND `{tickets}`; the old RU branch returned `${count} тикет` — Russian users saw "У вас 3 3 тикета в работе" (pre-existing bug). My first pass routed it through `plural()`, which embeds the count and broke the English assertions too.
- **Fix:** the word slot is noun-only again in both languages (`ruForm` for ru, `ticket`/`tickets` for en) — kills the RU double-count without moving English.
- **Files modified:** `ui/src/pages/MyWorkPage/MyWorkPage.tsx`
- **Verification:** MyWorkPage.test 4 previously-failing banner cases pass.
- **Committed in:** `bbb6ccaa`

**3. [Rule 1 - Bug] `formatTimestamp(iso, now, language)` put language in the `timeZone` slot**
- **Found during:** Task 3 (UsersPage suite: `RangeError: Invalid time zone specified: en`)
- **Issue:** the position-agnostic caller codemod appended `language` after the last given argument; two-argument `(iso, now)` call sites landed it in the `timeZone` parameter — a `string` slot that TypeScript silently accepts.
- **Fix:** an arity audit over every `formatTimestamp(` call normalized trailing-`language` calls to the exact 4-argument shape `(iso, now, undefined, language)`; UsersPage was the only offender.
- **Files modified:** `ui/src/pages/UsersPage/UsersPage.tsx`
- **Verification:** UsersPage.test 42/42; audit script reports zero malformed calls; full suite green.
- **Committed in:** `bbb6ccaa`

**4. [Rule 2 - Missing Critical] `hasErrorCopy` for language-safe fallback branching**
- **Found during:** Task 1
- **Issue:** 13 call sites detected "the code has no line of its own" by comparing `errorMessage(...)` to the English `GENERIC_ERROR`; under `ru` that comparison is always false and the context-specific fallback (e.g. `t('ticket.updateFailed')`) would be replaced by the generic line — the fallback branch would simply die.
- **Fix:** exported `hasErrorCopy(code)` from `getErrorCode.ts` (through `shared/api`), converted all 13 sites; `GENERIC_ERROR` kept exported for test compatibility.
- **Files modified:** `getErrorCode.ts`, dependencies.ts, statusChange.ts, DocComments.tsx, RsvpControl.tsx, TicketSidebar.tsx, PhaseEditor.tsx, EditMeetingPrefs.tsx, ConnectTelegram.tsx, ImportRoadmapModal.tsx, ImportTzModal.tsx, PostTeamReportButton.tsx, EditTicketTz.tsx, MeetingFormDrawer.tsx
- **Verification:** `getErrorCode.test.ts` (151 tests incl. the `hasErrorCopy` case); all touched suites green.
- **Committed in:** `110a531a`

**5. [Rule 3 - Blocking] Language-context mocks added to shared suites that render the now-hooked components**
- **Found during:** Task 3 (full suite)
- **Issue:** `docAnchor.test.ts`, `Markdown.test.tsx` and `MermaidBlock.test.tsx` render Markdown/attachments/diagram chrome that now reads `useLanguageContext` — without a provider the hook throws.
- **Fix:** added the standard `vi.mock('@/shared/lib/language', …)` ('en' + `translate('en', …)` + setLanguage) to the three files (Markdown.test already had one).
- **Verification:** shared/ui + shared/lib directories green; full suite green.
- **Committed in:** `110a531a` (AttachmentFile/docAnchor/Markdown), `20224ebc` (Mermaid)

**6. [Plan-scope check] `ErrorBoundary.tsx` and `AuthLayout.tsx` carry no copy → left unmodified**
- The plan lists both files, but reading them shows zero user-facing strings (the boundary is a class holding a `fallback` prop — its copy lives in AppErrorBoundary, which was translated; AuthLayout is a pure layout wrapper). No changes were made to them; the plan's intent (all chrome copy translated) is met through AppErrorBoundary. `AppRouter.test.tsx` likewise needed no edit — its mock and English assertions were already in place and pass.

**Total deviations:** 5 auto-fixed (3 bugs, 1 missing-critical, 1 blocking) + 1 verified no-op.
**Impact on plan:** All fixes were required for correctness of the plan's own change (localization semantics); no new dependencies, no contract change; the API/MCP surface is untouched (codes, routes and OpenAPI unchanged — no contract regeneration needed).

## Ledger disposition

- **#1 (13-06, error-copy map):** closed — Task 1.
- **#2 (13-09, shared weekday/month tables):** closed — Task 3 (`WEEKDAYS_RU`/`MONTHS_RU`, `wallParts`, meetings surfaces).
- **#3 (13-10, `VersionBanner` stored `Restored version {n}` change note):** **untouched, left in the ledger** — pending lead decision, per instructions.
- **#5/#6 (13-15, README/`_docs` items):** out of this phase's scope — untouched.

## Intentionally left untranslated (verified machine-facing)

- API error **codes** everywhere (`getErrorCode`, `error.*` key suffixes) — only copy moves (L10N-05).
- IANA zone names, `TEAM_TZ`, zone abbreviations (`MSK`, `EST`, `UTC+3` offsets) — `zoneLabel`/`teamZoneLabel`/`zoneOffsetLabel` unchanged; `zoneNamePart` keeps `'en-US'` because offsets/abbreviations are data.
- `'en-CA'` in formatTimestamp/formatTeamDay day-comparison internals and the `h23` digit formatting.
- `skut_`/`ulcal_` prefixes, temp passwords and the one-time secret **value**, sign-in-link URLs, route paths, `UL-n` keys, cycle keys (`2026-W46`), status/type/area/priority/enum values, HTTP methods, env key names in copy (e.g. `DB_SCHEMA_REPO`), the word «ТЗ» (`nav.tz`).
- `attachment-<id>` download fallback **file name** (a filename, not prose; the display label moved to `attachment.defaultAlt`).
- Language switcher `RU`/`EN` endonyms (`languageConfig.ts`) and `LANGUAGE_CONFIGS`.
- Developer-thrown context errors ('useLanguageContext must be used within a LanguageProvider', 'mermaid could not be loaded' in `MermaidLoadError`) — console text, never rendered.
- `DocHistory/VersionBanner`'s stored `Restored version {n}` change note — **ledger #3, pending lead decision** (behavior deliberately unchanged).
- README.md and `_docs/*` — ledger #5/#6, outside this phase.

## Orphan-key audit

Script over `en.ts`/`ru.ts` vs all of `ui/src` (source, tests, JSON fixtures): **2307 en keys = 2307 ru keys, 0 duplicates, 0 keys absent from `ru`, 0 keys referenced nowhere.** Every one of the 142 keys added by this plan is referenced (`getErrorCode.ts` map, `FAILURE_KEYS`, or direct `t(`/`translate(` sites) and asserted by at least one test (the 113 error lines by `getErrorCode.test.ts` `it.each`, the rest by their suites' ru cases).

## Issues Encountered

- Caller sweeps could not rely on `tsc` alone: optional trailing params keep old calls compiling, so mechanical threading was verified with a dedicated arity/reference audit script plus the full suite (the `formatTimestamp` timeZone-slot bug was caught this way).
- `TzPage.test.tsx` failed 2 tests twice in full parallel runs and passed 63/63 standalone both times — the known timing flake, not a regression (PhaseEditor.test.tsx did not flake this run).

## User Setup Required

None — no external service configuration required.

## Known Stubs

None introduced — no placeholder, TODO or dead-end values; all new keys resolve in both dictionaries.

## Threat Flags

None — no new surface; copy only. No npm installs (T-13-SC hold). The `untrusted`/machine-facing boundary analysis is unchanged: codes never interpolate, extras still render as React text.

## Next Phase Readiness

- Phase 13's automation gates are fully green; the remaining phase work is the human UAT list in `deferred-items.md` (Russian rendering of shell, work pages, board, ticket, reports, roadmap/ТЗ, meetings, docs — plus now the recovery screen, lead-only Results, RU age/day/plural lines and Mermaid fallback copy).
- Ledger #3 stays open for the lead; nothing else in the shared layer blocks a future phase from being English-free under `en` and Russian-complete under `ru`.

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*

## Self-Check: PASSED

All 18 claimed key files exist; all 4 task commits (`110a531a`, `9bc4dd74`, `bbb6ccaa`, `20224ebc`) are ancestors of HEAD. Key parity/counts re-measured at summary time: 2307 en = 2307 ru, 0 orphans.
