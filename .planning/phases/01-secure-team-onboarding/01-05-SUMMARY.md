---
phase: 01-secure-team-onboarding
plan: 05
subsystem: platform
tags: [openapi, codegen, rtk-query, eslint, ci, contract, plat-01, plat-02, d-32, d-33, d-39]
status: complete

requires:
  - phase: 01-01
    provides: "CI api job, uv.lock, ruff 0.17.2"
  - phase: 01-02
    provides: "csp-report route with include_in_schema=False"
  - phase: 01-03
    provides: "HTTPBearer auth dep (no authorization header param in OpenAPI), response_models on auth/users, UserResponse.role/must_change_password, POST /auth/change-password, TemporaryPasswordResponse"
  - phase: 01-04
    provides: "POST /users/{id}/reset-password, POST /users/{id}/reactivate, lead-only DELETE /users/{id}"
provides:
  - "FastAPI generate_unique_id_function=lambda route: route.name (operation id = handler name)"
  - "api-token handlers issue_api_token / list_api_tokens / revoke_api_token, router tag api-tokens"
  - "api/src/export_openapi.py: python -m src.export_openapi <out> (paths without /api/v1, servers [/api/v1], sort_keys, trailing newline)"
  - "api/openapi.json committed contract (30 paths, no csp-report, no duplicate operation ids)"
  - "ui/openapi-config.mjs + npm script codegen; @rtk-query/codegen-openapi 2.2.0"
  - "ui/src/shared/api/generated/trackerApi.ts: trackerApi + 15 auth/users endpoints and hooks, re-exported from @/shared/api"
  - "entities/User re-exports the generated hooks (useChangePasswordMutation, useLoginMutation, useLogoutMutation, useMeQuery, useLazyMeQuery, useRefreshMutation, useListUsersQuery, useLazyListUsersQuery, useCreateUserMutation, useDeactivateUserMutation, useGetUserQuery, useLazyGetUserQuery, usePatchUserMutation, useReactivateUserMutation, useResetPasswordMutation) and request/response types"
  - "entities/User/model/types.ts: User = UserResponse"
  - "entities/User/api/cacheTags.ts: patchUser invalidates ['users', 'auth']"
  - "ui/eslint.config.js (ESLint 10 flat config); npm run lint is functional"
  - "CI jobs ui and contract next to api; none has needs:, no path filters"
affects: [01-06, 01-07, 01-08, 01-09, ui, ci, contract]

actuals:
  tokens: 25400    # chars/4 over the added/removed diff lines, lockfile excluded (101,516 chars; ~70% is api/openapi.json)
  tasks: 3
  commits: 3       # git rev-list --count plan_head_before..plan_head_after
plan_head_before: 30e62bc78520612f702ff62ece1873c5ca1d0814
plan_head_after: ad53d9dc77635e19c2857a4e8d329035dad2a05a

tech-stack:
  added:
    - "@rtk-query/codegen-openapi 2.2.0"
    - "eslint 10.13.0"
    - "@eslint/js 10.0.1"
    - "typescript-eslint 8.72.0"
    - "globals 17.13.0"
    - "eslint-plugin-react-hooks 7.1.1"
    - "eslint-plugin-react-refresh 0.5.7"
  patterns:
    - "Contract-first client: change a backend auth/users endpoint, then run export_openapi plus npm run codegen and commit both. CI's contract job fails on any drift"
    - "Generated hooks are named after backend handler names. Renaming a handler renames its hook at every call site"
    - "Cache-tag tweaks for generated endpoints live in the entity (enhanceEndpoints in entities/User/api/cacheTags.ts), never in the generated file"
    - "The generated arg objects are named after the schema: { loginRequest }, { userId, userPatchRequest }, { changePasswordRequest }, { userCreateRequest }"

