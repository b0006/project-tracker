---
phase: 01-secure-team-onboarding
plan: 08
subsystem: ui
tags: [react, antd, rtk-query, users, roles, one-time-secret, fsd]

requires:
  - phase: 01-05
    provides: "create user returns {user, temporary_password}; the interim modal.info reveal (replaced here)"
  - phase: 01-06
    provides: "generated useSetUserRoleMutation / useResetPasswordMutation / useReactivateUserMutation; last_lead and forbidden codes"
  - phase: 01-07
    provides: "selectIsLead / isLeadUser, RoleTag, getErrorCode/errorMessage, the me → auth slice matcher"
provides:
  - "shared/ui/OneTimeSecret: domain-free one-time secret reveal"
  - "features/UserForm: two-step Create account modal (form → reveal)"
  - "features/UserAdminActions: row actions menu, confirms, reset reveal, last-lead guard"
  - "app/providers/router/RequireLead: 403 'Leads only' gate; /users wrapped in it"
  - "Sidebar Users item gated by selectIsLead; Header identity group label with RoleTag and a Settings item"
  - "entities/User: buildLoginMessage, useSetUserRoleMutation and RoleChangeRequest exported"
affects: [01-09, ui, users-page, header, sidebar, uat]

actuals:
  tokens: 14750   # chars/4 over the realized diff (58,988 chars)
  tasks: 2
  commits: 2

plan_head_before: 098aa461cf5d164ba56bb10f4f341eb94e75b467
plan_head_after: fcaaa848d1c201c3e1662e6d74542804e760f283

tech-stack:
  added: []
  patterns:
    - "One-time secrets live only in component state; the mutation result is read once and dropped with the hook's reset()"
    - "Single Modal swapped in place by a ternary, so the reveal branch can carry literal closable/maskClosable/keyboard={false}"
    - "Confirm onOk wraps the mutation and always resolves: the confirm closes and a failure shows errorMessage(getErrorCode(e))"
    - "State adjusted during render (wasOpen) instead of setState in an effect (react-hooks/set-state-in-effect)"

key-files:
  created:
    - ui/src/shared/ui/OneTimeSecret/OneTimeSecret.tsx
    - ui/src/shared/ui/OneTimeSecret/OneTimeSecret.test.tsx
    - ui/src/shared/ui/OneTimeSecret/index.ts
    - ui/src/features/UserAdminActions/UserAdminActions.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.test.tsx
    - ui/src/features/UserAdminActions/index.ts
    - ui/src/app/providers/router/RequireLead.tsx
    - ui/src/app/providers/router/RequireLead.test.tsx
    - ui/src/pages/UsersPage/UsersPage.test.tsx
    - ui/src/widgets/Sidebar/Sidebar.test.tsx
    - ui/src/entities/User/lib/loginMessage.ts
  modified:
    - ui/src/features/UserForm/UserForm.tsx
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/widgets/Sidebar/Sidebar.tsx
    - ui/src/widgets/Header/Header.tsx
    - ui/src/entities/User/index.ts

key-decisions:
  - "The login message builder lives in entities/User (buildLoginMessage), so UserForm and UserAdminActions share it without a feature→feature import"
  - "Both reveals call the mutation hook's reset() right after unwrap(), so the temporary password does not stay in the RTK mutation cache (T-01-32)"
  - "OneTimeSecret gained an optional details slot (the 'Username: …' line between the warning and the value) and extraCopy carries its own toast text, keeping the component domain-free"
  - "Self-demotion awaits the /auth/me refetch (the auth slice matcher updates the role), then toasts and navigates to the dashboard with replace"
  - "The Header menu keeps its existing hover trigger; the Settings item was added because the UI-SPEC lists Settings · Log out"

patterns-established:
  - "Reveal modals: closable={false}, maskClosable={false}, keyboard={false}, destroyOnHidden, secret cleared in afterClose and defensively on the next open"
  - "Last-lead guard: disabled menu item whose label is wrapped in a Tooltip with the last_lead copy"

requirements-completed: [ACCT-01, ACCT-03, ROLE-01, ROLE-02, ROLE-03, SEC-06]

