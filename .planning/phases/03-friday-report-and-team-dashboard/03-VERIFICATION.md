---
phase: 03-friday-report-and-team-dashboard
verified: 2026-11-07T17:45:00Z
status: passed
score: 15/15 must-haves verified (5/5 roadmap success criteria; 10/10 plan backstop truths — the 3 visual backstops confirmed in the browser by the orchestrator, see Human verification resolution)
human_verification_resolved: 2026-11-08 by the orchestrator (YOLO; the user delegated verification) — all 8 items, evidence below and in 03-UAT.md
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
  - "ui/src/widgets/AppShell/AppShell.test.tsx"
  - "ui/src/widgets/AppShell/AppShell.tsx"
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
covered_digest: "v3:sha256:0d90849b8642f8c8a5b75017ecc81869d6e816364bab3376693c308d2d15d6f9"
behavior_unverified: 0
overrides_applied: 0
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
human_verification:
  - test: "Team page at 1280 px and 768 px with long Russian names and long usernames (03-06 backstop)"
    expected: "Name and @username ellipsize inside a ~330 px card; 'Last active Tue, Nov 3' drops under the name; no overlap"
    why_human: "Layout wrapping cannot be measured in jsdom; not run in the autonomous session (03-06-SUMMARY, recorded unrun-verify)"
  - test: "Team page with 9 people and one person holding 8+ in-progress tickets (03-06 backstop)"
    expected: "Cards grow vertically; no inner scroll, no horizontal scroll"
    why_human: "Visual layout with seeded data; not run in the autonomous session"
  - test: "At 375 px and 320 px open /, /team, /report, /report/team and /users, and open the one-time password reveal modal on /users (03-07 backstop)"
    expected: "No horizontal scroll on any of the five routes; the password reveal modal fits the screen"
    why_human: "Orchestrator UAT observed the phone shell (Sider hidden, Drawer nav) at 375/320 px but did not record per-route horizontal-scroll results or the password modal; jsdom has no layout"
  - test: "unverified-prohibition (judgment, REP-07): read the draft_weekly_report / submit_weekly_report descriptions in api/src/mcp_server/tools/reports.py"
    expected: "They never invite the AI to add work not in the draft or the member's words, say «Сложности» is written by the member, and say submit happens only after the member confirms the preview"
    why_human: "Judgment-tier prohibition. Non-authoritative LLM verdict: SATISFIED (_RULES and the docstring state all three rules verbatim)"
  - test: "unverified-prohibition (judgment, REP-04): look at the missing list on /report/team"
    expected: "No ranking, no lateness timestamps, no per-person counts; each row says only Draft started or No draft yet"
    why_human: "Judgment-tier prohibition. Non-authoritative LLM verdict: SATISFIED (MissingRow carries only user + has_draft; UI renders avatar, name, Draft started / No draft yet; browser UAT saw it)"
  - test: "unverified-prohibition (judgment, DASH-01): look at /team"
    expected: "No per-person counts or percentages, no 'idle' / 'inactive for N days', people not sorted by activity; Free reads as calm (lime), not red/orange"
    why_human: "Judgment-tier prohibition. Non-authoritative LLM verdict: SATISFIED (Tag color lime outlined; test_people_carry_no_counts_scores_ranks_or_percentages; TeamView test 'no inactivity wording')"
  - test: "unverified-prohibition (judgment, DASH-02): look at My work (/)"
    expected: "No statistic tiles; no per-person number, percentage or ranking"
    why_human: "Judgment-tier prohibition. Non-authoritative LLM verdict: SATISFIED (no Statistic import in pages/MyWorkPage or widgets/MyWork)"
  - test: "unverified-prohibition (test-tier, MENT-01): 'Mention notifications MUST NOT be written outside log_event'"
    expected: "Decide whether the structural evidence is enough or add a test that fails if any module other than event_logger constructs Notification"
    why_human: "Test-tier prohibition with no dedicated enforcement test (fail-closed flag). Structural evidence: the only `Notification(` construction in api/src is event_logger.py:66; comment_service passes extra_recipients={uid: 'mention'}. Behavior is covered indirectly by test_mentions.py (one notification with reason mention, no watcher row)"
