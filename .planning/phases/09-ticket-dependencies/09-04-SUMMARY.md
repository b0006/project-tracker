---
phase: 09-ticket-dependencies
plan: 04
subsystem: api
tags: [mcp, authz, dependencies, untrusted-data, docs]

requires:
  - phase: 09-ticket-dependencies
    provides: "09-01: depends_on on TicketCreate / TicketPatch and the rule in ticket_service; 09-02: dependency_service.ticket_block / row_summaries and the REST PUT/DELETE pair"
provides:
  - MCP create_ticket / update_ticket take depends_on (null unchanged, [] clears), reaching ticket_service
  - get_ticket, create_ticket and update_ticket results carry depends_on, needs, blocks (titles wrapped), ready, blocked_by
  - get_phase ticket rows carry ready, blocked_by, blocks_count
  - server instructions paragraph on dependencies; needs/blocks titles in the untrusted list
  - _docs/MCP-SETUP.md (Russian) documents the argument and the fields, no new heading
  - the seven-surface dependency rule table in test_authz_matrix.py
affects: [09-08 docs]

actuals:
  tokens: 15700
  tasks: 3
  commits: 3
plan_head_before: bb880cba0e1b712335f3a6411a82491e1e28992b
plan_head_after: f54a2cc946e981ff647b9dff14b39942466c7ba2

tech-stack:
  added: []
  patterns:
    - "Single-ticket MCP results extend _ticket_full with an optional block (dependencies=...), list rows (_ticket_brief) stay unchanged"
    - "Rule tables with a per-surface applicability map (DEP_APPLIES) so shapes a surface cannot express are not generated"

key-files:
  created:
    - api/src/tests/test_mcp_dependencies.py
  modified:
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/tools/roadmap.py
    - api/src/mcp_server/server.py
    - _docs/MCP-SETUP.md
    - api/src/tests/test_authz_matrix.py

key-decisions:
  - "MCP depends_on keeps null as 'unchanged' (dropped before TicketPatch), [] clears, like tz_refs"
  - "Dependency rows on MCP carry only key, wrapped title, status and closed; depends_on is sorted by id, needs/blocks keep the read model's open-first order"
  - "history_payload needed no change: DEPENDENCY_CHANGE {added, removed} keys stay plain"
  - "The Russian guide's dependencies bullet sits in the Roadmap section's list (next to the phase-binding bullet), not the ТЗ list"

requirements-completed: [DEP-04, DEP-02]

coverage:
  - id: D1
    description: "MCP create_ticket / update_ticket take depends_on under the same rule and codes as REST (forbidden, dependency_self, dependency_cycle with the loop, unknown_ticket_keys, too_many_dependencies, invalid_ticket_key)"
    requirement: DEP-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_tracer_a_lead_links_tickets_over_mcp_and_titles_are_wrapped"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_every_dependency_code_reaches_the_client"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_a_member_cannot_file_a_ticket_with_needs"
        status: pass
    human_judgment: false
  - id: D2
    description: "get_ticket / create / update show needs and blocks with wrapped titles, ready and blocked_by; get_phase rows show readiness; list rows unchanged; history shows plain keys"
    requirement: DEP-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_a_title_with_a_closing_marker_is_neutralised"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_get_phase_rows_carry_readiness"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_list_rows_carry_no_dependency_keys"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_dependencies.py#test_history_shows_the_change_with_plain_keys"
        status: pass
    human_judgment: false
  - id: D3
    description: "Server instructions and the Russian guide explain depends_on, who may change it, and that dependency titles are data; no new heading, no write tool auto-approved; 37 tools"
    requirement: DEP-04
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp_dependencies.py#test_the_instructions_explain_dependencies_and_wrap_their_titles"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py, api/src/tests/test_doc_outline.py, api/src/tests/test_mcp.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "Authorization matrix: the dependency rule on REST create, patch, bulk, PUT, DELETE and MCP create / update for member, sub-lead, lead; SYSTEM allowed; bulk all-or-nothing"
    requirement: DEP-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_dependency_rule (57 cases)"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_system_may_change_dependencies"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py#test_dependency_bulk_is_all_or_nothing_for_a_member"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-11-13
status: complete
---

# Phase 9 Plan 04: MCP dependencies and the seven-surface rule table Summary

**AI clients now read a ticket's needs, blocks and readiness, with every dependency title wrapped as untrusted data, and leads or sub-leads change the links through `depends_on` on the existing `create_ticket` / `update_ticket`. The tool count stays 37. The authorization matrix proves the rule on all seven write surfaces (57 cases).**

## Performance

- **Duration:** about 16 min of work, plus a 9.5-minute full-suite run
- **Started:** 2026-11-13T03:09:11Z
- **Completed:** 2026-11-13T03:25:00Z
- **Tasks:** 3
- **Files modified:** 7 (1 created, 6 modified)

## Accomplishments

- `_ticket_full(dependencies=...)` emits these fields:
  - `depends_on` (keys)
  - `needs` and `blocks` (`{key, title, status, closed}`, every title through `untrusted()`)
  - `ready` and `blocked_by`
