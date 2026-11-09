---
phase: 07-meeting-calendar-and-time-zones
plan: 04
subsystem: ui
tags: [timezones, registration, users-page, antd, modal, fsd, vitest]

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01 PATCH /users/{id} timezone + UserResponse.timezone/timezone_is_default; 07-02 RegisterRequest.timezone and public GET /meta/timezones; 07-03 entities/TimeZone (TimeZoneSelect, TimeZoneNowLine, useTimeZoneOptions), shared/lib/timeZone, invalid_timezone copy"
provides:
  - "RegisterForm: FormValues.timezone, FIELD_OF_CODE.invalid_timezone, the Time zone field (prefill = listed browser zone, else null), timezone in the register body"
  - "features/UserAdminActions/TimeZoneModal: the lead's per-user zone editor; the `timezone` row-menu item (GlobalOutlined) after Email and Telegram"
  - "entities/TimeZone: ZONE_LIST_FAILED (moved from features/EditProfile)"
  - "entities/User: profileZoneOf (moved from features/EditProfile; EditProfile re-exports it)"
affects: [07-05, 07-07, 07-16, 07-20, meeting-form, users-page]

actuals:
  tokens: 10700
  tasks: 2
  commits: 4
plan_head_before: 719e5126e6ab59e2049c8935656015f79b0be4ee
plan_head_after: e1f8db41cfc0fb6ea40524b8b407763fd219f782

tech-stack:
  added: []
  patterns:
    - "A zone field in a Modal lives in an inner component rendered only while the modal is open, so a list of rows neither fetches the zone list nor runs a minute clock per row"
    - "AntD's dialog takes focus as it opens, after a child's autoFocus; afterOpenChange hands focus back to the Select through its ref"
    - "A one-shot prefill runs once when the zone list first arrives (ref guard) and never over a touched or filled field"

key-files:
  created:
    - ui/src/features/UserAdminActions/TimeZoneModal.tsx
    - ui/src/entities/User/lib/profileZone.ts
  modified:
    - ui/src/features/RegisterAccount/RegisterForm.tsx
    - ui/src/features/RegisterAccount/RegisterForm.test.tsx
    - ui/src/pages/RegisterPage/RegisterPage.test.tsx
    - ui/src/app/providers/router/AppRouter.test.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
    - ui/src/entities/TimeZone/index.ts
    - ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts
    - ui/src/entities/User/index.ts
    - ui/src/features/EditProfile/index.ts
    - ui/src/features/EditProfile/ProfileTimeZoneField.tsx
    - ui/src/features/EditProfile/profileZone.ts (deleted; moved to entities/User)

key-decisions:
  - "ZONE_LIST_FAILED moves to entities/TimeZone and profileZoneOf to entities/User: both are needed by a second feature, and features must not import features"
  - "The registration prefill is deviceZone from useTimeZoneOptions (the browser zone only when the server lists it and Intl can format it); it runs once, when the list first arrives"
  - "When the zone list fails on /group12 the field is disabled with the failed-list line and the account is still created with timezone null"
  - "TimeZoneModal's no-change check compares the field with profileZoneOf(user), so a default user saved as empty sends nothing"
  - "The modal focuses the Select in afterOpenChange in addition to autoFocus, because the dialog focuses itself on open"

patterns-established:
  - "Esc on a modal is tested on the modal rendered directly; opened from a Dropdown menu, jsdom never routes Esc to the modal (also true for ContactDetailsModal), so such a check would be vacuous"

requirements-completed: [PROF-TZ-01]

