---
phase: 01-secure-team-onboarding
plan: 03
subsystem: auth
tags: [accounts, roles, forced-password-change, errors, mcp, acct-01, acct-02, sec-01, role-02]
status: complete

requires:
  - phase: 01-01
    provides: "users.role / must_change_password / token_version, uq_users_username_lower, lead/member/pending fixtures, PENDING_PW, ruff 0.17.2"
  - phase: 01-02
    provides: "public POST /api/v1/csp-report (kept on the pending allow-list), Settings guard"
provides:
  - "core/errors.py: AppError, NotFoundError, ForbiddenError, ConflictError, BadRequestError, AuthenticationError, PasswordChangeRequiredError (stable codes)"
  - "main.py app_error_handler: every AppError -> {detail, code} with its status; 401 adds WWW-Authenticate: Bearer"
  - "services/authz.py: SystemActor, SYSTEM, Actor, is_lead, require_lead"
  - "services/user_service.py (flush-only): normalize_username, USERNAME_NEW_RE, validate_new_username, get_user_by_username_ci, check_new_password, create_user, change_password, update_profile"
  - "core/security.py: TEMP_PASSWORD_ALPHABET, generate_temp_password"
  - "core/deps.py: HTTPBearer(auto_error=False), _authenticate, get_current_user_allow_pending, get_current_user (refuses must_change_password)"
  - "POST /api/v1/auth/change-password (change_password): ChangePasswordRequest -> LoginResponse, rate-limited, rotated refresh cookie"
  - "POST /api/v1/users lead-only -> TemporaryPasswordResponse{user, temporary_password}; PATCH /api/v1/users/{id} self-or-lead, profile fields only"
  - "UserResponse.role and .must_change_password; UserCreateRequest.role; UserPatchRequest extra=forbid"
  - "MCP _actor refuses pending users with ToolError 'Password change required ... (code: password_change_required)'"
  - "test_forced_change.py: ALLOWED_FOR_PENDING + REST matrix (JWT and skut_ token) over app.routes + MCP matrix over list_tools()"
affects: [01-04, 01-05, 01-06, 01-07, 01-08, 01-09, auth, users, mcp, ui-error-map]

actuals:
  tokens: 9750     # chars/4 over the added/removed diff lines (39,009 chars)
  tasks: 2
  commits: 2       # git rev-list --count plan_head_before..plan_head_after
plan_head_before: 1bcc70dbac0e493191215046ce39c1fdedba470e
plan_head_after: 38304f55d166963748b5869a7cf3361ca5a00217

tech-stack:
  added: []
  patterns:
    - "Services raise AppError(code, detail); REST renders {detail, code} once in main.py; MCP maps to ToolError"
    - "get_current_user is the safe default; only /auth/me and /auth/change-password use get_current_user_allow_pending"
    - "Authorization lives in the service (require_lead), so REST, MCP and the CLI share it"
    - "Route matrices walk fastapi.routing.iter_route_contexts(app.routes): FastAPI 0.161 keeps included routers nested"

key-files:
  created:
    - api/src/core/errors.py
    - api/src/services/authz.py
    - api/src/services/user_service.py
    - api/src/tests/test_accounts.py
    - api/src/tests/test_forced_change.py
  modified:
    - api/src/main.py
    - api/src/core/deps.py
    - api/src/core/security.py
    - api/src/api/v1/auth.py
    - api/src/api/v1/users.py
    - api/src/schemas/auth.py
    - api/src/schemas/user.py
    - api/src/schemas/__init__.py
    - api/src/services/__init__.py
    - api/src/mcp_server.py
    - api/src/tests/test_phase2.py

key-decisions:
  - "FastAPI 0.161 keeps included routers as nested _IncludedRouter entries, so app.routes has no APIRoute for /api/v1. The REST matrix walks app.routes with the public fastapi.routing.iter_route_contexts"
  - "The 'username_invalid' rule is enforced in user_service, not the schema (UserCreateRequest.username is just 1..64), so clients get the code instead of a 422"
  - "Service rolls the session back after a flush IntegrityError before raising ConflictError('username_taken'), so the session is clean for any caller that catches it; still no commit in the service"
  - "Login failure is now AuthenticationError('invalid_credentials'); refresh failures use not_authenticated / invalid_token / account_deactivated. Exception text is no longer echoed into 401 details"
  - "MCP tools expose input_schema (not inputSchema) in mcp 2.3; MCPServer.call_tool raises the SDK ToolError, which the MCP matrix asserts on"

