---
phase: 03-friday-report-and-team-dashboard
plan: 03
subsystem: reports
tags: [fastapi, mcp, react, antd, rtk-query, authz, friday-report, team-report]
status: complete

requires:
  - phase: 03-friday-report-and-team-dashboard
    plan: 01
    provides: report_service (build_draft, _create_row, resolve_report_cycle), report_format.team_header / render_team_text, weekly_report_submissions.rendered_text, MCP tools/reports.py
  - phase: 03-friday-report-and-team-dashboard
    plan: 02
    provides: entities/Report barrel, ChannelText, ReportWeekSelector, parseReportCycleRef, getRouteReport, ReportPage
provides:
  - report_service.TeamReport, MissingRow, team_report (lead-only, read-only), create_missing_drafts (lead-only, never overwrites)
  - GET /api/v1/reports/team?cycle= (get_team_report), POST /api/v1/reports/team/drafts (create_missing_drafts)
  - schemas MissingMember, TeamReportResponse, CreateDraftsRequest, CreateDraftsResponse
  - MCP team_report (read-only, lead-only); 21 tools
  - generated useGetTeamReportQuery, useLazyGetTeamReportQuery, useCreateMissingDraftsMutation (re-exported from entities/Report)
  - features/CopyTeamReport (CopyTeamReportButton), features/GenerateDrafts (CreateMissingDraftsButton)
  - pages/TeamReportPage at /report/team; RoutePaths.teamReport, getRouteTeamReport(cycle?)
  - RequireLead props subTitle and action
  - My report lead-only link See the team report
affects: [03-04 / 03-05 team read model (lead-only pattern), 03-06 sidebar and getRouteDashboard callers in RequireLead, 03-07 My work report card (reports tag invalidation), Phase 4 Friday job (calls create_missing_drafts as SYSTEM), Phase 6 posting (posts the same team_text bytes)]

actuals:
  tokens: 29765
  tasks: 3
  commits: 5
plan_head_before: c76418a51be0f413e6c1c5bcdead5d1238027fc0
plan_head_after: f2d7e22505f7ce8d360e050472cbc259046722d9

tech-stack:
  added: []
  patterns:
    - "Lead-only read in the service: require_lead(actor) before the cycle is parsed, so a member gets 403 forbidden on REST and MCP even for an invalid cycle"
    - "Team text computed on read from stored snapshot bytes (latest submission version per user), never re-rendered"
    - "Disabled-button reason tooltips hang on an inline-block span wrapper (disabled buttons get no pointer events)"

key-files:
  created:
    - api/src/tests/test_reports_team.py
    - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
    - ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx
    - ui/src/features/CopyTeamReport/index.ts
    - ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx
    - ui/src/features/GenerateDrafts/CreateMissingDraftsButton.test.tsx
    - ui/src/features/GenerateDrafts/index.ts
    - ui/src/pages/TeamReportPage/TeamReportPage.tsx
    - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx
    - ui/src/pages/TeamReportPage/index.ts
  modified:
    - api/src/services/report_service.py
    - api/src/schemas/report.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/reports.py
    - api/src/mcp_server/tools/reports.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/server.py
    - api/src/tests/test_authz_matrix.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_reports.py
    - api/src/tests/test_mcp_setup_doc.py
    - _docs/MCP-SETUP.md
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/entities/Report/index.ts
    - ui/src/entities/Report/model/types.ts
    - ui/src/entities/Report/api/cacheTags.ts
    - ui/src/pages/ReportPage/ReportPage.tsx
    - ui/src/pages/ReportPage/ReportPage.test.tsx
    - ui/src/shared/const/router.ts
    - ui/src/app/providers/router/AppRouter.tsx
    - ui/src/app/providers/router/RequireLead.tsx
    - ui/src/app/providers/router/RequireLead.test.tsx
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "Team report roster = today's active member users ordered by (name.casefold(), id); leads' latest blocks follow the members' in the same order and are never counted or listed as missing"
  - "team_text keeps only the highest submission version per user for the cycle; drafts never reach it"
  - "Create missing drafts sits in the Submissions card header, shows only when the week is editable, and is disabled (with the reason tooltip) whenever no missing member lacks a draft, including when nobody is missing"
  - "/report/team: a not_found week shows Empty 'No team report for last week.' / 'No team report for <key>.'; a forbidden load error shows 'Only a lead can do that.' as the alert description"
  - "The See the team report and Open my report links carry the page's cycle param (none for this week)"