coverage:
  - id: D1
    description: "/group12 Time zone field after Telegram (large, allowClear): prefilled with a listed browser zone (Asia/Yekaterinburg) and sent; a browser zone the server lacks (Mars/Olympus) leaves it empty with 'Team default: Europe/Moscow (UTC+3)' and sends null; clearing sends null; the list failing disables it with its line and still registers"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#tracer: a browser on Asia/Yekaterinburg prefills the field, and Create account sends it"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#a browser zone the server does not list leaves the field on the team default and sends null"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#clearing the prefilled zone sends null (the team default)"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#the field sits after Telegram and before Create account, large, with a clear button"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#when the zone list fails the field is disabled with its line, and the account is still created"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/RegisterPage/RegisterPage.test.tsx#a teammate fills the form, waits for the GitHub check and lands on / signed in"
        status: pass
    human_judgment: false
  - id: D2
    description: "Registration copy: the extra names the team zone from the server (a team on Yekaterinburg says 'Yekaterinburg time') plus the now-there line; invalid_timezone lands under the field through FIELD_OF_CODE, not in the form Alert"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#says what the zone is for, names the team zone from the server, and the time there now"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/RegisterAccount/RegisterForm.test.tsx#a 422 invalid_timezone shows its line under the field, not in the form-level Alert"
        status: pass
    human_judgment: false
  - id: D3
    description: "Users page: Time zone after Email and Telegram for every active user (own row included), absent when deactivated; the modal 'Time zone for {name}' with the Select focused on the saved zone or the default placeholder, the extra and now line; PATCH {timezone} only on a change, null on clear, toast; no change and Close without saving send nothing; invalid_timezone under the field; 403 toast; ref guard; Esc and mask locked in flight"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/UserAdminActions/UserAdminActions.test.tsx#Time zone modal (D-03, U42, Interaction Contract 10)"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/UserAdminActions/UserAdminActions.test.tsx#an active teammate gets GitHub handle, Email and Telegram, Time zone, Copy sign-in link, Reset password, Make lead and Deactivate"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/UserAdminActions/UserAdminActions.test.tsx#your own row offers GitHub handle, Email and Telegram, Time zone and Make member (U15, U24, U42: the lead too)"
        status: pass
    human_judgment: false
  - id: D4
    description: "320px on /group12 and the Users page Time zone modal (no side scroll, the option labels and extra wrap), and real-browser focus and Esc behaviour of the modal"
    verification: []
    human_judgment: true
    rationale: "jsdom does no layout and does not route Esc to a menu-opened AntD modal; the plan names 320px a verifier/UAT backstop (07-20 UAT list)"

duration: 19min
completed: 2026-11-09
status: complete
---

# Phase 7 Plan 04: Registration time zone field and the Users page Time zone modal Summary

**A newcomer on `/group12` now registers already set to their own zone: the form prefills the browser's zone when the server lists it, and otherwise uses the team default (null). The lead gets a **Time zone** item in each active user's row menu on the Users page. It opens its own modal, which sends `PATCH /users/{id} {timezone}` only when the value changed.**

## Performance

- **Duration:** about 19 min
- **Started:** 2026-11-09T20:56Z
- **Completed:** 2026-11-09T21:16Z
- **Tasks:** 2 (1 tracer, 1 TDD)
- **Files:** 13 (2 created, 11 modified, 1 of them deleted by the move)

## Accomplishments

- **Registration (`features/RegisterAccount/RegisterForm`), D-03, U44:**
  - `FormValues.timezone` (a name or null) and `FIELD_OF_CODE.invalid_timezone = 'timezone'`.
  - The **Time zone** field sits after **Telegram** and before **Create account**. It is a `TimeZoneSelect` with `size="large"` and `allowClear`.
  - Placeholder: "Team default: {team_timezone} ({offset})".
  - Extra: "Meeting times and reminders use this zone. Team deadlines stay on {teamZoneLabel(team_timezone)} time.", then the now-there line from `useMinuteClock`.
  - **Prefill:** `useTimeZoneOptions().deviceZone`, which is the browser zone only when the server lists it and `Intl` can format it. It is set once, when the list first arrives, and never over a touched or filled field. Nothing is guessed from the browser language.
  - **List failed:** the field is disabled with the shared failed-list line, and registration still goes through with `timezone: null`.
  - The request body now has seven fields, including `timezone: values.timezone ?? null`.
- **Users page (`features/UserAdminActions`), D-03, U42, Interaction Contract 10:**
  - A `timezone` menu item (`GlobalOutlined`, "Time zone") right after **Email and Telegram**. It appears for every active user, the lead's own row included, and is absent on deactivated rows.
  - `TimeZoneModal` follows the `ContactDetailsModal` pattern:
    - title "Time zone for {name}", `destroyOnHidden`, `preserve={false}`
    - a `TimeZoneSelect` with `autoFocus` and `allowClear` (focus handed back in `afterOpenChange`), showing the saved zone, or empty with the team default placeholder
    - the extra "{name}'s meeting times and reminders use this zone. Team deadlines stay on {teamZoneLabel} time." plus the now-there line
    - footer **Close without saving** · **Save time zone** (primary, `loading`)
    - the toast "Time zone saved for {name}."
    - an unchanged value closes with no request and no toast
    - `invalid_timezone` shows under the field; any other error is an `errorMessage` toast
    - a ref guard blocks double submits; Esc, the mask and the close button are locked while the request is in flight
  - The field is an inner component that mounts only while the modal is open, so the Users page adds no zone list request and no minute clock per row.
