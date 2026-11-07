---
phase: 03-friday-report-and-team-dashboard
plan: 01
subsystem: api
tags: [fastapi, sqlalchemy, sqlite-triggers, alembic, mcp, rtk-query-codegen, friday-report]
status: complete

requires:
  - phase: 02-weekly-cycles-and-ticket-keys
    provides: cycles (ensure_current, _find, UTCDateTime windows), ticket keys (format_ticket_key, _MAX_ID), MCP conventions (_actor, untrusted, mcp_adapter), generated client
provides:
  - migration 0011 (weekly_reports, append-only weekly_report_submissions, notifications.reason)
  - pure core/report_format (draft line, member block, ru_range, team header/text, UL-n key regex)
  - report_service (build_draft, open_report, draft_for, save_report, regenerate_report, submit_report, validate_sections, report_status)
  - cycle_calendar.prev_week, cycle_service.resolve_report_cycle
  - REST GET /reports/me, PUT /reports/{id}, POST /reports/{id}/regenerate, POST /reports/{id}/submit
  - MCP draft_weekly_report, submit_weekly_report (20 tools)
  - AppError.extra (ADR 0015), codes stale_draft, unknown_ticket_keys, problems_required, report_too_long
  - generated hooks useGetMyReportQuery, useLazyGetMyReportQuery, useSaveReportMutation, useRegenerateReportMutation, useSubmitReportMutation
affects: [03-02 report editor UI, 03-03 team report, 03-04 mentions (notifications.reason), 03-05 my_work report status, phase 4 scheduled drafts, phase 6 posting]

actuals:
  tokens: 35500
  tasks: 3
  commits: 5
plan_head_before: d8a5bc407cca4d3fae961bdd476493dff9a83459
plan_head_after: b1c1f142bff26077a382a04b014464f57cee516b

tech-stack:
  added: []
  patterns:
    - "Append-only table enforced by SQLite BEFORE UPDATE/DELETE triggers, mirrored in conftest and dropped only around _truncate"
    - "Optimistic concurrency with an integer revision checked inside BEGIN IMMEDIATE (409 stale_draft)"
    - "AppError.extra: additive error payload merged into the REST body without overriding detail/code"
    - "Write-path check order: ownership (404) -> editable week (409) -> revision (409) -> validation (422)"

key-files:
  created:
    - api/alembic/versions/0011_reports_and_mentions.py
    - api/src/models/report.py
    - api/src/core/report_format.py
    - api/src/services/report_service.py
    - api/src/schemas/report.py
    - api/src/api/v1/reports.py
    - api/src/mcp_server/tools/reports.py
    - api/src/tests/test_reports.py
    - api/src/tests/test_reports_draft.py
    - api/src/tests/test_report_format.py
    - api/src/tests/test_mcp_reports.py
    - docs/adr/0015-app-error-extra-payload.md
  modified:
    - api/src/core/errors.py
    - api/src/main.py
    - api/src/core/cycle_calendar.py
    - api/src/services/cycle_service.py
    - api/src/models/notification.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_cycle_calendar.py
    - api/src/mcp_server/server.py
    - api/openapi.json
    - ui/openapi-config.mjs
    - ui/src/shared/api/rtkApi.ts
    - ui/src/shared/api/generated/trackerApi.ts
    - _docs/MCP-SETUP.md
    - docs/ARCHITECTURE.md
    - docs/adr/README.md
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "prev_week(2026, 1) is (2025, 52), not the plan's (2025, 1): 2025 has 52 ISO weeks; the test pins the correct value"
  - "A key for any existing week other than current/previous resolves as week=past (read-only), per the plan, including a planned future week"
  - "draft_weekly_report(regenerate=true) on a draft created in the same call does not rebuild twice; it returns the fresh draft at revision 1"
  - "ReportResponse.generated_at/updated_at/submitted_at are nullable, because a past week the member never opened has no row (id null, revision 0)"
  - "Saves do not validate content (only the 50 000 schema cap); validation runs on submit preview and confirm, as D-09 states"
  - "Ticket titles in ticket_refs_json are stored raw (title at submit time); draft lines and blocked hints use the one-line, 120-character title"

patterns-established:
  - "Report services take an aware `now` and call ensure_current; every adapter commits, GETs included"
  - "MCP tools unwrap one outer <untrusted-data> pair on inputs that may be echoed back from earlier tool output"

requirements-completed: [REP-01, REP-02, REP-07]

