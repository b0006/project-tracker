---
phase: 13-ui-localization-ru-en
plan: 02
subsystem: ui
tags: [i18n, localization, react, antd, settings, wip, timezone, telegram]
commits: 4
plan_head_before: 6befe32f8e14321680ba37b1552dcfe510e1eff8
plan_head_after: 182c1034f83a505a21a510a5b40462acbe2a8b97

# Dependency graph
requires:
  - phase: 13-ui-localization-ru-en
    provides: the i18n foundation and the component/pure-helper translation patterns (useLanguageContext().t, translate(language, key, params), flat en.ts/ru.ts dictionaries)
provides:
  - A Russian-by-default Settings page (profile, password, meetings prefs, Telegram, team chat, calendar feed, WIP limits, API tokens) localized via settings.*/profile.*/password.*/telegram.*/teamChat.*/calendar.*/apiToken.* keys
  - Language-aware WIP entities (wipLimitsSentence, wipWarningLines, tags/alerts/history popover) and the time-zone select/now-line
affects:
  - 13-15 (getErrorCode localization) — field-level server errors stay routed through shared/api/getErrorCode for now
  - any future Settings/team/registration surface that adds copy

# Actuals (#2632)
actuals:
  tokens: 44791
  tasks: 3
  commits: 4

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Component pattern: components call const { t } = useLanguageContext() and render t('key', params)"
    - "Pure-helper pattern: string helpers take language: Language = 'en' and route prose through translate(language, key, params)"
    - "English source of truth: en.ts defines TranslationKey; ru.ts is Record<keyof typeof en, string> (missing key = type error)"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/features/EditProfile/ProfileContactFields.tsx
    - ui/src/features/EditProfile/ProfileTimeZoneField.tsx
    - ui/src/features/ChangePassword/ChangePasswordForm.tsx
    - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
    - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
    - ui/src/features/ConnectTelegram/commandHint.ts
    - ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx
    - ui/src/features/ConnectTeamChat/TeamChatLine.tsx
    - ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx
    - ui/src/features/EditWipLimits/WipLimitsControl.tsx
    - ui/src/features/ApiTokens/IssueModal.tsx
    - ui/src/entities/Wip/lib/wipLimitsSentence.ts
    - ui/src/entities/Wip/lib/wipWarningLines.ts
    - ui/src/entities/Wip/ui/LimitOverrideTag.tsx
    - ui/src/entities/Wip/ui/OverWipTag.tsx
    - ui/src/entities/Wip/ui/ReviewQueueAlert.tsx
    - ui/src/entities/Wip/ui/WipHistoryPopover.tsx
    - ui/src/entities/TimeZone/ui/TimeZoneSelect.tsx

key-decisions:
  - "Field-level server error copy stays routed through shared/api/getErrorCode (localized in plan 15); no second inline copy."
  - "The bot command hint (/cmd@bot) keeps the bot name and command literals verbatim; only the surrounding copy is translated (commandHint takes a language param)."
  - "webcal/ulcal_ feed URLs and IANA zone names stay verbatim; only surrounding copy is translated."
  - "Russian pluralization for тикет is handled inline in wipWarningLines and OverWipTag (mirrors the ticketWord helper from MyWorkPage); English stays always-plural to avoid wording drift."

patterns-established:
  - "The language-context mock (language 'en') is added to every test that renders a component using useLanguageContext(), including out-of-scope tests that render the now-localized shared entities."

