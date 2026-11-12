---
phase: 08-sub-lead-ticket-assignment
plan: 01
subsystem: api
tags: [authz, sqlalchemy, alembic, sqlite, pytest, tickets]

requires:
  - phase: 07-calendar
    provides: migration head 0020_calendar and the users add_column form
provides:
  - users.can_assign (migration 0021_sub_lead, model column)
  - authz.can_assign_others / ensure_assignment_allowed / ASSIGN_OTHERS_DETAIL
  - the assignment check in ticket_service.create_ticket and update_ticket
  - conftest can_assign keyword, sub_lead / sub_lead_auth fixtures, _make_sub_lead helper
  - dev seed admin created as a lead
affects: [08-02 flag write and exposure, 08-03/08-04 UI picker gating, 08-05 docs and ADR 0026]

actuals:
  tokens: 11400
  tasks: 3
  commits: 3
plan_head_before: d178845d4a64e118914a83c42fe81b59a5edb7af
plan_head_after: bfe7ded7e1c4ac272f711b8db4d170bf538b152d

tech-stack:
  added: []
  patterns:
    - "Row-dependent authz in a service: check after the adapter loaded the row, before any write (D-13)"
    - "Opt-in test grant (_make_sub_lead) instead of changing fixture defaults"

key-files:
  created:
    - api/alembic/versions/0021_sub_lead.py
    - api/src/tests/test_sub_lead.py
  modified:
    - api/src/models/user.py
    - api/src/services/authz.py
    - api/src/services/ticket_service.py
    - api/src/cli.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - 17 existing test modules (acting user only)

key-decisions:
  - "Phase 8 08-01: ensure_assignment_allowed compares sets and discards the actor's id; it runs first in create_ticket (no ticket id consumed) and first in update_ticket only when 'assignees' is in the patch"
  - "Phase 8 08-01: tests grant the flag opt-in through conftest _make_sub_lead(user) at the acting user; conftest defaults stay plain members"
  - "Phase 8 08-01: test_mark_read_clears_unread was also adapted: it did not check its create's status and passed without testing anything under the rule"

patterns-established:
  - "Assignment rule: (before ^ after) - {actor.id} must be empty unless can_assign_others(actor)"

# Not marked complete in REQUIREMENTS.md: 08-02 also carries both (ROLE-SUB-01's UserResponse and
# whoami exposure, ROLE-SUB-03's proof across REST bulk and MCP) and closes them.
requirements-completed: []
requirements-advanced: [ROLE-SUB-01, ROLE-SUB-03]

coverage:
  - id: D1
    description: "Migration 0021 adds users.can_assign BOOLEAN NOT NULL default false; downgrade drops only it; alembic check clean, one head"
    requirement: ROLE-SUB-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_sub_lead_migration_adds_and_drops_can_assign"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
    human_judgment: false
  - id: D2
    description: "A plain member's PATCH that adds or removes anyone else is 403 forbidden with nothing written; self changes, equal sets and other fields pass; a sub-lead assigns anyone"
    requirement: ROLE-SUB-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_tracer_a_member_cannot_reassign_others_but_a_sub_lead_can"
        status: pass
    human_judgment: false
  - id: D3
    description: "A plain member cannot create a ticket for someone else (403, no row, no id consumed); self or empty creates pass; sub-leads and leads create for anyone"
    requirement: ROLE-SUB-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_a_member_cannot_create_a_ticket_for_someone_else"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_a_sub_lead_and_a_lead_may_create_for_anyone"
        status: pass
    human_judgment: false
  - id: D4
    description: "can_assign_others: SYSTEM, active lead, active flagged member; inactive users refused"
    requirement: ROLE-SUB-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_sub_lead.py#test_can_assign_others_cases"
        status: pass
    human_judgment: false
  - id: D5
    description: "The full api suite is green under the rule, the dev seed runs"
    verification:
      - kind: integration
        ref: "cd api && .venv/bin/python -m pytest -q (5,494 passed)"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_sub_lead.py#test_the_dev_seed_creates_the_demo_admin_as_the_lead"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-11-12
