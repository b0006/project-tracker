---
phase: 02-weekly-cycles-and-ticket-keys
plan: 04
subsystem: api
status: complete
tags: [cycles, planning, take, auto-add, mcp, filters, badges, time-machine]

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: "cycle_service ensure_current/resolve_cycle/add_ticket/remove_ticket/ticket_cycle_info, the cycles router, the MCP cycle tools (16), file_db fixture (02-03)"
provides:
  - "cycle_service.take_ticket, cycle_unassigned, plan_cycle (PlanItem, PlanResult, PLAN_MAX_REFS), auto_add, cycle_filter"
  - "ticket_service auto-add hook: update_ticket / create_ticket into IN_PROGRESS -> ensure_current, then cycle_service.auto_add (function-level import)"
  - "REST POST /tickets/{ticket_ref}/take, GET /cycles/{cycle}/unassigned, POST /cycles/{cycle}/plan (lead-only), GET /tickets?cycle="
  - "Schemas UnassignedResponse, PlanRequest, PlanItem, PlanResponse; TicketResponse.cycle_key / added_mid_cycle / carry_count"
  - "ticket_responses.tickets_to_responses / ticket_response (one ticket_cycle_info call per list)"
  - "MCP take_ticket, plan_cycle; cycle argument on list_tickets and board; cycle / added_mid_cycle / carry_count on every ticket row; 18 tools"
  - "Generated hooks useTakeTicketMutation, useCycleUnassignedQuery, usePlanCycleMutation"
  - "Error codes 409 already_taken, ticket_closed, cycle_read_only; 422 invalid_plan"
  - "test_cycle_invariants.py (membership invariant), 18-tool surface test"
affects: [02-05, 02-06, phase-3-report, phase-4-worker]

actuals:
  tokens: 38600
  tasks: 4
  commits: 7
plan_head_before: 82402f863a01523b025d5c8dfe5a62b07fd00e00
plan_head_after: f3e55832ef196ff96434d3da81647cb559deba51

tech-stack:
  added: []
  patterns:
    - "One service call for preview and apply: classify every item, write only when apply is true, return the same structure"
    - "Read-then-act inside BEGIN IMMEDIATE for races (take: the second taker sees the first assignment)"
    - "Implicit cycle write from ticket_service via a function-level import of cycle_service (import cycle)"
    - "Badge fields from one batched ticket_cycle_info call per response list, REST and MCP alike"
    - "Ticket read paths run ensure_current and commit (lazy close on the first Monday read)"

key-files:
  created:
    - api/src/tests/test_cycles_take.py
    - api/src/tests/test_cycles_plan.py
    - api/src/tests/test_cycle_badges.py
    - api/src/tests/test_cycles_filters.py
    - api/src/tests/test_cycle_invariants.py
  modified:
    - api/src/core/errors.py
    - api/src/services/cycle_service.py
    - api/src/services/ticket_service.py
    - api/src/schemas/cycle.py
    - api/src/schemas/ticket.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/cycles.py
    - api/src/api/v1/tickets.py
    - api/src/api/v1/ticket_responses.py
    - api/src/api/v1/dashboard.py
    - api/src/mcp_server/tools/cycles.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/__init__.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_cycles.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - _docs/MCP-SETUP.md
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "plan_cycle validates refs (cap, parse, add/remove overlap) right after require_lead and before resolving the cycle, so bad input fails fast without touching the DB (T-02-18)"
  - "plan_cycle accepts a target only when view_of says is_current or is_next; it never creates next week's row just to compare ids"
  - "Removing a closed (DONE) ticket that is in the target cycle is allowed (RESEARCH Pattern 7 lists only not_in_cycle and not_found for remove); ticket_closed is an add-only skip"
  - "plan_cycle classifies and applies each ticket in one pass inside the transaction; applied = the apply flag; added/removed/skipped count the actions (also in a preview)"
  - "take_ticket no-op only when the assignees are exactly {caller}; a ticket co-assigned to the caller and someone else is already_taken (the plan's exact rule)"
  - "cycle_filter('next') looks the row up and never creates it on a read (no row -> matches nothing)"
  - "create and patch build their response after the commit in a short read; list, get, dashboard, cycle detail, unassigned and take build it before the commit"
  - "MCP badge field for the cycle key is named `cycle` (REST: `cycle_key`); rows without info default to null / false / 0"
  - "Marked only MCP-02 complete: CYC-02/03/07 still need the UI (02-05/02-06), CYC-04 and CYC-06 need the Mid-cycle / Carried xN badges (02-06)"

