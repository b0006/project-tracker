---
phase: 09-ticket-dependencies
plan: 02
subsystem: api
tags: [fastapi, sqlalchemy, read-model, graph, openapi]

requires:
  - phase: 09-ticket-dependencies
    provides: "09-01: ticket_links, TicketLink, find_cycle, add_dependency / remove_dependency, the dependency write rule"
provides:
  - dependency_service read model (row_summaries, ticket_block, tree, phase_graph), read-only, never imported by ticket_service
  - core/dep_graph.capped_tree (BFS, expand-once, TREE_MAX_DEPTH 30, TREE_MAX_NODES 200) and layer_depths (pure)
  - depends_on and readiness {ready, blocked_by, blocks_count} on every REST ticket row; dependencies {needs, blocks, ready, blocked_by} on single answers
  - PUT/DELETE /tickets/{ref}/dependencies/{dep_ref} (idempotent single-link pair)
  - GET /tickets/{ref}/dependencies/tree?direction=needs|blocks
  - GET /phases/{num}/graph (getPhaseGraph)
  - schemas TicketReadiness, DependencyRef, TicketDependencies, DependencyTreeNode, DependencyTree, PhaseGraphTicket, PhaseGraphOutside, PhaseGraph
affects: [09-04 MCP, 09-05..09-07 UI, 09-08 docs]

tech-stack:
  added: []
  patterns:
    - "Batched row read model: one call per response, a fixed number of statements, none for an empty list"
    - "Expand-once capped BFS tree with a truncated flag (iterative, no recursion)"

key-files:
  created:
    - api/src/services/dependency_service.py
    - api/src/tests/test_ticket_dependency_reads.py
  modified:
    - api/src/core/dep_graph.py
    - api/src/schemas/ticket.py
    - api/src/schemas/phase.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/ticket_responses.py
    - api/src/api/v1/tickets.py
    - api/src/api/v1/roadmap.py
    - api/src/tests/test_ticket_dependencies.py
    - api/src/tests/test_dep_graph.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Needs and blocks in the single-ticket block are ordered open first, then closed, each by id; blocked_by is by id"
  - "Phase graph tickets are ordered by depth, then id; levels list keys by id; outside rows by id"
  - "layer_depths gives nodes left in a cycle one level after the deepest assigned depth (0 when none was assigned)"
  - "The node cap counts repeats; truncated is set only when something was actually left out"
  - "The phase graph route is read-only: no ensure_current and no commit (no cycle badges in it)"

requirements-completed: [DEP-03]

actuals:
  tokens: 26000
  tasks: 3
  commits: 3
plan_head_before: f8173951893c62b24a3932e99c5246db9934205b
plan_head_after: 0fdcd476c0e9a01c8c2a1d7706200f112bc9bc63

duration: 18min
completed: 2026-11-13
status: complete
---

# Phase 9 Plan 02: Dependency reads, the single-link pair, tree and phase graph Summary

**Every REST ticket row now carries `depends_on` and `readiness` (two `ticket_links` statements per response), single answers list needs and blocks with status, a one-link `PUT`/`DELETE` pair reuses 09-01's rule, and the capped tree and phase graph are one request each.**

## Performance

- **Duration:** about 18 min of work, plus a 10-minute full-suite run
- **Started:** 2026-11-13T02:28:04Z
- **Completed:** 2026-11-13T02:46:06Z
- **Tasks:** 3
- **Files modified:** 13 (2 created, 11 modified)

## Accomplishments

- `dependency_service` is a read-only model. It imports only the models, and `ticket_service` never imports it. It has four functions:
  - `row_summaries` runs 2 statements per response and none for an empty list.
  - `ticket_block` runs 2 statements.
  - `tree` runs 2 statements: all links, then the tickets in the result.
  - `phase_graph` runs 2 statements: the links touching the phase, then the outside tickets. It runs none for an empty phase.
- `ticket_responses` fills `depends_on` and `readiness` on every row. Single answers (GET, PATCH, create and take) also carry `dependencies`, and list rows keep it `null`.
- `core/dep_graph` gains two pure functions. Neither uses recursion.
  - `capped_tree` is a breadth-first walk that expands each ticket once. It stops at 30 levels and 200 nodes (repeats count toward the 200) and sets a `truncated` flag when it cuts anything.
  - `layer_depths` gives each ticket its longest in-phase dependency path using Kahn's algorithm. It still terminates on cyclic data.
