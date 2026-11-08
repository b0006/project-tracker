---
phase: 03-friday-report-and-team-dashboard
verified: 2026-11-08T00:30:00Z
status: passed
score: 15/15 must-haves verified (5/5 roadmap success criteria; 10/10 plan backstop truths)
covered_files:
  - ".env.example"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-01-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-01-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-02-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-02-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-03-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-03-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-04-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-04-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-05-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-05-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-06-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-06-SUMMARY.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-07-PLAN.md"
  - ".planning/phases/03-friday-report-and-team-dashboard/03-07-SUMMARY.md"
  - "CHANGELOG.md"
  - "CLAUDE.md"
  - "_docs/MCP-SETUP.md"
  - "api/alembic/versions/0011_reports_and_mentions.py"
  - "api/openapi.json"
  - "api/src/api/v1/__init__.py"
  - "api/src/api/v1/notifications.py"
  - "api/src/api/v1/reports.py"
  - "api/src/api/v1/team.py"
  - "api/src/core/config.py"
  - "api/src/core/cycle_calendar.py"
  - "api/src/core/errors.py"
  - "api/src/core/report_format.py"
  - "api/src/main.py"
  - "api/src/mcp_server/__init__.py"
  - "api/src/mcp_server/server.py"
  - "api/src/mcp_server/tools/__init__.py"
  - "api/src/mcp_server/tools/reports.py"
  - "api/src/mcp_server/tools/team.py"
  - "api/src/mcp_server/tools/tickets.py"
  - "api/src/models/__init__.py"
  - "api/src/models/notification.py"
  - "api/src/models/report.py"
  - "api/src/schemas/__init__.py"
  - "api/src/schemas/comment.py"
  - "api/src/schemas/event.py"
  - "api/src/schemas/report.py"
  - "api/src/schemas/team.py"
  - "api/src/services/comment_service.py"
  - "api/src/services/cycle_service.py"
  - "api/src/services/event_logger.py"
  - "api/src/services/mentions.py"
  - "api/src/services/report_service.py"
  - "api/src/services/team_query_service.py"
  - "api/src/tests/conftest.py"
  - "api/src/tests/test_authz_matrix.py"
  - "api/src/tests/test_cycle_calendar.py"
  - "api/src/tests/test_layering.py"
  - "api/src/tests/test_mcp.py"
  - "api/src/tests/test_mcp_reports.py"
  - "api/src/tests/test_mcp_setup_doc.py"
  - "api/src/tests/test_mention_parser.py"
  - "api/src/tests/test_mentions.py"
  - "api/src/tests/test_migrations.py"
  - "api/src/tests/test_my_work.py"
  - "api/src/tests/test_report_format.py"
  - "api/src/tests/test_reports.py"
  - "api/src/tests/test_reports_draft.py"
  - "api/src/tests/test_reports_team.py"
  - "api/src/tests/test_spec_progress.py"
  - "api/src/tests/test_team_status.py"
  - "api/src/tests/test_team_stuck.py"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0015-app-error-extra-payload.md"
  - "docs/adr/README.md"
  - "ui/openapi-config.mjs"
  - "ui/src/app/providers/router/AppRouter.tsx"
  - "ui/src/app/providers/router/RequireLead.test.tsx"
  - "ui/src/app/providers/router/RequireLead.tsx"
  - "ui/src/entities/Cycle/api/cacheTags.ts"
  - "ui/src/entities/Notification/api/notificationApi.ts"
  - "ui/src/entities/Notification/model/types.ts"
  - "ui/src/entities/Report/api/cacheTags.ts"
  - "ui/src/entities/Report/index.ts"
  - "ui/src/entities/Report/lib/parseReportCycleRef.ts"
  - "ui/src/entities/Report/lib/reportStatusCopy.ts"
  - "ui/src/entities/Report/model/types.ts"
  - "ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx"
  - "ui/src/entities/Report/ui/ReportStatusTag/index.ts"
  - "ui/src/entities/Team/Team.test.tsx"
  - "ui/src/entities/Team/api/cacheTags.ts"
  - "ui/src/entities/Team/index.ts"
  - "ui/src/entities/Team/model/types.ts"
  - "ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx"
  - "ui/src/entities/Team/ui/CycleProgressCard/index.ts"
  - "ui/src/entities/Team/ui/StuckTag/StuckTag.tsx"
  - "ui/src/entities/Team/ui/StuckTag/index.ts"
  - "ui/src/features/CommentForm/CommentForm.tsx"
  - "ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx"
  - "ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx"
  - "ui/src/features/CopyTeamReport/index.ts"
  - "ui/src/features/EditReport/EditReport.test.tsx"
  - "ui/src/features/EditReport/ReportAlerts.tsx"
  - "ui/src/features/EditReport/ReportEditor.tsx"
  - "ui/src/features/EditReport/SubmitReportModal.tsx"
  - "ui/src/features/EditReport/index.ts"
  - "ui/src/features/EditReport/useReportAutosave.ts"
  - "ui/src/features/GenerateDrafts/CreateMissingDraftsButton.test.tsx"
  - "ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx"
  - "ui/src/features/GenerateDrafts/index.ts"
  - "ui/src/features/MarkdownEditor/MarkdownEditor.test.tsx"
  - "ui/src/features/MarkdownEditor/MarkdownEditor.tsx"
  - "ui/src/pages/MyWorkPage/MyWorkPage.test.tsx"
  - "ui/src/pages/MyWorkPage/MyWorkPage.tsx"
  - "ui/src/pages/MyWorkPage/index.ts"
  - "ui/src/pages/ReportPage/ReportPage.test.tsx"
  - "ui/src/pages/ReportPage/ReportPage.tsx"
  - "ui/src/pages/ReportPage/index.ts"
  - "ui/src/pages/TeamPage/TeamPage.test.tsx"
  - "ui/src/pages/TeamPage/TeamPage.tsx"
  - "ui/src/pages/TeamPage/index.ts"
  - "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx"
  - "ui/src/pages/TeamReportPage/TeamReportPage.tsx"
  - "ui/src/pages/TeamReportPage/index.ts"
  - "ui/src/shared/api/generated/trackerApi.ts"
  - "ui/src/shared/api/getErrorCode.test.ts"
  - "ui/src/shared/api/getErrorCode.ts"
  - "ui/src/shared/api/index.ts"
  - "ui/src/shared/api/rtkApi.ts"
  - "ui/src/shared/const/router.ts"
  - "ui/src/shared/lib/formatTeamDay.test.ts"
  - "ui/src/shared/lib/formatTeamDay.ts"
  - "ui/src/shared/lib/formatTimestamp.test.ts"
  - "ui/src/shared/lib/formatTimestamp.ts"
  - "ui/src/shared/ui/ChannelText/ChannelText.tsx"
  - "ui/src/shared/ui/ChannelText/index.ts"
  - "ui/src/test/setup.ts"
  - "ui/src/widgets/AppShell/AppShell.test.tsx"
  - "ui/src/widgets/AppShell/AppShell.tsx"
  - "ui/src/widgets/CommentsFeed/CommentsFeed.test.tsx"
  - "ui/src/widgets/CommentsFeed/CommentsFeed.tsx"
  - "ui/src/widgets/Header/Header.test.tsx"
  - "ui/src/widgets/Header/Header.tsx"
  - "ui/src/widgets/MyWork/MyCycleTicketsPanel.tsx"
  - "ui/src/widgets/MyWork/MyWork.test.tsx"
  - "ui/src/widgets/MyWork/ReportStatusCard.tsx"
  - "ui/src/widgets/MyWork/WaitingOnYouPanel.tsx"
  - "ui/src/widgets/MyWork/index.ts"
  - "ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx"
  - "ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx"
  - "ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx"
  - "ui/src/widgets/ReportWeekSelector/index.ts"
  - "ui/src/widgets/Sidebar/Sidebar.test.tsx"
  - "ui/src/widgets/Sidebar/Sidebar.tsx"
  - "ui/src/widgets/TeamView/PersonCard.tsx"
  - "ui/src/widgets/TeamView/SpecProgressPanel.tsx"
  - "ui/src/widgets/TeamView/StuckPanel.tsx"
  - "ui/src/widgets/TeamView/TeamTicketRow.tsx"
  - "ui/src/widgets/TeamView/TeamView.test.tsx"
  - "ui/src/widgets/TeamView/index.ts"
