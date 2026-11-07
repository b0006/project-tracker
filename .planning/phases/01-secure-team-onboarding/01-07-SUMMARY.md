---
phase: 01-secure-team-onboarding
plan: 07
subsystem: ui
tags: [react, antd, rtk-query, auth, forced-password-change, logout-reason, error-map, acct-02, sec-01, sec-02, sec-06]
status: complete

requires:
  - phase: 01-03
    provides: "POST /auth/change-password (400 invalid_current_password, fresh LoginResponse), the 403 password_change_required gate, {detail, code} error bodies"
  - phase: 01-04
    provides: "session_revoked / account_deactivated 401 codes from check_session, also on /auth/refresh"
  - phase: 01-05
    provides: "generated trackerApi hooks re-exported from @/entities/User; User = UserResponse with role and must_change_password; the interim Settings password form"
provides:
  - "shared/api getErrorCode(error), errorMessage(code), GENERIC_ERROR: the single code → UI-SPEC copy map; 429 → rate_limited, network → network_error, schema 422 on username/new_password → username_invalid/password_too_short"
  - "base query: 403 password_change_required → auth/passwordChangeRequired; 403 forbidden → invalidateTags(['auth']); /auth/* still exempt from refresh-and-logout"
  - "refreshAccessToken() → { token, reason }; auth/sessionExpired carries payload.reason (session_revoked | account_deactivated | expired)"
  - "auth slice: passwordChangeRequired reducer, logoutReason field, sessionExpired action creator, /auth/me fulfilled keeps state.user current while signed in"
  - "selectors: isLeadUser, selectIsLead (only role comparison in the UI), selectLogoutReason"
  - "route /change-password (RoutePaths.changePassword, getRouteChangePassword) inside AuthGuard, outside AppShell; AuthGuard holds must_change_password users there and returns them to `from`"
  - "features/ChangePassword ChangePasswordForm (mode forced | settings)"
  - "pages/ChangePasswordPage (Set your password, Log out link)"
  - "entities/User RoleTag (purple lead / neutral member)"
  - "LoginPage logout-reason banners; LoginForm mapped errors and trimmed username"
  - "SettingsPage: role row, D-19 username rule on change only, ChangePasswordForm settings mode"
affects: [01-08, 01-09, ui, users-page, header, sidebar]

actuals:
  tokens: 14400    # chars/4 over the added/removed diff lines (57,650 chars)
  tasks: 3
  commits: 4       # git rev-list --count plan_head_before..plan_head_after (3 task commits + 1 test commit)
plan_head_before: 43d057dea8dda68245405cc914dcde74856df26a
plan_head_after: 6fd13ffd06f6d2b15bec16ec3be3606305960455

tech-stack:
  added: []
  patterns:
    - "Error copy comes only from errorMessage(getErrorCode(e)); components never read error.data.detail"
    - "shared/api dispatches plain-string auth actions ('auth/passwordChangeRequired', 'auth/sessionExpired'); entities/User owns the reducers. sessionExpired is a createAction with the same type so the slice is typed"
    - "Forced-route redirects in AuthGuard and the page's own success navigation compute the same target (state.from or dashboard), so the two never race to different places"

key-files:
  created:
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/api/rtkApi.test.ts
    - ui/src/features/ChangePassword/ChangePasswordForm.tsx
    - ui/src/features/ChangePassword/ChangePasswordForm.test.tsx
    - ui/src/features/ChangePassword/index.ts
    - ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
    - ui/src/pages/ChangePasswordPage/index.ts
    - ui/src/entities/User/ui/RoleTag/RoleTag.tsx
    - ui/src/entities/User/ui/RoleTag/index.ts
    - ui/src/pages/LoginPage/LoginPage.test.tsx
    - ui/src/pages/SettingsPage/SettingsPage.test.tsx
    - ui/src/app/providers/router/AuthGuard.test.tsx
  modified:
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/api/tokenManager.ts
    - ui/src/shared/api/index.ts
    - ui/src/shared/const/router.ts
    - ui/src/entities/User/model/authSlice.ts
    - ui/src/entities/User/model/selectors.ts
    - ui/src/entities/User/index.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/app/providers/router/AuthGuard.tsx
    - ui/src/pages/LoginPage/LoginPage.tsx
    - ui/src/features/AuthByCredentials/LoginForm.tsx
    - ui/src/pages/SettingsPage/SettingsPage.tsx

