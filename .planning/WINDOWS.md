---
schema_version: 1
open_count: 3
waived_count: 0
fixed_count: 0
total_count: 3
last_updated: 2026-11-07T09:49:40.587Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 02 | unrun-verify | ui/src/features/PlanCycle/PlanBar.tsx |  | Backstop: Plan-mode Affix bar wraps to two lines under the header without covering the first row at 768px; needs a visual check | open |  | 2026-11-07T09:31:57.924Z |  |
| 2 | 02 | unrun-verify | ui/src/widgets/KanbanBoard/KanbanBoard.tsx |  | Backstop: 'Carried ×12' + 'Mid-cycle' badges wrap inside a board card without overflowing at 1280px and 1024px; needs a visual check | open |  | 2026-11-07T09:49:40.480Z |  |
| 3 | 02 | unrun-verify | ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx |  | Backstop: the board cycle Segmented round-trips through the URL (?cycle=current) and survives a real browser reload; needs a browser check | open |  | 2026-11-07T09:49:40.587Z |  |

````json
[
  {
    "id": 1,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/features/PlanCycle/PlanBar.tsx",
    "line": null,
    "description": "Backstop: Plan-mode Affix bar wraps to two lines under the header without covering the first row at 768px; needs a visual check",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-07T09:31:57.924Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 2,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/widgets/KanbanBoard/KanbanBoard.tsx",
    "line": null,
    "description": "Backstop: 'Carried ×12' + 'Mid-cycle' badges wrap inside a board card without overflowing at 1280px and 1024px; needs a visual check",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-07T09:49:40.480Z",
    "resolved_at": null,
    "milestone": null
  },
  {
    "id": 3,
    "kind": "unrun-verify",
    "phase": "02",
    "file": "ui/src/widgets/TicketFilterBar/TicketFilterBar.tsx",
    "line": null,
    "description": "Backstop: the board cycle Segmented round-trips through the URL (?cycle=current) and survives a real browser reload; needs a browser check",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-11-07T09:49:40.587Z",
    "resolved_at": null,
    "milestone": null
  }
]
````