coverage:
  - id: D1
    description: "OneTimeSecret shows the warning, the monospace value and copy buttons; copy success toasts and a clipboard rejection (or missing API) shows the copy-by-hand toast while the value stays visible"
    requirement: SEC-06
    verification:
      - kind: unit
        ref: "ui/src/shared/ui/OneTimeSecret/OneTimeSecret.test.tsx"
        status: pass
    human_judgment: false
  - id: D2
    description: "A lead creates an account (trimmed username, D-19 rule, required display name, Member default) and sees the one-time reveal with no close button; username_taken is a field error; other errors toast; the result is reset out of the cache"
    requirement: ACCT-01
    verification:
      - kind: unit
        ref: "ui/src/pages/UsersPage/UsersPage.test.tsx#a lead creates an account and sees the temporary password once, with no way to close but the button"
        status: pass
      - kind: unit
        ref: "ui/src/pages/UsersPage/UsersPage.test.tsx#shows username_taken under the Username field and keeps the form open"
        status: pass
      - kind: unit
        ref: "ui/src/pages/UsersPage/UsersPage.test.tsx#validates the username rule and required display name before calling the server"
        status: pass
    human_judgment: false
  - id: D3
    description: "Users page: onboarding Alert with one active user, active-first ordering, role and status tags (temp password only when must_change_password), error Alert with Retry → refetch"
    requirement: ROLE-01
    verification:
      - kind: unit
        ref: "ui/src/pages/UsersPage/UsersPage.test.tsx"
        status: pass
    human_judgment: false
  - id: D4
    description: "Members cannot see or reach user management: no Users sidebar item; /users renders the 403 'Leads only' Result in place with Go to dashboard"
    requirement: ROLE-02
    verification:
      - kind: unit
        ref: "ui/src/app/providers/router/RequireLead.test.tsx"
        status: pass
      - kind: unit
        ref: "ui/src/widgets/Sidebar/Sidebar.test.tsx"
        status: pass
    human_judgment: false
  - id: D5
    description: "Row actions: per-row menus (active, deactivated, own row), last-lead disabled items with tooltip, reset → reveal, make lead, deactivate (danger), reactivate (no confirm), server last_lead copy, self-demotion → me refetch, toast, dashboard"
    requirement: ROLE-03
    verification:
      - kind: unit
        ref: "ui/src/features/UserAdminActions/UserAdminActions.test.tsx"
        status: pass
    human_judgment: false
  - id: D6
    description: "Reset/deactivate/reactivate flows against the real API (ACCT-03), header group label with role, reveal wrapping at 375px, confirm OK loading states"
    requirement: ACCT-03
    verification: []
    human_judgment: true
    rationale: "Plan backstop: the 375px reveal wrap, header long-name layout and confirm loading states are visual; the flows are unit-tested with mocked hooks only, no browser walk-through against the API was done"

duration: 8min
completed: 2026-11-07
status: complete
---

# Phase 1 Plan 08: Users page, one-time password reveal and lead account controls Summary

**A lead creates accounts in a two-step modal that reveals the temporary password exactly once (OneTimeSecret, cache-reset mutation result), and manages each teammate from a row menu (reset with reveal, role change, deactivate, reactivate) with a client last-lead guard; members get no Users nav item and a 403 "Leads only" page.**

## Performance

- **Duration:** about 8 min of execution (measured from the start stamp)
- **Started:** 2026-11-07T03:39:45Z
- **Completed:** 2026-11-07T03:47:28Z
- **Tasks:** 2 of 2
- **Files modified:** 17 (11 created, 6 modified)

## Accomplishments