patterns-established:
  - "A new REST route or MCP tool joins the forced-change matrix automatically. The only exemption is ALLOWED_FOR_PENDING, and test_allow_list_names_real_routes keeps that list honest"

requirements-completed: [ACCT-01, ACCT-02, SEC-01, ROLE-02]

coverage:
  - id: D1
    description: "A lead creates an account and gets 201 {user, temporary_password}. The password is 16 chars from the no-look-alike alphabet, stored only as Argon2, and must_change_password is true"
    requirement: ACCT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_tracer_create_forced_change_then_work"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_phase2.py#test_users_list_and_create"
        status: pass
    human_judgment: false
  - id: D2
    description: "A member creating an account gets 403 {code: forbidden}; require_lead runs inside user_service.create_user"
    requirement: ROLE-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_member_cannot_create_accounts"
        status: pass
    human_judgment: false
  - id: D3
    description: "A duplicate username in any letter case returns 409 username_taken and leaves the first hash unchanged; an IntegrityError race also maps to 409"
    requirement: ACCT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_duplicate_username_any_case_is_409_and_keeps_first"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_create_race_integrity_error_is_409"
        status: pass
    human_judgment: false
  - id: D4
    description: "A pending user gets 403 password_change_required on every /api/v1 route outside ALLOWED_FOR_PENDING, by JWT and by skut_ API token, and a ToolError from every MCP tool. /auth/me still works"
    requirement: ACCT-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_forced_change.py (81 cases: test_pending_jwt_is_refused_everywhere, test_pending_api_token_is_refused_everywhere, test_pending_user_is_refused_by_every_mcp_tool, test_pending_user_can_still_read_me)"
        status: pass
    human_judgment: false
  - id: D5
    description: "POST /auth/change-password: a wrong current password returns 400 invalid_current_password; password_too_short, password_matches_username and password_reused are enforced; success clears the flag, bumps token_version and returns a fresh token and refresh cookie"
    requirement: SEC-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_wrong_current_password_is_400_not_401"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_policy_codes"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_password_matching_username_any_case"
        status: pass
    human_judgment: false
  - id: D6
    description: "PATCH /users/{id} accepts only username, name and avatar_color (password, is_active and role give 422). A member editing someone else gets 403. Renaming checks case-insensitive uniqueness, and an unchanged legacy username is not re-validated"
    requirement: SEC-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_patch_rejects_non_profile_fields"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_member_cannot_patch_another_user"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_legacy_username_can_still_edit_display_name"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_auth.py#test_avatar_color_set_and_clear"
        status: pass
    human_judgment: false
  - id: D7
    description: "The temporary password never appears in captured logs or activity event payloads"
    requirement: ACCT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_tracer_create_forced_change_then_work (caplog at DEBUG + ActivityEvent scan)"
        status: pass
    human_judgment: false
  - id: D8
    description: "GET /users orders active first, then by display name, then by id"
    requirement: SEC-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_accounts.py#test_list_order_active_then_name_then_id"
        status: pass
    human_judgment: false

duration: 6 min
completed: 2026-11-07
---

# Phase 1 Plan 03: Accounts, Forced Password Change and Self-Only Profile Edits Summary

**A lead creates an account and gets a 16-character temporary password back once; it is stored only as an Argon2 hash. The teammate is then refused (403 `password_change_required` / ToolError) on every REST route, every API-token request and every MCP tool until they set their own password through `POST /auth/change-password`. `PATCH /users/{id}` no longer accepts passwords and is limited to self or a lead. All domain errors now reach clients as `{detail, code}`.**

## Performance

- **Duration:** 6 min
- **Started:** 2026-11-07T02:39:33Z
- **Completed:** 2026-11-07T02:45:55Z
- **Tasks:** 2
- **Files modified:** 16 (5 created, 11 modified)

## Accomplishments