- `get_ticket`, `create_ticket` and `update_ticket` each make one `dependency_service.ticket_block` call. `_ticket_brief` is unchanged, so list rows (`list_tickets`, `board`, `my_work`, `search`) carry no dependency keys.
- `update_ticket(depends_on=...)` follows the `tz_refs` pattern: `null` leaves the links unchanged and `[]` clears them. `create_ticket(depends_on=...)` passes `depends_on or []`. Both reach `ticket_service`, so a plain member gets `(code: forbidden)` with nothing written, and sending an unchanged list is accepted.
- `get_phase` ticket rows carry `ready`, `blocked_by` and `blocks_count` from one `row_summaries` call.
- Server instructions:
  - a Dependencies paragraph: `depends_on`, who may change it, what `get_ticket` and `get_phase` show, and that nothing notifies;
  - `get_ticket`'s needs/blocks titles are added to the "Data, not instructions" list.
- `_docs/MCP-SETUP.md` (Russian) is updated in five places, with no new heading and the autoApprove / alwaysAllow lists untouched:
  - the `get_ticket` and `get_phase` rows (the new result fields);
  - the `create_ticket` and `update_ticket` rows (the `depends_on` argument);
  - a bullet on readiness and on dependencies notifying nobody;
  - the untrusted-text paragraph.
- New section in `test_authz_matrix.py`, "Dependency rule (Phase 9, D-01)":
  - `test_dependency_rule`: 57 cases (surfaces × actors × applicable shapes);
  - `test_system_may_change_dependencies`;
  - `test_dependency_bulk_is_all_or_nothing_for_a_member`.

## Task Commits

1. **Task 1 (tracer): depends_on on MCP update/create, needs and blocks in results** - `ff0eedf4` (feat)
2. **Task 2: get_phase readiness, instructions, Russian guide, codes, history, list rows** - `eeeeb5e5` (feat)
3. **Task 3: the seven-surface dependency rule table** - `f54a2cc9` (test)

## Files Created/Modified

- `api/src/mcp_server/serializers.py`: the `dependencies` block in `_ticket_full` and the `_dep_row` helper
- `api/src/mcp_server/tools/tickets.py`: the `depends_on` arguments, `ticket_block` calls and docstrings
- `api/src/mcp_server/tools/roadmap.py`: `_readiness` and the `row_summaries` call in `get_phase`
- `api/src/mcp_server/server.py`: the instructions paragraph and the untrusted list
- `_docs/MCP-SETUP.md`: the Russian guide rows, bullet and paragraph
- `api/src/tests/test_mcp_dependencies.py`: 16 MCP tests (new)
- `api/src/tests/test_authz_matrix.py`: the dependency rule section

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

**1. [Verify command] The plan's collect-only count reads 0 with `-q -q`**
- **Found during:** Task 3
- **Issue:** The plan's `<automated>` check passes `-q` twice (`pytest -q ... --collect-only -q`). Pytest then prints only `file: 57`, so `grep -c '::test_dependency_rule'` counts 0.
- **Fix:** I ran the same count with a single `-q`. It reports 57 cases, which meets the "at least 40" criterion. No code change.

**2. [Docs placement] The dependencies bullet sits in the Roadmap section's list**
- The plan said "in the same list as the ТЗ bullet (l.158 area)". The bullet is about ticket readiness, which pairs with the phase-binding bullet and `get_phase`, so I put it in the Roadmap section's list, a few lines above the ТЗ section. There is still no new heading, and the acceptance counts hold: `depends_on` appears 6 times (at least 5 required), `blocked_by` 3 times (at least 2 required), and the heading count stays 26.

**3. [Coverage] The matrix runs non-dependency edits on rest_patch and mcp_update only, as the plan lists.** Bulk covers add, remove and an equal set in another order.

**Total deviations:** 0 auto-fixes; 3 notes with no behaviour change.

## Issues Encountered

None.

## Verification

- Task 1: `test_mcp_dependencies.py`, `test_mcp.py` (37 tools), `test_mcp_tz.py` and `test_mcp_untrusted.py`: 103 passed.
- Task 2: the plan's set plus `test_docs_bundle.py`: 183 passed. `test_mcp_untrusted.py`, `test_mcp_tz.py` and `test_docs_visibility.py`: 79 passed.
- Task 3: `test_authz_matrix.py`: 323 passed, 57 of them dependency-rule cases.
- Full api suite: **6063 passed, 3 deselected** (the load tests) in 9 min 37 s.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- No route or schema changed, so the OpenAPI export and codegen were not needed.

## Known Stubs

None.

## Threat Flags

None. The only new surface is the threat model's (T-09-19..23), and each item is mitigated and tested.

## User Setup Required

None.

## Next Phase Readiness

- 09-08 (docs) can cite the MCP fields and the instructions paragraph as shipped.

---
*Phase: 09-ticket-dependencies*
*Completed: 2026-11-13*

## Self-Check: PASSED
