---
phase: 09-ticket-dependencies
plan: 01
subsystem: api
tags: [sqlite, alembic, sqlalchemy, fastapi, authz, dependencies]

requires:
  - phase: 08-sub-lead-ticket-assignment
    provides: authz.can_assign_others (lead, sub-lead, SYSTEM)
  - phase: 05.2-roadmap-inserted
    provides: the phase-link loop finder (now core/dep_graph.find_cycle)
  - phase: 05.3-tz-coverage-inserted
    provides: the whole-list link field pattern (tz_refs, _set_tz_links, TZ_CHANGE)
provides:
  - ticket_links table (migration 0022, create-table only) and the TicketLink model
  - DEPENDENCY_CHANGE event kind (always notify=False)
  - authz.ensure_dependency_change_allowed and DEPENDENCY_DETAIL
  - ticket_service depends_on on create_ticket / update_ticket (REST create, PATCH, bulk)
  - ticket_service.dependency_edges, add_dependency, remove_dependency
  - core/dep_graph.find_cycle (shared with roadmap_service) and MAX_DEPENDENCIES = 30
  - codes dependency_self, dependency_cycle (path), too_many_dependencies; unknown_ticket_keys reused (keys)
  - layering lock: only ticket_service writes ticket_links
affects: [09-02 reads and REST pair, 09-03 backfill, 09-04 MCP, 09-05..09-07 UI, 09-08 docs]

actuals:
  tokens: 19124
  tasks: 3
  commits: 3
plan_head_before: 11a874082236254f57e7163625bf017a0939f46f
plan_head_after: d79bde052e973381b33a5f100bd5d3032276c677

tech-stack:
  added: []
  patterns:
    - "A link field only lead/sub-lead/SYSTEM may change: parse, compare sets, rights, then validate (self, cap, existence, loop)"
    - "Generic link-write layering rule _link_writes(tree, model, table) shared by ТЗ and dependency links"
    - "Migration tests pinned to their own revision (CAL_REV, SUB_REV) so they do not move with HEAD"

key-files:
  created:
    - api/alembic/versions/0022_ticket_links.py
    - api/src/models/ticket_link.py
    - api/src/core/dep_graph.py
    - api/src/tests/test_ticket_dependencies.py
    - api/src/tests/test_dep_graph.py
  modified:
    - api/src/models/__init__.py
    - api/src/core/enums.py
    - api/src/core/errors.py
    - api/src/services/authz.py
    - api/src/services/ticket_service.py
    - api/src/services/roadmap_service.py
    - api/src/schemas/ticket.py
    - api/src/main.py
    - api/src/api/v1/tickets.py
    - api/src/tests/conftest.py
    - api/src/tests/test_layering.py
    - api/src/tests/test_migrations.py
    - api/openapi.json

key-decisions:
  - "Order of checks on update: parse (invalid_ticket_key) → equal-set no-op → rights (403) → self → cap → existence → loop; on create the rights check runs right after the assignment rule, before any id is taken"
  - "DEPENDENCY_CHANGE is always notify=False, regardless of update_ticket's notify argument (D-04)"
  - "A null depends_on reaching the service is treated as 'unchanged' (REST refuses it at the schema with invalid_input)"
  - "add_dependency / remove_dependency always go through update_ticket with the sorted current list plus/minus one id, so an existing add or a missing remove is an equal set (no rights check, nothing written)"

patterns-established:
  - "Pinned migration revisions in test_migrations (CAL_REV, SUB_REV, DEPS_PREV) so later migrations never break earlier table-set assertions"

requirements-completed: [DEP-01, DEP-02]

coverage:
  - id: D1
    description: "ticket_links table via deploy-safe migration 0022 (CHECK not-self, index on depends_on_id, FK cascade both ways), tickets and FTS triggers untouched"
    requirement: DEP-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_deps_migration_upgrade_keeps_tickets_and_triggers"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_deps_migration_downgrade_drops_only_the_dependency_schema"
        status: pass
      - kind: other
        ref: "alembic upgrade head && alembic check (one head 0022) on a scratch DB"
        status: pass
    human_judgment: false
  - id: D2
    description: "One write rule for links: lead/sub-lead/SYSTEM only, equal set never refused, self/cap/unknown/loop/malformed codes, one silent DEPENDENCY_CHANGE, create and bulk all-or-nothing, single-link helpers"
    requirement: DEP-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_ticket_dependencies.py (12 tests incl. test_tracer_a_lead_links_a_ticket_and_a_member_is_refused)"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_dep_graph.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "Only ticket_service writes ticket_links (AST layering lock)"
    requirement: DEP-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_layering.py#test_only_ticket_service_writes_ticket_links"
        status: pass
    human_judgment: false

duration: 18min
completed: 2026-11-13
status: complete
---

# Phase 9 Plan 01: Ticket links storage and the one write rule Summary

**`ticket_links` table (migration 0022) with a single lead/sub-lead-only write path in `ticket_service`: whole-list `depends_on` on create, PATCH and bulk, loop/self/cap/unknown refusals with stable codes, and one silent `DEPENDENCY_CHANGE` per change**

## Performance

- **Duration:** about 18 min
- **Started:** 2026-11-13T02:07:41Z
- **Completed:** 2026-11-13T02:25:56Z
- **Tasks:** 3
- **Files modified:** 18 (5 created, 13 modified)

## Accomplishments