patterns-established:
  - "Lead-only read models: require_lead first in the service, then a LEAD_ONLY_REST / LEAD_ONLY_MCP matrix row; RequireLead with a route-specific subTitle and action is UX only"

requirements-completed: [REP-03, REP-04, REP-07]

coverage:
  - id: D1
    description: "GET /reports/team: submitted/expected over active members, missing with has_draft in roster order, team_text from stored rendered_text (members then leads), empty string when nobody submitted, deactivated users excluded, past weeks read with no writes"
    requirement: REP-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_counts_missing_list_and_team_text"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_roster_order_is_case_insensitive_and_leads_come_last"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_nobody_submitted_gives_empty_text"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_reading_a_past_week_writes_nothing"
        status: pass
    human_judgment: false
  - id: D2
    description: "team_text is the stored snapshot: a rename, a retitle and later draft edits leave it byte-identical; a resubmission replaces the block with version 2"
    requirement: REP-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_team_text_is_the_stored_snapshot"
        status: pass
    human_judgment: false
  - id: D3
    description: "Lead-only on every surface: member 403 forbidden on GET /reports/team, POST /reports/team/drafts and MCP team_report, also for cycle=abc; lead gets 422 invalid_cycle_key for abc; authz matrix rows"
    requirement: REP-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_member_is_forbidden_even_for_an_invalid_cycle"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_authz_matrix.py (LEAD_ONLY_REST, LEAD_ONLY_MCP team rows)"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py#test_team_report_is_forbidden_for_a_member_even_for_a_bad_cycle"
        status: pass
    human_judgment: false
  - id: D4
    description: "POST /reports/team/drafts creates drafts for members without one, never overwrites (an edited draft stays byte-identical), second call 0, previous works on Monday, older week 409 cycle_read_only, leads and deactivated members get none"
    requirement: REP-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_create_missing_drafts_never_overwrites"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_create_missing_drafts_weeks"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_team.py#test_create_missing_drafts_is_lead_only"
        status: pass
    human_judgment: false
  - id: D5
    description: "MCP team_report (read-only, lead-only): cycle, week, submitted, expected, summary, missing, team_text in untrusted markers; 21 tools; guide documents it and auto-approves it"
    requirement: REP-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp_reports.py#test_team_report_as_the_lead"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp.py#test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py"
        status: pass
    human_judgment: false
  - id: D6
    description: "The tracker never posts the report: report_service imports no HTTP client"
    requirement: REP-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_reports_team.py#test_report_service_has_no_http_client"
        status: pass
    human_judgment: false
  - id: D7
    description: "/report/team page: 6/8 submitted, Copy team report copies team_text byte for byte, skeletons, load error with reload, missing rows, all-submitted and empty-roster copy, helper warning (pluralised), Empty text with Copy disabled and tooltip, refused clipboard keeps text, week selector, invalid key warning, Open my report"
    requirement: REP-03
    verification:
      - kind: component
        ref: "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx"
        status: pass
      - kind: component
        ref: "ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx"
        status: pass
    human_judgment: false
  - id: D8
    description: "Create missing drafts button: one POST on a double click, plural toasts, mapped error, disabled tooltip; visible for this and last week, hidden for past; rows flip to Draft started after the refetch"
    requirement: REP-04
    verification:
      - kind: component
        ref: "ui/src/features/GenerateDrafts/CreateMissingDraftsButton.test.tsx"
        status: pass
      - kind: component
        ref: "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx (Create missing drafts describe block)"
        status: pass
    human_judgment: false
  - id: D9
    description: "Member on /report/team gets 403 Leads only with the report subtitle and Go to my report; /users keeps its copy; a lead sees See the team report on My report with the same cycle param, a member does not"
    requirement: REP-04
    verification:
      - kind: component
        ref: "ui/src/app/providers/router/RequireLead.test.tsx"
        status: pass
      - kind: component
        ref: "ui/src/pages/ReportPage/ReportPage.test.tsx (the lead link describe block)"
        status: pass
    human_judgment: false
  - id: D10
    description: "Missing list does not shame anyone; phone layout moves Copy team report under the card title; overall visual polish"
    requirement: REP-04
    human_judgment: true
    rationale: "Tone and layout are judgment calls, and jsdom does not lay out breakpoints"
  - id: D11
    description: "A lead demoted mid-session gets 'Only a lead can do that.' from the next team report request and the 403 Result on the next render"
    requirement: REP-04
    human_judgment: true
    rationale: "Backstop truth: relies on the existing rtkApi forbidden → /auth/me re-read; the page shows the forbidden copy in its error alert, but the full demote flow was not exercised end to end"