key-files:
  created:
    - api/src/export_openapi.py
    - api/openapi.json
    - ui/openapi-config.mjs
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/entities/User/api/cacheTags.ts
    - ui/eslint.config.js
  modified:
    - api/src/main.py
    - api/src/api/v1/__init__.py
    - api/src/api/v1/api_tokens.py
    - ui/package.json
    - ui/package-lock.json
    - ui/src/shared/api/index.ts
    - ui/src/entities/User/index.ts
    - ui/src/entities/User/model/types.ts
    - ui/src/features/AuthByCredentials/LoginForm.tsx
    - ui/src/features/UserForm/UserForm.tsx
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/widgets/AttachmentsPanel/AttachmentsPanel.test.tsx
    - .github/workflows/ci.yml
  deleted:
    - ui/src/entities/User/api/userApi.ts

key-decisions:
  - "Generated tags follow the OpenAPI tags ('auth', 'users'), so `me` provides 'auth' while patchUser invalidated only 'users'. entities/User/api/cacheTags.ts makes patchUser invalidate both, so `me` refreshes after a self-edit"
  - "The Settings password change keeps the access token that /auth/change-password returns and the user it returns: the change bumps tv, so the old in-memory token would be session_revoked on the next call"
  - "All seven new devDependencies are exact pins whose publish dates are at least 14 days old (newest: eslint 10.13.0, 2026-10-16), checked with npm view <pkg> time before install"
  - "The /auth/refresh endpoint is generated too (useRefreshMutation, with a cookie arg) because it carries the auth tag. The UI keeps its own fetch-based refresh in rtkApi.ts and does not use it"

patterns-established:
  - "After any change to an auth/users route or schema: cd api && .venv/bin/python -m src.export_openapi openapi.json && npm --prefix ui run codegen, then commit api/openapi.json + ui/src/shared/api/generated/"

requirements-completed: [PLAT-02, PLAT-01]   # PLAT-02 is shared with 01-06 and is not marked complete until 01-06 has finished

coverage:
  - id: D1
    description: "python -m src.export_openapi writes a deterministic schema: paths without /api/v1, servers [/api/v1], no csp-report, unique handler-name operation ids. Two export + codegen runs give byte-identical openapi.json and trackerApi.ts"
    requirement: PLAT-02
    verification:
      - kind: other
        ref: "export + codegen twice, shasum A == B (Task 1 verify)"
        status: pass
      - kind: other
        ref: "export + codegen + git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/ (clean on HEAD ad53d9d)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The UI's auth and users endpoints come from the generated client. userApi.ts is gone, User = UserResponse, and the call sites use the generated arg objects"
    requirement: PLAT-02
    verification:
      - kind: other
        ref: "npm --prefix ui run build (tsc -b + vite build, 0 error TS)"
        status: pass
      - kind: unit
        ref: "npm --prefix ui test (17 passed)"
        status: pass
      - kind: other
        ref: "test ! -e ui/src/entities/User/api/userApi.ts && grep -q useChangePasswordMutation ui/src/shared/api/generated/trackerApi.ts"
        status: pass
    human_judgment: false
  - id: D3
    description: "The interim flows work in a browser: login, Settings password change with the current password (still signed in afterwards), create user showing the copyable temp password, deactivate"
    requirement: PLAT-02
    verification: []
    human_judgment: true
    rationale: "No UI test exercises these components against the API. The flows are interim (01-07/01-08 replace them) and are not deployed, so a browser walk-through belongs to the phase-end UAT"
  - id: D4
    description: "npm run lint runs ESLint 10 with a flat config and exits 0 (0 errors, 1 warning that was already there)"
    requirement: PLAT-01
    verification:
      - kind: other
        ref: "npm --prefix ui run lint"
        status: pass
    human_judgment: false
  - id: D5
    description: "CI has independent api, ui and contract jobs, with no needs: and no path filters"
    requirement: PLAT-01
    verification:
      - kind: other
        ref: "yaml assert in Task 3 verify (jobs ⊇ {api, ui, contract}, no needs, no paths)"
        status: pass
    human_judgment: true
    rationale: "The workflow has not run on GitHub yet (no push in this plan). Whether ubuntu runners pass npm ci / uv sync --locked / the contract diff can only be seen in the first Actions run"

duration: 8min
completed: 2026-11-07
---

# Phase 1 Plan 05: OpenAPI Contract, Generated Client, ESLint and Full CI Summary