covered_digest: "v3:sha256:5864ed242d0046552be8d4d0564e3eb3997a481bdef57e69a635b1dca5519397"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 15/15 (orchestrator resolution of the 12/15 + 8 human items report of 2026-11-07T17:45:00Z)
  reason: "Stale fingerprint: covered source files changed after the report was written (afed0bc, 236d500, 3f49c6d, 3733e58)"
  gaps_closed:
    - "MENT-01 test-tier prohibition 'notifications only through log_event' now has wired enforcement: test_layering.py::test_only_log_event_writes_events_and_notifications (+ test_the_writer_rule_sees_the_writer)"
    - "B7/B8/B10 visual backstops resolved by orchestrator browser evidence (03-UAT test 12 and the resolution section below)"
  gaps_remaining: []
  regressions: []
deferred:
  - truth: "DASH-01: each person's open PRs on the team view"
    addressed_in: "Phase 4"
    evidence: "Phase 4 SC3: 'The dashboard shows each person's open PRs and the PRs waiting for review.' REQUIREMENTS split-delivery note: PR parts of DASH-01/DASH-03 are out of scope for Phase 3 verification. Slot `open_prs: []` ships in the read model."
  - truth: "DASH-03: PRs waiting for review flagged as stuck work"
    addressed_in: "Phase 4"
    evidence: "Phase 4 SC3 (same text). Slot `prs_waiting_review: []` ships in team status."
  - truth: "DASH-02: reviews waiting on the user in the personal view"
    addressed_in: "Phase 4"
    evidence: "Phase 4 SC3 (PRs waiting for review); ROADMAP Phase 3 notes and CLAUDE.md: 'Phase 4 fills open_prs, prs_waiting_review and reviews'. Slot `reviews: []` ships in my_work."