---

# Phase 3: Friday Report and Team Dashboard Verification Report

**Phase Goal:** As a team lead, I want to collect a ready-to-paste Friday report and see who runs what and what is stuck, so that I can run the team without chasing anyone.
**Mode:** mvp
**Verified:** 2026-11-07T17:45:00Z
**Status:** passed (after the human-verification items below were resolved)
**Re-verification:** No (initial verification)

The outcome clause ("run the team without chasing anyone") holds in the code. Members draft and submit over the UI or MCP. The lead sees "{submitted}/{expected} submitted" and who is missing, and copies the stored team text with one click. The team view, the stuck list and the progress views read live data from one read model. What remains is three visual backstops that were never run and the human sign-off on flagged prohibitions. No gaps.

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
| SC1 | Friday draft «Что сделано / Что планируем / Сложности» from week activity: one line per UL-n; «Сложности» asks for own words; editable + submittable; submit rejects unknown keys and stores an unchangeable snapshot; loop works over MCP | ✓ VERIFIED | `report_service.py` (`build_draft`, `validate_sections`, `submit_report` appends `WeeklyReportSubmission` with `rendered_text` + `ticket_refs_json`); `PROBLEMS_HINT` in Russian; 0011 triggers `weekly_report_submissions_no_update/no_delete`; REST `api/v1/reports.py` (5 routes, each commits); MCP `draft_weekly_report`/`submit_weekly_report`; tests `test_reports.py` (18), `test_reports_draft.py`, `test_mcp_reports.py` (11) pass |
| SC2 | Lead sees "6/8 submitted" + who is missing; copies the assembled team report in «Еженедельные отчёты» format in one click | ✓ VERIFIED | `team_report` (count over active members only, leads in text only, `MissingRow.has_draft`); `report_format.render_team_text` + `team_header`; `TeamReportPage.tsx:204` `${team.submitted}/${team.expected} submitted`; `CopyTeamReportButton` copies `team_text` byte for byte (TeamReportPage test line 147); member 403 (`test_member_is_forbidden_even_for_an_invalid_cycle`, MCP forbidden test, RequireLead test) |
| SC3 | Everyone sees the team view: current / in-review / blocked, last activity by day, no per-person metrics; free person + suggested unassigned cycle ticket | ✓ VERIFIED | `team_status` (all active users in name order, `ACTIVE_STATUSES` groups, `_last_active` → `team_date` in TEAM_TZ, `free = no IN_PROGRESS and no IN_REVIEW`, `suggested_next` from `_candidates` = unassigned TODO/BACKLOG in the active cycle); `PersonCard.tsx` lime Free tag; tests `test_people_are_in_name_order_never_by_load`, `test_free_people_get_distinct_suggestions_then_repeat`, `test_people_carry_no_counts_scores_ranks_or_percentages`. PR slot deferred to Phase 4 |
| SC4 | Personal view: cycle tickets, what's waiting on them, report status; `@username` in a comment notifies via the bell even for non-watchers and shows in "waiting on you" | ✓ VERIFIED | `my_work` (this_week groups, `_waiting_on` = unread `reason='mention'` notifications of 14 days, `report_summary` read-only); `mentions.resolve_mentions` → `comment_service` → `log_event(extra_recipients={uid:'mention'})` → `event_logger.py:66` writes the Notification; bell "mentioned you" in `NotificationsPanel.tsx`; `WaitingOnYouPanel.tsx`; tests `test_mention_rings_a_non_watcher_once_with_reason_mention`, `test_mentions_wait_until_read_newest_first_for_me_only`, `test_report_status_follows_the_report_and_my_work_never_drafts`. Review requests deferred to Phase 4 |
| SC5 | Dashboard flags tickets with no status movement for N days; cycle progress done/total; per-`spec:*` closed/total; team status, my-work, spec-progress over REST and MCP | ✓ VERIFIED | `_last_moves`/`_stuck_from` (`STUCK_AFTER_DAYS` setting, inclusive TEAM_TZ days, tickets only); `cycle_progress` (DONE over total minus WONTFIX); `spec_progress` (json_each with guards, `substr(...,1,5)=='spec:'`); REST `/team/status`, `/me/work`, `/specs/progress`; MCP `team_status`, `spec_progress`, extended `my_work`; parity tests `test_rest_and_mcp_return_the_same_team_status`, `test_rest_and_mcp_return_the_same_items`, `test_mcp_my_work_keeps_its_keys_and_matches_rest`, `test_mcp_team_status_carries_stuck_and_progress_like_rest`; 23 tools locked in `test_mcp.py:303` |
| B1 | (03-01 backstop) Two concurrent submits serialize under BEGIN IMMEDIATE: one gets N+1, the other 409 stale_draft | ✓ VERIFIED | `test_reports.py::test_two_concurrent_submits_serialize` (file_db) passed in the 987-test run |
| B2 | (03-02 backstop) A 4,500-character paste is kept whole: counter 4,500 / 4,000 in colorError; textarea grows to 16 rows then scrolls | ✓ VERIFIED | `EditReport.test.tsx:183` asserts value length 4500, '4,500 / 4,000', out-of-range class, and the PUT body sent whole. The 16-row growth is config only (`autoSize={{ minRows: 4, maxRows: 16 }}`, ReportEditor.tsx:395). jsdom cannot measure it (Info) |
| B3 | (03-03 backstop) A lead demoted mid-session gets 'Only a lead can do that.' and the 403 Result on the next render | ✓ VERIFIED | Shared mechanism: `rtkApi.ts:113` re-reads /auth/me on `forbidden`; `AuthGuard.test.tsx:157` (lead demoted mid-session loses the lead UI after a 403); `rtkApi.test.ts:67`; `TeamReportPage.tsx:180` shows `errorMessage('forbidden')`; RequireLead test for /report/team. No team-report-specific demotion test (Info) |
| B4 | (03-04 backstop) Typing @iv, ArrowDown, Enter inserts '@ivan ' and does not submit | ✓ VERIFIED | `MarkdownEditor.test.tsx:155`; browser UAT (Enter inserts, no submit) |
| B5 | (03-04 backstop) A bell mention row with excerpt `<img src=x onerror=alert(1)>` renders literal text and no img | ✓ VERIFIED | `NotificationsPanel.test.tsx:140`; no `dangerouslySetInnerHTML` anywhere in `ui/src` |
| B6 | (03-05 backstop) At 9 users, team status is a handful of grouped queries | ✓ VERIFIED | `test_team_status.py::test_nine_people_cost_a_handful_of_queries` passed; code has no per-person query loop (`_working_tickets`, `_last_active`, `_last_moves` are grouped) |
| B7 | (03-06 backstop) Russian names / long usernames at ~330 px card width at 1280 and 768 px | ? insufficient_spec | Built for it (ELLIPSIS + minWidth 0 + title), but not run: 03-06-SUMMARY says it is unrun-verify. Human item 1 |
| B8 | (03-06 backstop) 9 cards, one person with 8+ in-progress tickets: no inner or horizontal scroll | ? insufficient_spec | Not run (03-06-SUMMARY). Human item 2 |
| B9 | (03-07 backstop) Waiting on you excerpt `<img …>` renders literal text and no img | ✓ VERIFIED | `MyWork.test.tsx:176-177` |
| B10 | (03-07 backstop) At 375 / 320 px: Sider hidden, Drawer opens and closes, five routes without horizontal scroll, password reveal modal fits | ? insufficient_spec | Partly observed: the orchestrator's browser UAT saw the phone shell at 375/320 px, and AppShell/Header tests cover the Drawer logic. The per-route scroll checks and the password modal were not recorded. Human item 3 |