- Migration `0022_ticket_links` only creates the table. It has a composite PK, both FKs to `tickets.id` with ON DELETE CASCADE, `created_by` pointing at users, the `ck_ticket_links_not_self` CHECK and the `ix_ticket_links_depends_on_id` index. `alembic check` is clean and there is one head.
- `ticket_service` is the only writer:
  - `depends_on` works on `create_ticket` and `update_ticket`, so REST create, PATCH and bulk all take it.
  - A plain member who changes the set gets 403 before any write, `ensure_current` or id allocation. Sending the stored set back is never refused.
  - The refusal codes are `dependency_self`, `too_many_dependencies` (cap 30; a list over 200 is refused at the schema), `unknown_ticket_keys` (`keys`), `dependency_cycle` (`path`) and `invalid_ticket_key`.
  - Each real change writes exactly one `DEPENDENCY_CHANGE {added, removed}` with `notify=False`. A links-only change does not touch `updated_at`.
- `add_dependency` / `remove_dependency` (idempotent) and `dependency_edges` are ready for the REST pair in 09-02 and the backfill in 09-03.
- The loop finder moved from `roadmap_service` to the pure `core/dep_graph.find_cycle`, and the roadmap suites pass unchanged.
- A layering test now locks `ticket_links` to `ticket_service`; the ТЗ link rule was generalised into `_link_writes(tree, model, table)`.

## Task Commits

1. **Task 1: Tracer (table, model, event kind, rights helper, PATCH rule)** - `5ac1e940` (feat)
2. **Task 2: Cap, loops, create, bulk, single-link helpers, shared find_cycle** - `7ee80dfd` (feat)
3. **Task 3: Layering lock, 0022 up/down tests, OpenAPI refresh** - `d79bde05` (test)

## Files Created/Modified

- `api/alembic/versions/0022_ticket_links.py`: the `ticket_links` table (create-table only)
- `api/src/models/ticket_link.py`: `TicketLink`, matching the migration names exactly
- `api/src/core/dep_graph.py`: pure `find_cycle` and `MAX_DEPENDENCIES`
- `api/src/services/ticket_service.py`: `depends_on` rule, `_set_dependency_links`, `dependency_edges`, `add_dependency`, `remove_dependency`
- `api/src/services/authz.py`: `ensure_dependency_change_allowed`, `DEPENDENCY_DETAIL`
- `api/src/services/roadmap_service.py`: now imports `find_cycle` (private copy removed)
- `api/src/schemas/ticket.py`: `depends_on` on `TicketCreate` / `TicketPatch` (and so `BulkPatchItem`), hard cap 200
- `api/src/main.py`: a `depends_on` over the cap maps to `too_many_dependencies`
- `api/src/api/v1/tickets.py`: create passes `depends_on`
- `api/src/core/enums.py`, `api/src/core/errors.py`: `DEPENDENCY_CHANGE` and the code catalogue
- `api/src/tests/*`: `test_ticket_dependencies.py`, `test_dep_graph.py`, layering lock, migration tests, truncate entry
- `api/openapi.json`: `depends_on` on the ticket bodies

## Decisions Made

See `key-decisions` in the frontmatter. The order of checks follows the plan. Parsing comes first because the sets must be compared, so a malformed key is 422 even for a plain member.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Calendar migration tests asserted the exact table set at HEAD**
- **Found during:** Task 1
- **Issue:** `test_calendar_migration_creates_and_drops_the_meeting_tables` upgraded to `HEAD` and compared the full table set, so it failed once HEAD became 0022 and added `ticket_links`.
- **Fix:** I added `CAL_REV = _CAL.revision` and pinned the whole calendar section to `CAL_REV` / `CAL_PREV`. This is the same approach the plan prescribed for the sub-lead test (`SUB_REV`).
- **Files modified:** `api/src/tests/test_migrations.py`
- **Verification:** `test_migrations.py` passes (47 tests).
- **Committed in:** `5ac1e940`

**2. [Structure] `_check_dependencies` introduced in Task 1 rather than Task 2**
- In Task 1 it held only the self and existence checks; Task 2 added the cap and the loop check. The final order matches the plan, and the behaviour is unchanged.

**3. [Contract] Generated client unchanged**
- Codegen produced no diff in `ui/src/shared/api/generated/trackerApi.ts`. The `tickets` tag is not in `GENERATED_TAGS`, so only `api/openapi.json` was committed, as the plan allows for this case.

---

**Total deviations:** 1 auto-fixed (Rule 3), plus 2 notes with no behaviour change.
**Impact on plan:** none on scope.

## Issues Encountered

- `alembic upgrade head` with the default settings could not open the default DB path. I ran upgrade and check against a scratch DB through `DATABASE_URL`, the same way CI and `test_migrations` do. The result was clean, with one head, `0022`.

## Verification

- Targeted suites per task passed: test_ticket_dependencies, test_dep_graph, test_ticket_tz, the roadmap suites (edits, phases, import, mcp_roadmap), test_layering and test_migrations.
- Full api suite: **5883 passed, 3 deselected** (the load tests) in 9 min 12 s.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Export plus codegen followed by `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated` is empty, and `too_many_dependencies` appears in `api/openapi.json`.

## User Setup Required

None. No external service configuration is needed.

## Next Phase Readiness

- 09-02 can build the read model (`needs` / `blocks` / `ready`, tree, phase graph) on `ticket_links`. It can also add the REST pair `PUT`/`DELETE /tickets/{ref}/dependencies/{dep_ref}` over `add_dependency` / `remove_dependency`.
- 09-03 can read stored links through `ticket_service.dependency_edges` without naming the model.
- 09-04 MCP: `TicketPatch` already carries `depends_on`. The MCP tools must drop a null before building the patch, since MCP treats null as "unchanged".

---
*Phase: 09-ticket-dependencies*
*Completed: 2026-11-13*

## Self-Check: PASSED
