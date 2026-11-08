---
schema_version: 1
open_count: 0
waived_count: 0
fixed_count: 7
total_count: 7
last_updated: 2026-11-08T23:00:35.542Z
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
    "resolved_at": "2026-11-08T23:00:35.542Z",
    "milestone": null
  }
]
````