key-decisions:
  - "On a forbidden 403 the base query invalidates 'auth', and the auth slice now takes the user from any fulfilled /auth/me while signed in. Without that matcher the refetch would only update the RTK cache, so the plan's 'a demoted user's nav corrects itself' would not happen"
  - "When the flag is false on /change-password, AuthGuard goes to state.from or the dashboard (the plan said the dashboard). That is the page's own success target, so the guard's redirect and the page's navigate cannot race to different places"
  - "getErrorCode also returns client codes (rate_limited for 429, network_error for FETCH_ERROR/TIMEOUT_ERROR) and folds a schema 422 on username/new_password into username_invalid/password_too_short, so every caller gets copy from one map with no status checks"
  - "errorMessage(code) always returns a string (the generic copy for unknown codes) and uses Object.hasOwn, so a code like 'constructor' cannot pull a prototype member"
  - "LogoutReason and RefreshResult types live in shared/api/tokenManager.ts, next to the shared refresh promise, and are re-exported by @/shared/api and @/entities/User"
  - "The new-password rules use validateFirst, so exactly one message shows, in D-13 order (required, length, username, current/temporary)"

patterns-established:
  - "New error copy goes into ERROR_COPY in shared/api/getErrorCode.ts. Field-level codes are mapped to fields by the form; everything else is message.error(errorMessage(code))"
  - "Role checks use isLeadUser(user) or selectIsLead; nothing else compares role strings"

requirements-completed: [ACCT-02, SEC-01, SEC-02, SEC-06]   # ACCT-02/SEC-01/SEC-02 marked complete now; SEC-06 is shared with 01-08 and stays pending until 01-08 finishes