**Score:** 12/15 truths verified (0 present but behavior-unverified, 3 insufficient_spec). The non-backstop plan truths (about 150 across 7 plans) are present and wired. They are exercised by the suites, which pass at HEAD. I read the core services in full and sampled the UI truths against named tests. None contradicts the code.

### Prohibitions

| Plan | Req | Tier | Statement (short) | Enforcement evidence | Disposition |
|---|---|---|---|---|---|
| 03-01 | REP-01 | test | Draft only from own activity, deterministic, no LLM/network | `test_reports_draft.py`, `test_report_service_has_no_http_client` | verified |
| 03-01 | REP-01 | test | Server never pre-fills «Сложности» | `_create_row`/`_regenerate` set `""`; `test_regenerate_and_blocked_hints` | verified |
| 03-01 | REP-02 | test | Snapshot never changed/deleted | 0011 triggers; `test_a_submission_can_never_change` (UPDATE + DELETE) | verified |
| 03-01 | REP-02 | test | No access to another user's draft | `test_foreign_report_is_not_found_on_every_write`, `test_another_member_cannot_submit_my_report` | verified |
| 03-01 | REP-07 | test | Submit writes nothing unless confirm; guide never auto-approves draft/submit | `test_preview_then_confirm_with_echoed_sections`; `test_mcp_setup_doc.py`; MCP-SETUP.md lines 29/45 exclude both | verified |
| 03-01 | REP-07 | judgment | Tool descriptions do not invite invented work; member writes «Сложности»; confirm only after preview | `_RULES` + docstring | flagged (LLM: satisfied) |
| 03-02 | REP-02 | test | Editor never truncates or blocks a paste | `EditReport.test.tsx:183` | verified |
| 03-02 | REP-01 | test | UI never inserts hints/placeholder into «Сложности» | `EditReport.test.tsx:562`, `ReportPage.test.tsx:175` | verified |
| 03-02 | REP-02 | test | Regenerate needs the danger confirm; stale_draft never discards text | `EditReport.test.tsx:504, 218, 263` | verified |
| 03-02 | REP-02 | test | Opening an older week creates no draft | `ReportPage.test.tsx:341, 430`; `test_reading_a_past_week_writes_nothing` | verified |
| 03-03 | REP-03 | test | Tracker never posts the report | `test_report_service_has_no_http_client` | verified |
| 03-03 | REP-03 | test | Team text only from stored rendered_text | `test_team_text_is_the_stored_snapshot` | verified |
| 03-03 | REP-04 | test | Member never sees count / missing list | `test_member_is_forbidden_even_for_an_invalid_cycle`, MCP forbidden test, `RequireLead.test.tsx:74` | verified |
| 03-03 | REP-04 | judgment | Missing list does not shame | MissingRow = user + has_draft | flagged (LLM: satisfied) |
| 03-04 | MENT-01 | test | No watcher subscription; no author / inactive / unknown / code mention | `test_resolver_drops_unknown_inactive_and_the_author`, `test_self_mention_and_code_ping_nobody`, `test_mention_rings_a_non_watcher_once_with_reason_mention`, `test_mention_parser.py` | verified |
| 03-04 | MENT-01 | test | Notifications only through log_event | structural only (single `Notification(` in event_logger.py:66); no dedicated test | **flagged (fail-closed)** |
| 03-04 | MENT-01 | test | Edit never re-notifies earlier mentions | `test_edit_notifies_only_added_names`, `test_typo_fix_pings_nobody_new` | verified |
| 03-05 | DASH-01 | test | No per-person counts / ranking; name order | `test_people_carry_no_counts_scores_ranks_or_percentages`, `test_people_are_in_name_order_never_by_load` | verified |
| 03-05 | DASH-03 | test | Stuck on tickets only | `test_stuck_list_is_team_wide_and_has_no_person_level_flags` | verified |
| 03-05 | DASH-02 | test | my_work has no user argument | `test_my_work_takes_no_user_argument`, `test_mentions_wait_until_read_newest_first_for_me_only` | verified |
| 03-05 | DASH-06 | test | Reads never create drafts / past cycle rows | `test_report_status_follows_the_report_and_my_work_never_drafts`, `test_only_the_caller_and_a_fresh_db_without_a_cycle` | verified |
| 03-06 | DASH-01 | judgment | Team page: no counts, no idle wording, Free is calm | lime outlined Tag; TeamView test 'no inactivity wording' | flagged (LLM: satisfied) |
| 03-06 | DASH-05 | test | Take never on another person's card | `TeamView.test.tsx:79`, `TeamPage.test.tsx:243` | verified |
| 03-06 | DASH-01 | test | PR slots render nothing before Phase 4 | `TeamPage.test.tsx:229` 'never mentions PRs before Phase 4' | verified |
| 03-07 | DASH-02 | judgment | My work has no stat tiles or per-person numbers | no Statistic in MyWork page/widgets | flagged (LLM: satisfied) |
| 03-07 | MENT-01 | test | Mention excerpts never rendered as HTML | `MyWork.test.tsx:176`; no dangerouslySetInnerHTML | verified |
| 03-07 | DASH-02 | test | Opening My work creates no draft | `MyWorkPage.test.tsx:284` | verified |

