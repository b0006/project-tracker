---
phase: 08-sub-lead-ticket-assignment
plan: 02
subsystem: api
tags: [authz, pydantic, mcp, openapi, codegen, pytest]

requires:
  - phase: 08-sub-lead-ticket-assignment
    provides: "08-01: users.can_assign, authz.can_assign_others / ensure_assignment_allowed, sub_lead fixtures"
provides:
  - UserResponse.can_assign (raw flag) on /auth/me, GET /users, GET /users/{id}, PATCH /users/{id}
  - UserPatchRequest.can_assign (lead-only, optional, not nullable)
  - user_service.LEAD_ONLY_KEYS gate + flag write + ids-only INFO audit line
  - MCP whoami me.can_assign / me.can_assign_others; the rule in create_ticket / update_ticket docstrings and server instructions
  - the D-08 authorization matrix (sub-lead refusals, 72-case assignment table, SYSTEM, bulk, take)
  - api/openapi.json and the regenerated trackerApi.ts with can_assign
affects: [08-03 / 08-04 UI (selectCanAssignOthers reads UserResponse.can_assign; the Users row action PATCHes it), 08-05 docs and ADR 0026]

actuals:
  tokens: 8000
  tasks: 3
  commits: 3
plan_head_before: 2970ba3816400fbf833dcad33a7526addfd066b8
plan_head_after: b42e36afec7ac72b62e46345c0f7c9e1bb4b4026

tech-stack:
  added: []
  patterns:
    - "Lead-only profile keys: one tuple (LEAD_ONLY_KEYS) that forces require_lead even on the caller's own row"
    - "Assignment matrix as data: surfaces x actors x shapes with a single expected-refusal predicate"

key-files:
  created: []
  modified:
    - api/src/schemas/auth.py
    - api/src/schemas/user.py
    - api/src/services/user_service.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/server.py
    - api/src/tests/test_sub_lead.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Phase 8 08-02: GITHUB_IDENTITY_KEYS became LEAD_ONLY_KEYS = (github_login, send_invite, can_assign); require_lead runs before the lookup whenever any of them is in the changes, also on the caller's own row"
  - "Phase 8 08-02: the flag is written inside the existing profile savepoint only when it differs; the audit line is 'user %s can_assign set to %s by %s' (ids and the boolean only)"
  - "Phase 8 08-02: whoami me.can_assign_others comes from authz.can_assign_others(me), the same predicate the service rule uses"

patterns-established:
  - "A sub-lead row in every lead-only matrix table: a new lead-only route or tool added to LEAD_ONLY_REST / LEAD_ONLY_REST_BY_ID / LEAD_ONLY_MCP is automatically checked against a sub-lead too"

requirements-completed: [ROLE-SUB-01, ROLE-SUB-03, ROLE-SUB-04]
requirements-advanced: [ROLE-SUB-02, ROLE-SUB-06]

coverage:
  - id: D1
    description: "The lead turns can_assign on and off over REST; it applies on the user's next request with the same token"
    requirement: ROLE-SUB-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_tracer_the_lead_makes_a_sub_lead_who_may_then_assign_others"
        status: pass
    human_judgment: false
  - id: D2
    description: "A member or sub-lead cannot set or clear the flag on any row (own included); null is 422; POST /users ignores it; a role change keeps it"
    requirement: ROLE-SUB-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_a_member_cannot_make_themselves_a_sub_lead"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_a_sub_lead_cannot_remove_their_own_flag_or_grant_it"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_can_assign_null_is_422"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_create_user_ignores_can_assign"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_a_role_change_keeps_the_flag"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_missing_user_is_404_for_a_lead_and_403_for_a_member (can_assign row)"
        status: pass
    human_judgment: false
  - id: D3
    description: "UserResponse and MCP whoami expose the flag (raw) and the effective right; teammates stay {id, username, name}"
    requirement: ROLE-SUB-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_users_list_carries_can_assign"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_whoami_says_who_may_assign_others"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_timezone_surfaces.py#test_whoami_names_the_callers_zone_and_the_team_zone"
        status: pass
    human_judgment: false
  - id: D4
    description: "The rule on REST create / patch / bulk and MCP create_ticket / update_ticket for member, sub-lead and lead; SYSTEM passes; take unchanged"
    requirement: ROLE-SUB-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_assignment_rule (72 cases)"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_system_may_set_anyone_on_a_ticket"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_a_member_may_still_take_an_unassigned_ticket"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_mcp_update_ticket_refuses_a_member_reassigning_others"
        status: pass
    human_judgment: false
  - id: D5
    description: "Bulk is all-or-nothing for a member; a sub-lead's bulk applies every item"
    requirement: ROLE-SUB-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_bulk_is_all_or_nothing_for_a_member"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_bulk_by_a_sub_lead_applies_every_item"
        status: pass
    human_judgment: false
  - id: D6
    description: "A sub-lead is refused every lead-only REST route and MCP tool, and their own role change"
    requirement: ROLE-SUB-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_sub_lead_is_forbidden_on_rest"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_sub_lead_is_forbidden_on_rest_by_id"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_sub_lead_is_forbidden_on_mcp"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_sub_lead_cannot_change_their_own_role"
        status: pass
    human_judgment: false
  - id: D7
    description: "The OpenAPI schema and the generated client carry can_assign and are in sync"
    requirement: ROLE-SUB-06
    verification:
      - kind: integration
        ref: "export_openapi + codegen + git diff --exit-code (clean after every commit)"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-11-12