status: complete
---

# Phase 8 Plan 01: The server-side assignment rule and the sub-lead column Summary

**`users.can_assign` (migration 0021) and one service check, `authz.ensure_assignment_allowed`, run first in `ticket_service.create_ticket` and `update_ticket`. A plain member can now add or remove only themselves; leads, sub-leads and SYSTEM can assign anyone. The full suite passes with 5,494 tests.**

## Performance

- **Duration:** about 20 min (two full-suite runs of about 11 min each ran in the background)
- **Started:** 2026-11-12T17:38Z
- **Completed:** 2026-11-12T17:58Z
- **Tasks:** 3
- **Files modified:** 25 (2 created, 23 modified)

## Accomplishments

- Migration `0021_sub_lead`: a plain `op.add_column` with `server_default=sa.false()` and a plain `drop_column` downgrade. It is deploy-safe with the 0020 code. `alembic check` reports no drift and there is one head.
- `authz.can_assign_others(actor)` and `ensure_assignment_allowed(actor, before, after)`. The second compares sets and discards the actor's id. A refusal raises `ForbiddenError("forbidden", ASSIGN_OTHERS_DETAIL)`.
- `ticket_service`:
  - The check is the first statement of `create_ticket`, before `check_labels` and `_next_ticket_id`, so a refused create takes no id.
  - It is the first statement of `update_ticket`, guarded by `"assignees" in patch`, and runs before every pre-write check and `ensure_current`.
- The REST create, patch and bulk endpoints and the MCP create and update tools all reach the rule through those two functions. No adapter changed.
- The dev seed creates `admin` as a lead, so `python -m src.cli seed` still works.
- `test_sub_lead.py` has 14 tests: the tracer, the helper unit cases, the create cases and a seed check. `test_migrations.py` now reads HEAD from `*_sub_lead.py` and adds the 0021 migration test.

## Task Commits

1. **Task 1 (tracer): the column, the helpers, the update check, the fixtures and the migration test.** `325e6807` (feat)
2. **Task 2: the create check, the seed admin as lead, and the create tests.** `3b6ed753` (feat)
3. **Task 3: existing tests keep their intent under the rule.** `bfe7ded7` (test)

## D-04 caller audit (production callers of create_ticket / update_ticket)

`grep -rn "create_ticket(\|update_ticket(" api/src --include='*.py' | grep -v /tests/`. Each site was read; the list matches the research table and has no unexpected caller.

| Caller | File:line | Actor | Assignee change? | Effect |
|---|---|---|---|---|
| REST `POST /tickets` | api/src/api/v1/tickets.py:181 | current_user | `data.assignees` | Enforced |
| REST `PATCH /tickets/bulk` | api/src/api/v1/tickets.py:220 | current_user | per item | Enforced per item, all-or-nothing (one transaction) |
| REST `PATCH /tickets/{ref}` | api/src/api/v1/tickets.py:264 | current_user | `patch["assignees"]` | Enforced |
| MCP `create_ticket` | api/src/mcp_server/tools/tickets.py:524 | token owner | usernames to ids | Enforced |
| MCP `update_ticket` | api/src/mcp_server/tools/tickets.py:610 | token owner | `raw["assignees"]` | Enforced |
| `cycle_service.add_ticket` (plan, carry-over, auto-add) | api/src/services/cycle_service.py:159 | lead / SYSTEM / editor | no (`cycle_id`) | Unaffected |
| `cycle_service.remove_ticket` | api/src/services/cycle_service.py:183 | lead | no (`cycle_id: None`) | Unaffected |
| `cycle_service.take_ticket` | api/src/services/cycle_service.py:681 | the taker | yes, `[actor.id]` on an unowned ticket only | Passes (self only) |
| Roadmap importer | api/src/services/roadmap_service.py:1265 | importing lead | `assignees=[]` | Passes |
| ТЗ importer | api/src/services/tz_service.py:698 | lead | no (`tz_refs`) | Unaffected |
| GitHub move | api/src/services/github_service.py:1598 | mapped teammate or the `github` user | no (`status`) | Unaffected (check never runs) |
| CLI `seed` (dev) | api/src/cli.py:805 | `admin` | yes (claude, qa) | Passes now that admin is a lead |