Five prohibitions are flagged for human review: four judgment-tier and one test-tier that fails closed. This verify ran in an autonomous session, so the LLM verdicts above are not authoritative.

### Deferred Items

| # | Item | Addressed In | Evidence |
|---|---|---|---|
| 1 | DASH-01 per-person open PRs | Phase 4 | Phase 4 SC3 "The dashboard shows each person's open PRs and the PRs waiting for review"; REQUIREMENTS split-delivery note |
| 2 | DASH-03 PRs waiting for review | Phase 4 | Same SC; `prs_waiting_review: []` slot shipped |
| 3 | DASH-02 reviews waiting on me | Phase 4 | Phase 4 SC3; `reviews: []` slot shipped and not rendered |

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `api/alembic/versions/0011_reports_and_mentions.py` | reports tables, append-only triggers, notifications.reason | ✓ VERIFIED | triggers at lines 75–82, plain `op.add_column`, no batch mode |
| `api/src/services/report_service.py` | draft / save / regenerate / submit / team report | ✓ VERIFIED | 705 lines, substantive, used by REST + MCP |
| `api/src/core/report_format.py` | line format, key regex, channel block | ✓ VERIFIED | used by report_service |
| `api/src/services/mentions.py` | parser + resolver | ✓ VERIFIED | used by comment_service |
| `api/src/services/event_logger.py` | extra_recipients + reason precedence | ✓ VERIFIED | REASON_RANK; single Notification writer |
| `api/src/services/team_query_service.py` | team status, stuck, cycle/spec progress, my work | ✓ VERIFIED | 515 lines, used by api/v1/team.py, tools/team.py, tools/tickets.my_work |
| `api/src/api/v1/reports.py`, `team.py` | REST adapters | ✓ VERIFIED | every handler commits (ADR 0014) |
| `api/src/mcp_server/tools/reports.py`, `team.py` | MCP adapters | ✓ VERIFIED | 23 tools locked |
| `ui/src/pages/ReportPage`, `features/EditReport` | report editor | ✓ VERIFIED | routed at /report |
| `ui/src/pages/TeamReportPage`, `features/CopyTeamReport`, `features/GenerateDrafts` | lead team report | ✓ VERIFIED | routed at /report/team under RequireLead |
| `ui/src/pages/TeamPage`, `widgets/TeamView`, `entities/Team` | team view | ✓ VERIFIED | routed at /team |
| `ui/src/pages/MyWorkPage`, `widgets/MyWork` | personal view | ✓ VERIFIED | routed at /, /dashboard redirects |
| `ui/src/pages/DashboardPage/*` | (listed in 03-07 files_modified) | removed by design | Replaced by MyWorkPage; /dashboard → / redirect |
| `.planning/todos/pending/2026-11-07-responsive-app-shell.md` | (03-07 files_modified) | closed | Moved out of pending (the todo was closed); no pending copy |