coverage:
  - id: D1
    description: "A user with must_change_password is held on /change-password (outside AppShell, inside AuthGuard), and after Set password continues on the page they asked for with the fresh token. A mid-session 403 password_change_required re-routes there. A user without the flag who opens /change-password goes on to the dashboard"
    requirement: ACCT-02
    verification:
      - kind: integration
        ref: "ui/src/app/providers/router/AuthGuard.test.tsx (3 tests)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/api/rtkApi.test.ts#a 403 password_change_required dispatches auth/passwordChangeRequired"
        status: pass
    human_judgment: false
  - id: D2
    description: "ChangePasswordForm applies the D-13 client rules in order with the UI-SPEC copy, maps 400 codes to field errors (password_reused copy per mode), never logs out on a 400, and on success stores the fresh token and user"
    requirement: SEC-01
    verification:
      - kind: unit
        ref: "ui/src/features/ChangePassword/ChangePasswordForm.test.tsx (8 tests)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/api/rtkApi.test.ts#a 400 from /auth/change-password neither refreshes nor ends the session"
        status: pass
    human_judgment: false
  - id: D3
    description: "getErrorCode/errorMessage map every UI-SPEC code to its copy, unknown codes to 'Something went wrong. Try again.', and never pass raw detail through"
    requirement: SEC-01
    verification:
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts (18 tests)"
        status: pass
    human_judgment: false
  - id: D4
    description: "A failed refresh after a 401 ends the session with reason session_revoked / account_deactivated / expired, and Login shows the matching Alert; a manual logout shows none; login 429, invalid_credentials use the mapped copy"
    requirement: SEC-02
    verification:
      - kind: unit
        ref: "ui/src/shared/api/rtkApi.test.ts#a failed refresh with code %s ends the session with reason %s (+ never-answers case)"
        status: pass
      - kind: integration
        ref: "ui/src/pages/LoginPage/LoginPage.test.tsx (8 tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Settings: role shown as a read-only RoleTag; a changed username is checked against ^[A-Za-z0-9._-]{2,32}$ on the trimmed value, an unchanged legacy username is not; username_taken shows under the field; the change-password card uses ChangePasswordForm settings mode with its own loading state and the UI-SPEC toast"
    requirement: SEC-06
    verification:
      - kind: integration
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx (7 tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "When a lead resets or deactivates a user who is mid-session, that user's next request leads to Login with the matching banner within one request"
    requirement: SEC-02
    verification: []
    human_judgment: true
    rationale: "UI-SPEC backstop: needs two real browser sessions against a running API. The unit tests cover the base-query and slice path, not the live round trip"
  - id: D7
    description: "Visual fit of the forced page, Login banners (including 320px wrapping, the flagged assumption) and the Settings cards in light and dark themes"
    verification: []
    human_judgment: true
    rationale: "Layout and theme rendering are not asserted by jsdom tests; the UI was not run in a browser in this plan"

duration: 8min
completed: 2026-11-07
---

# Phase 1 Plan 07: Forced Password Change, Logout Reasons and Settings Password/Role Summary

**A teammate who logs in with a temporary password is held on a Login-style "Set your password" page and then continues on the same session with the fresh token. Login now explains why a session ended (revoked, deactivated, expired). Settings changes your own password only with the current one and shows your role. All error copy comes from one `getErrorCode()`/`errorMessage()` map.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-11-07T03:27:27Z
- **Completed:** 2026-11-07T03:35:45Z
- **Tasks:** 3 (plus 1 test-only commit)
- **Files modified:** 25 (13 created, 12 modified)

## Accomplishments

- Tracer: the forced first-login path. `must_change_password` → AuthGuard redirect → `ChangePasswordPage` → `POST /auth/change-password` → `setAccessToken` + `setUser` → back to the original page. A route-level test covers it.
- The base query reacts to 403 codes: `password_change_required` flips the slice flag, and `forbidden` re-reads `/auth/me`. The `/auth/*` exemption still keeps change-password off the logout path, and a unit test confirms it.
- `logoutReason` travels in the slice, never in the URL. Login renders the info/warning/info Alerts with `Alert title`, on `token.colorBgLayout`, so dark mode works.
- `LoginForm` trims the username and turns off autocapitalize, autocorrect and spellcheck. Its errors are mapped (invalid credentials, 429, network, deactivated warning).
- Settings has the role row (`RoleTag`), the D-19 username rule (only on a changed value), username errors under the field, and the shared `ChangePasswordForm`. The 12px gaps are now 8px, and `Space direction` is now `orientation`.
- UI tests went from 17 to 68 (5 new test files plus the guard test). Lint shows 0 errors, and the build is clean.

## Task Commits

1. **Task 1: Forced change-password page and guard (tracer)** - `f7e894c` (feat)
2. **Task 2: Login explains why a session ended; mapped login errors** - `f21dc89` (feat)
3. **Task 3: Settings password change with the current one, role display** - `6f9d04f` (feat)
4. **Route-level test of the forced change** - `6fd13ff` (test)

**Plan metadata:** see the docs(01-07) commit that adds this file.

## Files Created/Modified

- `ui/src/shared/api/getErrorCode.ts`: `getErrorCode`, `errorMessage`, `GENERIC_ERROR`
- `ui/src/shared/api/rtkApi.ts`: the 403 rules, `refreshAccessToken` → `{ token, reason }`, `sessionExpired` payload, and the `auth`/`users` tag types
- `ui/src/shared/api/tokenManager.ts`: the `LogoutReason` and `RefreshResult` types for the shared refresh promise
- `ui/src/shared/api/index.ts`: exports the error helper and `LogoutReason`
- `ui/src/shared/const/router.ts`: `changePassword` and `getRouteChangePassword`
- `ui/src/entities/User/model/authSlice.ts`: `passwordChangeRequired`, `logoutReason`, `sessionExpired` and the `me` matcher
- `ui/src/entities/User/model/selectors.ts`: `isLeadUser`, `selectIsLead`, `selectLogoutReason`
- `ui/src/entities/User/ui/RoleTag/*`: `RoleTag`
- `ui/src/entities/User/index.ts`: the new exports
- `ui/src/app/providers/router/AuthGuard.tsx`: forced-change redirect in both directions
- `ui/src/app/providers/router/AppRouter.tsx`: the `/change-password` route
- `ui/src/features/ChangePassword/*`: `ChangePasswordForm`
- `ui/src/pages/ChangePasswordPage/*`: the forced page
- `ui/src/pages/LoginPage/LoginPage.tsx`: the banners and the theme token background
- `ui/src/features/AuthByCredentials/LoginForm.tsx`: mapped errors, trim, input attributes, `Alert title`
- `ui/src/pages/SettingsPage/SettingsPage.tsx`: the role row, the username rule and errors, `ChangePasswordForm`, spacing and props
- Tests: `getErrorCode.test.ts`, `rtkApi.test.ts`, `ChangePasswordForm.test.tsx`, `LoginPage.test.tsx`, `SettingsPage.test.tsx`, `AuthGuard.test.tsx`

## Decisions Made

See `key-decisions` in the frontmatter. The two that change behavior beyond the plan text:
- The slice takes the user from a fulfilled `/auth/me`. Without this, the `forbidden` invalidation would refresh only the cache.
- The guard's "flag false" redirect goes to `state.from` or the dashboard. It is the same target as the page, so there is no race.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] A `forbidden` invalidation would not have reached the nav**
- **Found during:** Task 1
- **Issue:** The AuthGuard fetches `me` lazily and copies the result into the slice once. Invalidating `auth` refetches the cache entry, but the Header and Sidebar read `state.auth.user`, so a demoted user's nav would stay stale.
- **Fix:** An `addMatcher(trackerApi.endpoints.me.matchFulfilled)` in `authSlice` updates `state.user`, but only while signed in, so a late response cannot revive a cleared session. `'auth'` and `'users'` are added to `rtkApi` `tagTypes`, so the base query can name the tag without importing the generated file.
- **Files modified:** ui/src/entities/User/model/authSlice.ts, ui/src/shared/api/rtkApi.ts
- **Commit:** f7e894c

**2. [Rule 1 - Bug] Possible redirect race after Set password**
- **Found during:** Task 1
- **Issue:** The plan sends a flag-false user on `/change-password` to the dashboard. The page also navigates to `from` on success. If the Redux re-render landed before the navigation, the user would end up on the dashboard instead of the page they asked for.
- **Fix:** The guard uses the same `from`-or-dashboard target as the page. `AuthGuard.test.tsx` asserts that the user lands on `/board`, not the dashboard.
- **Files modified:** ui/src/app/providers/router/AuthGuard.tsx
- **Commit:** f7e894c (test in 6fd13ff)

**3. [Rule 3 - Blocking] The refresh-promise type lived in tokenManager**
- **Found during:** Task 2
- **Issue:** `refreshAccessToken` now returns `{ token, reason }`, but `tokenManager.ts` typed the shared promise as `Promise<string | null>`, so the build would fail. That file is not in the plan's list.
- **Fix:** `LogoutReason` and `RefreshResult` are defined in `tokenManager.ts` and imported by `rtkApi.ts`, so the union exists in one place.
- **Files modified:** ui/src/shared/api/tokenManager.ts
- **Commit:** f21dc89

**4. [Rule 1 - Bug] An invalid profile form threw an unhandled rejection**
- **Found during:** Task 3 (vitest reported it as an unhandled error)
- **Issue:** `saveProfile` awaited `profileForm.validateFields()` outside its try, so every failed validation raised an unhandled promise rejection. The old code had this too.
- **Fix:** `validateFields().catch(() => null)` and return early. The field errors still show.
- **Files modified:** ui/src/pages/SettingsPage/SettingsPage.tsx
- **Commit:** 6f9d04f

**5. [Rule 2 - Missing critical] Route-level test for the tracer**
- **Found during:** after Task 3
- **Issue:** The plan's tests check the form and the base query separately, but nothing checks the guard redirect or the return to `from`.
- **Fix:** `AuthGuard.test.tsx` adds 3 tests on the real route shape.
- **Commit:** 6fd13ff

---

**Total deviations:** 5 auto-fixed (2 bugs, 2 missing critical, 1 blocking)
**Impact on plan:** All are small and stay inside the plan's slices. The only extra file is `tokenManager.ts`, plus one extra test file. The backend and the OpenAPI contract are untouched, so no codegen was needed.

## Issues Encountered

- A test fixture mistake: `'ANDREY'` (6 characters) correctly failed the length rule before the username rule. The fixture now uses a username of 10 or more characters. No code change.
- jsdom has no `ResizeObserver`, which AntD Table and ColorPicker need. It is stubbed in `SettingsPage.test.tsx` only, and `src/test/setup.ts` is unchanged.
- The UI was not run in a browser in this plan. The visual and two-browser checks are coverage items D6 and D7 for the phase UAT.

## Known Stubs

None.

## Threat Flags

None. There is no new network surface. T-01-30 is mitigated: `logoutReason` lives only in the Redux slice. T-01-31 is mitigated: all copy goes through `errorMessage`, and the tests assert that raw `detail` never renders. T-01-29 is accepted as planned, since the server enforces D-14.

## User Setup Required

None.

## Next Phase Readiness

- 01-08 (Users page, row actions, Header, Sidebar gating) can use `selectIsLead`/`isLeadUser`, `RoleTag`, `errorMessage(getErrorCode(e))` (it already maps `last_lead`, `cannot_deactivate_self`, `forbidden` and `username_taken`), and the `forbidden` → `/auth/me` refresh.
- SEC-06 stays pending until 01-08 ships the Create account username rule.

## Self-Check: PASSED

- FOUND: every file in key-files.created exists on disk
- FOUND commits: f7e894c, f21dc89, 6f9d04f, 6fd13ff (ancestors of HEAD)
- Plan verification on HEAD 6fd13ff: `npm --prefix ui run lint` 0 errors (1 warning that was already there), `npm --prefix ui test` 10 files / 68 tests passed, `npm --prefix ui run build` 0 error TS
- Acceptance greps: getRouteChangePassword in AuthGuard.tsx and router.ts; password_change_required and the `/auth/` exemption in rtkApi.ts; logoutReason in authSlice.ts; all three titles and no #f5f5f5 in LoginPage.tsx; autoCapitalize="none" in LoginForm.tsx; ChangePasswordForm mode="settings" and RoleTag in SettingsPage.tsx; RoleTag/isLeadUser/selectIsLead exported from entities/User

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*