status: complete
---

# Phase 8 Plan 02: The sub-lead flag write, its exposure and the authorization matrix Summary

**The lead can now turn `can_assign` on or off with `PATCH /users/{id}`. Nobody else can, not even on their own row. Every user answer carries the raw flag, MCP `whoami` adds `me.can_assign` and `me.can_assign_others`, and the matrix proves the assignment rule on all five ticket surfaces. The full api suite passes: 5,629 tests.**

## Performance

- **Duration:** about 15 min (the full suite took 9 min 48 s in the background)
- **Started:** 2026-11-12T18:01Z
- **Completed:** 2026-11-12T18:16Z
- **Tasks:** 3
- **Files modified:** 9

## Accomplishments

- `UserResponse.can_assign: bool = False`. It is copied from the ORM row like the other plain fields, so `/auth/me`, `GET /users`, `GET /users/{id}`, the PATCH answer and `LoginResponse` all carry it.
- `UserPatchRequest.can_assign` follows the `TicketPatch` style. Leaving it out keeps the value, and an explicit null is a 422. `UserCreateRequest` has no such field, so `POST /users` ignores the key.
- In `user_service`, `LEAD_ONLY_KEYS = ("github_login", "send_invite", "can_assign")` gates `require_lead` before the lookup. That check runs on the caller's own row too.
  - The flag is written inside the existing savepoint, only when the value changes.
  - Each change logs one INFO line, `user %s can_assign set to %s by %s`, with the target id, the new value and the actor id.
  - `set_role` is untouched (D-11).
- MCP `whoami`: `me` gains `can_assign` (the raw flag) and `can_assign_others` (from `authz.can_assign_others(me)`). Teammates stay `{id, username, name}`.
- The `create_ticket` and `update_ticket` docstrings and the server instructions now state the rule, including Pitfall 6: a member who adds or removes only themselves must send the full current list.
- The matrix:
  - A `can_assign` row in `LEAD_ONLY_REST`.
  - Sub-lead refusal tests over `LEAD_ONLY_REST`, `LEAD_ONLY_REST_BY_ID` and `LEAD_ONLY_MCP`, plus their own role change over REST and MCP.
  - A 72-case `test_assignment_rule`: 3 update surfaces × 3 actors × 6 shapes, plus 2 create surfaces × 3 actors × 3 shapes.
  - SYSTEM through a direct `ticket_service.update_ticket` call, bulk all-or-nothing, and take.
- `api/openapi.json` and `trackerApi.ts` were regenerated. `can_assign` is on `UserResponse`, `UserPatchResponse` and `UserPatchRequest`, optional on the TS types. `npm --prefix ui run build` passes.

## Task Commits

1. **Task 1 (tracer): the lead makes a member a sub-lead over REST.** `42410261` (feat). The tracer gate passed: after the commit I re-ran the export and codegen, and `git diff --exit-code` was clean.
2. **Task 2: `whoami` and the MCP wording.** `ac243efc` (feat)
3. **Task 3: the authorization matrix.** `b42e36af` (test)

## Test results