patterns-established:
  - "Preview/apply service: same request body, items {key, ticket_id, title, action, reason}, writes only when apply"
  - "Ticket-returning adapter: info = await cycle_service.ticket_cycle_info(db, tickets); map with info[t.id]"

requirements-completed: [MCP-02]

coverage:
  - id: D1
    description: "Take by UL-n or n over REST and MCP: only assignee, watcher, status unchanged, one ASSIGNEE_CHANGE; owner re-take no-op; already_taken; ticket_closed; 404/422; unassigned list; file-DB race with one winner"
    requirement: CYC-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles_take.py"
        status: pass
  - id: D2
    description: "Plan preview writes nothing, apply adds once with CYCLE_CHANGE reason plan, repeat skips already_in_cycle; all skip reasons; invalid_ticket_key, invalid_plan, 201 refs; next not mid-cycle; cycle_read_only; 404 two weeks ahead; remove/re-add; reopened ticket from a closed week; move out of next; member forbidden; concurrent applies"
    requirement: CYC-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles_plan.py; api/src/tests/test_mcp_cycles.py#test_plan_cycle_previews_by_default_then_applies, test_member_cannot_plan_over_mcp; api/src/tests/test_authz_matrix.py"
        status: pass
  - id: D3
    description: "Auto-add on IN_PROGRESS via PATCH, bulk, MCP update_ticket, REST and MCP create; reason auto_add, no notification; no event when already in the week; no auto-add for IN_REVIEW/TODO/BLOCKED or IN_PROGRESS->IN_PROGRESS; next-week row removed; not mid-cycle after an early close"
    requirement: CYC-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles_plan.py#test_patch_to_in_progress_adds_the_ticket_to_the_week, test_bulk_mcp_and_create_paths_auto_add, test_no_auto_add_when_already_in_the_week_or_for_other_statuses, test_a_ticket_planned_for_next_week_joins_this_week_when_started, test_auto_add_after_an_early_close_is_not_mid_cycle"
        status: pass
  - id: D4
    description: "cycle_key / added_mid_cycle / carry_count on every REST ticket route and cycle / added_mid_cycle / carry_count on every MCP ticket row; carried twice = 2; closed week keeps its DONE ticket; first Monday GET /tickets closes and commits, second writes nothing"
    requirement: CYC-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycle_badges.py"
        status: pass
  - id: D5
    description: "?cycle=current|next|none|<key> on GET /tickets and MCP list_tickets/board: same order as unfiltered, blank = unfiltered, unknown week empty, 422 invalid_cycle_key, combines with other filters"
    requirement: CYC-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycles_filters.py"
        status: pass
  - id: D6
    description: "18 flat tools (18 <= n <= 25), ticket args str|int, no ticket_id/action params, every ticket-shaped result keyed; guide lists all 18 and never auto-approves plan_cycle/close_cycle/take_ticket/update_ticket"
    requirement: MCP-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_eighteen_and_never_handle_passwords, test_every_ticket_argument_takes_a_key_or_a_number, test_every_ticket_shaped_result_names_the_ticket_by_key; api/src/tests/test_mcp_setup_doc.py"
        status: pass
  - id: D7
    description: "Membership invariant after plan add, auto-add, remove, re-add, plan next, done, lazy close with carry, start of a planned ticket and early close"
    requirement: CYC-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_cycle_invariants.py"
        status: pass

duration: ~25min
completed: 2026-11-07
---

# Phase 2 Plan 04: Plan, Take, Auto-add, Badges and Cycle Filters Summary

**The week now has its actions. A member takes an unassigned ticket by `UL-n` over REST (`POST /tickets/{ref}/take`) or MCP (`take_ticket`), and of two racing takers exactly one wins. The lead plans the current or next week through one preview-then-apply service (`POST /cycles/{cycle}/plan`, MCP `plan_cycle`), where the preview is exactly what applies. Moving work to IN_PROGRESS adds it to the active week by itself. Every REST and MCP ticket carries `cycle_key` (MCP: `cycle`), `added_mid_cycle` and `carry_count`, and the first ticket read on Monday closes last week. Lists, the board and the MCP list tools filter with `cycle=current|next|none|<key>`. MCP has its final 18 tools.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-07
- **Tasks:** 4 of 4
- **Files:** 28 changed (5 created), +2217 / -85
- **Backend suite:** 624 → 673 passing. UI: 196 passing, build clean, lint shows only the known TicketList warning. `uv lock --check` clean. Re-running export and codegen leaves no contract drift.