requirements-completed: [L10N-02, L10N-03, L10N-04]

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "The Settings page shell, profile, password, meetings prefs, Telegram, team chat, calendar feed, WIP limits and API token cards read English under `en`."
    requirement: L10N-02
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx, ui/src/features/EditProfile/ProfileContactFields.test.tsx, ui/src/features/ChangePassword/ChangePasswordForm.test.tsx"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx, ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx, ui/src/features/SubscribeCalendar/SubscribeCalendar.test.tsx, ui/src/features/EditWipLimits/EditWipLimits.test.tsx, ui/src/features/ApiTokens/IssueModal.test.tsx"
        status: pass
    human_judgment: false
  - id: D2
    description: "WIP sentences, tags, alerts and the time-zone select are language-aware with no English wording drift."
    requirement: L10N-03
    verification:
      - kind: automated_ui
        ref: "ui/src/entities/Wip/Wip.test.tsx, ui/src/entities/TimeZone/ui/TimeZoneSelect.test.tsx"
        status: pass
    human_judgment: false
  - id: D3
    description: "The Settings page and its cards render Russian under `ru` (default)."
    requirement: L10N-04
    verification: []
    human_judgment: true
    rationale: "No automated test asserts the Russian rendering (the test mock pins language to 'en' and asserts exact English); Russian copy must be verified visually by a person."

# Metrics
duration: 50min
completed: 2026-12-13
status: complete
---

# Phase 13 Plan 02: Settings page localization Summary

**Settings page and its integration features localized to Russian/English through the i18n component and pure-helper patterns, with the WIP and time-zone entities made language-aware.**

## Performance

- **Duration:** ~50 min
- **Started:** 2026-12-13T02:55:00+07:00
- **Completed:** 2026-12-13T03:45:41+07:00
- **Tasks:** 3
- **Files modified:** 42

## Accomplishments
- Translated the Settings page end to end (profile, password, meetings prefs, Telegram, team chat, calendar feed, WIP limits, API tokens) via `useLanguageContext().t`, with exact-English keys so the `en` dictionary is the source of truth and no English wording drifted.
- Added the `settings.*`, `profile.*`, `password.*`, `timeZone.*`, `meetings.*`, `telegram.*`, `teamChat.*`, `calendar.*`, `apiToken.*` and `wip.*` key groups to both `en.ts` and `ru.ts` (`ru` typed to cover every key).
- Made `wipLimitsSentence`, `wipWarningLines` and `commandHint` language-aware pure helpers (a `language: Language = 'en'` param) and localized the WIP tags/alerts/history popover and the time-zone select/now-line.
- Added the language-context mock (`language: 'en'`) to every test that renders a component using `useLanguageContext()`, including out-of-scope tests that render the shared entities.
- `npx tsc -b` and `npm --prefix ui run lint` both pass.

## Task Commits

Each task was committed atomically:

1. **Task 1: Translate Settings page + profile + change password** - `19d40d3a` (feat)
2. **Task 2: Translate the Settings integration features** - `e48c3cc0` (feat)
3. **Task 3: Translate the WIP and time-zone entities** - `d14ee7be` (feat)
4. **Additional language-context mocks for tests rendering localized shared components** - `182c1034` (test)