- **Error seam:** `core/errors.py` has no FastAPI import. `main.py`'s `app_error_handler` renders any `AppError` as `{detail, code}` and adds `WWW-Authenticate: Bearer` on 401. Auth failures now carry codes: `not_authenticated`, `invalid_token`, `account_deactivated`, `invalid_credentials`.
- **Lead-only create:** `user_service.create_user` runs `require_lead` first, then validates the username (`username_invalid`) and the role (`role_invalid`). A case-insensitive duplicate is `username_taken`, and so is a lost race caught as an `IntegrityError` at flush. It then generates the temporary password and sets `must_change_password=True`. The REST handler commits and returns `TemporaryPasswordResponse`.
- **Forced change:** `get_current_user` refuses pending users, so every route is safe by default. Only `GET /auth/me` and `POST /auth/change-password` use `get_current_user_allow_pending`. MCP `_actor` refuses pending users too.
- **Self password change:** `POST /auth/change-password`:
  - is rate-limited with `LOGIN_RATE_LIMIT`;
  - returns 400 `invalid_current_password` for a wrong current password, never a 401;
  - enforces `password_too_short`, `password_matches_username` (casefold) and `password_reused`;
  - on success, clears the flag, bumps `token_version`, and returns a new access token plus a rotated refresh cookie.
- **Account-takeover hole closed:** `UserPatchRequest` is `extra=forbid` with only `username`, `name` and `avatar_color`. `update_profile` requires self or a lead. A rename goes through `validate_new_username` and a case-insensitive uniqueness check, but an unchanged legacy username is not re-validated.
- **Proof matrix:** `test_forced_change.py` builds its cases from the live app and MCP server, giving 81 cases. These cover every gated `/api/v1` route (by JWT and by `skut_` token), all 10 MCP tools, the allowed `/auth/me`, and a guard that every `ALLOWED_FOR_PENDING` entry is a real route.

## Task Commits

1. **Task 1 (tracer): lead creates account, forced change in REST + MCP, then work** - `cb95df2` (feat)
2. **Task 2: gate proven on every route and tool; profile edits self-or-lead** - `38304f5` (feat)

**Tracer gate:** auto mode is off, `human_verify_mode` is `end-of-phase`, and the tracer's verify is automated-only. The Task 1 verify was re-run (`test_accounts.py` 12 passed, full suite 110 passed) before starting Task 2.

## Files Created/Modified

- `api/src/core/errors.py`: the `AppError` hierarchy and the code list
- `api/src/services/authz.py`: `SystemActor`, `SYSTEM`, `Actor`, `is_lead`, `require_lead`
- `api/src/services/user_service.py`: account lifecycle (flush-only)
- `api/src/core/deps.py`: `HTTPBearer`, `_authenticate`, the two dependencies; `AuthError` deleted
- `api/src/core/security.py`: `TEMP_PASSWORD_ALPHABET`, `generate_temp_password`
- `api/src/api/v1/auth.py`: `me` allows pending users, new `change_password` route, `AuthenticationError` codes
- `api/src/api/v1/users.py`: `create_user` and `patch_user` call the service; list order adds `id`
- `api/src/schemas/{auth,user,__init__}.py`: `UserResponse.role/must_change_password`, `ChangePasswordRequest`, `TemporaryPasswordResponse`, `UserCreateRequest.role`, strict `UserPatchRequest`
- `api/src/main.py`: `app_error_handler`
- `api/src/mcp_server.py`: the `_actor` pending gate
- `api/src/services/__init__.py`: exports `authz` and `user_service`
- Tests: `test_accounts.py` (new, 24 cases), `test_forced_change.py` (new, 81 cases), `test_phase2.py` (`test_users_list_and_create` now uses `lead_auth`)

## Decisions Made

See `key-decisions` in the frontmatter. The one with consequences for later plans: in FastAPI 0.161, `app.routes` no longer contains the included `APIRoute`s. Any test or tool that enumerates routes must walk `fastapi.routing.iter_route_contexts(app.routes)`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The route matrix had to walk nested routers**
- **Found during:** Task 2
- **Issue:** The plan says to iterate `APIRoute` in `app.routes`. In FastAPI 0.161, `app.routes` holds a single `_IncludedRouter` for `/api/v1`, so the matrix collected 0 routes (`test_matrix_is_not_empty` caught this).
- **Fix:** Iterate `fastapi.routing.iter_route_contexts(app.routes)` and keep the contexts whose `original_route` is an `APIRoute`. The matrix is still derived from `app.routes` and is not hand-written.
- **Files modified:** `api/src/tests/test_forced_change.py`
- **Commit:** 38304f5