## Accomplishments

- **Take (Task 1, the tracer):**
  - `cycle_service.take_ticket` runs `ensure_current`, resolves the ref, and then decides. A closed ticket is 409 `ticket_closed`. A ticket owned by exactly the caller is a no-op. Any other owner gives 409 `already_taken`. Otherwise the ticket goes through `update_ticket(patch={"assignees": [caller]})`, which writes one ASSIGNEE_CHANGE, and then gets an explicit `_add_watcher`. The status is never touched.
  - `cycle_unassigned` returns the open tickets of a cycle that have no `ticket_assignees` row, ordered by id. `cycle_status.unassigned` reuses it.
  - The file-DB race test runs two sessions on two engines through `asyncio.gather`. One returns `ok` and the other `already_taken`, and the ticket ends with one assignee.
  - I re-ran the tracer gate after the commit (132 passed) before expanding.
- **Plan and auto-add (Task 2):**
  - `plan_cycle` runs `require_lead` first, then the ref checks, then the target check. Only the current or next week can be planned (a past week is `cycle_read_only`), and the call returns per-ticket `add` / `remove` / `skip` items with the D-18 reasons.
  - Only `apply=true` writes, through `add_ticket` / `remove_ticket`. A preview leaves the `cycle_tickets`, `tickets.cycle_id` and event counts identical, and a second apply reports `already_in_cycle`.
  - `auto_add` runs from `update_ticket` (for any transition into IN_PROGRESS) and from `create_ticket` (status IN_PROGRESS). `ensure_current` runs before the patch, and the import is at function level.
  - Two concurrent applies on the file DB both land.
- **Badges (Task 3):**
  - `TicketResponse` has `cycle_key`, `added_mid_cycle` and `carry_count`. `tickets_to_responses` makes one `ticket_cycle_info` call per list, and every REST route that returns tickets uses it.
  - `GET /tickets`, `GET /tickets/{ref}`, `GET /dashboard` and the MCP read tools (`my_work`, `list_tickets`, `get_ticket`, `search`, `board`) run `ensure_current` and commit.
  - MCP `_ticket_brief` / `_ticket_full` take `info` and add `cycle`, `added_mid_cycle` and `carry_count`.
- **Filters, surface and docs (Task 4):**
  - `cycle_filter` turns `current | next | none | key` into a SQL condition. `none` also matches tickets whose cycle is closed, and a week that never existed gives `false()`. `/tickets` applies it to both the count and the page query without reordering them. MCP `list_tickets` and `board` take `cycle`.
  - `test_mcp.py` locks the 18 names and the 18–25 bound, checks that every `ticket` argument is a `str|int` `anyOf`, and checks that every ticket-shaped result has a `key`.
  - `test_cycle_invariants.py` runs a scripted week and checks the membership invariant after every step.
  - `docs/ARCHITECTURE.md` gains flow 8 (plan / take / auto-add / filter), flow 7 step 6 (ticket reads run `ensure_current`), an extension of rule 14 (generic edits never move `cycle_id`) and two security bullets. `CLAUDE.md` now says 18 tools and lists the new routes, codes and the `cycle=` filter. `CHANGELOG.md` has the 0.8.0 bullet. The Russian guide documents all 18 tools, with a `plan_cycle` preview → apply dialogue and the `cycle` argument.

## Task Commits

1. **Task 1 (tracer): take by key, REST + MCP + hook, race.** `3eb87b9` (feat)
2. **Task 2: plan with preview, IN_PROGRESS auto-add.** RED `305f2f7` (test), GREEN `df88004` (feat)
3. **Task 3: badge fields everywhere.** RED `f21ecf7` (test), GREEN `eb1fcb8` (feat)
4. **Task 4: cycle filter, 18-tool lock, invariant, docs.** RED `9ec4a3a` (test), GREEN `f3e5583` (feat)

## TDD Gate Compliance

- **Task 2:** `305f2f7` was committed with 23 failing tests (missing `plan_cycle`, route and tool; no auto-add), then GREEN `df88004`.
- **Task 3:** `f21ecf7` was committed with 5 failing tests (missing fields, `KeyError`), then GREEN `eb1fcb8`.
- **Task 4:** `9ec4a3a` was committed with 6 failing filter tests (the MCP `cycle` kwarg was unknown, and REST ignored `?cycle=`), then GREEN `f3e5583`.
  - The invariant test and the MCP surface tests in that RED commit already passed. They lock behaviour that Tasks 1–3 had built, so they had nothing to turn green.
