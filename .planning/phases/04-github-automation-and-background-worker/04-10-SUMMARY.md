---
phase: 04-github-automation-and-background-worker
plan: 10
subsystem: friday-report
tags: [github, report, draft, hints, mcp, untrusted, safe-url, contract, codegen, rep-06, d-27]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-09: github_service._open_prs, _authors (bound id, else unbound case-insensitive login), _team_pr_row, TeamPrRow, waiting_days rule of prs_waiting_review"
  - phase: 03
    provides: "report_service.build_draft / DraftSections / ReportView, report_format.draft_line, blocked_hints block in ReportEditor"
provides:
  - "report_format (pure): ru_days(n), pr_suffix(numbers), REVIEW_WAIT_HINT, CI_FAIL_HINT"
  - "github_service.merged_prs_for(db, ticket_ids) -> {ticket_id: [PR numbers]} (driving, non-revert, merged; one query)"
  - "github_service.authored_open_prs(db, user, *, today) -> [TeamPrRow] (own open PRs, waiting_days for ready review_required PRs, oldest ready first)"
  - "report_service.GithubHint(text, url); DraftSections.github_hints, ReportView.github_hints; build_draft(..., now=None)"
  - "schemas.GithubHint {text, url}; ReportResponse.github_hints (required list); MCP draft_weekly_report github_hints with text wrapped by untrusted()"
  - "ui/src/shared/lib/safeGithubUrl.ts: the one GitHub link guard (04-13 entities/GitHub re-exports it)"
  - "ReportEditor: 'From GitHub, in case they belong here:' hint block after the blocked hints"
  - "Generated client: type GithubHint, Report.github_hints"
affects: [04-13, 04-17, report-editor, mcp-draft-weekly-report, reports-me]

actuals:
  tokens: 6900
  tasks: 3
  commits: 6
plan_head_before: 246233c905a34b0b4e3153a2df45728c9eef625e
plan_head_after: b52d543e567dd6a617455011de4cedfeab46a758

tech-stack:
  added: []
  patterns:
    - "Draft GitHub facts read stored ticket_git_links snapshots only (no GitHub call at draft time); hints are computed per view like blocked_hints, editable weeks only"
    - "report_service reads team days through a function-local import of team_query_service.team_date (team_query_service imports report_service at module level)"
    - "Every GitHub link in the UI goes through shared/lib/safeGithubUrl; an unsafe or missing URL renders the text without a link"

key-files:
  created:
    - api/src/tests/test_reports_github_facts.py
    - ui/src/shared/lib/safeGithubUrl.ts
    - ui/src/shared/lib/safeGithubUrl.test.ts
  modified:
    - api/src/core/report_format.py
    - api/src/services/github_service.py
    - api/src/services/report_service.py
    - api/src/schemas/report.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/reports.py
    - api/src/mcp_server/tools/reports.py
    - api/src/tests/test_report_format.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/features/EditReport/ReportEditor.tsx
    - ui/src/features/EditReport/EditReport.test.tsx
    - ui/src/pages/ReportPage/ReportPage.test.tsx

key-decisions:
  - "04-10: the «Что сделано» PR suffix lists driving, non-revert PRs in state merged (any base branch), number order, once each; IN_REVIEW lines never get a suffix"
  - "04-10: a review hint needs a ready PR with review_state review_required waiting >= STUCK_AFTER_DAYS team days, counted from ready_at (else the link's created_at, the prs_waiting_review rule); a CI hint is any own open PR (ready or draft) with ci_state failure"
  - "04-10: hint order is review hints oldest ready first, then CI hints by PR number then repo; a PR can yield both"
  - "04-10: github_hints is computed per view (like blocked_hints) for editable weeks only; past weeks return []"
  - "04-10: ReportResponse.github_hints is a required list (no default) so the generated Report type has it non-optional"
  - "04-10: safeGithubUrl also refuses credentials in the URL and any port (host must be exactly github.com)"

patterns-established:
  - "GitHub hint text on MCP is wrapped by untrusted(); the url is passed through unchanged (REST and MCP agree apart from the wrapper)"

requirements-completed: [REP-06]