### Key Link Verification

| From | To | Via | Status |
|---|---|---|---|
| REST `/reports/*` | `report_service` | direct calls + `db.commit()` | WIRED |
| MCP `draft_weekly_report` / `submit_weekly_report` / `team_report` | `report_service` | `draft_for`, `submit_report`, `team_report` | WIRED |
| `comment_service` | `log_event` | `extra_recipients={uid: "mention"}` (add and edit diff) | WIRED |
| `log_event` | `notifications.reason` | `Notification(..., reason=reason)` | WIRED |
| REST `/team/status`, `/me/work`, `/specs/progress` + MCP `team_status`, `my_work`, `spec_progress` | `team_query_service` | same functions; parity tests | WIRED |
| `my_work` | `report_service.report_summary` | read-only status | WIRED |
| `TeamReportPage` | `GET /reports/team` | `useGetTeamReportQuery` → `team.submitted/expected/missing/team_text` | WIRED |
| `CopyTeamReportButton` | clipboard | `navigator.clipboard.writeText(text)` | WIRED |
| `TeamPage` | `GET /team/status` | `useTeamStatusQuery` | WIRED |
| `MyWorkPage` | `GET /me/work` | `useGetMyWorkQuery` | WIRED |
| `CommentForm` | `@` autocomplete | `MarkdownEditor mentions` | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| TeamReportPage | `team.team_text`, `submitted`, `missing` | `WeeklyReportSubmission` rows (stored `rendered_text`) + active `User` rows | yes (DB queries) | ✓ FLOWING |
| ReportEditor | `done/planned/problems` | `weekly_reports` row, seeded by `build_draft` from `activity_events` | yes | ✓ FLOWING |
| TeamPage PersonCard | `current/in_review/blocked/free/suggested_next/last_active_on` | `tickets` + `ticket_assignees` + `activity_events` grouped queries | yes | ✓ FLOWING |
| StuckPanel | `stuck` | latest STATUS_CHANGE per ticket vs TEAM_TZ today | yes | ✓ FLOWING |
| SpecProgressPanel | `specs` | `json_each(tickets.labels)` grouped | yes | ✓ FLOWING |
| WaitingOnYouPanel | `waiting_on_you` | `notifications` (reason mention, unread, 14 d) join `activity_events` | yes | ✓ FLOWING |
| PersonCard `open_prs`, team `prs_waiting_review`, my_work `reviews` | slots | hard `[]` | no (by design) | deferred to Phase 4 |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Backend suite at HEAD | `cd api && .venv/bin/python -m pytest -q` | 987 passed, 2 warnings (alembic reflection warnings) | ✓ PASS |
| UI suite at HEAD | `npm --prefix ui test` | 635 passed / 69 files. The first run printed "Errors 1 error" (an unhandled error, not shown in the tail). A rerun was clean (635 passed, no errors) | ✓ PASS (Info: one flaky unhandled error, not reproduced) |
| MCP tool count | `test_mcp.py:303` `len(names) == 23` | in passing suite | ✓ PASS |
| Lint/build/contract | orchestrator evidence (ruff clean, ui lint+build clean, OpenAPI + codegen no drift) | cited, not re-run | ✓ PASS (cited) |

