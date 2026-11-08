---
phase: 04-github-automation-and-background-worker
plan: 02
subsystem: auth
tags: [github, system-user, auth, rosters, cli, mcp, d-18]

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: users.is_system and the migration 0012 github system user row"
provides:
  - user_service.github_system_user (get-or-create, found by is_system)
  - "github" reserved for new usernames; get_user_by_username_ci(exclude_system=True)
  - user_service._refuse_system and the 409 system_user code
  - is_system refusals in check_credentials, check_session, _resolve_api_token, the MCP verifier and _actor
  - is_system exclusions in GET /users, GET /users/{id}, assignee validation, MCP whoami / _resolve_usernames, mentions, team_query_service and report_service rosters
affects: [04-03, 04-05, 04-22, github-webhook, worker, friday-job, users-ui]

actuals:
  tokens: 9200
  tasks: 2
  commits: 2
plan_head_before: 8e9d241c2f3c6770e45e1054280e731e14eaec3c
plan_head_after: 37d47e7ae5b4bbfbc973606adb4ed16594c36c1e

tech-stack:
  added: []
  patterns:
    - "The system user is invisible by default: get_user_by_username_ci excludes is_system unless a uniqueness check or the CLI asks for it"
    - "_refuse_system runs right after the existing lookup, so require_lead still comes first"

key-files:
  created:
    - api/src/tests/test_github_system_user.py
  modified:
    - api/src/services/user_service.py
    - api/src/services/auth_service.py
    - api/src/core/deps.py
    - api/src/mcp_server/auth.py
    - api/src/core/errors.py
    - api/src/cli.py
    - api/src/api/v1/users.py
    - api/src/api/v1/tickets.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/services/mentions.py
    - api/src/services/team_query_service.py
    - api/src/services/report_service.py

key-decisions:
  - "A JWT or API token for the system user is refused with the deactivated-account code (401 account_deactivated), as the plan specified; login stays invalid_credentials, the same as an unknown user"
  - "The CLI looks users up with exclude_system=False so reset-password / set-role on github reach the service and fail with system_user, not a misleading not_found"
  - "create_user and update_profile check uniqueness with exclude_system=False, so a rename onto github-system is username_taken before the unique index fires"
  - "MCP set_user_role / set_user_active do not find the system user at all (not_found): the default lookup hides it, and there is no id-based MCP path"
  - "GET /users/{id} now raises NotFoundError (404 {detail, code: not_found}) instead of a bare HTTPException, for unknown ids as well as the system user"

requirements-completed: []

coverage:
  - id: D1
    description: "github_system_user is get-or-create, found by is_system (even after a rename), with the migration's values, and takes github-system when a human owns github"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_github_system_user_is_get_or_create_and_found_by_flag"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_github_system_user_takes_the_fallback_name_when_github_is_taken"
        status: pass
    human_judgment: false
  - id: D2
    description: "Login as github is invalid_credentials for any password, identical to an unknown user, and runs the dummy-hash verify"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_login_as_github_is_invalid_credentials_whatever_the_password"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_github_system_user.py#test_check_credentials_runs_the_dummy_hash_for_the_system_user"
        status: pass
    human_judgment: false
  - id: D3
    description: "A JWT and an API token for the system user are refused on REST; the MCP verifier and _actor refuse it"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_a_jwt_for_the_system_user_is_refused"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_an_api_token_for_the_system_user_is_refused_on_rest_and_mcp"
        status: pass
    human_judgment: false
  - id: D4
    description: "Lead PATCH, role, reset-password, deactivate and reactivate on the system user are 409 system_user and change nothing; a member still gets forbidden first; MCP admin tools cannot reach it"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_lead_admin_routes_refuse_the_system_user"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_a_member_still_gets_forbidden_first"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_mcp_admin_tools_cannot_reach_the_system_user"
        status: pass
    human_judgment: false
  - id: D5
    description: "github is reserved for new usernames and renames; the CLI create-user github is refused and reset-password / set-role exit 1 with system_user against the migrated row"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_new_accounts_can_never_be_named_github"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_renaming_a_user_to_github_is_refused"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_renaming_onto_the_fallback_system_name_is_taken"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_cli_refuses_the_system_user"
        status: pass
    human_judgment: false
  - id: D6
    description: "The system user is absent from GET /users (lead and member), 404 on GET /users/{id}, unassignable on REST create and patch, unresolvable over MCP (whoami, list_tickets, create_ticket), never mentioned, absent from team status (REST and MCP) and the report roster (expected, missing, create_missing_drafts)"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_users_list_never_shows_it_and_detail_is_404"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_it_cannot_be_assigned_on_rest"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_mcp_never_resolves_it"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_at_github_in_a_comment_notifies_nobody"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_team_status_has_no_github_person"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_system_user.py#test_report_roster_skips_it"
        status: pass
    human_judgment: false

duration: 6min
completed: 2026-11-08
status: complete
---

# Phase 4 Plan 02: The github System User Is Safe Summary

**The built-in `github` account now exists for attribution only. Nobody can sign in as it: login treats it as an unknown user, and JWT, API-token and MCP auth all refuse it. Leads and the CLI cannot give it a password or a role (409 `system_user`), and it never appears in the users list, the assignee checks, MCP teammates or username resolution, mentions, the team status or the Friday report roster. `user_service.github_system_user(db)` is the one way code gets the account.**

## Performance