duration: 15 min
completed: 2026-11-07
---

# Phase 3 Plan 03: Team report (lead) Summary

**The lead's Friday is one page and one MCP tool. It shows "6/8 submitted" over active members, who is missing with Draft started / No draft yet, Create missing drafts that never overwrites, and the «Еженедельные отчёты» text built from each latest stored submission and copied byte for byte. It is lead-only in the service, so REST and MCP refuse members even for an invalid cycle.**

## Performance

- **Duration:** about 15 min
- **Started:** 2026-11-07T19:49Z
- **Completed:** 2026-11-07T20:05Z
- **Tasks:** 3
- **Files modified:** 36 (10 created, 26 modified)

## Accomplishments

- `report_service.team_report` and `create_missing_drafts` start with `require_lead(actor)`, before the cycle is parsed. A member gets 403 `forbidden` on `GET /reports/team`, `POST /reports/team/drafts` and MCP `team_report`, even for `cycle=abc`.
- The team text uses only the stored `rendered_text` of each user's latest submission version: members in roster order, then leads. A rename, a retitle or a later draft edit never changes it. Phase 6 can post exactly these bytes.
- MCP now has 21 tools. `team_report` is read-only and lead-only, returns `summary` ("2/3 submitted"), the missing list and `team_text` in untrusted markers, and is documented in Russian in `_docs/MCP-SETUP.md`. The guide may auto-approve it.
- `/report/team` covers every UI-SPEC state. Members get a report-specific "Leads only" page with **Go to my report**. Leads see **See the team report** on My report, the link 03-02 deferred.

## Task Commits

1. **Task 1 (tracer): team report REST + page with copy**: `2e894c5` (feat)
2. **Task 2: create_missing_drafts, MCP team_report, matrix**: RED `dcb8efb` (test), GREEN `dbcd26e` (feat)
3. **Task 3: page states, Create missing drafts button, RequireLead props, lead link, docs**: RED `fa6831f` (test), GREEN `f2d7e22` (feat)

## TDD Gate Compliance

- Task 2: RED `dcb8efb`. 11 tests failed on behaviour: no `/reports/team/drafts` route, no `team_report` tool, a tool count of 20, and the auto-approve set not matching the registered tools. GREEN `dbcd26e`: all pass. No refactor commit.
- Task 3: RED `fa6831f`. 16 tests failed on behaviour: no skeletons or states, no RequireLead props, no lead link, no disabled tooltip. The CreateMissingDraftsButton suite failed because the module did not exist yet. GREEN `f2d7e22`: all pass. No refactor commit.
- Tracer gate (Task 1): `<verify>` re-run green (backend suite, ruff, export + codegen, page test, build) before expansion.

## Files Created/Modified