## Adapted tests (Task 3: only the acting user changed, never an assertion)

Run 1 (after Tasks 1-2) failed exactly the research's probe list: 29 failed + 14 errors = 43 tests in 17 files. No test outside that list failed (`test_cli` was already fixed by Task 2).

| File | Tests | Actor change |
|---|---|---|
| test_github_review_requested.py | 10 (via fixture `two_tickets`) | module `alice` fixture overridden as a sub-lead, same name |
| test_github_scenarios.py | 5 (fixture `team`, `_sandbox_tickets`) | module `alice` fixture overridden as a sub-lead |
| test_wip_warnings.py | 4: two_assignee_move, adding_an_assignee, dropping_a_co_assignee, mcp_update_ticket_warns | `_make_sub_lead(alice)` |
| test_mentions.py | 4: watchers_and_assignees_keep_their_reasons, assignee_who_is_mentioned, status_change_reasons, assignee_change_reasons | `_make_sub_lead(alice)` |
| test_ticket_tz.py | 3: create_with_tz_refs (carol), a_link_edit_notifies (alice), notify_false (alice) | `_make_sub_lead(carol / alice)` |
| test_phase2.py | 3 + 1: notification_fanout (alice), watcher_gets_change (alice), dashboard_lists_my_open (bob), **mark_read_clears_unread (alice)** | `_make_sub_lead` |
| test_mcp.py | 2: create_ticket_attributed_and_assigned_by_username, my_work_board_and_list_filters | `_make_sub_lead(alice)` |
| test_my_work.py | 2: this_week_holds_only_my_cycle_tickets (alice), mentions_wait_until_read (carol) | `_make_sub_lead` |
| test_wip.py | 2: a_two_assignee_ticket_counts_once, system_and_deactivated_users_are_absent | `_make_sub_lead(alice)` |
| test_github_identity.py | a_review_credits_the_reviewer | `_make_sub_lead(alice)` |
| test_notification_reminder.py | ticket_notifications_keep_their_event | `_make_sub_lead(bob)` |
| test_reports_draft.py | planned_order_filters_and_dedup | `_make_sub_lead(alice)` |
| test_reports_github_facts.py | only_the_members_own_prs_are_hints | `_make_sub_lead(alice)` |
| test_team_status.py | rest_and_mcp_return_the_same_team_status | `_make_sub_lead(bob)` |
| test_team_stuck.py | naming_a_blocker_writes_nothing_to_tickets | `_make_sub_lead(alice)` |
| test_ticket_keys.py | events_and_notifications_carry_ticket_key | `_make_sub_lead(alice)` (fixture `alice` added to the signature) |
| test_ticket_phase.py | creating_in_a_phase_rings_each_bell_once | `_make_sub_lead(carol)` (fixture `carol` added to the signature) |

Each changed spot carries the comment "Phase 8: assigning someone else needs a sub-lead or a lead (D-01)." Run 2 is the final full suite: 5,494 passed, 0 failed, 3 deselected. It loaded a probe plugin (kept in the scratchpad, not the repo) that logged every refusal by the service check. Refusals happened only in `test_sub_lead.py`'s intended cases, so no other test hits a 403 and still passes without testing anything.

## Files Created/Modified

- `api/alembic/versions/0021_sub_lead.py`: revision 0021, users.can_assign.
- `api/src/models/user.py`: `can_assign` column matching the migration.
- `api/src/services/authz.py`: `ASSIGN_OTHERS_DETAIL`, `can_assign_others` and `ensure_assignment_allowed`, plus one docstring sentence (D-13).
- `api/src/services/ticket_service.py`: the check in `create_ticket` and `update_ticket`, plus a docstring bullet.
- `api/src/cli.py`: `_seed` creates the demo admin as a lead.
- `api/src/tests/conftest.py`: `_mk_user(can_assign=False)`, `sub_lead` / `sub_lead_auth`, and `_make_sub_lead(user)`.
- `api/src/tests/test_sub_lead.py`: new, 14 tests.
- `api/src/tests/test_migrations.py`: `_SUB`, `HEAD = _SUB.revision`, `SUB_PREV`, and the 0021 test. The calendar tests stay on HEAD and still pass.
- 17 existing test modules, as listed above.

