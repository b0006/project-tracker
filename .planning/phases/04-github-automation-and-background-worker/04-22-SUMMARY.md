---
phase: 04-github-automation-and-background-worker
plan: 22
subsystem: ui
tags: [github, users, invite, handle, d-19, d-20, gh-02, u15, u16, u17, u18, u19]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-16: POST /users + PATCH /users/{id} accept github_login + send_invite, UserPatchResponse.invite, TemporaryPasswordResponse.invite (InviteResult), codes github_login_invalid / github_login_taken; 04-19: useGetGithubStatusQuery (token_configured, org) from entities/GitHub; 04-10: safeGithubUrl"
provides:
  - "features/UserAdminActions GitHubHandleModal: pre-filled handle field, client rule, PATCH github_login (+ send_invite), saved/removed toasts, field errors, invite outcome with a Close footer"
  - "GitHub handle row-menu item (GithubOutlined) for every active user, the lead included"
  - "features/UserForm: GitHub handle (optional) field after Display name, invite checkbox / no-token line, invite Alert above the temporary password"
  - "Users table GitHub column (after Username, width 160), '· not seen yet' note with tooltip, system-account footnote, scroll x 880"
  - "entities/GitHub: normalizeGithubHandle, isValidGithubHandle, githubProfileUrl (lib/githubHandle.ts), InviteOutcomeAlert (static reason map), InviteResult type"
  - "getErrorCode copy: github_login_invalid, github_login_taken, unmapped_account_not_found, system_user"
affects: [04-23, 04-24, architecture-doc, claude-md]

actuals:
  tokens: 10900
  tasks: 2
  commits: 4
plan_head_before: aecdda6274fa5c77dc06975161d3a8118e2295b1
plan_head_after: 08ce6c014308f921a2f7f7744bc2e70c6fe0d055

tech-stack:
  added: []
  patterns:
    - "Handle helpers shared by two features live in the entity (entities/GitHub/lib), never feature to feature"
    - "A status-dependent control renders nothing while its query loads: show = valid value && status?.token_configured === true / === false, so undefined (loading or error) shows neither"
    - "Per-row modal mounted with its row and its query skipped until open (useGetGithubStatusQuery(undefined, { skip: !open })), so a closed table fires no status requests"
    - "Modal close in jsdom is read from the onClose prop: the modal is rendered directly in tests because AntD motion leaves jsdom visibility meaningless"

key-files:
  created:
    - ui/src/features/UserAdminActions/GitHubHandleModal.tsx
    - ui/src/entities/GitHub/lib/githubHandle.ts
    - ui/src/entities/GitHub/lib/githubHandle.test.ts
    - ui/src/entities/GitHub/ui/InviteOutcomeAlert.tsx
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/features/UserAdminActions/UserAdminActions.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
    - ui/src/features/UserForm/UserForm.tsx
    - ui/src/features/UserForm/UserForm.test.tsx
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/pages/UsersPage/UsersPage.test.tsx

key-decisions:
  - "The GitHub handle item comes first in the row menu (active teammate: GitHub handle, Reset password, Make lead/member, Deactivate; own row: GitHub handle, Make member). The UI-SPEC gives no order; this one keeps the non-destructive edit on top"
  - "The no-token line shows in the same place and under the same condition as the checkbox (a valid handle in the field), so an empty create form shows neither"
  - "A failed GitHub status request is treated like loading: neither the checkbox nor the no-token line, and no send_invite is sent"
  - "The edit modal labels its field 'GitHub handle' (the create form keeps 'GitHub handle (optional)'). Its extra text is the clearing note when a handle exists and the create form's extra otherwise"
  - "After a save with an invite the modal body is only the outcome Alert (the form is not shown again), with Close as the only footer button; Esc, the mask and the X also close it"
  - "send_invite is sent only when the checkbox is visible, ticked and the handle is not empty; github_login is left out of the create request when the field is empty"
  - "The table links @login only after GitHub's rule and safeGithubUrl (githubProfileUrl); a login that fails the rule is plain text (T-04-44)"

patterns-established:
  - "Invite outcome copy lives once in entities/GitHub InviteOutcomeAlert; both the edit modal and the create reveal step render it"

requirements-completed: []

duration: 12min
completed: 2026-11-08
---

# Phase 4 Plan 22: GitHub handle and org invite on the Users page Summary

**A lead now sets, changes or clears a teammate's GitHub handle from a new GitHub handle item in the Users row menu, or when creating the account. The handle is checked against GitHub's username rule in the browser (one leading `@` and spaces are stripped). With a server token and a valid handle, an unchecked "Send an invite to {org} on GitHub" checkbox appears; without a token, a short line says to invite them on GitHub instead. The invite outcome (invited, already a member, or failed with a plain reason) shows inline, in the edit modal or above the temporary password, and the handle is saved either way. The users table gains a GitHub column with `@login` profile links, a "· not seen yet" note until GitHub's first delivery binds the account, and a footnote about the built-in GitHub account.**

