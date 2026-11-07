---
phase: 01-secure-team-onboarding
plan: 04
subsystem: auth
tags: [jwt, token-version, revocation, lead-controls, last-lead, usernames, cli, mcp, sec-02, acct-03, sec-06, role-03]
status: complete

requires:
  - phase: 01-01
    provides: "users.token_version / role / must_change_password, uq_users_username_lower, UTCDateTime on api_tokens.last_used_at, BEGIN IMMEDIATE"
  - phase: 01-02
    provides: "cli seed production guard (kept)"
  - phase: 01-03
    provides: "core/errors.py codes, services/authz (require_lead, SYSTEM), user_service (create_user, change_password, get_user_by_username_ci), deps._authenticate, TemporaryPasswordResponse"
provides:
  - "JWT tv claim: create_access_token(..., token_version), create_refresh_token(..., token_version, jti=None); decode_token requires exp/iat/sub/tv and an int tv; TokenPayload.tv"
  - "core/deps.check_session(user, token_version): invalid_token / account_deactivated / session_revoked, shared by the access path and /auth/refresh"
  - "core/deps.TOKEN_TOUCH_INTERVAL (5 min), utcnow(), touch_api_token(row, now) -> bool; REST commits the touch at once, the MCP verifier reuses it"
  - "user_service.reset_password (lead-only, not self, temp password, must_change_password, tv += 1, revokes all live API tokens)"
  - "user_service.deactivate_user (lead-only, not self, last-lead guard, tv += 1) and reactivate_user (lead-only, no tv bump)"
  - "user_service._ensure_not_last_active_lead -> 409 last_lead"
  - "POST /api/v1/users/{user_id}/reset-password (reset_password, no body) -> TemporaryPasswordResponse"
  - "POST /api/v1/users/{user_id}/reactivate (reactivate_user) -> UserResponse; DELETE /api/v1/users/{user_id} (deactivate_user) is lead-only and guarded"
  - "auth_service.authenticate_user raises (invalid_credentials / account_deactivated) with a cached dummy Argon2 hash for unknown users"
  - "LoginRequest trims the username before the pattern check"
  - "CLI create-user --username --name --role lead|member and reset-password --username print a one-time temporary password; no --password option"
affects: [01-05, 01-06, 01-07, 01-08, 01-09, auth, users, mcp, cli, deploy, ui-error-map]

actuals:
  tokens: 13575     # chars/4 over the added/removed diff lines (54,301 chars)
  tasks: 3
  commits: 3        # git rev-list --count plan_head_before..plan_head_after
plan_head_before: edea1168ea88daec62a87b5a79302a4558bddd15
plan_head_after: e1b030b8b971a9975f3a8808d6ce3ea0fba99f6a

tech-stack:
  added: []
  patterns:
    - "One check_session for every JWT (access and refresh): inactive is reported before a tv mismatch"
    - "Revocation by version: anything that must log a user out everywhere bumps users.token_version; only a lead reset also revokes API tokens"
    - "Throttled write-through: a dependency that writes on a read path commits immediately, or the write is rolled back with the GET"
    - "CLI commands act as SYSTEM through user_service and map AppError to 'error: <detail> (code: <code>)' with exit 1"

key-files:
  created:
    - api/src/tests/test_sessions.py
    - api/src/tests/test_lead_controls.py
    - api/src/tests/test_usernames.py
    - api/src/tests/test_cli.py
  modified:
    - api/src/core/security.py
    - api/src/core/deps.py
    - api/src/api/v1/auth.py
    - api/src/api/v1/users.py
    - api/src/services/user_service.py
    - api/src/services/auth_service.py
    - api/src/mcp_server.py
    - api/src/cli.py
    - api/src/schemas/auth.py
    - api/src/schemas/user.py
    - deploy/scripts/deploy.sh
    - deploy/README.md