See the `key-files` frontmatter. Main pieces:
- `api/src/services/report_service.py`: `TeamReport`, `MissingRow`, `team_report`, `create_missing_drafts`, `_active_users`
- `api/src/api/v1/reports.py`: `get_team_report`, `create_missing_drafts`, `team_to_response`, `_cycle_info`
- `api/src/mcp_server/tools/reports.py`: `team_report`
- `ui/src/pages/TeamReportPage/TeamReportPage.tsx`: `?cycle=` parsing, states, missing list, channel card

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] ARCHITECTURE component table still said 18 MCP tools**
- **Found during:** Task 3 (docs)
- **Issue:** the MCP package row in `docs/ARCHITECTURE.md` listed 18 tools and left out `tools/reports.py`. 03-01 had not updated it.
- **Fix:** it now lists `tools/reports.py` (with the lead-only `team_report`) and 21 tools.
- **Files:** `docs/ARCHITECTURE.md`
- **Commit:** `f2d7e22`

**2. [Rule 2 - Missing critical] Not-found and forbidden load states on /report/team**
- **Found during:** Task 3
- **Issue:** the UI-SPEC covers only a generic load error. `?cycle=previous` with no last week, or a key for a week that never existed, would have shown "Couldn't load" with a reload that can never work.
- **Fix:** `not_found` shows Empty "No team report for last week." / "No team report for <key>.", mirroring My report. A `forbidden` error shows the existing copy "Only a lead can do that." as the alert description.
- **Files:** `ui/src/pages/TeamReportPage/TeamReportPage.tsx`
- **Commit:** `f2d7e22`

### Other adjustments (YOLO, recommended option)

- Disabled **Copy team report** and **Create missing drafts** hang their reason tooltip on an inline-block span wrapper, because a disabled button gets no pointer events.
- **Create missing drafts** sits in the Submissions card header, since the UI-SPEC gives no position. It is disabled whenever no missing member lacks a draft, including when nobody is missing.
- My report's title row now spans the 880px column, with the lead link at the right.
- The two feature test files stub `ResizeObserver` (AntD Tooltip), like the page tests.
- The no-HTTP-client prohibition test also rejects `requests`.

**Total deviations:** 2 auto-fixed (1 bug, 1 missing critical), plus 5 minor YOLO adjustments. **Impact:** no scope change. Both fixes add copy for states the spec did not cover.

## Issues Encountered

None.

## Verification

- Backend `cd api && .venv/bin/python -m pytest -q`: 888 passed (865 before 03-03, plus 23 new). `ruff check` and `ruff format --check` are clean.
- UI `npm --prefix ui test`: 59 files, 493 tests passed. `npm --prefix ui run build` is clean. `npm --prefix ui run lint` reports 0 problems.
- Contract: re-exporting `api/openapi.json` and re-running codegen leaves no diff. `ui/package-lock.json` and `api/uv.lock` are unchanged, and no packages were added (T-03-SC).
- Acceptance greps all pass:
  - `require_lead(actor)` is the first statement in both service functions;
  - `"/reports/team"` comes before the `{report_id}` routes;
  - `render_team_text` is used;
  - `useGetTeamReportQuery` and `useCreateMissingDraftsMutation` are generated and re-exported;
  - `teamReport: '/report/team'` exists;
  - the matrix has the rows;
  - the tool count is `== 21`;
  - `team_report` is in the guide;
  - the tooltip and subtitle copy is present;
  - there are no feature → feature imports.
- Threat mitigations:
  - T-03-11 and T-03-12: `require_lead` first, matrix rows.
  - T-03-13: `untrusted(team_text)`, the tool docstring and the server instructions.
  - T-03-14: the snapshot test.
  - T-03-15: the no-HTTP-client test.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

- 03-06 should move the `RequireLead` default action from `getRouteDashboard` to `getRouteRoot` when `/` becomes My work.
- 03-07 can invalidate the team report through the same `reports` tag.
- Phase 4's Friday job can call `report_service.create_missing_drafts(db, actor=SYSTEM)`.

## Self-Check: PASSED