- **Moves (FSD):** `ZONE_LIST_FAILED` moved to `entities/TimeZone`, and `profileZoneOf` to `entities/User`. `features/EditProfile` re-exports `profileZoneOf`, so SettingsPage did not change.

## Task Commits

1. **Task 1 (tracer): a newcomer registers in their own zone:** `4b16d26c` (feat)
2. **Task 2 (TDD):**
   - RED: `856d48c9` (test)
   - A regression fix from Task 1 found by the full run: `46cd6ea5` (test, the AppRouter request list)
   - GREEN: `e1f8db41` (feat)
   - REFACTOR: none needed

## TDD Gate Compliance

- **Task 1 (tracer).** `<verify>` passed on the committed tree: RegisterAccount + RegisterPage vitest 38/38, lint and build clean. Auto mode is off and `human_verify_mode` is end-of-phase with an automated-only verify, so there was no checkpoint. The tracer was verified and expansion continued.
  - Mutation check: each file was copied to the scratchpad first and copied back afterwards. All 3 mutants were killed:
    - dropping `timezone` from the body: 4 failures
    - no prefill: 4 failures
    - no `FIELD_OF_CODE.invalid_timezone`: 1 failure
- **Task 2: genuine RED.**
  - 14 tests failed: the two menu-order tests and every modal test except "is absent on a deactivated row".
  - The JUnit record `api/.pytest_cache/red/07-04-t2.json` (report `07-04-t2.xml`; gitignored, kept locally) targets "picking Asia/Kolkata and saving sends exactly {timezone}, toasts and closes". `gsd-tools check tdd-red-evidence` returned `RED_EVIDENCE_OK` / `target_test_failed`.
  - **Semantic assessment:** the target ran and failed on its planned assertion, `expected [ 'GitHub handle', …(5) ] to include 'Time zone'`. The intended cause is that the menu item did not exist. There were no import, fixture or syntax faults: the tests reach the modal through the row menu, so no missing module was imported.
- **GREEN** (`e1f8db41`): UserAdminActions + UsersPage 128/128; full vitest 2670/2670.
  - Two test changes went in with GREEN:
    - The Esc checks now render the modal directly. A menu-opened Esc check could never pass, because jsdom never routes Esc to a modal opened from a Dropdown. This is equally true of `ContactDetailsModal`, which I checked. The "Esc does not close in flight" test was vacuous in that form.
    - A team-on-Yekaterinburg test was added after a mutation check.
- **Mutation check of GREEN:** 10 mutants, all killed. Each file was copied to the scratchpad and copied back.
  - Killed: no no-change shortcut; Esc always on; no ref guard; `invalid_timezone` as a toast; no focus hand-back; clear sends `undefined`; no success toast; close button always on.
  - A literal "Moscow" in the extra first **survived**, because the fixture's team zone is Moscow. The Yekaterinburg test kills it.

## Decisions Made

See `key-decisions` in the frontmatter. In short:

- The two helpers moved down a layer.
- The prefill is the hook's `deviceZone`, set once.
- A failed list still lets the newcomer register.
- The no-change check uses `profileZoneOf`.
- Focus is handed back after the dialog's own focus.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Shared helpers moved to entities so a second feature can use them**
- **Found during:** Task 1 (`ZONE_LIST_FAILED`) and Task 2 (`profileZoneOf`)
- **Issue:** both lived in `features/EditProfile`, and features must not import features (FSD hard invariant).
- **Fix:**
  - `ZONE_LIST_FAILED` moved to `entities/TimeZone/lib/useTimeZoneOptions.ts` and is exported from the barrel. `ProfileTimeZoneField` imports it from there.
  - `profileZoneOf` moved to `entities/User/lib/profileZone.ts` and is exported from the barrel. `features/EditProfile/profileZone.ts` was deleted, and the EditProfile barrel re-exports `profileZoneOf` from `@/entities/User`.
- **Files modified:**
  - `ui/src/entities/TimeZone/{index.ts,lib/useTimeZoneOptions.ts}`
  - `ui/src/entities/User/{index.ts,lib/profileZone.ts}`
  - `ui/src/features/EditProfile/{index.ts,ProfileTimeZoneField.tsx,profileZone.ts}`
- **Commits:** 4b16d26c, e1f8db41

**2. [Rule 1 - Bug] Two existing tests pinned the old registration traffic**
- **Found during:** Task 1 (`RegisterPage.test.tsx`, its own verify) and Task 2's full run (`AppRouter.test.tsx`)
- **Issue:**
  - The RegisterPage test pinned the six-field body; the body now has seven fields.
  - The `/group12` route test pinned the request list as `['/auth/options']`. The form now also loads the public `GET /meta/timezones`.