**2. [Rule 3 - Blocking] The MCP tool schema attribute is `input_schema`**
- **Found during:** Task 2
- **Issue:** The plan refers to `inputSchema`. In mcp 2.3, `MCPServer.list_tools()` returns `Tool` objects with `input_schema`.
- **Fix:** The matrix reads `tool.input_schema`. Required args are filled as the plan specifies: integer 1, string "x", boolean True, array [].
- **Files modified:** `api/src/tests/test_forced_change.py`
- **Commit:** 38304f5

**3. [Rule 2 - Hardening] Allow-list guard plus extra negative cases**
- **Found during:** Task 2
- **Issue:** A stale `ALLOWED_FOR_PENDING` entry would go unnoticed. The plan also only listed `password` as a field to reject.
- **Fix:**
  - `test_allow_list_names_real_routes` checks that every allow-list entry exists;
  - `test_patch_rejects_non_profile_fields` also covers `is_active` and `role`;
  - `test_pending_api_token_can_read_me` was added;
  - a 404 `not_found` patch case was added.
- **Files modified:** `api/src/tests/test_forced_change.py`, `api/src/tests/test_accounts.py`
- **Commit:** 38304f5

**4. [Rule 2 - Security] 401 details no longer echo exception text**
- **Found during:** Task 1
- **Issue:** The old `AuthError(f"Invalid token: {exc}")` put PyJWT's exception text into the response body.
- **Fix:** All 401s now return fixed copy with a code (`invalid_token`, etc.).
- **Files modified:** `api/src/core/deps.py`, `api/src/api/v1/auth.py`
- **Commit:** cb95df2

**5. [Note] `# noqa: RUF001` on the `username_invalid` detail**
- The en dash in "Use 2–32 letters…" is the UI-SPEC copy, so ruff's ambiguous-character rule is suppressed on that one line.
- **Commit:** cb95df2

**Total deviations:** 5 (2 blocking test-mechanics fixes, 2 hardenings, 1 lint note)
**Impact on plan:** None on scope. Every planned name, route, code and verify command is delivered.

## Issues Encountered

- **The UI breaks until 01-07/01-08 ship (not deployed, no action now).**
  - The current Users-page create form still sends `password`. It is ignored, and the UI does not show the returned temporary password.
  - Settings "change password" still uses `PATCH /users/{id}` with `password`, which is now a 422.
  - Plans 01-07/01-08 own those UI changes. Do not deploy between this plan and those.
- `requirements.ready-ids` reports 0/4 ready, because ACCT-01, ACCT-02, SEC-01 and ROLE-02 are also declared by later sibling plans. REQUIREMENTS.md was not marked; the last declaring plan marks them.

## Known Stubs

None.

## Threat Flags

None. `POST /auth/change-password` is the only new surface. It is in the threat model as T-01-14 and is rate-limited.

## Next Phase Readiness

- 01-04 can add the `tv` claim check in `_authenticate` and `/auth/refresh`. `change_password` already bumps `token_version`, and `session_revoked` is reserved in `errors.py`.
- 01-04's lead reset and CLI should call `user_service` with `actor=SYSTEM` (CLI) or the lead, and should reuse `generate_temp_password` and `check_new_password`. The codes `cannot_reset_self`, `cannot_deactivate_self` and `last_lead` are reserved.
- The UI error map (01-07/01-08) reads `{detail, code}` and the code list in `core/errors.py`.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **203 passed**.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- Acceptance greps:
  - seven error classes in `errors.py`;
  - `exception_handler(AppError)` in `main.py`;
  - `HTTPBearer(auto_error=False)`, `get_current_user_allow_pending` and `PasswordChangeRequiredError` in `deps.py`, with no `class AuthError`;
  - no `.commit(` in `user_service.py`;
  - `"extra": "forbid"` with no password or is_active field on `UserPatchRequest`;
  - `patch_user` calls `update_profile`.

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*

## Self-Check: PASSED

- Files: errors.py, authz.py, user_service.py, test_accounts.py, test_forced_change.py all present.
- Commits: cb95df2 and 38304f5 are ancestors of HEAD.