coverage:
  - id: D1
    description: "Migration 0011: weekly_reports, weekly_report_submissions with append-only triggers, notifications.reason; alembic check clean, one head"
    requirement: REP-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0011_upgrade_from_0010_state_adds_reports_and_reason"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0011_downgrade_drops_only_the_report_schema"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
    human_judgment: false
  - id: D2
    description: "Deterministic draft from STATUS_CHANGE events in the half-open UTC window: DONE and IN_REVIEW rules, planned order and dedup, one-line titles, BLOCKED hints, empty «Сложности»"
    requirement: REP-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_draft.py (7 tests: window edges, reopen, in-review, planned order, titles, blocked hints, determinism)"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_report_format.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "REST open/save/regenerate/submit with revision, preview/confirm, one validation (unknown keys with body keys, problems_required, report_too_long), previous week editable, past read-only, status lifecycle, foreign report 404, immutable snapshots"
    requirement: REP-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports.py (13 tests incl. test_two_concurrent_submits_serialize on file_db)"
        status: pass
    human_judgment: false
  - id: D4
    description: "MCP draft_weekly_report and submit_weekly_report over the same service: draft once, regenerate, wrapped sections, echoed sections unwrap, error codes, REST-then-MCP stale revision; 20 locked tool names; guide documents both and never auto-approves them"
    requirement: REP-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py (6 tests)"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_forced_change.py, api/src/tests/test_authz_matrix.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "MCP tool descriptions and server instructions do not invite invented work, say «Сложности» is the member's own words and that submit is confirmed only after the member agreed"
    requirement: REP-07
    human_judgment: true
    rationale: "Prompt wording quality for AI clients is a judgment call no test asserts (plan prohibition marked verification: judgment)"
  - id: D6
    description: "Generated client hooks for the report routes and a clean contract diff"
    verification:
      - kind: other
        ref: "export_openapi + npm run codegen + git diff --exit-code api/openapi.json ui/src/shared/api/generated/ ; npm --prefix ui run build ; npm --prefix ui test"
        status: pass
    human_judgment: false

duration: 22 min
completed: 2026-11-07
---

# Phase 3 Plan 01: Friday Report Backend (REST + MCP) Summary

**Deterministic Russian Friday-report draft built from each member's own STATUS_CHANGE events in the cycle window, edited with optimistic revisions and submitted as database-enforced append-only snapshots, over four REST routes and two MCP tools sharing one `report_service`.**

## Performance

- **Duration:** 22 min
- **Started:** 2026-11-07T19:04:39Z
- **Completed:** 2026-11-07T19:26:30Z
- **Tasks:** 3 (Task 1 tracer, Tasks 2-3 TDD)
- **Files modified:** 36

## Accomplishments

- Migration 0011 with `weekly_reports`, `weekly_report_submissions` (BEFORE UPDATE/DELETE triggers that abort with `weekly_report_submissions is append-only`) and `notifications.reason` (plain `add_column`, default `watching`); no batch mode, FTS triggers untouched, `alembic check` clean, one head.
- `report_service`: draft on demand, regenerate, autosave with `revision` (409 `stale_draft`), preview/confirm submit with one `validate_sections`, status `not_started | draft | submitted | edited_after_submit`, ownership 404, current and previous week editable, older weeks read-only (409 `cycle_read_only`).
- Pure `core/report_format.py`: draft line, member block (`—` for empty sections, plain text), `ru_range`, `team_header`, `render_team_text`, whole-key `UL-n` regex; the en dash is an escape (RUF001 clean).
- REST `GET /reports/me`, `PUT /reports/{report_id}`, `POST /reports/{report_id}/regenerate`, `POST /reports/{report_id}/submit`; `AppError.extra` merged into the REST body (ADR 0015), so `unknown_ticket_keys` returns `keys`.
- MCP `draft_weekly_report` and `submit_weekly_report` (20 tools), server instructions and `_docs/MCP-SETUP.md` with the Russian draft → polish → preview → confirm dialogue; neither tool is auto-approved.
- Codegen tag `reports`: `useGetMyReportQuery`, `useLazyGetMyReportQuery`, `useSaveReportMutation`, `useRegenerateReportMutation`, `useSubmitReportMutation` for 03-02.

## Task Commits

1. **Task 1: open, preview and submit over REST, append-only snapshot (tracer)** - `3568c3f` (feat)
2. **Task 2: full draft rules, save, regenerate, validation, previous week** - `3d6d5da` (test, RED), `6bc5f75` (feat, GREEN)
3. **Task 3: MCP tools, generated hooks, docs** - `33ecb7c` (test, RED), `b1c1f14` (feat, GREEN)

## Verification