human_verification_resolved:
  - test: "Team page at 1280 px and 768 px with long Russian names and long usernames (03-06 backstop, B7)"
    expected: "Name and @username ellipsize inside a ~330 px card; 'Last active' drops under the name; no overlap"
    status: resolved
    resolution: "pass — orchestrator browser run, 03-UAT test 12: name ellipsizes, every .ant-card scrollWidth <= clientWidth, page width == viewport"
  - test: "Team page with 9 people and one person holding 8+ in-progress tickets (03-06 backstop, B8)"
    expected: "Cards grow vertically; no inner scroll, no horizontal scroll"
    status: resolved
    resolution: "pass — 8 IN_PROGRESS tickets on one card, 0 card bodies with inner scroll, no horizontal scroll at 1280 / 768 px (03-UAT test 12)"
  - test: "At 375 px and 320 px open /, /team, /report, /report/team, /users and the one-time password reveal modal (03-07 backstop, B10)"
    expected: "No horizontal scroll on any of the five routes; the password reveal modal fits the screen"
    status: resolved
    resolution: "pass — documentElement.scrollWidth == innerWidth on all five routes at 375 and 320 px; password modal spans 12–316 px at a true 320 px viewport, 0 overflowing descendants"
  - test: "unverified-prohibition (judgment, REP-07): draft_weekly_report / submit_weekly_report descriptions"
    expected: "Never invite invented work; «Сложности» written by the member; submit only after the member confirms the preview"
    status: resolved
    resolution: "signed off by the orchestrator (user-delegated); _RULES and docstrings state all three rules; live MCP preview applied:false by default"
  - test: "unverified-prohibition (judgment, REP-04): missing list on /report/team"
    expected: "No ranking, no lateness timestamps, no per-person counts; each row says only Draft started or No draft yet"
    status: resolved
    resolution: "signed off; rows are avatar + name + Draft started / No draft yet; members get 403 / forbidden"
  - test: "unverified-prohibition (judgment, DASH-01): /team"
    expected: "No per-person counts or percentages, no idle wording, name order; Free is calm (lime)"
    status: resolved
    resolution: "signed off; outlined lime Free tag, name order, stuck flags on tickets only"
  - test: "unverified-prohibition (judgment, DASH-02): My work (/)"
    expected: "No statistic tiles; no per-person number, percentage or ranking"
    status: resolved
    resolution: "signed off; no Statistic in MyWorkPage / widgets/MyWork; only the team-level 'X of Y tickets done' bar"
  - test: "unverified-prohibition (test-tier, MENT-01): 'Mention notifications MUST NOT be written outside log_event'"
    expected: "A test that fails if any module other than event_logger constructs Notification"
    status: resolved
    resolution: "enforced by test — test_layering.py::test_only_log_event_writes_events_and_notifications (AST scan of every non-test module under api/src; 84 parametrized cases pass) and test_the_writer_rule_sees_the_writer (commit 236d500); re-run by this verifier"
---

# Phase 3: Friday Report and Team Dashboard Verification Report

**Phase Goal:** As a team lead, I want to collect a ready-to-paste Friday report and see who runs what and what is stuck, so that I can run the team without chasing anyone.
**Mode:** mvp
**Verified:** 2026-11-08T00:30:00Z
**Status:** passed
**Re-verification:** Yes. The previous report (2026-11-07T17:45:00Z, resolved to passed by the orchestrator) went stale because covered source files changed after it was written.

## Re-verification delta

Commits since the previous report that touch covered source:

| Commit | Change | Effect on must-haves | Evidence |
|---|---|---|---|
| `afed0bc` | T-03-16: `COMMENT_MAX_CHARS = 100_000` in `api/src/schemas/comment.py` backs `CommentCreate` / `CommentPatch`; MCP `add_comment` (`api/src/mcp_server/tools/tickets.py:449`) raises `ToolError("Comment is too long …")` above it before calling `comment_service.add_comment` | Additive guard on the MCP comment path. The mention flow (SC4 / MENT-01) is unchanged: `comment_service` → `log_event(extra_recipients=…)` still runs for bodies within the cap. REST behavior is unchanged (same 100 000 value, now named) | `test_mcp.py::test_add_comment_has_the_rest_length_cap` passes (100 001 chars rejected, 100 000 accepted) |
| `236d500` | New AST guard in `api/src/tests/test_layering.py`: every non-test module under `api/src` except `services/event_logger.py` must not call `ActivityEvent(...)` / `Notification(...)`; a companion test asserts the writer still builds both | Closes the fail-closed MENT-01 test-tier prohibition (former human item 8). Test-only, no production change | `pytest src/tests/test_layering.py -k "writer or only_log_event"`: 84 passed. A grep for `insert(Notification|ActivityEvent)` and raw `INSERT INTO notifications|activity_events` outside tests finds nothing, so the AST guard has no obvious bypass |
| `3f49c6d` | `ui/src/test/setup.ts` stubs `scrollIntoView` in jsdom | Test-harness only; fixes the flaky unhandled error noted earlier (previous Info item) | n/a (UI suite not re-run here; see note) |
| `3733e58` | UI audit top-3 fixes (03-UI-REVIEW.md): theme tokens instead of raw colors in CommentsFeed / NotificationsPanel, `fontSizeSM` tokens, labelled + tooltipped comment edit/delete buttons, Space key also activates a bell row, spacing 6→8 / 12→16, TeamReportPage card title is now the plain string `${submitted}/${expected} submitted`; new `CommentsFeed.test.tsx` | Style and a11y only. The SC2 count line keeps its text, the copy button is untouched, the bell row still renders the excerpt as text (B5) | Verifier diff review + `vitest run` on TeamReportPage, NotificationsPanel, CommentsFeed, MarkdownEditor, CopyTeamReport: 5 files, 33 tests passed; orchestrator reports full UI suite 636 passed, lint + build clean |