- **Duration:** about 6 min
- **Started:** 2026-11-08T02:29:07Z
- **Completed:** 2026-11-08T02:35:00Z
- **Tasks:** 2 of 2
- **Files:** 13 (1 created, 12 modified)

## Accomplishments

- `user_service.github_system_user(db)` looks the account up by `is_system`, never by username. If there is none, it inserts one with migration 0012's values (`github`, or `github-system` when a human owns `github`) and flushes. Production gets the migration row; test DBs get the same row lazily.
- `"github"` is in `RESERVED_USERNAMES`. The error text explains why for each reserved name. `get_user_by_username_ci` hides the system user by default (`exclude_system=True`), so login, MCP username resolution and the MCP admin tools never find it. Uniqueness checks and the CLI opt out.
- `_refuse_system` raises 409 `system_user` ("The GitHub account is built in and can't be changed.") right after the lookup in `reset_password`, `deactivate_user`, `reactivate_user`, `set_role` and `update_profile`, so `require_lead` still comes first.
- `check_credentials` handles `is_system` exactly like a missing user: the same dummy-hash verify (so the timing matches) and the same `invalid_credentials`. `check_session`, `_resolve_api_token`, `ApiTokenVerifier` and `_actor` refuse it too, as defence in depth.
- `User.is_system.is_(False)` is now applied in `list_users`, `get_user` (404), `_validate_assignees`, MCP `whoami` and `_resolve_usernames` (including its "Valid usernames" list), `resolve_mentions`, `team_query_service._active_users` and `report_service._active_users` (expected count, missing list, `create_missing_drafts`).

## Task Commits

1. **Task 1: The built-in GitHub account can never sign in, hold a token or be given a password** - `c6271c9` (feat; tracer, RED and GREEN together, verified end to end before Task 2)
2. **Task 2: The built-in GitHub account never shows up as a teammate anywhere** - `37d47e7` (feat)

## Verification

- Backend: `pytest -q` 1109 passed (19 new tests in `test_github_system_user.py`). The listed suites passed (`test_cli`, `test_auth`, `test_lead_controls`, `test_team_status`, `test_reports_team`, `test_mentions`, `test_mcp`).
- `ruff@0.17.2 check` and `format --check` are clean.
- UI: vitest 636 passed (70 files) and ESLint is clean. There is no UI change, so `npm run build` was not re-run.
- OpenAPI: a fresh export is byte-identical to `api/openapi.json`, so no codegen was needed.
- Acceptance greps: `_refuse_system` appears 6 times in `user_service.py` (the definition plus 5 call sites), and `is_system` appears 23 times outside the tests (at least 10 were required).

## Decisions Made

See `key-decisions` in the frontmatter. The main one: a token for the system user is refused with `account_deactivated`, which is the plan's "same error as a deactivated account". Login stays `invalid_credentials`, so the login form never reveals that the account exists.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] CLI lookups would have hidden the system user behind `not_found`**
- **Found during:** Task 1
- **Issue:** The plan says the CLI "already goes through the service". But with the new `exclude_system=True` default, the CLI's `get_user_by_username_ci` would never find `github`, so `reset-password` and `set-role` would report `not_found` instead of `system_user`.
- **Fix:** `_reset_password` and `_set_role` look users up with `exclude_system=False`, so the service refuses with `system_user`.
- **Files modified:** api/src/cli.py
- **Commit:** c6271c9

**2. [Rule 2 - Correctness] Uniqueness checks must still see the system user**
- **Found during:** Task 1
- **Issue:** The default exclusion would make `create_user` and `update_profile` miss a clash with `github-system`. Only the unique index would catch it.
- **Fix:** Both pass `exclude_system=False`. Covered by `test_renaming_onto_the_fallback_system_name_is_taken`.
- **Files modified:** api/src/services/user_service.py
- **Commit:** c6271c9

**3. [Rule 1 - Bug] `GET /users/{id}` 404 had no `code`**
- **Found during:** Task 2
- **Issue:** The plan expects 404 `not_found`, but the route raised a bare `HTTPException`, whose body is `{detail}` with no `code`.
- **Fix:** It now raises `NotFoundError("not_found", "User not found.")`, for unknown ids and the system user alike. The OpenAPI schema did not change.
- **Files modified:** api/src/api/v1/users.py
- **Commit:** 37d47e7

**4. [Plan detail] CLI tests use a subprocess, not Typer's `CliRunner`**
- The plan says "CliRunner like `test_cli.py`", but `test_cli.py` actually runs `python -m src.cli` as a subprocess against an `alembic upgrade head` file DB. The new CLI test reuses those helpers, so it meets the real migration 0012 row.

## Known Stubs

None.

## Next Phase Readiness

- 04-03 (Friday job reminders) can rely on `report_service._active_users` excluding the system user, and still has to filter `is_system` in its own reminder query, as the plan's flagged assumption says.
- 04-05 starts crediting GitHub work with `user_service.github_system_user(db)` as the actor.
- The "System accounts" footnote on the Users page is UI work for 04-22. `GET /users` no longer returns the account, so that UI needs its own source if it wants to show it.
- GH-07 is not ticked: this plan covers only its safety half.

## Self-Check: PASSED

- FOUND: api/src/tests/test_github_system_user.py
- FOUND: c6271c9 (ancestor of HEAD)
- FOUND: 37d47e7 (ancestor of HEAD)
