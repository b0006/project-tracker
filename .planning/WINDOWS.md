---
schema_version: 1
open_count: 13
waived_count: 0
fixed_count: 11
total_count: 24
last_updated: 2026-12-13T13:50:00.000Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 02 | unrun-verify | ui/src/features/PlanCycle/PlanBar.tsx |  | Backstop: Plan-mode Affix bar wraps to two lines under the header without covering the first row at 768px; needs a visual check | fixed |  | 2026-11-07T09:31:57.924Z | 2026-11-07T23:37:49.652Z |
| 2 | 02 | unrun-verify | ui/src/widgets/KanbanBoard/KanbanBoard.tsx |  | Backstop: 'Carried ×12' + 'Mid-cycle' badges wrap inside a board card without overflowing at 1280px and 1024px; needs a visual check | fixed |  | 2026-11-07T09:49:40.480Z | 2026-11-07T23:37:49.778Z |
| 3 | 02 | unrun-verify | ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx |  | Backstop: the board cycle Segmented round-trips through the URL (?cycle=current) and survives a real browser reload; needs a browser check | fixed |  | 2026-11-07T09:49:40.587Z | 2026-11-07T23:37:49.903Z |
| 4 | 3 | unrun-verify | ui/src/widgets/TeamView/PersonCard.tsx |  | 03-06 backstop: person cards with long Russian names/usernames at ~330px card width (1280px and 768px) not checked visually yet | fixed |  | 2026-11-07T20:52:25.551Z | 2026-11-07T23:37:50.028Z |
| 5 | 3 | unrun-verify | ui/src/pages/TeamPage/TeamPage.tsx |  | 03-06 backstop: nine person cards with one person holding 8+ in-progress tickets (no inner or horizontal scroll) not checked visually yet | fixed |  | 2026-11-07T20:52:25.653Z | 2026-11-07T23:37:50.152Z |
| 6 | 3 | unrun-verify | ui/src/widgets/AppShell/AppShell.tsx |  | 03-07 backstop: at 375 px and 320 px check Sider hidden, Drawer nav opens/closes, no horizontal scroll on /, /team, /report, /report/team, /users, and the one-time password reveal modal fits (visual, not run in the autonomous session) | fixed |  | 2026-11-07T21:13:56.197Z | 2026-11-07T23:37:50.276Z |
| 7 | 5.2 | deviation | api/src/tests/test_roadmap_import.py |  | 05.2-04: the blocks-warning test drops '11' from phase 6's blocks and adds '9' (the plan said drop '9', which phase 6 does not list) | fixed |  | 2026-11-08T23:00:19.654Z | 2026-11-08T23:00:35.542Z |
| 8 | 5.2 | stub | ui/src/widgets/RoadmapOverview/RoadmapOverview.tsx |  | 05.2-05: the populated overview has no Recently closed card or Backlog panel yet (the loading skeleton already shows Recently closed); 05.2-06 adds both | fixed |  | 2026-11-08T23:10:41.530Z | 2026-11-08T23:20:11.005Z |
| 9 | 5.2 | stub | ui/src/pages/RoadmapPage/RoadmapPage.tsx |  | 05.2-05: no lead header actions and no emptyActions passed yet (New phase in 05.2-08, Import roadmap in 05.2-09); a lead's empty roadmap shows the body with no buttons | fixed |  | 2026-11-08T23:10:41.655Z | 2026-11-09T00:19:49.798Z |
| 10 | 5.2 | stub | ui/src/widgets/RoadmapOverview/RoadmapOverview.tsx |  | 05.2-05: open phase rows show line 1 only; line 2 (area, schedule, readiness, blocks) and line 3 (progress) arrive in 05.2-06 | fixed |  | 2026-11-08T23:10:41.779Z | 2026-11-08T23:20:11.109Z |
| 11 | 5.2 | unrun-verify | ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx |  | 05.2-06 backstop: phase 10's ~100-character title and 7-item scope wrap without ellipsis in Open phases at 320px and 375px, no horizontal page scroll; needs a visual check after the real import | open |  | 2026-11-08T23:20:11.216Z |  |
| 12 | 5.2 | unrun-verify | ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx |  | 05.2-06 backstop: phase 11's 45-character schedule and phase 6's 3 deps + Blocks 11, 12, 15 wrap on line 2 at 320px; needs a visual check after the real import | open |  | 2026-11-08T23:20:11.320Z |  |
| 13 | 5.2 | unrun-verify | ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx |  | 05.2-06 backstop: phase 15 shows its own ★ plus the Optional tag cleanly at 320px, title not rewritten; needs a visual check after the real import | open |  | 2026-11-08T23:20:11.425Z |  |
| 14 | 5.2 | unrun-verify | ui/src/widgets/PhaseDetail/PhaseDetail.tsx |  | 05.2-07 backstop: at 320px phase 13's Tickets table (11 tickets after the real import) scrolls inside its card with no horizontal page scroll, and the lead's status Select is full width; needs a visual check on a dev DB | open |  | 2026-11-08T23:31:32.948Z |  |
| 15 | 5.2 | stub | ui/src/widgets/PhaseDetail/PhaseDetail.tsx |  | 05.2-07: the lead's empty goal/criteria hints say 'Add … in Edit phase.' but the Edit phase button (and the editor Drawer) arrives in 05.2-08; More holds only Delete phase until then | fixed |  | 2026-11-08T23:31:33.055Z | 2026-11-08T23:57:36.538Z |
| 16 | 5.2 | unrun-verify | ui/src/features/EditPhase/PhaseEditor.tsx |  | 05.2-08 backstop: at 320px in the full-width Drawer, the Depends on dropdown with 27 options (phase 13 after the real import) fits the viewport and its tags collapse with maxTagCount=responsive; needs a visual check on a dev DB | open |  | 2026-11-08T23:57:36.647Z |  |
| 17 | 5.2 | unrun-verify | ui/src/features/EditPhase/CriteriaListEditor.tsx |  | 05.2-08 backstop: at 320px with 20 success criteria and a 4,000-character goal the Drawer body scrolls, the footer with Save phase stays pinned and criterion inputs wrap; needs a visual check on a dev DB | open |  | 2026-11-08T23:57:36.751Z |  |
| 18 | 5.2 | unrun-verify | ui/src/features/ImportRoadmap/ImportRoadmapModal.tsx |  | 05.2-09 backstop: real import on a dev DB: preview of slack-analog-roadmap.json reads 15 phases, 13 backlog items, 23 dependencies, 118 tickets (44 TODO, 74 BACKLOG); apply shows the UL key range links; a re-preview shows the Nothing new Alert; needs a hand check before UAT sign-off | open |  | 2026-11-09T00:19:56.415Z |  |
| 19 | 5.2 | unrun-verify | ui/src/features/ImportRoadmap/ImportPreview.tsx |  | 05.2-09 backstop: at 320px the Import roadmap Modal fits the viewport, summary lines wrap and the problems list scrolls inside its 240px box with no horizontal page scroll; needs a visual check | open |  | 2026-11-09T00:19:56.522Z |  |
| 20 | 11 | unrun-verify | ui/src/shared/ui/Markdown/MermaidBlock.tsx |  | 11-01 browser human-check (320 px, light/dark, no elk request, no CSP violation) not run; due in UAT 11-08 | open |  | 2026-11-14T21:18:18.622Z |  |
| 21 | 12 | unrun-verify | .planning/phases/12-pr-digest/12-07-PLAN.md |  | 12-07 Task 3: the real dev-bot PR digest DM check is pending the lead's yes (batched with 10-07) | open |  | 2026-11-26T03:20:20.374Z |  |
| 22 | 13 | deviation | ui/src/features/SetTzStatus/statusChange.ts |  | Plan 13-08 localized the is-now toast and error lines; they live in statusChange.ts, which the plan file list omitted | open |  | 2026-12-13T09:57:16.983Z |  |
| 23 | 13 | deviation | ui/src/features/ImportTz/importTzReport.ts |  | Plan 13-08 localized the import summary part words and fieldWord; they live in importTzReport.ts, which the plan file list omitted | open |  | 2026-12-13T09:57:17.779Z |  |
| 24 | 13 | deviation | ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx |  | 13-15: formatCycleRange is language-aware, but TeamReportPage, TeamPage, ReportPage, MyWorkPage, CycleProgressCard, ReportWeekSelector and TicketFilterBar still call it without language, so their week-range month word stays English under ru; 13-16 passes language at those call sites | open |  | 2026-12-13T13:50:00.000Z |  |