No regressions. The full backend suite passes at HEAD: **1072 passed**, 2 warnings (known Alembic reflection warnings). That is up from 987 because of the new parametrized guard and the cap test. Every truth that passed before was regression-checked: its implementing files still exist and are unchanged, apart from the two diffs above. The two diffs are additive and do not touch the report, team-query or event-logger services.

## User Flow Coverage (MVP)

| Story step | Expected | Evidence in codebase | Status |
|---|---|---|---|
| Member opens a Friday draft | Built from the week's STATUS_CHANGE events, one line per UL-n, empty «Сложности» | `report_service.build_draft` (`_moved_into` over `[starts_at, ends_at)`, `_mine` assignments, `draft_line`); `_create_row` sets `problems_text=""`; `test_reports_draft.py` | VERIFIED |
| Member edits and submits | Autosave with revision, submit preview then confirm, unknown keys rejected, append-only snapshot | `save_report`, `submit_report`, `validate_sections` (`unknown_ticket_keys` + `extra.keys`); migration 0011 triggers `RAISE(ABORT)`; `test_a_submission_can_never_change`; UI `features/EditReport` | VERIFIED |
| Same loop from an AI client | `draft_weekly_report` → polish → `submit_weekly_report(confirm)` | `mcp_server/tools/reports.py` calls the same service; `test_preview_then_confirm_with_echoed_sections`; MCP UAT draft → preview (applied false) → confirm (applied true) | VERIFIED |
| Lead collects the report | "6/8 submitted", missing list, one-click copy in channel format | `report_service.team_report` (require_lead first, roster = active members, text from stored `rendered_text`); `TeamReportPage` renders `${submitted}/${expected} submitted`, `CopyTeamReportButton` → `navigator.clipboard.writeText(team_text)` | VERIFIED |
| Lead sees who runs what / what is stuck | Team view, stuck tickets, progress | `team_query_service.team_status` / `spec_progress`; `/team` page wired to `useTeamStatusQuery` | VERIFIED |

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| SC1 | Friday draft «Что сделано / Что планируем / Сложности» from week activity: one line per UL-n; «Сложности» asks for own words; editable + submittable; submit rejects unknown keys and stores an unchangeable snapshot; loop works over MCP | ✓ VERIFIED | `report_service.py` (`build_draft`, `validate_sections`, `submit_report` appends `WeeklyReportSubmission` with `rendered_text` + `ticket_refs_json`); `PROBLEMS_HINT`; 0011 triggers; REST `api/v1/reports.py`; MCP `draft_weekly_report` / `submit_weekly_report`; `test_reports.py`, `test_reports_draft.py`, `test_mcp_reports.py` pass in the 1072 run |
| SC2 | Lead sees "6/8 submitted" + who is missing; copies the assembled team report in «Еженедельные отчёты» format in one click | ✓ VERIFIED | `team_report` (active members only, `MissingRow.has_draft`); `report_format.render_team_text`; `TeamReportPage.tsx` `${team.submitted}/${team.expected} submitted`; `CopyTeamReportButton` copies `team_text`; member 403 tests; UAT test 4 |
| SC3 | Everyone sees the team view: current / in-review / blocked, last activity by day, no per-person metrics; free person + suggested unassigned cycle ticket | ✓ VERIFIED | `team_status`; `PersonCard.tsx` lime Free tag; `test_people_are_in_name_order_never_by_load`, `test_free_people_get_distinct_suggestions_then_repeat`, `test_people_carry_no_counts_scores_ranks_or_percentages`; UAT test 7. PR slot deferred to Phase 4 |
| SC4 | Personal view: cycle tickets, what's waiting on them, report status; `@username` in a comment notifies via the bell even for non-watchers and shows in "waiting on you" | ✓ VERIFIED | `my_work`; `mentions.resolve_mentions` → `comment_service` → `log_event(extra_recipients={uid:'mention'})` → `event_logger.py` sole Notification writer (now test-enforced); `test_mention_rings_a_non_watcher_once_with_reason_mention`, `test_mentions_wait_until_read_newest_first_for_me_only`; MCP comment cap added without touching this path. Review requests deferred to Phase 4 |
| SC5 | Dashboard flags tickets with no status movement for N days; cycle progress done/total; per-`spec:*` closed/total; team status, my-work, spec-progress over REST and MCP | ✓ VERIFIED | `_last_moves` / `_stuck_from` (`STUCK_AFTER_DAYS`); `cycle_progress`; `spec_progress`; REST `/team/status`, `/me/work`, `/specs/progress`; MCP parity tests; 23 tools still locked in `test_mcp.py` (passes) |
| B1 | (03-01) Two concurrent submits serialize: one N+1, the other 409 stale_draft | ✓ VERIFIED | `test_reports.py::test_two_concurrent_submits_serialize` in the 1072 run |
| B2 | (03-02) A 4,500-character paste is kept whole; counter in colorError; textarea grows to 16 rows | ✓ VERIFIED | `EditReport.test.tsx` 4500-char test; `autoSize={{ minRows: 4, maxRows: 16 }}` (Info: growth is config) |
| B3 | (03-03) A lead demoted mid-session gets 'Only a lead can do that.' and the 403 Result | ✓ VERIFIED | `rtkApi.ts` re-reads /auth/me on `forbidden`; `AuthGuard.test.tsx`, `rtkApi.test.ts`; RequireLead test |
| B4 | (03-04) @iv, ArrowDown, Enter inserts '@ivan ' and does not submit | ✓ VERIFIED | `MarkdownEditor.test.tsx`; browser UAT |
| B5 | (03-04) Bell mention excerpt `<img …>` renders literal text | ✓ VERIFIED | `NotificationsPanel.test.tsx`; no `dangerouslySetInnerHTML` in `ui/src` |
| B6 | (03-05) At 9 users, team status is a handful of grouped queries | ✓ VERIFIED | `test_team_status.py::test_nine_people_cost_a_handful_of_queries` in the 1072 run |
| B7 | (03-06) Russian names / long usernames at ~330 px card width at 1280 and 768 px | ✓ VERIFIED | Orchestrator browser evidence (user-delegated, authoritative): 03-UAT test 12, resolution item 1 |
| B8 | (03-06) 9 cards, one with 8+ in-progress tickets: no inner or horizontal scroll | ✓ VERIFIED | Orchestrator browser evidence: 03-UAT test 12, resolution item 2 |
| B9 | (03-07) Waiting on you excerpt `<img …>` renders literal text | ✓ VERIFIED | `MyWork.test.tsx` |
| B10 | (03-07) At 375 / 320 px: Sider hidden, Drawer works, five routes without horizontal scroll, password modal fits | ✓ VERIFIED | AppShell/Header tests + orchestrator browser evidence (resolution item 3: scrollWidth == innerWidth on all five routes; modal 12–316 px at 320 px) |

