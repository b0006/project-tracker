---
phase: 01-secure-team-onboarding
plan: 06
subsystem: auth
tags: [roles, authz, mcp, cli, layering, contract, role-01, role-02, role-03, acct-02, plat-02, d-03, d-04, d-08, d-09, d-15, d-16, d-31]
status: complete

requires:
  - phase: 01-03
    provides: "user_service (create/change/update_profile), authz.require_lead + SYSTEM, AppError family, _actor password_change_required gate"
  - phase: 01-04
    provides: "reset_password, deactivate_user, reactivate_user, _ensure_not_last_active_lead (409 last_lead)"
  - phase: 01-05
    provides: "export_openapi + npm run codegen contract, generated trackerApi.ts, CI contract job"
provides:
  - "user_service.set_role(db, *, actor, user_id, role): require_lead -> not_found -> role_invalid -> last-lead guard on demotion; no token_version bump"
  - "PATCH /api/v1/users/{user_id}/role (handler set_user_role), RoleChangeRequest {role: 'lead'|'member'} in the schema"
  - "Generated hook useSetUserRoleMutation (arg { userId, roleChangeRequest })"
  - "cli set-role --username --role (SYSTEM actor, case-insensitive lookup)"
  - "Package api/src/mcp_server/: server (mcp, ToolError, mcp_adapter, build_mcp_app), auth (ApiTokenVerifier, _token_user_id, _actor), serializers, tools/tickets (10 tools), tools/users (set_user_role, set_user_active)"
  - "mcp_adapter: AppError -> ToolError('<detail> (code: <code>)') around all 12 tools"
  - "services.comment_service (add_comment, edit_comment, delete_comment) and services.search_service (fts_escape, search, search_ticket_ids)"
  - "test_authz_matrix.py (LEAD_ONLY_REST, LEAD_ONLY_MCP), test_layering.py, 12-tool name test"
affects: [01-07, 01-08, 01-09, mcp, cli, ui-users]

actuals:
  tokens: 14700    # chars/4 over added/removed diff lines (58,787 chars), rename shown as delete+add
  tasks: 3
  commits: 3       # git rev-list --count plan_head_before..plan_head_after
plan_head_before: be8232a1ab4f122bd0e7f4d2cf0af9a29de6aa43
plan_head_after: 5f533a788125a31524c1659aab97c51247756bba

tech-stack:
  added: []
  patterns:
    - "Authorization before existence and before validation, in the service: a member gets 403 forbidden for a missing id or a bad value, the same on REST and MCP"
    - "MCP tools are `@mcp.tool()` over `@mcp_adapter`; tools and `_actor` raise AppError (or ToolError for tool-only messages) and the adapter is the one translation"
    - "Patch the MCP identity at `src.mcp_server.auth._token_user_id` (and `src.mcp_server.auth.utcnow`); the package deliberately does not re-export `_token_user_id`"
    - "Adapters (REST, MCP, CLI) own commit(); services flush only, enforced by test_layering"

key-files:
  created:
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/server.py
    - api/src/mcp_server/auth.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/tools/__init__.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/tools/users.py
    - api/src/services/comment_service.py
    - api/src/services/search_service.py
    - api/src/tests/test_authz_matrix.py
    - api/src/tests/test_layering.py
  modified:
    - api/src/services/user_service.py
    - api/src/services/__init__.py
    - api/src/schemas/user.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/users.py
    - api/src/api/v1/comments.py
    - api/src/api/v1/search.py
    - api/src/cli.py
    - api/src/main.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - api/src/tests/test_mcp.py
    - api/src/tests/test_forced_change.py
    - api/src/tests/test_accounts.py
    - api/src/tests/test_usernames.py
    - api/src/tests/test_lead_controls.py
    - _docs/MCP-SETUP.md
  deleted:
    - api/src/mcp_server.py

key-decisions:
  - "RoleChangeRequest.role is a str carrying enum [lead, member] in the JSON schema, not a Literal: the generated TS type is still 'lead' | 'member', but the value is validated in set_role after require_lead, so a member gets 403 forbidden (not 422) for a bad role, matching MCP (ROLE-02 ordering)"
  - "update_profile now checks require_lead before the existence lookup when the id is not the caller's own, so a member gets 403 for a missing id (ROLE-02 empty); a lead still gets 404"
  - "The MCP user tools call require_lead before looking up the username, so a member gets forbidden (not not_found) for an unknown username; the service still runs its own check"
  - "auth._actor raises AuthenticationError / PasswordChangeRequiredError instead of ToolError, so auth.py does not import server.py; through mcp_adapter the model sees the same text as before ('Not authenticated: ...', 'Password change required: ... (code: password_change_required)')"
  - "search_service has two read functions: search (snippet hits for REST) and search_ticket_ids (deduplicated best-first ids for MCP). One merged function could not keep both outputs identical"
  - "Editing someone else's comment is now ForbiddenError('forbidden', 'Not your comment'): still 403 with the same detail, the body gains code: forbidden"