coverage:
  - id: D1
    description: "A DONE line ends with (PR #12) / (PR #12, #14) for driving non-revert merged PRs; linked-only, revert, open and closed PRs never listed; long titles cut before the suffix; IN_REVIEW keeps (на ревью) only"
    requirement: REP-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_a_done_line_names_its_merged_pr"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_several_merged_prs_are_listed_in_number_order"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_linked_only_revert_open_and_closed_prs_are_never_listed"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_a_long_title_is_cut_before_the_suffix"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_an_in_review_line_keeps_its_suffix_and_no_pr"
        status: pass
    human_judgment: false
  - id: D2
    description: "Without GitHub rows the draft is the Phase 3 draft; two builds are identical"
    requirement: REP-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_without_github_rows_the_draft_is_the_phase_3_draft"
        status: pass
    human_judgment: false
  - id: D3
    description: "ru_days plural table and pr_suffix / hint templates"
    requirement: REP-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_report_format.py#test_ru_days"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_report_format.py#test_pr_suffix"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_report_format.py#test_hint_templates"
        status: pass
    human_judgment: false
  - id: D4
    description: "Review-wait (>= STUCK_AFTER_DAYS) and CI-failure hints for the member's own PRs only, stable order, problems never touched"
    requirement: REP-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_a_pr_waiting_three_days_for_review_is_a_hint_not_text"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_two_days_of_waiting_is_not_yet_a_hint"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_failing_ci_is_a_hint"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_review_hints_come_oldest_first_then_ci_hints_by_number"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_only_the_members_own_prs_are_hints"
        status: pass
    human_judgment: false
  - id: D5
    description: "REST GET /reports/me returns github_hints [{text, url}] with problems empty; MCP draft_weekly_report wraps text with untrusted() and otherwise equals REST (T-04-51)"
    requirement: REP-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_rest_returns_github_hints_and_problems_stays_empty"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_reports_github_facts.py#test_mcp_wraps_the_hint_text_and_agrees_with_rest"
        status: pass
    human_judgment: false
  - id: D6
    description: "safeGithubUrl allows only https on exactly github.com (T-04-52)"
    verification:
      - kind: unit
        ref: "ui/src/shared/lib/safeGithubUrl.test.ts"
        status: pass
    human_judgment: false
  - id: D7
    description: "Editor shows the GitHub hint block after the blocked hints; safe URLs are new-tab links, others plain text; nothing when empty; «Сложности» unchanged; text never rendered as markup"
    requirement: REP-06
    verification:
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#lists GitHub hints after the blocked hints, links only safe GitHub URLs, never enters the text"
        status: pass
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#renders GitHub hint text as text, never as markup"
        status: pass
      - kind: component
        ref: "ui/src/features/EditReport/EditReport.test.tsx#shows no GitHub hints block when there are none"
        status: pass
    human_judgment: true
    note: "Visual placement and spacing of the hint block is a UAT item"

metrics:
  duration: "~15 min"
  completed: 2026-11-07
---

# Phase 4 Plan 10: GitHub facts in the Friday draft Summary

The Friday draft now ends each finished ticket's «Что сделано» line with its merged PRs (`(PR #12, #14)`), and offers the member's own PRs stuck in review for STUCK_AFTER_DAYS team days or failing CI as separate Russian hints. They appear in REST `github_hints`, in MCP (text wrapped by `untrusted()`), and in the report editor under «Сложности», with links only for safe github.com URLs. Nothing is ever written into «Сложности».

## What was built

- **Pure formatter** (`api/src/core/report_format.py`): `ru_days` (день/дня/дней), `pr_suffix` (sorted, deduplicated), `REVIEW_WAIT_HINT`, `CI_FAIL_HINT`. The module still imports nothing from the app.
- **Read side** (`api/src/services/github_service.py`): `merged_prs_for` returns the driving, non-revert, merged PR numbers per ticket in one query. `authored_open_prs` returns the member's own open PRs, matched by author the same way as `open_prs_by_user`, with `waiting_days` computed by the `prs_waiting_review` rule.
- **Draft** (`api/src/services/report_service.py`): DONE lines get the suffix. `GithubHint` holds a hint's text and URL. `_github_hints` puts review hints first, oldest first, then CI hints by PR number. `DraftSections.github_hints` and `ReportView.github_hints` carry the hints, and `build_draft` takes an optional `now`. Nothing touches `problems`, and draft time never calls GitHub (no httpx and no github_client in report_service).
- **Contract**: `GithubHint {text, url}` and `ReportResponse.github_hints`. MCP `draft_weekly_report` returns `github_hints` and its docstring explains them. OpenAPI was exported and the client regenerated (`type GithubHint`); a re-run leaves no changes.
- **UI**: `shared/lib/safeGithubUrl.ts` and its tests. In `ReportEditor` a hint block follows the blocked hints: `PullRequestOutlined` plus the server text, as a new-tab `noopener noreferrer` link only when `safeGithubUrl` passes the URL. Otherwise it renders as plain text. Rendering is React text only, with no `dangerouslySetInnerHTML`.