**The UI's auth and users client is now generated from a committed, deterministic `api/openapi.json` with `@rtk-query/codegen-openapi` 2.2.0, and its hooks are named after the FastAPI handlers. CI now has independent `api`, `ui` (ESLint 10, vitest, tsc + vite build) and `contract` (export + codegen + `git diff --exit-code`) jobs.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-11-07T03:02:42Z
- **Completed:** 2026-11-07T03:10:30Z
- **Tasks:** 3
- **Files modified:** 21 (6 created, 14 modified, 1 deleted)

## Accomplishments

- Tracer: `me` flows from schema to generated hook to `AuthGuard` session boot. `fetchMe()` is unchanged.
- `export_openapi` is deterministic: sorted keys, prefix stripped, and `servers: [{url: /api/v1}]`. The export plus codegen gave the same sha1 twice.
- All 15 auth and users operations are generated, including 01-04's `resetPassword` and `reactivateUser`. The hand-written `userApi.ts` is deleted.
- `role` and `must_change_password` now reach the UI through `User = UserResponse`.
- Settings password change uses `/auth/change-password`, which needs the current password. Create user shows the one-time temporary password. Both are interim until 01-07 and 01-08.
- `npm run lint` works for the first time: 0 errors and 1 warning that was already there.
- CI is complete for PLAT-01: three jobs, no `needs:`, no path filters, `permissions: contents: read`, and every action pinned to an exact tag.

## Task Commits

1. **Task 1: Schema → generated client → session boot, CI drift check (tracer)** - `d91060b` (feat)
2. **Task 2: All auth and users endpoints come from the generated client** - `7a9ebed` (feat)
3. **Task 3: ESLint runs on the UI, CI gains the ui job** - `ad53d9d` (chore)

**Plan metadata:** see the docs(01-05) commit that adds this file.

## Files Created/Modified

- `api/src/main.py`: `generate_unique_id_function=lambda route: route.name`
- `api/src/api/v1/api_tokens.py`: handlers renamed to `issue_api_token` / `list_api_tokens` / `revoke_api_token`
- `api/src/api/v1/__init__.py`: the api-tokens router tag is now `api-tokens`
- `api/src/export_openapi.py`: deterministic schema export CLI
- `api/openapi.json`: committed contract
- `ui/openapi-config.mjs`: JSDoc-typed codegen config (auth + users tags only)
- `ui/src/shared/api/generated/trackerApi.ts`: generated endpoints and hooks, injected into `rtkApi`
- `ui/src/shared/api/index.ts`: `export * from './generated/trackerApi'`
- `ui/src/entities/User/index.ts`: re-exports the generated hooks and types; side-effect import of `cacheTags`
- `ui/src/entities/User/api/cacheTags.ts`: `patchUser` also invalidates `auth`
- `ui/src/entities/User/model/types.ts`: `User = UserResponse`
- `ui/src/features/AuthByCredentials/LoginForm.tsx`: `login({ loginRequest })`
- `ui/src/features/UserForm/UserForm.tsx`: no password field; `createUser({ userCreateRequest })`; `modal.info` shows the copyable temp password
- `ui/src/pages/SettingsPage/SettingsPage.tsx`: `patchUser({ userId, userPatchRequest })`; `changePassword({ changePasswordRequest })` with a current-password field, storing the new access token
- `ui/src/pages/UsersPage/UsersPage.tsx`: `deactivateUser({ userId })`
- `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.test.tsx`: unused `_obj` param removed (the only lint error)
- `ui/eslint.config.js`: ESLint 10 flat config
- `ui/package.json` / `package-lock.json`: `codegen` script plus the seven exact devDependency pins
- `.github/workflows/ci.yml`: `ui` and `contract` jobs

## Decisions Made