````json
[
  {
    "id": 1,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/features/PlanCycle/PlanBar.tsx",
    "line": null,
    "description": "Backstop: Plan-mode Affix bar wraps to two lines under the header without covering the first row at 768px; needs a visual check",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T09:31:57.924Z",
    "resolved_at": "2026-11-07T23:37:49.652Z"
  },
  {
    "id": 2,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/widgets/KanbanBoard/KanbanBoard.tsx",
    "line": null,
    "description": "Backstop: 'Carried ×12' + 'Mid-cycle' badges wrap inside a board card without overflowing at 1280px and 1024px; needs a visual check",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T09:49:40.480Z",
    "resolved_at": "2026-11-07T23:37:49.778Z"
  },
  {
    "id": 3,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx",
    "line": null,
    "description": "Backstop: the board cycle Segmented round-trips through the URL (?cycle=current) and survives a real browser reload; needs a browser check",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T09:49:40.587Z",
    "resolved_at": "2026-11-07T23:37:49.903Z"
  },
  {
    "id": 4,
    "kind": "unrun-verify",
    "phase": "3",
    "file": "ui/src/widgets/TeamView/PersonCard.tsx",
    "line": null,
    "description": "03-06 backstop: person cards with long Russian names/usernames at ~330px card width (1280px and 768px) not checked visually yet",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T20:52:25.551Z",
    "resolved_at": "2026-11-07T23:37:50.028Z"
  },
  {
    "id": 5,
    "kind": "unrun-verify",
    "phase": "3",
    "file": "ui/src/pages/TeamPage/TeamPage.tsx",
    "line": null,
    "description": "03-06 backstop: nine person cards with one person holding 8+ in-progress tickets (no inner or horizontal scroll) not checked visually yet",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T20:52:25.653Z",
    "resolved_at": "2026-11-07T23:37:50.152Z"
  },
  {
    "id": 6,
    "kind": "unrun-verify",
    "phase": "3",
    "file": "ui/src/widgets/AppShell/AppShell.tsx",
    "line": null,
    "description": "03-07 backstop: at 375 px and 320 px check Sider hidden, Drawer nav opens/closes, no horizontal scroll on /, /team, /report, /report/team, /users, and the one-time password reveal modal fits (visual, not run in the autonomous session)",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-07T21:13:56.197Z",
    "resolved_at": "2026-11-07T23:37:50.276Z"
  },
  {
    "id": 7,
    "kind": "deviation",
    "phase": "5.2",
    "file": "api/src/tests/test_roadmap_import.py",
    "line": null,
    "description": "05.2-04: the blocks-warning test drops '11' from phase 6's blocks and adds '9' (the plan said drop '9', which phase 6 does not list)",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-08T23:00:19.654Z",
    "resolved_at": "2026-11-08T23:00:35.542Z"
  },
  {
    "id": 8,
    "kind": "stub",
    "phase": "5.2",
    "file": "ui/src/widgets/RoadmapOverview/RoadmapOverview.tsx",
    "line": null,
    "description": "05.2-05: the populated overview has no Recently closed card or Backlog panel yet (the loading skeleton already shows Recently closed); 05.2-06 adds both",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-08T23:10:41.530Z",
    "resolved_at": "2026-11-08T23:20:11.005Z"
  },
  {
    "id": 9,
    "kind": "stub",
    "phase": "5.2",
    "file": "ui/src/pages/RoadmapPage/RoadmapPage.tsx",
    "line": null,
    "description": "05.2-05: no lead header actions and no emptyActions passed yet (New phase in 05.2-08, Import roadmap in 05.2-09); a lead's empty roadmap shows the body with no buttons",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-08T23:10:41.655Z",
    "resolved_at": "2026-11-09T00:19:49.798Z"
  },
  {
    "id": 10,
    "kind": "stub",
    "phase": "5.2",
    "file": "ui/src/widgets/RoadmapOverview/RoadmapOverview.tsx",
    "line": null,
    "description": "05.2-05: open phase rows show line 1 only; line 2 (area, schedule, readiness, blocks) and line 3 (progress) arrive in 05.2-06",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-08T23:10:41.779Z",
    "resolved_at": "2026-11-08T23:20:11.109Z"
  },
  {
    "id": 11,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx",
    "line": null,
    "description": "05.2-06 backstop: phase 10's ~100-character title and 7-item scope wrap without ellipsis in Open phases at 320px and 375px, no horizontal page scroll; needs a visual check after the real import",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:20:11.216Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 12,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx",
    "line": null,
    "description": "05.2-06 backstop: phase 11's 45-character schedule and phase 6's 3 deps + Blocks 11, 12, 15 wrap on line 2 at 320px; needs a visual check after the real import",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:20:11.320Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 13,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/widgets/RoadmapOverview/OpenPhaseRow.tsx",
    "line": null,
    "description": "05.2-06 backstop: phase 15 shows its own ★ plus the Optional tag cleanly at 320px, title not rewritten; needs a visual check after the real import",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:20:11.425Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 14,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/widgets/PhaseDetail/PhaseDetail.tsx",
    "line": null,
    "description": "05.2-07 backstop: at 320px phase 13's Tickets table (11 tickets after the real import) scrolls inside its card with no horizontal page scroll, and the lead's status Select is full width; needs a visual check on a dev DB",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:31:32.948Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 15,
    "kind": "stub",
    "phase": "5.2",
    "file": "ui/src/widgets/PhaseDetail/PhaseDetail.tsx",
    "line": null,
    "description": "05.2-07: the lead's empty goal/criteria hints say 'Add … in Edit phase.' but the Edit phase button (and the editor Drawer) arrives in 05.2-08; More holds only Delete phase until then",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-08T23:31:33.055Z",
    "resolved_at": "2026-11-08T23:57:36.538Z",
    "milestone": null
  },
  {
    "id": 16,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/features/EditPhase/PhaseEditor.tsx",
    "line": null,
    "description": "05.2-08 backstop: at 320px in the full-width Drawer, the Depends on dropdown with 27 options (phase 13 after the real import) fits the viewport and its tags collapse with maxTagCount=responsive; needs a visual check on a dev DB",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:57:36.647Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 17,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/features/EditPhase/CriteriaListEditor.tsx",
    "line": null,
    "description": "05.2-08 backstop: at 320px with 20 success criteria and a 4,000-character goal the Drawer body scrolls, the footer with Save phase stays pinned and criterion inputs wrap; needs a visual check on a dev DB",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-08T23:57:36.751Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 18,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/features/ImportRoadmap/ImportRoadmapModal.tsx",
    "line": null,
    "description": "05.2-09 backstop: real import on a dev DB: preview of slack-analog-roadmap.json reads 15 phases, 13 backlog items, 23 dependencies, 118 tickets (44 TODO, 74 BACKLOG); apply shows the UL key range links; a re-preview shows the Nothing new Alert; needs a hand check before UAT sign-off",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-09T00:19:56.415Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 19,
    "kind": "unrun-verify",
    "phase": "5.2",
    "file": "ui/src/features/ImportRoadmap/ImportPreview.tsx",
    "line": null,
    "description": "05.2-09 backstop: at 320px the Import roadmap Modal fits the viewport, summary lines wrap and the problems list scrolls inside its 240px box with no horizontal page scroll; needs a visual check",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-09T00:19:56.522Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 20,
    "kind": "unrun-verify",
    "phase": "11",
    "file": "ui/src/shared/ui/Markdown/MermaidBlock.tsx",
    "line": null,
    "description": "11-01 browser human-check (320 px, light/dark, no elk request, no CSP violation) not run; due in UAT 11-08",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-14T21:18:18.622Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 21,
    "kind": "unrun-verify",
    "phase": "12",
    "file": ".planning/phases/12-pr-digest/12-07-PLAN.md",
    "line": null,
    "description": "12-07 Task 3: the real dev-bot PR digest DM check is pending the lead's yes (batched with 10-07)",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-26T03:20:20.374Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 22,
    "kind": "deviation",
    "phase": "13",
    "file": "ui/src/features/SetTzStatus/statusChange.ts",
    "line": null,
    "description": "Plan 13-08 localized the is-now toast and error lines; they live in statusChange.ts, which the plan file list omitted",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-13T09:57:16.983Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 23,
    "kind": "deviation",
    "phase": "13",
    "file": "ui/src/features/ImportTz/importTzReport.ts",
    "line": null,
    "description": "Plan 13-08 localized the import summary part words and fieldWord; they live in importTzReport.ts, which the plan file list omitted",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-13T09:57:17.779Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 24,
    "kind": "deviation",
    "phase": "13",
    "file": "ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx",
    "line": null,
    "description": "13-15: formatCycleRange is language-aware, but TeamReportPage, TeamPage, ReportPage, MyWorkPage, CycleProgressCard, ReportWeekSelector and TicketFilterBar still call it without language, so their week-range month word stays English under ru; 13-16 passes language at those call sites",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-13T13:50:00.000Z",
    "resolved_at": null,
    "milestone": null
  }
]
````