patterns-established:
  - "New lead-only operation: require_lead first in the service, add a row to LEAD_ONLY_REST and/or LEAD_ONLY_MCP in test_authz_matrix.py"
  - "New MCP tool: put it in mcp_server/tools/<area>.py under @mcp.tool() @mcp_adapter, re-export it from mcp_server/__init__.py, and update the 12-name set in test_mcp.py"

requirements-completed: [PLAT-02]   # ROLE-01..03 are shared with 01-08 and ACCT-02 with 01-07; they stay open until those plans finish

coverage:
  - id: D1
    description: "A lead changes a role via PATCH /users/{id}/role, MCP set_user_role or cli set-role; no token_version bump and the next request sees the new role"
    requirement: ROLE-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_lead_promotes_and_demotes"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_role_change_keeps_the_session_and_applies_on_the_next_request"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_mcp_set_user_role_returns_the_user_with_the_new_role"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_cli_set_role_lead_promotes_a_member"
        status: pass
    human_judgment: false
  - id: D2
    description: "A member gets 403 forbidden on all 6 lead-only REST operations and (code: forbidden) on set_user_role and set_user_active; missing user is 404 for a lead and 403 for a member; forbidden wins over role validation on both surfaces"
    requirement: ROLE-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_member_is_forbidden_on_rest, test_lead_is_allowed_on_rest, test_missing_user_is_404_for_a_lead_and_403_for_a_member"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_member_is_forbidden_on_mcp, test_member_is_forbidden_on_mcp_for_a_missing_user, test_lead_gets_not_found_on_mcp_for_a_missing_user"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_invalid_role_is_forbidden_for_a_member_and_400_for_a_lead, test_mcp_invalid_role_is_forbidden_for_a_member_and_role_invalid_for_a_lead"
        status: pass
    human_judgment: false
  - id: D3
    description: "The last active lead cannot be demoted on REST (409 last_lead), MCP (last_lead ToolError) or the CLI (exit 1); with two leads a self-demotion works; cli set-role --role lead always works"
    requirement: ROLE-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_last_lead_cannot_demote_themselves_on_rest, test_last_lead_cannot_demote_themselves_on_mcp, test_lead_may_demote_themselves_while_another_lead_exists"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_cli_refuses_to_demote_the_last_lead, test_cli_set_role_unknown_user_fails"
        status: pass
    human_judgment: false
  - id: D4
    description: "MCP is the src/mcp_server/ package; all 12 tools go through mcp_adapter; exactly 12 tools, none creates users or resets passwords; set_user_active deactivates/reactivates; the SDK is not shadowed"
    requirement: ACCT-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_twelve_and_never_handle_passwords"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_authz_matrix.py#test_mcp_set_user_active_deactivates_and_reactivates, test_mcp_set_user_active_refuses_self"
        status: pass
      - kind: other
        ref: "cd api/src && ../.venv/bin/python -c \"import sys; sys.path.insert(0, '.'); import mcp.server.mcpserver\"; grep -c @mcp_adapter tools/*.py totals 12"
        status: pass
    human_judgment: false
  - id: D5
    description: "Comments and search go through comment_service and search_service from REST and MCP; services never commit; mcp_server never imports src.api"
    requirement: PLAT-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_layering.py"
        status: pass
      - kind: unit
        ref: "cd api && .venv/bin/python -m pytest -q (323 passed, incl. existing comment/search tests in test_phase2.py and test_mcp.py)"
        status: pass
    human_judgment: false
  - id: D6
    description: "api/openapi.json and trackerApi.ts include set_user_role / useSetUserRoleMutation (plus resetPassword, reactivateUser); two export+codegen runs are identical and the committed contract has no drift; UI build is green"
    requirement: PLAT-02
    verification:
      - kind: other
        ref: "export + codegen twice, shasum equal; export + codegen + git diff --exit-code clean on 5f533a7; npm --prefix ui run build"
        status: pass
    human_judgment: false
  - id: D7
    description: "_docs/MCP-SETUP.md (Russian) lists set_user_role and set_user_active as lead-only, says 12 tools, and says accounts and password resets are web-only"
    requirement: ACCT-02
    verification: []
    human_judgment: true
    rationale: "Prose quality and Russian wording are a human read; only the presence of the tool names is grep-checked"