- `cacheTags.ts` restores the old cache behavior: the hand-written `patchUser` invalidated `User/ME`, and the generated one tags only `users`.
- After a self password change the UI stores the fresh token. The server bumps `tv`, so the old token would be revoked.
- The exact pins come from the plan's D-39 list. Publish dates were confirmed with `npm view <pkg> time`: codegen 2025-12-08, @eslint/js 2026-02-06, react-hooks 2026-04-17, react-refresh 2026-09-14, globals 2026-10-01, eslint 2026-10-16, typescript-eslint 2026-10-19. All are at least 14 days before 2026-11-07. `npm view <pkg>@<ver> name version repository.url` matched the upstream repos.
- The UserForm username max is now 64, matching `UserCreateRequest.username.maxLength` in the schema. It was 320.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `me` would go stale after a profile edit**
- **Found during:** Task 2
- **Issue:** The generated `patchUser` invalidates only the `users` tag, and `me` provides `auth`. The deleted hand-written endpoint invalidated `User/ME`, so a self-edit refreshed `me`.
- **Fix:** `entities/User/api/cacheTags.ts` uses `trackerApi.enhanceEndpoints` so `patchUser` invalidates `['users', 'auth']`. The generated file is untouched.
- **Files modified:** ui/src/entities/User/api/cacheTags.ts, ui/src/entities/User/index.ts
- **Verification:** build and tests pass
- **Committed in:** 7a9ebed

**2. [Rule 1 - Bug] The password change would have logged the user out**
- **Found during:** Task 2
- **Issue:** `/auth/change-password` bumps `token_version`. Calling it and ignoring the response leaves a dead access token in memory, and the next request gets 401 `session_revoked`.
- **Fix:** SettingsPage stores `res.access_token` with `setAccessToken` and dispatches `setUser(res.user)`. The server already rotates the refresh cookie. Error `detail` is shown so `password_too_short` and `password_reused` reach the user. The client min length is 10, matching the service.
- **Files modified:** ui/src/pages/SettingsPage/SettingsPage.tsx
- **Committed in:** 7a9ebed

**3. [Rule 3 - Blocking] One ESLint error in an existing test**
- **Found during:** Task 3
- **Issue:** `@typescript-eslint/no-unused-vars` on `_obj` in AttachmentsPanel.test.tsx made `npm run lint` exit 1.
- **Fix:** typed the mock with `vi.fn<(obj: Blob | MediaSource) => string>(() => ...)`.
- **Committed in:** ad53d9d

---

**Total deviations:** 3 auto-fixed (2 bugs, 1 blocking)
**Impact on plan:** All three are needed for correct behavior or a green lint. There is no scope creep.

## Issues Encountered

- `ui/node_modules` is a real directory (created 13:58, before this plan) and `ui/node_modules.nosync` is empty. I left both alone, per the project rule, and logged it in `deferred-items.md`.
- `npm audit` shows 23 advisories (8 high) that were already in the tree. The lint toolchain adds only a moderate, dev-only `minimatch` advisory. Logged as deferred.
- I didn't check whether a local `api/.env` affects the export, because `.env` files must not be read. The schema contains no settings values I'm aware of, and the CI contract job runs without a `.env`, so it would catch any difference.

## Known Stubs

None. The `modal.info` temp-password reveal is a planned interim UI, replaced in 01-08. It is not a stub: it shows real data.

## Threat Flags

None. No new network surface. The workflow keeps `permissions: contents: read` and uses no secrets (T-01-21). The contract job closes T-01-22. `openapi.json` has no csp-report path (T-01-23). The D-39 pins plus `npm ci` cover T-01-SC.

## User Setup Required

None. No external service configuration is required.

## Next Phase Readiness

- 01-06 adds `PATCH /users/{id}/role` and recovery. Afterwards, run export + codegen and commit both files, or the contract job fails. PLAT-02 is closed by 01-06.
- 01-07 and 01-08 can build on `useChangePasswordMutation`, `useResetPasswordMutation`, `useReactivateUserMutation`, `useCreateUserMutation` (it returns `temporary_password`) and `User.role` / `User.must_change_password`.
- CI has not run on GitHub yet. The first push to main will be its first real run.

## Self-Check: PASSED

- FOUND: api/src/export_openapi.py, api/openapi.json, ui/openapi-config.mjs, ui/src/shared/api/generated/trackerApi.ts, ui/src/entities/User/api/cacheTags.ts, ui/eslint.config.js
- FOUND commits: d91060b, 7a9ebed, ad53d9d (ancestors of HEAD)
- Plan verification on HEAD: lint 0 errors, vitest 17 passed, build 0 error TS, pytest 262 passed, ruff check + format clean, export + codegen + git diff --exit-code clean

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*
