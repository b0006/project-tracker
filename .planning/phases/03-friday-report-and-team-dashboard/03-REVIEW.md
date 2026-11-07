---
phase: 03-friday-report-and-team-dashboard
reviewed: 2026-11-07T21:30:00Z
depth: standard
scope: merged from three parallel passes (api, ui1, ui2) scoped from git diff 685e0ff..bf43507 (all source files changed in the phase, generated client and openapi.json excluded)
files_reviewed: 111
files_reviewed_list:
  - api/alembic/versions/0011_reports_and_mentions.py
  - api/src/api/v1/__init__.py
  - api/src/api/v1/notifications.py
  - api/src/api/v1/reports.py
  - api/src/api/v1/team.py
  - api/src/core/config.py
  - api/src/core/cycle_calendar.py
  - api/src/core/errors.py
  - api/src/core/report_format.py
  - api/src/main.py
  - api/src/mcp_server/__init__.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/__init__.py
  - api/src/mcp_server/tools/reports.py
  - api/src/mcp_server/tools/team.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/models/__init__.py
  - api/src/models/notification.py
  - api/src/models/report.py
  - api/src/schemas/__init__.py
  - api/src/schemas/event.py
  - api/src/schemas/report.py
  - api/src/schemas/team.py
  - api/src/services/comment_service.py
  - api/src/services/cycle_service.py
  - api/src/services/event_logger.py
  - api/src/services/mentions.py
  - api/src/services/report_service.py
  - api/src/services/team_query_service.py
  - api/src/tests/conftest.py
  - api/src/tests/test_authz_matrix.py
  - api/src/tests/test_cycle_calendar.py
  - api/src/tests/test_mcp.py
  - api/src/tests/test_mcp_reports.py
  - api/src/tests/test_mcp_setup_doc.py
  - api/src/tests/test_mention_parser.py
  - api/src/tests/test_mentions.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_my_work.py
  - api/src/tests/test_report_format.py
  - api/src/tests/test_reports.py
  - api/src/tests/test_reports_draft.py
  - api/src/tests/test_reports_team.py
  - api/src/tests/test_spec_progress.py
  - api/src/tests/test_team_status.py
  - api/src/tests/test_team_stuck.py
  - ui/openapi-config.mjs
  - ui/src/entities/Notification/api/notificationApi.ts
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Report/api/cacheTags.ts
  - ui/src/entities/Report/index.ts
  - ui/src/entities/Report/lib/parseReportCycleRef.ts
  - ui/src/entities/Report/lib/reportStatusCopy.ts
  - ui/src/entities/Report/model/types.ts
  - ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx
  - ui/src/entities/Report/ui/ReportStatusTag/index.ts
  - ui/src/features/CommentForm/CommentForm.tsx
  - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
  - ui/src/features/CopyTeamReport/index.ts
  - ui/src/features/EditReport/ReportAlerts.tsx
  - ui/src/features/EditReport/ReportEditor.tsx
  - ui/src/features/EditReport/SubmitReportModal.tsx
  - ui/src/features/EditReport/index.ts
  - ui/src/features/EditReport/useReportAutosave.ts
  - ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx
  - ui/src/features/GenerateDrafts/index.ts
  - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
  - ui/src/pages/ReportPage/ReportPage.tsx
  - ui/src/pages/ReportPage/index.ts
  - ui/src/pages/TeamReportPage/TeamReportPage.tsx
  - ui/src/pages/TeamReportPage/index.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/ui/ChannelText/ChannelText.tsx
  - ui/src/shared/ui/ChannelText/index.ts
  - ui/src/widgets/CommentsFeed/CommentsFeed.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx
  - ui/src/widgets/ReportWeekSelector/index.ts
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/app/providers/router/RequireLead.tsx
  - ui/src/entities/Cycle/api/cacheTags.ts
  - ui/src/entities/Team/api/cacheTags.ts
  - ui/src/entities/Team/index.ts
  - ui/src/entities/Team/lib/progressFill.ts
  - ui/src/entities/Team/model/types.ts
  - ui/src/entities/Team/ui/CycleProgressCard/CycleProgressCard.tsx
  - ui/src/entities/Team/ui/CycleProgressCard/index.ts
  - ui/src/entities/Team/ui/StuckTag/StuckTag.tsx
  - ui/src/entities/Team/ui/StuckTag/index.ts
  - ui/src/pages/MyWorkPage/MyWorkPage.tsx
  - ui/src/pages/MyWorkPage/index.ts
  - ui/src/pages/TeamPage/TeamPage.tsx
  - ui/src/pages/TeamPage/index.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/formatTeamDay.ts
  - ui/src/shared/lib/formatTimestamp.ts
  - ui/src/widgets/AppShell/AppShell.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/MyWork/MyCycleTicketsPanel.tsx
  - ui/src/widgets/MyWork/ReportStatusCard.tsx
  - ui/src/widgets/MyWork/WaitingOnYouPanel.tsx
  - ui/src/widgets/MyWork/index.ts
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/src/widgets/TeamView/PersonCard.tsx
  - ui/src/widgets/TeamView/SpecProgressPanel.tsx
  - ui/src/widgets/TeamView/StuckPanel.tsx
  - ui/src/widgets/TeamView/TeamTicketRow.tsx
  - ui/src/widgets/TeamView/index.ts
findings:
  critical: 3
  warning: 11
  info: 25
  total: 39
status: issues_found
---

# Phase 3: Code Review Report (merged)

Three parallel standard-depth passes. Details per pass:

- [03-REVIEW-api.md](03-REVIEW-api.md): 0 critical, 3 warning (WR-01 IN_REVIEW «Сделано» without assignment check; WR-02 regenerate without revision; WR-03 future cycle reported as past), 8 info
- [03-REVIEW-ui1.md](03-REVIEW-ui1.md): 2 critical (CR-01 report page remount uses stale cached draft → false stale_draft; CR-02 submit pairs click-time text with live revision / overwrites newer text), 3 warning (WR-01 unmount drain double-save; WR-02 week switch drops unsaved text; WR-03 refetchOnFocus never enabled), 10 info
- [03-REVIEW-ui2.md](03-REVIEW-ui2.md): 1 critical (CR-01 ticket/comment mutations never invalidate 'team' → stale Team page), 5 warning (WR-01 refetchOnFocus; WR-02 mark-read guard released early; WR-03 drawer stays open on Back / rotation; WR-04 StuckTag aria-label on span; WR-05 progress bars announce a percentage), 7 info

IDs below are pass-prefixed in the disposition: API-WR-01, UI1-CR-01, UI2-CR-01, …