**Score:** 15/15 truths verified (0 present but behavior-unverified, 0 insufficient_spec).

### Prohibitions

| Plan | Req | Tier | Statement (short) | Enforcement evidence | Disposition |
|---|---|---|---|---|---|
| 03-01 | REP-01 | test | Draft only from own activity, deterministic, no LLM/network | `test_reports_draft.py`, `test_report_service_has_no_http_client` | verified |
| 03-01 | REP-01 | test | Server never pre-fills «Сложности» | `test_regenerate_and_blocked_hints` | verified |
| 03-01 | REP-02 | test | Snapshot never changed/deleted | 0011 triggers; `test_a_submission_can_never_change` | verified |
| 03-01 | REP-02 | test | No access to another user's draft | `test_foreign_report_is_not_found_on_every_write`, `test_another_member_cannot_submit_my_report` | verified |
| 03-01 | REP-07 | test | Submit writes nothing unless confirm; guide never auto-approves draft/submit | `test_preview_then_confirm_with_echoed_sections`; `test_mcp_setup_doc.py` | verified |
| 03-01 | REP-07 | judgment | Tool descriptions do not invite invented work; member writes «Сложности»; confirm only after preview | `_RULES` + docstring | signed off (orchestrator, user-delegated) |
| 03-02 | REP-02 | test | Editor never truncates or blocks a paste | `EditReport.test.tsx` | verified |
| 03-02 | REP-01 | test | UI never inserts hints into «Сложности» | `EditReport.test.tsx`, `ReportPage.test.tsx` | verified |
| 03-02 | REP-02 | test | Regenerate needs the danger confirm; stale_draft never discards text | `EditReport.test.tsx` | verified |
| 03-02 | REP-02 | test | Opening an older week creates no draft | `ReportPage.test.tsx`; `test_reading_a_past_week_writes_nothing` | verified |
| 03-03 | REP-03 | test | Tracker never posts the report | `test_report_service_has_no_http_client` | verified |
| 03-03 | REP-03 | test | Team text only from stored rendered_text | `test_team_text_is_the_stored_snapshot` | verified |
| 03-03 | REP-04 | test | Member never sees count / missing list | member-forbidden tests (REST, MCP, RequireLead) | verified |
| 03-03 | REP-04 | judgment | Missing list does not shame | MissingRow = user + has_draft | signed off |
| 03-04 | MENT-01 | test | No watcher subscription; no author / inactive / unknown / code mention | `test_resolver_drops_unknown_inactive_and_the_author`, `test_self_mention_and_code_ping_nobody`, `test_mention_parser.py` | verified |
| 03-04 | MENT-01 | test | Notifications only through log_event | `test_layering.py::test_only_log_event_writes_events_and_notifications` + `test_the_writer_rule_sees_the_writer` (236d500), re-run green | **verified (was fail-closed flag)** |
| 03-04 | MENT-01 | test | Edit never re-notifies earlier mentions | `test_edit_notifies_only_added_names`, `test_typo_fix_pings_nobody_new` | verified |
| 03-05 | DASH-01 | test | No per-person counts / ranking; name order | `test_people_carry_no_counts_scores_ranks_or_percentages`, `test_people_are_in_name_order_never_by_load` | verified |
| 03-05 | DASH-03 | test | Stuck on tickets only | `test_stuck_list_is_team_wide_and_has_no_person_level_flags` | verified |
| 03-05 | DASH-02 | test | my_work has no user argument | `test_my_work_takes_no_user_argument` | verified |
| 03-05 | DASH-06 | test | Reads never create drafts / past cycle rows | `test_report_status_follows_the_report_and_my_work_never_drafts` | verified |
| 03-06 | DASH-01 | judgment | Team page: no counts, no idle wording, Free is calm | lime outlined Tag; TeamView test | signed off |
| 03-06 | DASH-05 | test | Take never on another person's card | `TeamView.test.tsx`, `TeamPage.test.tsx` | verified |
| 03-06 | DASH-01 | test | PR slots render nothing before Phase 4 | `TeamPage.test.tsx` | verified |
| 03-07 | DASH-02 | judgment | My work has no stat tiles or per-person numbers | no Statistic in MyWork | signed off |
| 03-07 | MENT-01 | test | Mention excerpts never rendered as HTML | `MyWork.test.tsx`; no dangerouslySetInnerHTML | verified |
| 03-07 | DASH-02 | test | Opening My work creates no draft | `MyWorkPage.test.tsx` | verified |

