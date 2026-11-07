---
phase: 03-friday-report-and-team-dashboard
plan: 05
subsystem: api
tags: [fastapi, sqlalchemy, sqlite, json_each, mcp, rtk-query-codegen, team-dashboard]

requires:
  - phase: 03-01
    provides: report_service (report_status, WeeklyReport timestamps), notifications.reason, migration 0011
  - phase: 03-04
    provides: mention notifications (reason "mention") with COMMENT_ADD / COMMENT_EDIT payload excerpt
provides:
  - team_query_service (team_status, spec_progress, cycle_progress, my_work, team_date, _aware, _stuck_days)
  - GET /api/v1/team/status, GET /api/v1/me/work, GET /api/v1/specs/progress (tag team)
  - MCP team_status and spec_progress; my_work extended additively (23 tools, final for phase 3)
  - STUCK_AFTER_DAYS setting (default 3, 1-60)
  - report_service.report_summary (status + updated_at + submitted_at, read only)
  - generated hooks useTeamStatusQuery, useGetMyWorkQuery, useSpecProgressQuery (+ lazy variants)
affects: [03-06 Team page, 03-07 My work page, phase 4 (open_prs, prs_waiting_review, reviews slots)]

actuals:
  tokens: 35500
  tasks: 3
  commits: 5
plan_head_before: 887f92a71f28fb2b53b2ef204944f92a13072a2d
plan_head_after: 6ff4feaf9232c35fe482db886ae5d465e803a4bd

tech-stack:
  added: []
  patterns:
    - "Service returns dataclasses; schemas/team.py converters build the Pydantic response, REST returns it and MCP returns its model_dump(mode='json') (parity by construction)"
    - "Day math only in team_query_service.team_date() (TEAM_TZ); every stored timestamp through _aware()"
    - "Statement-count backstop via SQLAlchemy before_cursor_execute listener"

key-files:
  created:
    - api/src/services/team_query_service.py
    - api/src/schemas/team.py
    - api/src/api/v1/team.py
    - api/src/mcp_server/tools/team.py
    - api/src/tests/test_team_status.py
    - api/src/tests/test_team_stuck.py
    - api/src/tests/test_spec_progress.py
    - api/src/tests/test_my_work.py
  modified:
    - api/src/services/report_service.py
    - api/src/core/config.py
    - .env.example
    - api/src/schemas/__init__.py
    - api/src/api/v1/__init__.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/tools/__init__.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/server.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_setup_doc.py
    - _docs/MCP-SETUP.md
    - api/openapi.json
    - ui/openapi-config.mjs
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/api/generated/trackerApi.ts
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "REST/MCP parity by construction: one converter per response in schemas/team.py; MCP returns the REST model's JSON dump (MCP my_work adds me/total/by_status and wraps mention excerpts with untrusted())"
  - "Person groups and the stuck list come from one query of all IN_PROGRESS/IN_REVIEW/BLOCKED tickets with selectinload(assignees), grouped in Python, instead of a (TicketAssignee.user_id, Ticket) row query: the stuck list needs assignees too"
  - "Last status change = grouped max(STATUS_CHANGE.created_at) with the Python fallback to tickets.created_at (one statement, no outer join)"
  - "My work this_week lists only non-empty groups in the fixed order IN_PROGRESS, IN_REVIEW, BLOCKED, TODO, BACKLOG, DONE (UI-SPEC: each group only when non-empty)"
  - "report_service.report_summary added (read only) and report_status now delegates to it; my_work reads report_summary"
  - "Stuck boundary is inclusive (days >= STUCK_AFTER_DAYS) in TEAM_TZ calendar days; STUCK_AFTER_DAYS bounded 1-60"
  - "GET /specs/progress and MCP spec_progress run ensure_current and commit, like every team view"

patterns-established:
  - "Team read model: computed on read, grouped queries, no per-person numbers, name order only"

requirements-completed: [DASH-01, DASH-02, DASH-03, DASH-04, DASH-05, DASH-06]