## Performance

- **Duration:** about 12 min (07:17Z to 07:29Z)
- **Tasks:** 2 (both TDD, RED then GREEN; Task 1 is the tracer)
- **Files:** 13 (4 created, 9 modified)

## Accomplishments

- **GitHubHandleModal** (`features/UserAdminActions`):
  - Title `GitHub handle for {Name}`, `GithubOutlined` prefix, placeholder `ivan-dev`, pre-filled without the `@`.
  - The clearing note shows when the user has a handle.
  - The client rule `^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$` runs on the trimmed value with one leading `@` stripped. Empty is allowed and clears the handle.
  - Footer: **Close without saving** and **Save GitHub handle** (primary). Saving sends `PATCH /users/{id}` with `github_login` (null when cleared).
  - Toasts: `GitHub handle saved for {Name}.` and `GitHub handle removed for {Name}.`
  - `github_login_invalid` and `github_login_taken` appear under the field. Any other error is the mapped toast and the modal stays open.
  - While the request is in flight there is no X, Esc and the mask do nothing, and Close without saving is disabled.
- **Row menu**: a `GithubOutlined` **GitHub handle** item for every active user, the lead's own row included. Deactivated rows still offer only Reactivate.
- **Invite (U17)**:
  - The checkbox appears only when the GitHub status says `token_configured` and the field holds a valid handle. It starts unchecked and its label uses the status `org`.
  - Without a token, the no-token line (12px secondary) appears instead. While the status loads, neither shows.
  - `send_invite: true` is sent only when the box is ticked.
  - Edit modal: a response with `invite` replaces the form with the outcome Alert, the footer becomes **Close**, and no toast shows.
  - Create form: the same Alert sits at the top of the reveal step, above the temporary password. The password stays in component state only and the Alert never touches it.
- **InviteOutcomeAlert** (`entities/GitHub`): success for `invited`, info for `already_member`, and warning for `failed`. The warning copy maps reasons statically:
  - `user_not_found`: GitHub has no user @login
  - `forbidden`: the token isn't allowed
  - `rate_limited`: GitHub is rate-limiting the tracker
  - anything else, `no_token` included: GitHub didn't accept the invite
- **Create form**: **GitHub handle (optional)** comes after Display name, with the UI-SPEC extra text and the same rule. `github_login` is sent only when filled. Field codes map to their fields (username or handle).
- **Users table**:
  - The **GitHub** column sits after Username, width 160. It shows `@login` as an external link (`target=_blank`, `rel=noopener noreferrer`) built by `githubProfileUrl`, which applies the rule and then `safeGithubUrl`. With no handle it shows a secondary `—`.
  - While `github_linked` is false, a `· not seen yet` note appears in `token.fontSizeSM` with the UI-SPEC tooltip.
  - The table scrolls at `x: 880`, and the footnote sits under the table.
  - The name cell's literal `fontSize: 12` now uses `token.fontSizeSM`.
- **Error copy**: the four new codes each get one static line.

## Task Commits

1. **Task 1: a lead records a teammate's GitHub handle from the Users page** (tracer)
   - RED `59d2377` (test)
   - GREEN `cec54ae` (feat)
   - Tracer gate: the automated verify (vitest paths, build, lint) passed on re-run in end-of-phase mode, so the plan moved on to Task 2.
2. **Task 2: saving a handle can also invite the teammate to the org, with the outcome shown inline**
   - RED `53adb0d` (test)
   - GREEN `08ce6c0` (feat)

## Verification

- `npm --prefix ui test`: **78 files, 874 tests passed** (827 after 04-21, +47)
- `npm --prefix ui run build`: passed, no `error TS`
- `npm --prefix ui run lint`: clean
- `cd api && .venv/bin/python -m pytest -q`: **1938 passed, 3 deselected** (the backend was not touched)
- Acceptance greps:
  - PASS: `github_login_invalid` and `github_login_taken` are in `getErrorCode.ts`.
  - PASS: `GitHub handle` is in `UserAdminActions.tsx`, and both footer buttons are in `GitHubHandleModal.tsx`.
  - PASS: `x: 880` is in `UsersPage.tsx`.
  - PASS: the no-token sentence is in both `UserForm.tsx` and `GitHubHandleModal.tsx`.
  - PASS: `useGetGithubStatusQuery` is in `UserForm.tsx`, imported from `'@/entities/GitHub'`.