## Decisions Made

- **Opt-in grant helper.** I added `_make_sub_lead(user)` to conftest instead of re-creating users per test. It flips the flag on the DB row and on the passed object, because the service-level setup helpers pass that detached object as `actor`. Every default fixture stays a plain member, and the conftest gate (`can_assign=True` only on the `sub_lead` line) holds.
- **GitHub modules.** In the two GitHub modules every setup reports and assigns as alice, so the module overrides the `alice` fixture with `can_assign=True` under the same username and name, as the plan suggested.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] test_phase2.py::test_mark_read_clears_unread passed vacuously under the rule**
- **Found during:** Task 3
- **Issue:** The test never checks its `POST /tickets` status. Under the rule, alice's create assigning bob is a 403, so bob's inbox was empty and the "mark read clears unread" assertion held without testing anything. The probe could not list it because it did not fail.
- **Fix:** alice acts as a sub-lead, like the other adapted tests. The refusal-probe run then confirmed that no other test reaches a refusal without failing.
- **Files modified:** api/src/tests/test_phase2.py
- **Commit:** bfe7ded7

**2. [Rule 2 - Test infra] conftest `_make_sub_lead` helper**
- **Found during:** Task 3
- **Issue:** The plan's patterns are `_mk_user(..., can_assign=True)` or the `sub_lead` fixture. Most failing tests take the shared `alice` / `bob` / `carol` fixtures, and their `*_auth` fixtures are built from those same users, so re-creating the users was not an option.
- **Fix:** an opt-in helper that flips the flag on an existing user. Conftest defaults are unchanged.
- **Commit:** bfe7ded7

**3. Extra unit and seed tests**
- `test_ensure_assignment_allowed_refuses_others` (parametrized, also proves sub-lead, lead and SYSTEM pass) and `test_the_dev_seed_creates_the_demo_admin_as_the_lead` cover what the plan asked to verify through `test_cli`. These are additions only.

**Requirements left open:** `requirements.mark-complete` would have ticked ROLE-SUB-01 and ROLE-SUB-03. I reverted that and left both open: ROLE-SUB-01 also needs the `UserResponse` / MCP `whoami` exposure, and 08-02 owns both IDs. This plan delivers the column and the rule.

**Note on state files:** the plan's executor rules say not to edit STATE.md, ROADMAP.md or REQUIREMENTS.md. The orchestrator's success criteria require the gsd-tools state and roadmap updates. I used only the gsd-tools verbs and made no hand edits.

## Issues Encountered

- A full suite run takes about 11 minutes here (the research measured 8). Running the two full runs in the background, overlapping the fixes, kept the wall time down.

## Known Stubs

None.

## User Setup Required

None. No real user's flag changes here; the lead sets it after the 08-02 flag write ships.

## Next Phase Readiness

- 08-02 can add the lead-only `PATCH /users/{id}` `can_assign` write: put `can_assign` in the lead-only key tuple of `update_profile` (Pitfall 1). It can also add exposure on `UserResponse` and MCP `whoami`, and the authz-matrix rows. The `sub_lead` / `sub_lead_auth` fixtures are ready.
- The rule's 403 detail (`ASSIGN_OTHERS_DETAIL`) is what MCP clients see verbatim. The UI plans map `forbidden` on assignment writes to their own copy.

## Self-Check: PASSED

- FOUND: api/alembic/versions/0021_sub_lead.py, api/src/tests/test_sub_lead.py
- FOUND commits: 325e6807, 3b6ed753, bfe7ded7 (ancestors of HEAD)