duration: 8min
completed: 2026-11-07
---

# Phase 1 Plan 06: Roles, MCP Package and Shared Comment/Search Services Summary

**A lead now changes roles over `PATCH /users/{id}/role`, the MCP `set_user_role` tool or `cli set-role`. Members get the same `forbidden` refusal on REST and MCP, and the last active lead can't be demoted on any of them. MCP is now the `src/mcp_server/` package: 12 tools, all behind one `mcp_adapter`, including the new lead-only `set_user_active`. Comment writes and search go through `comment_service` and `search_service`.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-11-07T03:15Z
- **Completed:** 2026-11-07T03:23Z
- **Tasks:** 3
- **Files modified:** 28 (11 created, 16 modified, 1 deleted)

## Accomplishments

- `user_service.set_role` checks things in this order: `require_lead`, then `not_found`, then `role_invalid`, then the last-lead guard on demotion. It does not bump `token_version`. It is wired to REST (`set_user_role`), MCP and a `set-role` CLI command that runs as `SYSTEM`.
- `test_authz_matrix.py` (D-09) holds 6 lead-only REST rows and 2 MCP tools. It covers member refusal, lead success, 404-vs-403 for a missing user, forbidden winning over validation, the last-lead guard on all three surfaces, and a role change keeping the session.
- `api/src/mcp_server.py` is split into `server`, `auth`, `serializers`, `tools/tickets` and `tools/users`. `main.py`'s import is unchanged, and so are the `/mcp` mount, the lifespan and the token-path log filters.
- A test pins the tool set to exactly 12 names, none of which creates users or resets passwords (D-15).
- `comment_service` (flush-only) and `search_service` are shared by REST and MCP. MCP no longer imports `api/v1/search.py`. `test_layering.py` checks both rules with `ast`.
- The contract was regenerated: `useSetUserRoleMutation` is in the generated client. `main.py`'s first-run hint now shows the real `create-user --username --name --role lead` syntax.
- `_docs/MCP-SETUP.md` (Russian) documents the two lead-only tools and says that accounts and resets are web-only.

## Task Commits

1. **Task 1 (tracer): roles over REST, MCP and CLI with the last-lead guard.** `e6702ef` (feat). Tracer gate: every `<verify>` re-ran green before expanding: 33 matrix tests, 298 total, stable contract, UI build.
2. **Task 2: MCP package split + set_user_active.** `f1963f5` (refactor)
3. **Task 3: comment_service and search_service.** `5f533a7` (refactor)

## Files Created/Modified

- `api/src/services/user_service.py`: adds `set_role`. `update_profile` now checks authorization before existence.
- `api/src/schemas/user.py`: adds `RoleChangeRequest`.
- `api/src/api/v1/users.py`: adds `PATCH /{user_id}/role`.
- `api/src/cli.py`: adds `set-role`.
- `api/src/main.py`: first-run hint.
- `api/src/mcp_server/*`: the package. `api/src/mcp_server.py` is deleted (git records it as a rename to `tools/tickets.py`).
- `api/src/services/comment_service.py` and `api/src/services/search_service.py`: new. `api/v1/comments.py` and `api/v1/search.py` are now thin adapters.
- Tests: `test_authz_matrix.py` and `test_layering.py` are new. Five test files had only their patch targets retargeted, and `test_mcp.py` gained the 12-name test.
- `api/openapi.json` and `ui/src/shared/api/generated/trackerApi.ts`: regenerated.
- `_docs/MCP-SETUP.md`: updated.

## Decisions Made

See `key-decisions` in the frontmatter. Two matter for 01-08:

- The UI's role switch calls `useSetUserRoleMutation({ userId, roleChangeRequest: { role } })`.
- `last_lead` (409) and `forbidden` (403) are the codes to map.

D-31 @mention answer: no @mention parsing exists anywhere in `api/src` or `ui/src`. A grep for `mention` and `@`-handle patterns, outside the generated client, finds only one test string in `test_phase2.py` that contains the word "mentions".

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] Forbidden-before-validation for the role body**
- **Found during:** Task 1
- **Issue:** With `role: Literal["lead","member"]`, Pydantic would return 422 to a member who sends a bad role, while MCP returns `forbidden`. That breaks the ROLE-02 ordering truth.
- **Fix:** `role: str` with `json_schema_extra={"enum": ["lead","member"]}`. The generated TS type is unchanged (`"lead" | "member"`), and `set_role` validates after `require_lead`.
- **Files modified:** `api/src/schemas/user.py`
- **Verification:** `test_invalid_role_is_forbidden_for_a_member_and_400_for_a_lead` and its MCP twin
- **Commit:** e6702ef