- REST additions:
  - `PUT` and `DELETE /tickets/{ref}/dependencies/{dep_ref}` add or remove one link. Both are idempotent and apply the same rule and event as the whole list. A plain member gets 403 on a real change and 200/204 on a no-op.
  - `GET /tickets/{ref}/dependencies/tree?direction=needs|blocks`. Any other direction is 422 `invalid_input`.
  - `GET /phases/{num}/graph`: 422 `invalid_phase_num` for a malformed number, 404 for an unknown one.
- The contract is refreshed. `api/openapi.json` carries all the new models, and the generated client has `getPhaseGraph`, `PhaseGraph*`, `TicketReadiness` and `TicketDependencies`.

## Task Commits

1. **Task 1 (tracer): rows say what they need and whether they are ready** - `ce05d62c` (feat)
2. **Task 2: single-link PUT/DELETE pair and the capped tree** - `53a43942` (feat)
3. **Task 3: phase graph and the refreshed contract** - `0fdcd476` (feat)

## Files Created/Modified

- `api/src/services/dependency_service.py`: the read model (`row_summaries`, `ticket_block`, `tree`, `phase_graph`)
- `api/src/core/dep_graph.py`: `TREE_MAX_DEPTH`, `TREE_MAX_NODES`, `TreeNode`, `capped_tree`, `layer_depths`
- `api/src/schemas/ticket.py`: `TicketReadiness`, `DependencyRef`, `TicketDependencies`, `DependencyTreeNode`, `DependencyTree`; three new `TicketResponse` fields
- `api/src/schemas/phase.py`: `PhaseGraphTicket`, `PhaseGraphOutside`, `PhaseGraph`
- `api/src/api/v1/ticket_responses.py`: one `row_summaries` call per response; `dependencies_out` and `dependency_ref_out`
- `api/src/api/v1/tickets.py`: `add_ticket_dependency`, `remove_ticket_dependency`, `get_dependency_tree` (the link model is never named here)
- `api/src/api/v1/roadmap.py`: `get_phase_graph`
- Tests:
  - `test_ticket_dependency_reads.py` has 13 tests: the tracer, rows, the block, statement counts, the tree and the graph.
  - `test_ticket_dependencies.py` gains 4 tests for the pair.
  - `test_dep_graph.py` gains 13 tests for `capped_tree` and `layer_depths`.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

**1. [Contract] The contract is refreshed in every task commit, not only in Task 3**
- Task 1 changed the response schema, so I ran export and codegen in each task and committed them together, following the executor rule. The final state is the same as the plan's.

**2. [Contract] `DependencyTree` is in `api/openapi.json` but not in the generated client**
- The `tickets` tag is not in `GENERATED_TAGS` (`ui/openapi-config.mjs`, D-33), so codegen emits no ticket endpoints. `DependencyTree` / `DependencyTreeNode` therefore appear only in `api/openapi.json`. The phase graph is under the generated `roadmap` tag, so `getPhaseGraph` and `PhaseGraph*` are generated. `TicketReadiness` and `TicketDependencies` come through `PhaseDetail.tickets`.
- This does not block 09-05: that plan hand-writes these types in `ui/src/entities/Ticket/model/types.ts`, as it already does for the ticket endpoints. The plan's automated check only greps `getPhaseGraph` and `TicketReadiness`, and both pass. I did not add the `tickets` tag, because it would collide with the hand-written ticket endpoints.

**Total deviations:** 0 auto-fixes; 2 contract notes with no behaviour change.

## Issues Encountered

None.

## Verification

- Targeted suites per task passed: the reads, the dependencies, `test_dep_graph`, `test_ticket_tz`, `test_phase2`, `test_cycles_take`, `test_forced_change` (all three new ticket routes and the graph route are gated through `app.routes`), `test_layering` (`test_only_ticket_service_writes_ticket_links` still passes) and `test_roadmap_phases`.
- Full api suite: **5927 passed, 3 deselected** (the load tests) in 10 min 10 s.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Re-running export and codegen and then `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated` after the last commit shows no diff.
- `npm --prefix ui run build` passes. UI vitest: 3137 passed (150 files). ESLint is clean.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

- 09-04 (MCP) can serialize from `dependency_service.ticket_block` / `row_summaries` / `tree` / `phase_graph` without new queries.
- 09-05..09-07 (UI) can use these:
  - rows: `depends_on` and `readiness`; single answers: `dependencies`
  - the pair `PUT`/`DELETE /tickets/{ref}/dependencies/{dep_ref}`, answering the block / 204
  - `GET /tickets/{ref}/dependencies/tree`, to hand-write in the Ticket entity
  - the generated `useGetPhaseGraphQuery`

---
*Phase: 09-ticket-dependencies*
*Completed: 2026-11-13*

## Self-Check: PASSED