No prohibitions remain flagged. The orchestrator signed off the four judgment-tier items (the user delegated that decision). The one test-tier item that failed closed now has a wired enforcement test.

### Deferred Items

| # | Item | Addressed In | Evidence |
|---|---|---|---|
| 1 | DASH-01 per-person open PRs | Phase 4 | Phase 4 SC3; REQUIREMENTS split-delivery note |
| 2 | DASH-03 PRs waiting for review | Phase 4 | Same SC; `prs_waiting_review: []` slot shipped |
| 3 | DASH-02 reviews waiting on me | Phase 4 | Phase 4 SC3; `reviews: []` slot shipped and not rendered |

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `api/alembic/versions/0011_reports_and_mentions.py` | reports tables, append-only triggers, notifications.reason | ✓ VERIFIED | unchanged since the previous report |
| `api/src/services/report_service.py` | draft / save / regenerate / submit / team report | ✓ VERIFIED | unchanged; used by REST + MCP |
| `api/src/core/report_format.py` | line format, key regex, channel block | ✓ VERIFIED | unchanged |
| `api/src/services/mentions.py` | parser + resolver | ✓ VERIFIED | unchanged; used by comment_service |
| `api/src/services/event_logger.py` | extra_recipients + reason precedence; sole writer | ✓ VERIFIED | sole-writer rule now enforced by `test_layering.py` |
| `api/src/services/team_query_service.py` | team status, stuck, cycle/spec progress, my work | ✓ VERIFIED | unchanged |
| `api/src/api/v1/reports.py`, `team.py` | REST adapters | ✓ VERIFIED | unchanged |
| `api/src/mcp_server/tools/reports.py`, `team.py`, `tickets.py` | MCP adapters | ✓ VERIFIED | `tickets.add_comment` gains the `COMMENT_MAX_CHARS` cap; 23 tools still locked |
| `api/src/schemas/comment.py` | single comment-length constant | ✓ VERIFIED | `COMMENT_MAX_CHARS` imported by `mcp_server/tools/tickets.py` and used by both schemas |
| `api/src/tests/test_layering.py` | ActivityEvent/Notification writer guard | ✓ VERIFIED | 84 parametrized cases + writer self-check pass |
| `ui/src/pages/ReportPage`, `features/EditReport` | report editor | ✓ VERIFIED | routed at /report |
| `ui/src/pages/TeamReportPage`, `features/CopyTeamReport`, `features/GenerateDrafts` | lead team report | ✓ VERIFIED | routed at /report/team under RequireLead |
| `ui/src/pages/TeamPage`, `widgets/TeamView`, `entities/Team` | team view | ✓ VERIFIED | routed at /team |
| `ui/src/pages/MyWorkPage`, `widgets/MyWork` | personal view | ✓ VERIFIED | routed at /, /dashboard redirects |

### Key Link Verification