## Files Created/Modified
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` - all new key groups for Settings, profile, password, time zone, meetings, Telegram, team chat, calendar, API tokens and WIP
- `ui/src/pages/SettingsPage/SettingsPage.tsx` - the page shell and all cards localized
- `ui/src/features/EditProfile/ProfileContactFields.tsx`, `ProfileTimeZoneField.tsx` - profile sub-forms localized
- `ui/src/features/ChangePassword/ChangePasswordForm.tsx` - both change-password modes localized
- `ui/src/features/EditMeetingPrefs/`, `ConnectTelegram/` (+ `commandHint.ts`), `ConnectTeamChat/`, `SubscribeCalendar/`, `EditWipLimits/`, `ApiTokens/IssueModal.tsx` - Settings integration features localized
- `ui/src/entities/Wip/lib/wipLimitsSentence.ts`, `lib/wipWarningLines.ts`, `ui/LimitOverrideTag.tsx`, `ui/OverWipTag.tsx`, `ui/ReviewQueueAlert.tsx`, `ui/WipHistoryPopover.tsx` - WIP entity language-aware
- `ui/src/entities/TimeZone/ui/TimeZoneSelect.tsx` - `TimeZoneSelect` no-match line and `TimeZoneNowLine` localized
- Test files across `pages/`, `features/`, `widgets/`, `entities/` and `app/providers/router/` - language-context mocks added

## Decisions Made
- Field-level server error copy stays routed through `shared/api/getErrorCode` (localized in plan 15); no second inline copy.
- The `/cmd@bot` Telegram hint keeps the bot name and command literals verbatim; only the surrounding copy is translated.
- `webcal`/`ulcal_` feed URLs and IANA zone names stay verbatim; only surrounding copy is translated.
- Russian pluralization for "тикет" is handled inline in `wipWarningLines` and `OverWipTag`; English stays always-plural to avoid wording drift.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added the language-context mock to out-of-scope tests rendering the now-localized shared entities/components.**
- **Found during:** Full-suite run after Task 3.
- **Issue:** Localizing the shared `TimeZoneSelect`/`TimeZoneNowLine`, `ChangePasswordForm`, `ReviewQueueAlert`, `OverWipTag`, `LimitOverrideTag` and `WipHistoryPopover` components made every test that renders them (directly or transitively via a page/widget) throw `useLanguageContext must be used within a LanguageProvider`, since those tests render the real components without a provider.
- **Fix:** Added the standard `vi.mock('@/shared/lib/language', …)` (language `'en'`) to the affected out-of-scope test files: `ChangePasswordPage.test.tsx`, `ChangePasswordForm.store.test.tsx`, `TeamPage.test.tsx`, `TeamView.test.tsx`, `RegisterForm.test.tsx`, `UserAdminActions.test.tsx`, `EditMeeting.test.tsx`, `MeetingsPage.test.tsx`, `RegisterPage.test.tsx`, `AppRouter.test.tsx`, `AuthGuard.test.tsx`.
- **Files modified:** the 11 test files listed above.
- **Verification:** All listed test files pass; `npx tsc -b` and lint pass.
- **Committed in:** `19d40d3a`, `d14ee7be`, `182c1034` (spread across the task commits + one follow-up test commit).

**2. [Rule 3 - Blocking] Plan's Task 3 verify command referenced a wrong test path.**
- **Found during:** Task 3 verify.
- **Issue:** The plan listed `src/entities/TimeZone/TimeZoneSelect.test.tsx`; the real file lives at `src/entities/TimeZone/ui/TimeZoneSelect.test.tsx`.
- **Fix:** Ran the test with the correct path (passes, 36 tests).
- **Files modified:** none (documentation-only correction).
- **Committed in:** n/a.

**3. [Rule 2 - Missing Critical] Added the `apiToken.*` key group the plan's artifacts named.**
- **Found during:** Task 2.
- **Issue:** The plan's `must_haves.artifacts` listed `apiToken.*`, but the initial dictionary additions omitted it; `IssueModal.tsx` referenced those keys.
- **Fix:** Added the `apiToken.*` keys to both `en.ts` and `ru.ts`.
- **Files modified:** `ui/src/shared/lib/i18n/en.ts`, `ui/src/shared/lib/i18n/ru.ts`.
- **Committed in:** `e48c3cc0`.

---

**Total deviations:** 3 auto-fixed (2 blocking, 1 missing-critical)
**Impact on plan:** All are necessary consequences of localizing shared components or completing the declared key groups. No scope creep beyond adding the language mock to tests that render the now-localized shared components.

## Issues Encountered
- The full UI test suite has a handful of pre-existing flaky failures (timing/async tests in `PhaseEditor.test.tsx`, `ManageOccurrence.test.tsx`, `TzPage.test.tsx`, and `RegisterForm.test.tsx` client-rule tests). They are unrelated to localization (they do not render the localized components, or they pass in isolation and their failure set varies run to run).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- The Settings page, its integration features, and the WIP/time-zone entities are fully localized and typed-checked, with the `en` dictionary as the source of truth.
- Plan 13-15 can localize `getErrorCode` field-level server errors, which remain routed through that helper (unchanged here).

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