- Task 1 is `type="tracer"`, not TDD. Its tests were written with the code in one `feat` commit.
- No REFACTOR commits were needed.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- Ref validation fails fast, before any DB work.
- The target check uses `view_of` and never creates next week's row.
- Removing a DONE ticket from the planned cycle is allowed, following RESEARCH Pattern 7.
- `take` is a no-op only when the assignees are exactly the caller.
- `cycle=next` never creates the row on a read.
- The MCP field name is `cycle`.
- Only MCP-02 is marked complete. The other requirement IDs of this plan stay pending because the UI plans 02-05 and 02-06 list them too.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug, test] The carried-twice badge test needed a read in the middle week**
- **Found during:** Task 3 (GREEN)
- **Issue:** My first draft jumped from W45 straight to W47 and expected `carry_count` 2. The 02-03 successor rule (gaps carry once, no empty past weeks) correctly produced 1. The test was wrong, not the code.
- **Fix:** The test now calls `_ensure(THURSDAY_W46)` in between, as a team using the tracker every week would, and asserts 2.
- **Files modified:** `api/src/tests/test_cycle_badges.py`
- **Commit:** `eb1fcb8`

**2. [Rule 3 - Blocking] ruff RUF100 and I001 on new code**
- **Found during:** Tasks 1 and 2
- **Issue:** A `# noqa: BLE001` was flagged as unused (that rule is not enabled), and the import order in `tools/cycles.py` was off.
- **Fix:** The cap test now uses `pytest.raises(UnprocessableError)`, and the imports are sorted with `ruff --fix`.

**3. [Note] `PLAN_MAX_REFS` constant and an `id` key in the MCP plan items**
- The plan names the 200 cap but not a constant. MCP `plan_cycle` items are `{key, id, title, action, reason}`, which follows the key-first + `id` convention of every MCP row. REST `PlanItem` keeps the plan's `ticket_id`.

No existing test had to change for the auto-add. `_seed` with IN_PROGRESS now auto-adds first, and its `add_ticket(plan)` then becomes a no-op. Every earlier assertion still held.

---

**Total deviations:** 2 auto-fixed (1 test bug, 1 blocking lint) plus 1 note. No scope creep, and no architectural changes.

## Issues Encountered

- A doc-edit script failed on nested quotes before it wrote anything. I re-ran the edits from a scratchpad script, and they apply exactly once.

## Threat Flags

None beyond the plan's `<threat_model>`. Each threat is mitigated and tested:
- **T-02-16:** `require_lead` runs first in `plan_cycle`, and the REST and MCP matrix rows cover it. A member gets `forbidden` for `abc` and for `UL-99999`.
- **T-02-17:** the file-DB race test shows one winner.
- **T-02-18:** the cap is enforced twice: Pydantic `max_length=200` and the service's `PLAN_MAX_REFS`.
- **T-02-19:** preview is the default, and the guide never auto-approves `plan_cycle`, `close_cycle`, `take_ticket` or `update_ticket`. The doc test enforces the read-only arrays.
- **T-02-20:** only a transition into IN_PROGRESS triggers the auto-add, and the negative transitions are tested.
- **T-02-SC:** no packages were added.

## Known Stubs

None. The hand-written UI `Ticket` type does not have the badge fields yet. That is by design: plan 02-06 adds the badges to the UI. The generated `TicketResponse` type already has them.

## User Setup Required

None. No migration, no new settings, no deploy.

## Next Phase Readiness

- **02-05 (Cycles page):** can use `useGetCycleQuery`, `useCycleUnassignedQuery`, `useTakeTicketMutation` and `usePlanCycleMutation`. `PlanResponse.items` reasons map 1:1 to the UI-SPEC skip copy. A ref in both lists is `invalid_plan`, which the UI's disjoint tables make impossible.
- **02-06 (filters, badges, ticket page):** `?cycle=` works on `GET /tickets`, and every ticket response carries `cycle_key`, `added_mid_cycle` and `carry_count`. `CYCLE_CHANGE` payloads now also use reason `auto_add`.

## Self-Check: PASSED

- All 5 created test files exist.
- Commits `3eb87b9`, `305f2f7`, `df88004`, `f21ecf7`, `eb1fcb8`, `9ec4a3a` and `f3e5583` are ancestors of HEAD.
- Gates:
  - backend: 673 passed;
  - ruff check and format: clean;
  - `uv lock --check`: clean;
  - UI: 196 passed, build clean, lint shows only the known warning;
  - contract re-export and codegen: `git diff --exit-code` clean.