key-decisions:
  - "decode_token also rejects a non-integer tv (a bool or string), not just a missing one, so a crafted tv can't slip past the equality check"
  - "The last-lead 409 can't be reached over REST: an active-lead actor plus a different active-lead target always means at least two leads, and self is refused first (400). The guard is proven on the SYSTEM (CLI) route that 01-06 recovery uses"
  - "deactivate bumps token_version, so after reactivation the old JWTs stay dead (session_revoked) while API tokens work again; reactivate itself does not bump"
  - "UserCreateRequest/UserPatchRequest.username lost min_length=1 so an empty name reaches the service and gets 400 username_invalid instead of 422; login keeps 422 for empty/blank"
  - "deploy.sh's first-lead bootstrap captures the CLI's printed temporary password into the access file (the CLI no longer accepts --password)"

patterns-established:
  - "A test that needs the clock patches src.core.deps.utcnow (REST) or src.mcp_server.utcnow (MCP verifier)"
  - "CLI tests run python -m src.cli as a subprocess against a temp file DB built by python -m alembic upgrade head, with an explicit clean env"

requirements-completed: [SEC-02, ACCT-03, SEC-06, ROLE-03, SEC-01, ACCT-01]

coverage:
  - id: D1
    description: "Access and refresh JWTs carry tv; a mismatching tv is 401 session_revoked, an inactive user 401 account_deactivated, a token without tv (pre-phase) 401 invalid_token"
    requirement: SEC-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_access_token_without_tv_is_invalid"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_refresh_token_without_tv_is_invalid"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_non_integer_tv_is_invalid"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_future_tv_is_revoked"
        status: pass
    human_judgment: false
  - id: D2
    description: "A lead's reset returns a server-generated temporary password and kills the teammate's old access token, refresh cookie and skut_ token on REST and MCP; the lead can't supply a password, can't reset themselves, a member gets 403"
    requirement: SEC-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_tracer_reset_revokes_access_refresh_and_api_tokens"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_reset_takes_no_password_from_the_lead"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_reset_ignores_a_supplied_password"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_member_cannot_reset"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_lead_cannot_reset_self"
        status: pass
    human_judgment: false
  - id: D3
    description: "A self password change kills the user's other sessions and their own previous token, the returned token and its refresh cookie work, and API tokens keep working (ACCT-02 concurrency)"
    requirement: SEC-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_self_change_kills_other_sessions_but_keeps_api_tokens"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sessions.py#test_pending_user_old_token_dies_after_change"
        status: pass
    human_judgment: false
  - id: D4
    description: "A lead deactivates (204) and reactivates (200 UserResponse) users. While inactive, JWT and skut_ fail on REST and MCP; after reactivation the same skut_ token and password login work. Self is 400, member is 403, unknown is 404"
    requirement: ACCT-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_deactivate_blocks_jwt_and_api_token_then_reactivate_restores"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_cannot_deactivate_self"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_member_cannot_deactivate_or_reactivate"
        status: pass
    human_judgment: false
  - id: D5
    description: "The last active lead can't be deactivated (409 last_lead); inactive leads don't count"
    requirement: ROLE-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_single_lead_cannot_be_deactivated_by_another_route"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_two_leads_deactivate_one_then_the_second_is_409"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_inactive_lead_is_not_counted"
        status: pass
    human_judgment: false
  - id: D6
    description: "Deactivation keeps every ticket, assignee link, comment, watch, attachment and activity event byte-for-byte"
    requirement: ACCT-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_deactivation_keeps_tickets_comments_watches_attachments_history"
        status: pass
    human_judgment: false
  - id: D7
    description: "api_tokens.last_used_at is written at most once per 5 minutes per token by REST and MCP, and a GET persists the write"
    requirement: SEC-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_rest_touch_is_throttled_and_persisted_on_get"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_lead_controls.py#test_mcp_touch_is_throttled"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_lead_controls.py#test_touch_api_token_unit"
        status: pass
    human_judgment: false
  - id: D8
    description: "Login, MCP assignee and CLI lookups are case-insensitive and trimmed. Case-variant create/rename is 409, renaming to a variant of your own name works, blank usernames are 400 username_invalid, and a blank login is 422"
    requirement: SEC-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_usernames.py (21 cases)"
        status: pass
    human_judgment: false
  - id: D9
    description: "An unknown-username login runs exactly one Argon2 verify against the dummy hash and returns invalid_credentials. account_deactivated only comes after a correct password"
    requirement: SEC-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_usernames.py#test_unknown_user_runs_one_argon2_verify"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_usernames.py#test_deactivated_user_code_only_after_correct_password"
        status: pass
    human_judgment: false
  - id: D10
    description: "CLI create-user (--role lead|member) and reset-password (any case) print a 16-character one-time temporary password, take no --password, and map errors to 'error: ... (code: ...)' with exit 1"
    requirement: ACCT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_cli.py (9 cases, subprocess against an alembic-built file DB)"
        status: pass
    human_judgment: false
  - id: D11
    description: "deploy.sh first-lead bootstrap (only on an empty DB) captures the CLI temporary password into the access file"
    verification:
      - kind: other
        ref: "bash -n deploy/scripts/deploy.sh"
        status: pass
    human_judgment: true
    rationale: "Only runs against a fresh remote box over ssh; not exercised locally and not deployed in this plan"