- **Fix:**
  - The RegisterPage body now includes `timezone: null`, because that test does not serve the list.
  - The AppRouter list is now `['/auth/options', '/meta/timezones']`, with no session request, as before.
- **Files modified:** `ui/src/pages/RegisterPage/RegisterPage.test.tsx`, `ui/src/app/providers/router/AppRouter.test.tsx`
- **Commits:** 4b16d26c, 46cd6ea5

**3. [Rule 2 - Missing critical] The modal focuses the Select after the dialog's own focus**
- **Found during:** Task 2 GREEN
- **Issue:** AntD's dialog focuses itself on open, which overrides the Select's `autoFocus` (U42 requires the Select to be focused).
- **Fix:** an `afterOpenChange` handler that focuses the Select through its ref.
- **Files modified:** `ui/src/features/UserAdminActions/TimeZoneModal.tsx`
- **Commit:** e1f8db41

### Notes

- **Commit hygiene:** the staged `git mv` of `profileZone.ts` rode along into the first version of the AppRouter test commit. I amended that local, unpushed commit to drop the rename, so `46cd6ea5` builds on its own. The move landed whole in `e1f8db41`. No reset, rebase or stash was used.
- **Files beyond the plan's list:** 8 extra files: the two moves, their barrels and `ProfileTimeZoneField`, plus the two test fixes above.

---

**Total deviations:** 3 auto-fixed (1 Rule 3, 1 Rule 1, 1 Rule 2). **Impact:** no scope change; FSD direction kept.

## Issues Encountered

None.

## Verification

- **Full UI vitest:** 137 files, **2670 passed**, up from 2649 after 07-03.
- **Task verifies:**
  - Task 1: RegisterAccount + RegisterPage, 38/38.
  - Task 2: UserAdminActions + UsersPage, 128/128, then the full suite.
- **Lint:** `npm --prefix ui run lint` is clean after each task.
- **Build:** `npm --prefix ui run build` is clean (no `error TS`).
- **Acceptance greps (all PASS):**
  - `invalid_timezone: 'timezone'` (RegisterForm.tsx l.68)
  - `TimeZoneSelect` in RegisterForm.tsx
  - `label: 'Time zone'` (UserAdminActions.tsx l.239)
  - "Time zone for" (TimeZoneModal.tsx l.107)
  - `grep -c "Time zone"` in UserAdminActions.test.tsx prints 25 (at least 5 were required)
  - "Save time zone" and `@/entities/TimeZone` in TimeZoneModal.tsx
- **Prohibitions:**
  - `ContactDetailsModal.tsx` has no zone field.
  - `ui/package.json` and `ui/package-lock.json` are unchanged (T-07-SC).
  - No feature imports another feature.
- **api:** untouched by this plan, so the api suite was not re-run (07-02 ended at 4728 passed).

## Hand-offs for Later Plans

- **`profileZoneOf`** is now in `@/entities/User`; `@/features/EditProfile` still re-exports it. **`ZONE_LIST_FAILED`** is in `@/entities/TimeZone`. Any new zone field should take both from there.
- **Zone field in a Modal or Drawer** (meeting form, 07-05+): put the field in an inner component, so the zone list and the minute clock start only while it is open. Focus the Select in `afterOpenChange` (AntD's dialog takes focus on open), or in the Drawer equivalent.
- **Tests:**
  - The `mockBrowser` / `ZONE_FIXTURE` / `vi.mock('@/shared/api', … useListTimezonesQuery)` block is copied into RegisterForm.test.tsx and UserAdminActions.test.tsx.
  - Check Esc on a modal rendered directly, never on one opened from a Dropdown menu.
- **07-20 UAT:** 320px on `/group12` and in the Users page Time zone modal, and focus and Esc in a real browser.

## Known Stubs

None.

## Threat Flags

None.
- T-07-09: the menu item renders only inside the lead's `UserAdminActions`, and the server's `update_profile` remains the lead check.
- T-07-10: only the browser's own zone is sent, and only on submit.
- T-07-SC: no package was added.

## Next Phase Readiness

PROF-TZ-01 is now covered at registration, in Settings (07-03) and by the lead. The picker and its patterns are ready for the meeting surfaces.

## Self-Check: PASSED

- Created files exist: `ui/src/features/UserAdminActions/TimeZoneModal.tsx`, `ui/src/entities/User/lib/profileZone.ts`.
- All 4 task commits are ancestors of HEAD: 4b16d26c, 856d48c9, 46cd6ea5, e1f8db41.