- `OneTimeSecret` (shared, domain-free): warning Alert, optional details line, label, a read-only box in `fontFamilyCode` at 16px/600 with `user-select: all` and wrapping, then Copy password and an optional extra copy button. Success and clipboard-failure toasts match the UI-SPEC.
- `UserForm` rewritten as one Modal with two steps. Form step: Username (D-19 rule on the trimmed value, the extra copy, `autoCapitalize`/`autoCorrect`/`spellCheck` off), Display name (required, max 200), Role radio (Member by default). The Create account button shows loading, and a ref drops a second submit. Reveal step: "Account created for {name}", the username line, OneTimeSecret with Copy login message, and "I've saved the password" as the only exit (`closable`, `maskClosable` and `keyboard` all false, `destroyOnHidden`). The 01-05 interim `modal.info` is gone.
- `UserAdminActions`: an icon-only `MoreOutlined` Dropdown (`size="small"` at md and up). Active rows get Reset password · Make lead/member · divider · Deactivate (danger). Deactivated rows get Reactivate only, with no confirm. Your own row gets Make member only. For the last active lead, Make member and Deactivate are disabled with the tooltip. All confirm titles, content, OK labels and success toasts use the UI-SPEC copy. Reset opens a reveal modal with the token-revocation warning.
- `RequireLead` wraps `/users`. The Sidebar Users item renders only for leads.
- `UsersPage`: title row with Create account, the "You're the only one here" Alert, the "Couldn't load users." Alert with Retry, and a table (`rowKey="id"`, `pagination={false}`, `loading={isFetching}`, `scroll={{ x: 720 }}`) ordered active-first, then by name.
- `Header`: a non-interactive `type: 'group'` label (`{name} · @{username} · RoleTag`), then Settings and Log out. The trigger name ellipsizes at 160px and is hidden below `sm`.
- UI suite: 94 tests pass (68 before; 26 new). Lint has 0 errors (one pre-existing warning in `TicketList.tsx`). The build is green.

## Task Commits

1. **Task 1 (tracer): a lead creates an account and sees the temporary password once; members can't reach Users** - `a7a5afd` (feat)
2. **Task 2: a lead resets, deactivates, reactivates and changes roles from the row menu, never removing the last lead** - `fcaaa84` (feat)

Tracer gate: auto mode off, `human_verify_mode` end-of-phase, and the tracer's `<verify>` is automated-only. I re-ran it (OneTimeSecret + UsersPage tests, lint, build), it passed, and Task 2 followed.

## Files Created/Modified

- `ui/src/shared/ui/OneTimeSecret/{OneTimeSecret.tsx,index.ts,OneTimeSecret.test.tsx}`: the reveal primitive and its copy/failure tests
- `ui/src/features/UserForm/UserForm.tsx`: the two-step Create account modal
- `ui/src/features/UserAdminActions/{UserAdminActions.tsx,index.ts,UserAdminActions.test.tsx}`: row menu, confirms, reset reveal
- `ui/src/pages/UsersPage/{UsersPage.tsx,UsersPage.test.tsx}`: the rewritten page and the create/reveal tests
- `ui/src/app/providers/router/{RequireLead.tsx,RequireLead.test.tsx,AppRouter.tsx}`: the 403 gate and the route wrap
- `ui/src/widgets/Sidebar/{Sidebar.tsx,Sidebar.test.tsx}`: Users item only for leads
- `ui/src/widgets/Header/Header.tsx`: the identity group label, the Settings item, the ellipsis
- `ui/src/entities/User/{index.ts,lib/loginMessage.ts}`: `buildLoginMessage`, plus the `useSetUserRoleMutation` / `RoleChangeRequest` re-exports

## Decisions Made

See `key-decisions` in the frontmatter. The one that matters most for security (T-01-32): the temporary password exists only in the component's `useState`. The mutation's `reset()` runs right after `unwrap()`, so RTK's mutation entry does not keep the result for the life of the hook. The secret is cleared in `afterClose`, and again defensively on the next open. Nothing is logged or written to storage or the URL.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `useSetUserRoleMutation` was not re-exported from `@/entities/User`**
- **Found during:** Task 1 (reading the barrel)
- **Issue:** The plan's interfaces list it under `@/entities/User`, but 01-07's barrel stopped at `useResetPasswordMutation`. Features may only import through the barrel.
- **Fix:** Added `useSetUserRoleMutation` and the `RoleChangeRequest` type to `entities/User/index.ts`.
- **Files modified:** ui/src/entities/User/index.ts
- **Committed in:** a7a5afd