duration: 10 min
completed: 2026-11-07
---

# Phase 1 Plan 04: Immediate Revocation, Lead Account Controls and Case-Insensitive Usernames Summary

**Every JWT now carries `tv = users.token_version`, checked by one `check_session` on both the access path and `/auth/refresh`. A lead's reset (`POST /users/{id}/reset-password`, no body) issues a server-generated temporary password, bumps the version and revokes every API token, so a stolen refresh cookie or `skut_` token dies at once. Leads can now deactivate and reactivate users, and the last active lead can never be removed (409 `last_lead`). `last_used_at` writes are throttled to once per 5 minutes and persisted on GET routes. Login, MCP and CLI find usernames in any case without a timing tell, and the CLI never takes a password.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-11-07T02:49:26Z
- **Completed:** 2026-11-07T02:59:07Z
- **Tasks:** 3
- **Files modified:** 16 (4 created, 12 modified)

## Accomplishments

- **Token versioning (D-16, D-17):**
  - `decode_token` requires `exp`, `iat`, `sub` and an integer `tv`. Pre-phase JWTs are rejected once with `invalid_token`.
  - `check_session` reports inactive users before a version mismatch, so a deactivated user sees `account_deactivated`, not `session_revoked`.
  - `login`, `refresh` and `change_password` issue tokens with the current version.
- **Lead reset (D-11):** `user_service.reset_password` does five things:
  - checks `require_lead`;
  - returns 404 for an unknown user and 400 `cannot_reset_self` for the lead's own account;
  - generates a temporary password and sets `must_change_password`;
  - bumps `token_version`;
  - revokes every live API token with one bulk `UPDATE`.

  The route takes no request body (checked in OpenAPI), so a lead cannot pick the password.
- **Deactivate and reactivate:**
  - `deactivate_user` is lead-only. It refuses self (400) and the last active lead (409), sets `is_active=False` and bumps the version.
  - `reactivate_user` restores access without a version bump. Old API tokens work again; old JWTs stay dead.
  - No user rows other than the user's own are touched (the snapshot test compares six tables).
- **Throttle (D-18):** `touch_api_token` + `TOKEN_TOUCH_INTERVAL`.
  - The REST API-token branch commits the touch immediately. It used to be flushed and then discarded on GETs.
  - The MCP verifier no longer commits on every call.
- **Case-insensitive usernames (D-19, SEC-06):**
  - `authenticate_user` uses `get_user_by_username_ci`.
  - An unknown user runs one Argon2 verify against a cached dummy hash, and unknown/wrong share `invalid_credentials`.
  - `LoginRequest` trims before its pattern check.
  - MCP `_resolve_usernames` uses the helper with `active_only=True`.
  - No `User.username ==` remains in services, routers, the CLI or MCP.
- **CLI (D-04, D-10):** `create-user --username --name --role` and `reset-password --username` go through `user_service` as `SYSTEM` and print the temporary password once. Errors print `error: <detail> (code: <code>)` and exit 1. `seed` lookups use the helper, and its production guard is unchanged.