- Backend: `cd api && .venv/bin/python -m pytest -q` → **865 passed** (baseline before the plan: 808). `uvx ruff@0.17.2 check .` and `format --check .` clean.
- Migrations: `alembic upgrade head` on an empty DB, `alembic check` ("No new upgrade operations detected"), exactly one head (`0011`).
- UI: `npm --prefix ui run build` OK, `npm --prefix ui test` → **407 passed** (51 files), `npm --prefix ui run lint` clean.
- Contract: re-running export + codegen after the last commit leaves `api/openapi.json` and `ui/src/shared/api/generated/` unchanged.
- Tracer gate (Task 1): its `<verify>` (report + migration tests, full suite, alembic upgrade/check/heads, export + codegen + build) re-run green before expansion.

## TDD Gate Compliance

- Task 2: RED `3d6d5da` (23 failing: missing format helpers, routes, rules) → GREEN `6bc5f75`.
- Task 3: RED `33ecb7c` (7 failing: tools not registered, count 18 ≠ 20) → GREEN `b1c1f14`.
- No REFACTOR commits were needed.

## Files Created/Modified

See `key-files` in the front matter. Notable: `api/src/services/report_service.py` (all report rules), `api/src/core/report_format.py` (pure channel format), `api/src/mcp_server/tools/reports.py` (MCP adapter), `api/src/tests/conftest.py` (`_APPEND_ONLY_DDL` created in `_init_db`, dropped and re-created around `_truncate`).

## Decisions Made

See `key-decisions` in the front matter. Reversibility: migration 0011 is the one-way door (rated in the plan); the shape matches D-06/D-07 exactly. The MCP names and argument shapes (`draft_weekly_report(cycle, regenerate)`, `submit_weekly_report(draft_id, done, planned, problems, revision, confirm)`) are the costly-to-change contract, shipped as specified.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `prev_week(2026, 1)` expected value in the plan was wrong**
- **Found during:** Task 2 (RED tests)
- **Issue:** The plan's behavior says `prev_week(2026, 1) == (2025, 1)`; the week before 2026-W01 (Monday 2025-12-29) is 2025-W52.
- **Fix:** The test pins `(2025, 52)` (plus `(2027, 1) → (2026, 53)` and a mid-year case) and checks `next_week` round-trips.
- **Files modified:** api/src/tests/test_cycle_calendar.py
- **Commit:** 3d6d5da

**2. [Rule 3 - Blocking] Older migration downgrade tests compared trigger sets that now include 0011's triggers**
- **Found during:** Task 1
- **Issue:** `test_0009_downgrade…` and `test_0010_downgrade…` captured the trigger set at head and expected it unchanged after downgrading below 0011, which now (correctly) drops the two append-only triggers.
- **Fix:** Those tests compare against `triggers - APPEND_ONLY_TRIGGERS`; `APPEND_ONLY_TRIGGERS` sits next to `ALL_TRIGGERS`.
- **Files modified:** api/src/tests/test_migrations.py
- **Commit:** 3568c3f

**3. [Rule 2 - Missing critical] Nullable timestamps on the read-only past-week view**
- **Found during:** Task 1 (schema design)
- **Issue:** `ReportResponse` lists `generated_at`, `updated_at`, `submitted_at`, but a past week the member never opened has no row; non-null fields would 500.
- **Fix:** The three fields are `datetime | None`; `id` is `None` and `revision` is `0` for that view.
- **Files modified:** api/src/schemas/report.py, api/src/api/v1/reports.py
- **Commit:** 3568c3f

---

**Total deviations:** 3 auto-fixed (1 bug in the plan's expected value, 1 blocking test update, 1 missing null-safety). **Impact:** no scope change.

## Issues Encountered

- Ruff RUF001 also flags Cyrillic letters that sit next to an escape inside a string (`"\nНет"`), not only the en dash. Tests build such strings from a `NO = "Нет"` constant or a list joined with `"\n"`.

## Known Stubs

None. `notifications.reason` is a column only (default `watching`); the fan-out that sets other reasons is plan 03-04, as the plan states.

## Threat Flags

None beyond the plan's threat model: T-03-01 (triggers + tests), T-03-02 (`_load_own` 404 on REST and MCP, tested), T-03-03 (confirm defaults false, wrapped sections/titles/rendered text, instructions, guide never auto-approves), T-03-05 (50 000 schema cap → `report_too_long`, 4000/10000 service caps, ids above `_MAX_ID` never queried), T-03-06 (`extra` cannot override `detail`/`code`), T-03-07 (revision check inside BEGIN IMMEDIATE, file-DB race test) are all in place. No package was added.

## User Setup Required

None.

## Next Phase Readiness

Ready for 03-02 (browser report editor on the generated hooks). 03-03 can render the team text from `render_team_text` + `team_header` over the stored `rendered_text` of the latest submission per user.

## Self-Check: PASSED

- All 12 created files exist on disk.
- Commits 3568c3f, 3d6d5da, 6bc5f75, 33ecb7c, b1c1f14 are ancestors of HEAD.