| From | To | Via | Status |
|---|---|---|---|
| REST `/reports/*` | `report_service` | direct calls + `db.commit()` | WIRED |
| MCP `draft_weekly_report` / `submit_weekly_report` / `team_report` | `report_service` | `draft_for`, `submit_report`, `team_report` | WIRED |
| MCP `add_comment` | `comment_service.add_comment` | after the empty-body and `COMMENT_MAX_CHARS` checks | WIRED |
| `comment_service` | `log_event` | `extra_recipients={uid: "mention"}` | WIRED |
| `log_event` | `notifications.reason` | `Notification(..., reason=reason)`, the only construction site (test-enforced) | WIRED |
| REST `/team/status`, `/me/work`, `/specs/progress` + MCP `team_status`, `my_work`, `spec_progress` | `team_query_service` | same functions; parity tests | WIRED |
| `my_work` | `report_service.report_summary` | read-only status | WIRED |
| `TeamReportPage` | `GET /reports/team` | `useGetTeamReportQuery` | WIRED |
| `CopyTeamReportButton` | clipboard | `navigator.clipboard.writeText(text)` | WIRED |
| `TeamPage` | `GET /team/status` | `useTeamStatusQuery` | WIRED |
| `MyWorkPage` | `GET /me/work` | `useGetMyWorkQuery` | WIRED |
| `CommentForm` | `@` autocomplete | `MarkdownEditor mentions` | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| TeamReportPage | `team.team_text`, `submitted`, `missing` | `WeeklyReportSubmission` rows + active `User` rows | yes | ✓ FLOWING |
| ReportEditor | `done/planned/problems` | `weekly_reports` row seeded by `build_draft` from `activity_events` | yes | ✓ FLOWING |
| TeamPage PersonCard | `current/in_review/blocked/free/suggested_next/last_active_on` | grouped queries over tickets, assignees, events | yes | ✓ FLOWING |
| StuckPanel | `stuck` | latest STATUS_CHANGE per ticket vs TEAM_TZ today | yes | ✓ FLOWING |
| SpecProgressPanel | `specs` | `json_each(tickets.labels)` grouped | yes | ✓ FLOWING |
| WaitingOnYouPanel | `waiting_on_you` | `notifications` (mention, unread, 14 d) join `activity_events` | yes | ✓ FLOWING |
| PersonCard `open_prs`, team `prs_waiting_review`, my_work `reviews` | slots | hard `[]` | no (by design) | deferred to Phase 4 |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Backend suite at HEAD | `cd api && .venv/bin/python -m pytest -q` | 1072 passed, 2 warnings in 71 s | ✓ PASS |
| Writer guard | `pytest -q src/tests/test_layering.py -k "writer or only_log_event"` | 84 passed | ✓ PASS |
| MCP comment cap | `pytest -q src/tests/test_mcp.py::test_add_comment_has_the_rest_length_cap` | 1 passed | ✓ PASS |
| No bypass writers | grep `insert(Notification|ActivityEvent)` / raw `INSERT INTO notifications|activity_events` in non-test `api/src` | no matches | ✓ PASS |
| UI tests touched by `3733e58` | `npx vitest run src/pages/TeamReportPage src/widgets/NotificationsPanel src/widgets/CommentsFeed src/features/MarkdownEditor src/features/CopyTeamReport` | 5 files, 33 passed | ✓ PASS |
| UI suite | `npm --prefix ui test` | not re-run in full here; orchestrator reports 636 passed after `3733e58` (635 + the new CommentsFeed test) | ✓ PASS (cited) |

### Probe Execution

None declared, and `scripts/*/tests/probe-*.sh` matched nothing. Not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| REP-01 | 03-01, 03-02 | Deterministic Friday draft, one line per UL-n, own-words «Сложности» | ✓ SATISFIED | build_draft + tests; editor |
| REP-02 | 03-01, 03-02 | Edit + submit; keys validated; unchangeable snapshot | ✓ SATISFIED | validate_sections, triggers, autosave/revision |
| REP-03 | 03-03 | Team report assembled + copyable in channel format | ✓ SATISFIED | render_team_text from stored rendered_text; Copy button |
| REP-04 | 03-03 | "6/8 submitted" + who is missing | ✓ SATISFIED | team_report counts + missing |
| REP-07 | 03-01, 03-03 | Draft, polish, submit fully over MCP | ✓ SATISFIED | MCP tools + MCP UAT |
| DASH-01 | 03-05, 03-06 | Team view per person; no metrics | ✓ SATISFIED (PR part deferred to Phase 4) | team_status + Team page |
| DASH-02 | 03-05, 03-07 | Personal view | ✓ SATISFIED (reviews part deferred to Phase 4) | my_work + My work page |
| DASH-03 | 03-05, 03-06 | Stuck flagged on tickets | ✓ SATISFIED (PR part deferred to Phase 4) | _stuck_from + StuckTag/StuckPanel |
| DASH-04 | 03-05, 03-06, 03-07 | Cycle done/total + spec closed/total | ✓ SATISFIED | cycle_progress, spec_progress |
| DASH-05 | 03-05, 03-06 | Free + suggested next unassigned cycle ticket | ✓ SATISFIED | free/suggested_next |
| DASH-06 | 03-05 | Team status, my work, spec progress over REST and MCP | ✓ SATISFIED | parity tests |
| MENT-01 | 03-04, 03-07 | @username notifies via bell even for non-watchers | ✓ SATISFIED (Telegram is TG-02, Phase 6) | mentions → log_event (sole writer, test-enforced); bell; Waiting on you |