## Task Commits

1. **Task 1 (tracer): lead reset kills every session; tv claim on access and refresh** - `44c479e` (feat)
2. **Task 2: lead deactivate/reactivate with last-lead guard; throttled token touch** - `1d1f004` (feat)
3. **Task 3: case-insensitive usernames at every lookup; CLI prints temp passwords** - `e1b030b` (feat)

**Tracer gate:** auto mode is off, `human_verify_mode` is `end-of-phase`, and the tracer's verify is automated-only. Task 1's verify was re-run after formatting (`test_sessions.py` 13 passed, full suite 218 passed) before Task 2 started.

## Files Created/Modified

- `api/src/core/security.py`: `tv` claim, `token_version` parameters, `decode_token` requires `tv`
- `api/src/core/deps.py`: `check_session`, `TOKEN_TOUCH_INTERVAL`, `utcnow`, `touch_api_token`; the JWT branch calls `check_session`; the API-token branch commits the throttled touch
- `api/src/api/v1/auth.py`: tokens carry `user.token_version`; `refresh` calls `check_session`; `login` relies on `authenticate_user` raising
- `api/src/api/v1/users.py`: `reset_password` and `reactivate_user` routes; `deactivate_user` calls the service
- `api/src/services/user_service.py`: `reset_password`, `_ensure_not_last_active_lead`, `deactivate_user`, `reactivate_user`
- `api/src/services/auth_service.py`: raising `authenticate_user`, `_dummy_hash`
- `api/src/mcp_server.py`: verifier uses `touch_api_token`; `_resolve_usernames` uses `get_user_by_username_ci`
- `api/src/cli.py`: new `create-user` / `reset-password` shape over `user_service`; `seed` lookups case-insensitive
- `api/src/schemas/auth.py`: `LoginRequest` username trim validator
- `api/src/schemas/user.py`: username `min_length` removed on create/patch (blank names get `username_invalid`)
- `deploy/scripts/deploy.sh`, `deploy/README.md`: first-lead bootstrap and the manual create-user line match the new CLI
- Tests: `test_sessions.py` (13), `test_lead_controls.py` (12), `test_usernames.py` (21), `test_cli.py` (9)

## Decisions Made

See `key-decisions` in the frontmatter. The one that matters for later plans: the REST API can never return `last_lead` from DELETE, because self-deactivation is refused first. The 409 matters for the SYSTEM path and for 01-05's role changes (demoting the last lead), which should call `_ensure_not_last_active_lead` the same way.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Blank usernames got a 422, not `username_invalid`**
- **Found during:** Task 3
- **Issue:** `UserCreateRequest.username` and `UserPatchRequest.username` had `min_length=1`, so `""` failed in Pydantic before the service could return 400 `username_invalid` (a plan truth).
- **Fix:** Removed `min_length` on both. `max_length=64` stays. Blank and whitespace-only names now reach `validate_new_username`.
- **Files modified:** `api/src/schemas/user.py`
- **Verification:** `test_usernames.py::test_create_blank_username_is_400`, `::test_rename_blank_username_is_400`
- **Committed in:** e1b030b

**2. [Rule 1 - Bug] `" lead "` could not sign in**
- **Found during:** Task 3
- **Issue:** `LoginRequest.username` has the pattern `^\S+$`, so padded input was a 422 before the trimmed lookup ran.
- **Fix:** A `mode="before"` validator strips the username, then the pattern and `min_length` apply. A blank login stays a 422, as the plan expects.
- **Files modified:** `api/src/schemas/auth.py`
- **Committed in:** e1b030b

**3. [Rule 3 - Blocking] deploy.sh bootstrap used the removed `--password`**
- **Found during:** Task 3
- **Issue:** `deploy/scripts/deploy.sh` creates the first admin with `create-user ... --password "$(cat)"`. That only runs when the DB has no users, but on a fresh box it would now fail.
- **Fix:**
  - The script runs `create-user ... --role lead`, reads the `Temporary password (shown once):` line into the 0600 access file without printing it, and fails loudly if the line is missing.
  - `deploy/README.md`'s manual create-user line is updated the same way.