- Targeted runs:
  - Task 1: 201 passed (sub_lead, authz_matrix, auth, user_contacts, user_timezone).
  - Task 2: 60 passed (sub_lead, timezone_surfaces, mcp, mcp_setup_doc).
  - Task 3: 240 passed (authz_matrix).
- **Full api suite:** 5,629 passed, 3 deselected (the load test), 0 failed, in 9 min 48 s. That is 135 more than 08-01's 5,494.
- ruff 0.17.2 `check` and `format --check` are clean.
- Contract: `export_openapi` plus `codegen` plus `git diff --exit-code` is clean at HEAD.
- **Mutation check (the table is not vacuous):** with `ensure_assignment_allowed` short-circuited, exactly 9 tests failed: the 8 member-refused cells (3 update surfaces × 2 shapes, plus 2 create surfaces × 1 shape) and the bulk all-or-nothing test. The file was restored from a scratch copy, and `git diff` showed no change.

## Files Created/Modified

- `api/src/schemas/auth.py`: `UserResponse.can_assign`.
- `api/src/schemas/user.py`: `UserPatchRequest.can_assign`.
- `api/src/services/user_service.py`: `LEAD_ONLY_KEYS`, the flag write, the audit line and a docstring paragraph.
- `api/src/mcp_server/tools/tickets.py`: the `whoami` fields and the three docstrings.
- `api/src/mcp_server/server.py`: one sentence in the instructions.
- `api/src/tests/test_sub_lead.py`: 7 REST flag tests (the tracer among them), 3 parametrized `whoami` cases and an MCP refusal test.
- `api/src/tests/test_authz_matrix.py`: the `can_assign` row, the sub-lead section, the assignment section, SYSTEM, bulk and take.
- `api/openapi.json` and `ui/src/shared/api/generated/trackerApi.ts`: regenerated, not hand-edited.

## Decisions Made

- The audit line logs `target.can_assign` after the write, which is the new value, as the plan asked.
- `whoami` returns `bool(me.can_assign)`, so a value never shows as `None` on a row that predates the column default.
- `actors` is a local fixture that takes all six user and auth fixtures. `request.getfixturevalue` on async fixtures fails under this pytest-asyncio setup ("Runner.run() cannot be called from a running event loop"), so the `whoami` test takes `member`, `sub_lead` and `lead` as plain arguments.

## Deviations from Plan

**1. [Rule 2 - Coverage] Sub-lead refusals also over `LEAD_ONLY_REST_BY_ID`**
- **Found during:** Task 3
- **Issue:** The plan named `LEAD_ONLY_REST` and `LEAD_ONLY_MCP`. The by-id table holds the docs, roadmap, ТЗ and meeting writes that D-06a also lists ("roadmap, ТЗ, meetings").
- **Fix:** I added `test_sub_lead_is_forbidden_on_rest_by_id` over that table. This is an addition only.
- **Commit:** b42e36af

**2. [Rule 2 - Coverage] The MCP refusal test also checks the allowed self-assign over MCP**
- **Found during:** Task 2. This is an addition only.

**Requirements:** `requirements.mark-complete` ticks ROLE-SUB-01, -03 and -04, whose server side and exposure are now done and proven. ROLE-SUB-02 stays open, because it also names the Users page row action (08-03/08-04). ROLE-SUB-06 stays open, because it names the docs and ADR 0026 (08-05).

**Note on state files:** the plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md. The orchestrator's success criteria require the gsd-tools state and roadmap updates. As in 08-01, I used only the gsd-tools verbs and made no hand edits.

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None. No new surface beyond the plan's threat model: T-08-07, -08, -09, -10, -11, -12, -13 and -15 are mitigated and tested as listed above, and T-08-14 is accepted.

## User Setup Required

None. No real user's flag changes; the lead sets it after deploy (or from the Users page once 08-03/08-04 ship).

## Next Phase Readiness

- UI plans: the generated `UserResponse.can_assign?: boolean` and `UserPatchRequest.can_assign?: boolean` are ready for `selectCanAssignOthers` and the Users row action. The REST refusal for a ticket assignment is 403 `forbidden` with `ASSIGN_OTHERS_DETAIL`.
- 08-05: the MCP wording is in place. `_docs/MCP-SETUP.md`, CLAUDE.md, ARCHITECTURE and ADR 0026 remain.

## Self-Check: PASSED

- FOUND: every modified file listed above
- FOUND commits: 42410261, ac243efc, b42e36af (ancestors of HEAD)