### Probe Execution

None declared, and `scripts/*/tests/probe-*.sh` matched nothing. Step 7c: not applicable.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| REP-01 | 03-01, 03-02 | Deterministic Friday draft, one line per UL-n, own-words «Сложности» | ✓ SATISFIED | build_draft + tests; editor |
| REP-02 | 03-01, 03-02 | Edit + submit; keys validated; unchangeable snapshot | ✓ SATISFIED | validate_sections, triggers, autosave/revision |
| REP-03 | 03-03 | Team report assembled + copyable in channel format | ✓ SATISFIED | render_team_text from stored rendered_text; Copy button |
| REP-04 | 03-03 | "6/8 submitted" + who is missing | ✓ SATISFIED | team_report counts + missing; UI line 204 |
| REP-07 | 03-01, 03-03 | Draft, polish, submit fully over MCP | ✓ SATISFIED | MCP tools + MCP UAT |
| DASH-01 | 03-05, 03-06 | Team view per person; no metrics | ✓ SATISFIED (PR part deferred to Phase 4) | team_status + Team page |
| DASH-02 | 03-05, 03-07 | Personal view: cycle tickets, waiting on (mentions), report status | ✓ SATISFIED (reviews part deferred to Phase 4) | my_work + My work page |
| DASH-03 | 03-05, 03-06 | Stuck flagged on tickets | ✓ SATISFIED (PR part deferred to Phase 4) | _stuck_from + StuckTag/StuckPanel |
| DASH-04 | 03-05, 03-06, 03-07 | Cycle done/total + spec closed/total | ✓ SATISFIED | cycle_progress, spec_progress |
| DASH-05 | 03-05, 03-06 | Free + suggested next unassigned cycle ticket | ✓ SATISFIED | free/suggested_next; Take on own card |
| DASH-06 | 03-05 | Team status, my work, spec progress over REST and MCP | ✓ SATISFIED | parity tests |
| MENT-01 | 03-04, 03-07 | @username notifies via bell even for non-watchers | ✓ SATISFIED (bell; Telegram is TG-02, Phase 6) | mentions → log_event; bell row; Waiting on you |