- **Files modified:** `deploy/scripts/deploy.sh`, `deploy/README.md`
- **Verification:** `bash -n` passes. Not run remotely (no deploy in this plan).
- **Committed in:** e1b030b

**4. [Rule 2 - Hardening] Extra cases beyond the plan**
- `decode_token` rejects a non-integer `tv`.
- New tests:
  - a future `tv` is revoked;
  - reset leaves other users' tokens alone;
  - reset ignores a supplied password body;
  - reactivated users' old JWTs stay revoked;
  - MCP does not resolve deactivated users;
  - CLI rejects `--password` and an invalid role, and handles an unknown reset target.
- **Committed in:** 44c479e, 1d1f004, e1b030b

**5. [Note] Last-lead test shape**
- The plan's "two leads, deactivate one (204), then attempt the second (409)" can't run end-to-end over REST: the remaining lead is the only possible actor and gets 400 `cannot_deactivate_self` first.
- The test does the REST 204, then the REST 400, then the 409 on the SYSTEM route, and asserts `status_code == 409`.

**Total deviations:** 5 (2 bugs, 1 blocking, 1 hardening, 1 test-shape note)
**Impact on plan:** None on scope. Every planned name, route, code and verify command is delivered.

## Issues Encountered

- **Pre-phase sessions:** once this ships, every existing browser session is logged out once (D-17). The two production `skut_` tokens owned by andrew are unaffected: API tokens are not version-checked and are revoked only by a lead reset.
- **UI still lags (owned by 01-07/01-08):** the Users page has no reset or reactivate buttons yet and doesn't show `session_revoked` copy. Do not deploy before those plans.
- **`main.py` first-run hint** still shows the stale `create-user` syntax. Plan 01-06 owns that line.
- **Requirements:** `requirements.ready-ids` reports 0/6 ready. Each ID is also declared by a later sibling plan, so REQUIREMENTS.md was not marked.

## Known Stubs

None.

## Threat Flags

None. The new routes (`reset-password`, `reactivate`) are covered by T-01-15/16/17. The deploy.sh change keeps the existing 0600 access-file pattern and never prints the password.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- 01-05 (roles) should call `_ensure_not_last_active_lead` before demoting a lead, and bump `token_version` if a role change must end sessions.
- 01-06 (CLI recovery) can call `user_service` as `SYSTEM`. `create-user`/`reset-password` already have the final shape; only the `main.py` hint and any `set-role` command remain.
- 01-07/01-08 (UI) should map `session_revoked`, `account_deactivated`, `last_lead`, `cannot_deactivate_self` and `cannot_reset_self`, and show the reset response's `temporary_password` once.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **262 passed**.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `cd ui && npm test && npm run build`: 17 passed, build OK.
- Acceptance greps, all PASS:
  - Task 1:
    - `"tv"` in `_encode` and `"require": ["exp", "iat", "sub", "tv"]` in `decode_token`;
    - `check_session` is defined in deps and called by `refresh`;
    - the reset-password route is in OpenAPI.
  - Task 2:
    - `deactivate_user`, `reactivate_user`, `_ensure_not_last_active_lead` and `last_lead` are in `user_service`;
    - the reactivate route exists;
    - `TOKEN_TOUCH_INTERVAL` and `touch_api_token` are in deps, and `mcp_server` imports `touch_api_token`.
  - Task 3:
    - `auth_service` uses `get_user_by_username_ci` and `_dummy_hash`;
    - no `User.username ==` in services, `api/v1`, `cli.py` or `mcp_server.py`;
    - `create-user --help` lists `--role` and not `--password`.

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*

## Self-Check: PASSED

- Files: test_sessions.py, test_lead_controls.py, test_usernames.py, test_cli.py all present.
- Commits: 44c479e, 1d1f004 and e1b030b are ancestors of HEAD.