- The test checks that the table is 880 px wide. Backstop (by hand at verify time): at 320 px and 375 px the users table scrolls inside itself and the page does not scroll horizontally.
- No package was added and `ui/package-lock.json` is unchanged (T-04-SC). No real invite was sent: every test mocks the mutation or `fetch`.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- The menu order puts GitHub handle first.
- The no-token line uses the checkbox's condition.
- A failed status request is treated like loading.
- The edit field has its own label, and its extra text depends on whether a handle exists.
- After an invite outcome the modal shows only the Alert.
- `send_invite` and `github_login` are sent only when they are meaningful.
- Links go through the login rule and `safeGithubUrl`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - FSD correctness] Shared handle helpers and the outcome Alert live in `entities/GitHub`**
- **Found during:** Task 1 and Task 2
- **Issue:** `UserForm` and `UserAdminActions` both need the handle rule, the `@` stripping and the invite outcome copy. Copying them would mean two copies of the copy and the regex. A feature-to-feature import is forbidden.
- **Fix:** `entities/GitHub/lib/githubHandle.ts` (`normalizeGithubHandle`, `isValidGithubHandle`, `githubProfileUrl`, with its own unit test) and `entities/GitHub/ui/InviteOutcomeAlert.tsx`, both exported from the GitHub barrel together with `InviteResult`. The checkbox and the no-token line stay inline in each feature, so the acceptance grep for the sentence matches both files.
- **Files:** 3 new files that were not in `files_modified`, plus `entities/GitHub/index.ts`
- **Commits:** `cec54ae`, `08ce6c0`

**2. [Rule 1 - Test bug] The modal's open/close is asserted through `onClose`, not visibility**
- **Found during:** Task 1 GREEN
- **Issue:** In jsdom, AntD's modal motion never finishes. A closed modal still reads as visible, and an open one reads as not visible (opacity during enter).
- **Fix:** the modal tests render `GitHubHandleModal` directly with an `onClose` mock. A separate test covers the path from the menu item to the modal through `UserAdminActions`.
- **Files:** `UserAdminActions.test.tsx`
- **Commit:** `cec54ae`

**3. [Rule 1 - Test bug] Test selectors for the footer Close and the reveal's own Alert**
- **Found during:** Task 2 GREEN
- **Issue:** the header X is also labelled "Close", and the reveal step already has an Alert (the password warning in `OneTimeSecret`).
- **Fix:** the test looks up Close inside `.ant-modal-footer` and asserts that footer holds only that button. The no-invite create test checks that there is no "Handle saved" text, instead of checking that no `.ant-alert` exists.
- **Files:** `UserAdminActions.test.tsx`, `UserForm.test.tsx`
- **Commit:** `08ce6c0`

**4. [Rule 3 - Blocking] Existing tests now handle the status request**
- **Found during:** Task 2 RED
- **Issue:** `UserForm` now asks for `GET /github/status` while open. The real-store tests used one `fetch` answer for every request and counted every call. `UsersPage.test.tsx` and `UserAdminActions.test.tsx` mock `entities/User` without an RTK store.
- **Fix:** the `UserForm` tests answer by URL and count only `/users` calls. The page and actions tests mock `useGetGithubStatusQuery` and `usePatchUserMutation`.
- **Files:** `UserForm.test.tsx`, `UsersPage.test.tsx`, `UserAdminActions.test.tsx`
- **Commits:** `59d2377`, `53adb0d`

**Total deviations:** 4 auto-fixed (1 correctness/FSD, 2 test bugs, 1 blocking). **Impact:** none on behavior or copy. Three shared files were added to the GitHub entity.

## Issues Encountered

None.

## Known Stubs

None. Every control reads live data from its generated endpoint.

## Notes for 04-23

- `patchUser` and `createUser` invalidate `users` (and `auth`) but not `GitHubStatus` or the unmapped list. If a saved handle matches an undismissed unmapped account, 04-16 binds it and deletes the row on the server. The Unmapped GitHub accounts panel (04-23) should invalidate or refetch its list after a handle save, for example by adding its tag to `patchUser` / `createUser` in its cache tags.

## Next Phase Readiness

The UI side of GH-02 is complete: the lead records a handle on create and on edit, can send the org invite and sees the outcome inline, and the table shows "not seen yet" until the numeric id is bound. GH-02 stays unticked until the phase closes, because other plans also declare it. Next up are 04-23 (unmapped accounts panel on the Users page) and 04-24.

## Self-Check: PASSED

- FOUND: ui/src/features/UserAdminActions/GitHubHandleModal.tsx, ui/src/entities/GitHub/lib/githubHandle.ts, ui/src/entities/GitHub/lib/githubHandle.test.ts, ui/src/entities/GitHub/ui/InviteOutcomeAlert.tsx
- FOUND commits: 59d2377, cec54ae, 53adb0d, 08ce6c0 (all ancestors of HEAD)