All 12 phase IDs are claimed by at least one plan. No REQUIREMENTS.md ID mapped to Phase 3 is missing from the plans, so nothing is orphaned. REP-05 and REP-06 belong to Phase 4 and are correctly unclaimed.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---|---|---|---|
| CHANGELOG.md | 120 | historical "TODO/FIXME/HACK/XXX" text from an old SkuTickr entry | ℹ️ Info | Not a debt marker for this phase |
| PersonCard / team_status / my_work | n/a | `open_prs: []`, `prs_waiting_review: []`, `reviews: []` | ℹ️ Info | Intentional Phase 4 slots, never rendered (tested) |
| ReportEditor.tsx | 395 | 16-row growth is config, not test-verified | ℹ️ Info | jsdom limitation |
| UI test run | n/a | One unhandled error in the first full run, clean on the rerun | ℹ️ Info | Possible flaky test; worth a look if it recurs in CI |

No TBD, FIXME or XXX markers in phase-modified implementation files. No stubs. No `dangerouslySetInnerHTML` in `ui/src`.

Deferred review info items (from 03-REVIEW-DISPOSITION.md, accepted as low risk): API-IN-02..08, UI1/UI2 info, R2-IN-01. None blocks the goal.

### Human Verification Required

1. **Team page with long Russian names (03-06 backstop).** Test: at 1280 px and 768 px, seed users with long Cyrillic names and long usernames, then open /team. Expected: the name and @username ellipsize, and "Last active …" drops under the name. Why human: jsdom has no layout, and the check was not run.
2. **Tall person cards (03-06 backstop).** Test: 9 people, one with 8+ IN_PROGRESS tickets. Expected: cards grow vertically, with no inner scroll and no horizontal scroll. Why human: visual.
3. **Phone widths (03-07 backstop).** Test: at 375 px and 320 px, open /, /team, /report, /report/team and /users, then open the one-time password reveal. Expected: no horizontal scroll and the modal fits. Why human: only the shell itself was recorded in UAT.
4. **Judgment prohibition REP-07.** MCP report tool descriptions (LLM verdict: satisfied).
5. **Judgment prohibition REP-04.** The missing list does not shame anyone (LLM verdict: satisfied).
6. **Judgment prohibition DASH-01.** No per-person numbers or idle wording on the Team page, and Free is lime (LLM verdict: satisfied).
7. **Judgment prohibition DASH-02.** No stat tiles on My work (LLM verdict: satisfied).
8. **Test-tier prohibition MENT-01 "only through log_event" (fail-closed).** Accept the structural evidence (one `Notification(` construction in `event_logger.py:66`), or add a guard test.

### Gaps Summary

No gaps. All 5 roadmap success criteria and all 12 requirement IDs are backed by substantive, wired code with passing tests (987 API, 635 UI). The PR and review parts of DASH-01, DASH-02 and DASH-03 are deferred to Phase 4, where the empty slots already exist. The status is `human_needed` for two reasons: three visual backstops were never run (B7, B8, and part of B10), and five prohibitions need human sign-off (four judgment-tier and one test-tier with no dedicated enforcement test).

---

_Verified: 2026-11-07T17:45:00Z_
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