All 12 phase IDs are claimed by plans, and none is orphaned.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| CHANGELOG.md | 120 | historical "TODO/FIXME/HACK/XXX" text from an old SkuTickr entry | ℹ️ Info | Not a debt marker for this phase |
| PersonCard / team_status / my_work | n/a | `open_prs: []`, `prs_waiting_review: []`, `reviews: []` | ℹ️ Info | Intentional Phase 4 slots |
| ReportEditor.tsx | 395 | 16-row growth is config, not test-verified | ℹ️ Info | jsdom limitation |
| test_layering.py | n/a | Guard matches `ActivityEvent(...)` / `Notification(...)` calls only, not `insert()` constructs or raw SQL | ℹ️ Info | No such bypass exists today (grep clean). Widen the guard if Core inserts are ever introduced |

The newly changed files (`schemas/comment.py`, `mcp_server/tools/tickets.py`, `tests/test_layering.py`, `tests/test_mcp.py`) contain no TBD, FIXME or XXX markers and no stubs. The earlier flaky UI unhandled error is addressed by `3f49c6d`.

### Human Verification

All 8 items from the previous report are resolved. Each one is listed under `human_verification_resolved` in the frontmatter with its resolution, and the evidence is in the orchestrator's section below and in `03-UAT.md` (13/13 pass). The user delegated verification in this YOLO run, so the orchestrator's browser evidence is authoritative for the visual items. Nothing is open.

### Gaps Summary

There are no gaps and no regressions. All 5 roadmap success criteria, all 10 plan backstop truths and all 12 requirement IDs are backed by substantive, wired code. The backend suite passes at 1072. Since the last report, `afed0bc` tightened the MCP comment path and `236d500` turned the last fail-closed prohibition into a test. Neither weakens any must-have. The PR and review parts of DASH-01, DASH-02 and DASH-03 stay deferred to Phase 4. 03-SECURITY.md records `threats_open: 0`, with T-03-16 closed by `afed0bc`.

---

_Verified: 2026-11-08T00:30:00Z (re-verification)_
_Verifier: Claude (gsd-verifier)_

## Human verification resolution (orchestrator, 2026-11-08)

The user asked for a YOLO run and delegated verification, so the orchestrator ran every human item itself:

1. **Long names at 1280 / 768 px — pass.** /team with «Александра Константиновна Иванова-Петровская»: name ellipsizes inside the card, no card overflows (`scrollWidth <= clientWidth` for every `.ant-card`), page width equals the viewport (03-UAT test 12).
2. **9 people, one with 8+ in-progress tickets — pass.** Владимир Кузнецов with 8 IN_PROGRESS tickets: the card grows vertically, 0 card bodies with inner scroll, no horizontal scroll at 1280 and 768 px (03-UAT test 12).
3. **375 / 320 px routes and the password modal — pass.** `document.documentElement.scrollWidth == innerWidth` on /, /team, /report, /report/team, /users at 375 and 320 px; at a true 320 px device viewport (chrome-devtools emulation) the one-time password modal spans 12–316 px with 0 overflowing descendants (created and then reset a local test account).
4. **REP-07 descriptions — signed off.** The tool docstrings and `_RULES` state: one line per UL-n, never add work not in the draft or the member's words, «Сложности» in the member's words, submit only after the member confirms the preview; the live MCP smoke showed preview `applied: false` by default.
5. **REP-04 missing list — signed off.** Rows show avatar, name and «Draft started» / «No draft yet» only; no times, ranks or counts per person; members never see the list (403 / `forbidden`).
6. **DASH-01 team view — signed off.** No per-person numbers, percentages or inactivity wording; people in name order; «Free» is an outlined lime tag; stuck flags sit on tickets.
7. **DASH-02 My work — signed off.** No statistic tiles (the old `DashboardPage` and the unused `MyTicketsPanel` are deleted); only the team-level "X of Y tickets done" bar.
8. **MENT-01 writer rule — enforced by a test.** `test_layering.py::test_only_log_event_writes_events_and_notifications` (AST scan of every app module: only `services/event_logger.py` builds `ActivityEvent` or `Notification`), commit `236d500`.

Suites at the time of this resolution: api 1072 passed (incl. the new parametrized writer guard and the T-03-16 cap test), ui 635 passed, lint/build clean; CI flake (jsdom `scrollIntoView` in the Mentions dropdown) fixed in `3f49c6d`.


> Fingerprint refresh (orchestrator, 2026-11-08): after the deploy, CHANGELOG.md's 0.9.0 heading gained the release id (docs only). The digest was recomputed with `gsd-tools query verification.fingerprint` over the same 155 covered files; no source changed.