coverage:
  - id: D1
    description: "Team status: people in name order with current/in-review/blocked, last active by TEAM_TZ day, Free + distinct suggested next, no per-person numbers, REST/MCP parity, fresh DB gets a cycle"
    requirement: DASH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_status.py (13 tests)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Free + suggested next ticket (distinct, then repeating; IDEA/closed/assigned/out-of-cycle never suggested)"
    requirement: DASH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_status.py#test_free_people_get_distinct_suggestions_then_repeat"
        status: pass
    human_judgment: false
  - id: D3
    description: "Stuck tickets (STUCK_AFTER_DAYS, inclusive, creation fallback, oldest first, ticket-only flag) and cycle progress"
    requirement: DASH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_stuck.py (10 tests)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Spec progress over json_each with array/text guards, exact lowercase prefix, distinct per label, open-first order"
    requirement: DASH-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_spec_progress.py (4 tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "My work: this week's groups with stuck_days, unread mentions <= 14 days, report status without creating a draft, MCP my_work additive and in parity"
    requirement: DASH-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_my_work.py (8 tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "Everything over REST and MCP from one service; 23 MCP tools; guide and auto-approve lists; contract regenerated"
    requirement: DASH-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py"
        status: pass
      - kind: other
        ref: "export_openapi + npm run codegen; git diff --exit-code api/openapi.json ui/src/shared/api/generated/"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-11-07
status: complete
---

# Phase 3 Plan 05: Team read model (team status, stuck, cycle and spec progress, my work) Summary

**One `team_query_service`, computed on read, serves `GET /team/status`, `/specs/progress`, `/me/work` and MCP `team_status`, `spec_progress`, extended `my_work` through shared converters: people in name order with Free + suggested next, TEAM_TZ last-active days, `STUCK_AFTER_DAYS` stuck tickets, done/total cycle progress, guarded `json_each` spec progress, and each member's week, mentions and report status (23 MCP tools).**

## Performance

- **Duration:** 16 min
- **Started:** 2026-11-07T20:22:50Z
- **Completed:** 2026-11-07T20:39:00Z
- **Tasks:** 3
- **Files modified:** 27

## Accomplishments

- `team_status`: every active user (members and leads) ordered by name then username; current / in-review / blocked tickets in priority-then-id order; `last_active_on` from one grouped `max(activity_events.created_at)` by actor converted to the TEAM_TZ day; Free = nothing in progress or in review, with distinct suggested unassigned TODO/BACKLOG cycle tickets in roster order, repeating when they run out; `today` in TEAM_TZ. No count, score, rank or percent key on a person (tested).
- Stuck: IN_PROGRESS/IN_REVIEW/BLOCKED with the latest STATUS_CHANGE (or creation) `STUCK_AFTER_DAYS` or more team days ago, inclusive; `stuck_days` on every ticket row, a team-wide stuck list oldest first, `stuck_after_days`, empty `prs_waiting_review`. Cycle progress done/total (WONTFIX excluded; 0 of 0 for an empty week). Spec progress for exact `spec:` labels with legacy-value guards.
- `my_work`: the caller's active-cycle tickets in non-empty groups with `stuck_days`, unread mention notifications of the last 14 days newest first (gone once read, edit mentions included), report status with timestamps via `report_service.report_summary` (never creates a draft), cycle progress, `reviews: []`. MCP `my_work` keeps `me`, `total`, `by_status` unchanged and adds these fields with `untrusted()` excerpts; server instructions name the team tools and say there are no per-person numbers.
- Contract: tag `team` in the codegen filter and `rtkApi` tagTypes; `useTeamStatusQuery`, `useGetMyWorkQuery`, `useSpecProgressQuery` generated. Docs: ARCHITECTURE (Components, request flow 10, 23 tools), CLAUDE.md (MCP 23 tools, Team views, key paths, curl examples), CHANGELOG, MCP guide (Russian rows, examples, autoApprove arrays).

## Task Commits

1. **Task 1: Team status over REST and MCP (tracer)** - `4f392ff` (feat); tracer gate re-ran `<verify>` green before expansion
2. **Task 2: Stuck, cycle and spec progress** - `c9dea6a` (test, RED), `1060c6e` (feat, GREEN)
3. **Task 3: My work** - `056d918` (test, RED), `6ff4fea` (feat, GREEN)

## Files Created/Modified

- `api/src/services/team_query_service.py` - the read model (team_status, spec_progress, cycle_progress, my_work, helpers)
- `api/src/schemas/team.py` - response models and the shared converters
- `api/src/api/v1/team.py` - the three GET routes (commit after ensure_current)
- `api/src/mcp_server/tools/team.py` - `team_status`, `spec_progress`
- `api/src/mcp_server/tools/tickets.py` - `my_work` extended additively
- `api/src/services/report_service.py` - `report_summary` (read only)
- `api/src/core/config.py`, `.env.example` - `STUCK_AFTER_DAYS`
- tests: `test_team_status.py`, `test_team_stuck.py`, `test_spec_progress.py`, `test_my_work.py`, `test_mcp.py` (23), `test_mcp_setup_doc.py` (AUTO_APPROVE_OK)

## Decisions Made

See `key-decisions` in the frontmatter. The main one: parity between REST and MCP is structural (MCP returns the REST model's JSON dump), so the parity tests compare whole payloads with `==`.

## Deviations from Plan

### Auto-adjusted

**1. [Rule 3 - Blocking/structure] Ticket groups from one selectinload query instead of a (TicketAssignee.user_id, Ticket) row query**
- **Found during:** Task 1
- **Issue:** Task 2's stuck list needs each stuck ticket's assignees; a user-id/ticket row query would need a second assignee lookup.
- **Fix:** `_working_tickets` loads every IN_PROGRESS/IN_REVIEW/BLOCKED ticket with `selectinload(Ticket.assignees)` (two statements) and groups in Python. Still a handful of grouped queries; the 9-person statement-count test (<= 12 SELECTs) passes.
- **Commit:** 4f392ff

**2. [Rule 3] Latest status change computed without an outer join**
- **Found during:** Task 2
- **Issue:** The plan described an outer-joined grouped subquery with a `tickets.created_at` fallback; the tickets are already loaded.
- **Fix:** One grouped `max(created_at)` over STATUS_CHANGE events for the ticket ids, fallback to the loaded `created_at` in Python. Same result, one statement.
- **Commit:** 1060c6e

**3. [Plan option taken] `report_service.report_summary` instead of calling `report_status` from my_work**
- **Found during:** Task 3
- **Issue:** My work needs `updated_at` and `submitted_at`; the plan allowed adding `report_summary` and using it from both places.
- **Fix:** `report_summary` added; `report_status` now delegates to it. The plan's key_link grep pattern `report_service.report_status` therefore matches `report_service.report_summary` in team_query_service instead.
- **Commit:** 6ff4fea

**4. [Interpretation] `this_week` lists only non-empty groups**
- The plan listed the group order; UI-SPEC says each group shows only when non-empty, so the API omits empty groups (order fixed).

**Total deviations:** 4 (2 structural simplifications, 1 plan-offered option, 1 interpretation). **Impact:** none on behaviour or the contract the plan specified.

## Issues Encountered

- ruff F811 when importing the `as_user` fixture across test modules; each new test module defines its own `as_user` fixture (as `test_mcp_reports.py` does).

## Known Stubs

Intentional contract slots for Phase 4 (GitHub), specified by D-14/D-15/D-18 and the plan, not defects: `open_prs` on each person, `prs_waiting_review` on the team status, `reviews` on my work, all always `[]`. Not added to the windows ledger because they are designed slots, not unfinished work.

## Verification

- Backend: `.venv/bin/python -m pytest -q` → **979 passed** (35 new tests in this plan); `uvx ruff@0.17.2 check .` and `format --check .` clean.
- UI: `npm --prefix ui test` → **504 passed (61 files)**; `npm --prefix ui run build` ok; `npm --prefix ui run lint` clean.
- Contract: export + codegen re-run after the last commit leaves `api/openapi.json` and `ui/src/shared/api/generated/` unchanged.
- Acceptance greps of all three tasks pass (one `ZoneInfo(` construction, inside `team_date`; no `render_derived` or `.like(`; `== 23` tool count; hooks present; `team_query_service` in ARCHITECTURE and CLAUDE.md; "23 tools" in CLAUDE.md).

## Next Phase Readiness

Ready for 03-06 (Team page) and 03-07 (My work page): the generated hooks and response shapes are in place.

## Self-Check: PASSED

- Created files exist: team_query_service.py, schemas/team.py, api/v1/team.py, tools/team.py, the four test files.
- Commits 4f392ff, c9dea6a, 1060c6e, 056d918, 6ff4fea are ancestors of HEAD.