**2. [Rule 2 - Missing critical] The mutation result was cleared from the RTK cache**
- **Found during:** Task 1 / Task 2
- **Issue:** Without `fixedCacheKey`, RTK still keeps a mutation's last result in `state.api.mutations` while the hook is mounted. The Users page stays mounted after a reveal, so the temporary password would have stayed in Redux (T-01-32).
- **Fix:** Call the hook's `reset()` right after `unwrap()` in both the create and the reset flows. Tests assert that it is called.
- **Files modified:** UserForm.tsx, UserAdminActions.tsx
- **Committed in:** a7a5afd, fcaaa84

**3. [Rule 3 - Blocking] A shared login-message builder was needed without a feature→feature import**
- **Found during:** Task 1
- **Issue:** UserForm and UserAdminActions both need the same login message, and FSD forbids one feature importing the other.
- **Fix:** Added `entities/User/lib/loginMessage.ts` (`buildLoginMessage`), exported from the barrel. This file was not in the plan's `files_modified`.
- **Committed in:** a7a5afd

**4. [Rule 2 - Missing functionality] OneTimeSecret props extended**
- **Found during:** Task 1
- **Issue:** The UI-SPEC puts the "Username: `{username}`" line between the warning Alert and the value. Also, the extra button needs its own toast ("Login message copied") while the component stays domain-free.
- **Fix:** Added an optional `details` slot. `extraCopy` is `{ label, text, copiedMessage }`.
- **Committed in:** a7a5afd

**5. [Rule 2 - Test coverage] Extra test files for RequireLead and the Sidebar**
- **Found during:** Task 1
- **Issue:** The plan asks for "a member rendering /users inside RequireLead sees 'Leads only'" and "the Sidebar hides Users for a member". Putting those in `UsersPage.test.tsx` would make a page test import the app layer.
- **Fix:** Created `RequireLead.test.tsx` and `Sidebar.test.tsx` next to their units.
- **Committed in:** a7a5afd

**6. [Rule 3 - Lint] `react-hooks/set-state-in-effect`**
- **Found during:** Task 1
- **Issue:** Clearing a stale reveal in a `useEffect` on `open` fails the repo's ESLint rule.
- **Fix:** Track the previous `open` with a state variable and adjust during render, the React-recommended pattern.
- **Committed in:** a7a5afd

---

**Total deviations:** 6 auto-fixed (3 blocking, 3 missing critical/functionality). **Impact:** all are small and inside the plan's intent. No endpoint changed, so there was no contract regeneration and no backend run was needed.

## Issues Encountered

- AntD's `modal.confirm` renders its title twice in jsdom, so the confirm-title assertions use `findAllByText`.
- AntD's Dropdown and Tooltip need a `ResizeObserver` stub in jsdom. It is added per test file, the same as the existing Settings test.

## Known Stubs

None. The `placeholder` matches in the scan are Input `placeholder` attributes (`andrey`, `Andrey Petrov`).

## User Setup Required

None. No external service configuration required.

## Next Phase Readiness

- Plan 01-09 (CI/docs) can proceed. The UI part of ACCT-01/03, ROLE-01..03 and SEC-06 is in place.
- Backstop for end-of-phase UAT (not automated): check the reveal at a 375px viewport (password and long usernames wrap inside the 520px modal), the header menu with long names, and the confirm OK loading state against the real API. Also walk through the flows against a running API once. The UI was not run in a browser during this plan.

## Self-Check: PASSED

- FOUND: ui/src/shared/ui/OneTimeSecret/OneTimeSecret.tsx, ui/src/features/UserAdminActions/UserAdminActions.tsx, ui/src/app/providers/router/RequireLead.tsx, ui/src/entities/User/lib/loginMessage.ts
- FOUND commits: a7a5afd, fcaaa84 (evaluation-scope resolves both for 01-08)
- Acceptance greps: UserForm has `OneTimeSecret`, "I've saved the password" and `maskClosable={false}`, and no `@/features/` import. AppRouter wraps `/users` in `RequireLead`. Sidebar uses `selectIsLead`. UserAdminActions uses all four mutation hooks and the last-lead copy. Header has `RoleTag` in a `type: 'group'` item.
- `npm --prefix ui run lint` (0 errors) · `npm --prefix ui test` (94/94) · `npm --prefix ui run build` (green)

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*