**2. [Rule 1 - Bug] Member got 404, not 403, for PATCH on a missing user**
- **Found during:** Task 1 (the ROLE-02 empty truth)
- **Issue:** `update_profile` looked the user up before `require_lead`.
- **Fix:** It now checks `require_lead` first whenever `user_id != actor.id`.
- **Files modified:** `api/src/services/user_service.py`
- **Verification:** `test_missing_user_is_404_for_a_lead_and_403_for_a_member[PATCH /api/v1/users/{other}]`
- **Commit:** e6702ef

**3. [Rule 1 - Bug] MCP user tools leaked not_found to members**
- **Found during:** Task 1
- **Issue:** The tool resolves the username before calling the service, so a member asking about an unknown name got `not_found`.
- **Fix:** `require_lead(me)` runs before the lookup. The service check stays.
- **Files modified:** `api/src/mcp_server.py`, then `api/src/mcp_server/tools/users.py`
- **Verification:** `test_member_is_forbidden_on_mcp_for_a_missing_user`
- **Commit:** e6702ef, f1963f5

**4. [Rule 3 - Blocking] Two extra test files patched the old module**
- **Found during:** Task 2
- **Issue:**
  - `test_accounts.py` and `test_usernames.py` also patched `m._token_user_id`;
  - `test_lead_controls.py::test_mcp_touch_is_throttled` patched `m.utcnow`, which now lives in `auth`.
- **Fix:** Retargeted to `src.mcp_server.auth._token_user_id` / `src.mcp_server.auth.utcnow`. Only the patch target changed, not the test intent.
- **Files modified:** `api/src/tests/test_accounts.py`, `api/src/tests/test_usernames.py`, `api/src/tests/test_lead_controls.py`
- **Commit:** f1963f5

**5. [Rule 3 - Blocking] auth.py cannot raise server.ToolError without importing server**
- **Found during:** Task 2
- **Fix:** `_actor` raises `AuthenticationError` / `PasswordChangeRequiredError`. `mcp_adapter` turns them into the same model-visible text; the not-authenticated message now also ends in `(code: not_authenticated)`.
- **Files modified:** `api/src/mcp_server/auth.py`
- **Commit:** f1963f5

**6. [Rule 3 - Shape] search_service exposes `search_ticket_ids` next to `search`**
- **Found during:** Task 3
- **Issue:** REST returns per-row snippet hits (each kind capped at `limit`, with total = combined length). MCP returns tickets deduplicated by their best rank over all comments. Deriving one from the other changes MCP results in edge cases.
- **Fix:** Two read functions in one service, with the SQL unchanged.
- **Commit:** 5f533a7

---

**Total deviations:** 6 auto-fixed (2 bugs, 1 correctness, 3 blocking/shape)
**Impact:** All six are needed for the plan's own truths (ROLE-02 ordering and empty cases) or for the split itself. The API surface is the planned one.

## Issues Encountered

None.

## Known Stubs

None.

## Deferred / Notes for Later Plans

- `CLAUDE.md` and `.claude/CLAUDE.md` still name `api/src/mcp_server.py` and "everyone is admin". The architecture/doc refresh in 01-09 should update them to the `src/mcp_server/` package and the lead/member roles.
- D-36 is unchanged: any member may still delete comments (`comment_service.delete_comment` has no author check). It is recorded for `docs/ARCHITECTURE.md` in 01-09.

## Next Phase Readiness

- 01-07 (forced change / account UI) can rely on unchanged MCP gating. The pending-user matrix in `test_forced_change.py` now also covers `set_user_role` and `set_user_active`.
- 01-08 (Users page) has `useSetUserRoleMutation`, `useResetPasswordMutation` and `useReactivateUserMutation` in the generated client.

## Self-Check: PASSED

- All 11 created files exist; `api/src/mcp_server.py` is gone.
- Commits e6702ef, f1963f5 and 5f533a7 are ancestors of HEAD.
- Backend: 323 passed. Ruff check and format are clean.
- Contract: export + codegen gives no diff.
- UI: `npm --prefix ui run build` is green; tests (17) and lint (0 errors) were checked after Task 1.