## Commits

| Task | Commit | Message |
|------|--------|---------|
| 1 RED | 76af389 | test(04-10): a finished ticket's draft line must name its merged PRs; ru_days and pr_suffix (RED) |
| 1 GREEN | 61b5b47 | feat(04-10): a finished ticket's draft line names the PR that was merged for it |
| 2 RED | 3277b0b | test(04-10): the draft must offer review and CI trouble on the member's own PRs as hints, in REST and MCP (RED) |
| 2 GREEN | 3b83635 | feat(04-10): review and CI trouble on the member's own PRs shows up as hints next to «Сложности», in REST and MCP |
| 3 RED | 2efdb7e | test(04-10): the report editor must show GitHub hints with safe links only, never in the text (RED) |
| 3 GREEN | b52d543 | feat(04-10): the report editor shows the GitHub hints without ever writing them into the text |

## TDD Gate Compliance

Each task has a RED `test(...)` commit with failing tests, followed by its GREEN `feat(...)` commit:

- Task 1 RED: 19 tests failed.
- Task 2 RED: 7 tests failed.
- Task 3 RED: 2 test files failed.

The Task 1 tracer gate passed: its verify command was re-run green before Task 2 started.

## Verification

- Backend: `pytest -q` gives **1628 passed** (1621 before Task 2). `ruff@0.17.2 check` and `format --check` are clean.
- UI: `npm test` gives **71 files, 652 tests passed**. `build` succeeds and `lint` is clean.
- Contract: export plus codegen re-run, then `git diff --exit-code`, shows no changes.
- Acceptance greps: `def ru_days` and `def pr_suffix` are present, and report_format has no `from ..` or settings import. `merged_prs_for` is called in report_service, and `github_hints` appears in the schema, the service and the MCP tool. report_service has no httpx or github_client. `GithubHint` is in the generated client, the label and `safeGithubUrl` are in ReportEditor, and EditReport has no `dangerouslySetInnerHTML`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `ReportResponse.github_hints` is required, not `= []`**
- **Found during:** Task 2 codegen
- **Issue:** With a default, the generated `Report` type had `github_hints?: GithubHint[]`. Every editor read would then need a fallback, even though the server always sends the field.
- **Fix:** I declared `github_hints: list[GithubHint]` without a default, matching `blocked_hints`. `report_to_response` always sets it.
- **Files modified:** api/src/schemas/report.py, api/openapi.json, ui/src/shared/api/generated/trackerApi.ts
- **Commit:** 3b83635

**2. [Rule 3 - Blocking] `ReportPage.test.tsx` fixtures gained `github_hints: []`**
- **Found during:** Task 3
- **Issue:** Test files are outside `tsc -b`, so the two `Report` fixtures in ReportPage tests would have crashed at runtime on `latest.github_hints.length`.
- **Fix:** I added `github_hints: []` to both fixtures. This file was not in the plan's file list.
- **Files modified:** ui/src/pages/ReportPage/ReportPage.test.tsx
- **Commit:** 2efdb7e

**3. [Rule 2 - Security] `safeGithubUrl` also refuses URLs with credentials or a port**
- **Found during:** Task 3
- **Issue:** `https://user@github.com/...` and `https://github.com:8443/...` would have passed a protocol-plus-hostname check.
- **Fix:** The guard compares `host`, which includes any port, with `github.com` exactly, and refuses any username or password. Tests cover both cases, plus `github.com@evil.test` and the `gist.` subdomain.
- **Commit:** b52d543

### Decisions taken under YOLO (ambiguity resolved with the recommended option)

- A CI hint covers any of the member's own open PRs, ready or draft, read literally from "the member's own open PRs ... ci_state failure". A review hint needs a ready PR, since drafts never wait for review.
- When `ready_at` is missing, waiting days count from the link's `created_at`, the same rule as `prs_waiting_review`, so the team view and the draft agree.
- Hints are computed per view, like `blocked_hints`, for editable weeks only. A past week returns `[]`.

## Known Stubs

None.

## Threat Flags

None. T-04-51 (MCP hint text wrapped by `untrusted()`, compared with REST in a test) and T-04-52 (`safeGithubUrl`, `rel="noopener noreferrer"`, React text only) are mitigated as planned. No package was added (T-04-SC).

## Self-Check: PASSED

- FOUND: api/src/tests/test_reports_github_facts.py, ui/src/shared/lib/safeGithubUrl.ts, ui/src/shared/lib/safeGithubUrl.test.ts
- FOUND commits: 76af389, 61b5b47, 3277b0b, 3b83635, 2efdb7e, b52d543
