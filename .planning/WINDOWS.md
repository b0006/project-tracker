---
schema_version: 1
open_count: 1
waived_count: 0
fixed_count: 0
total_count: 1
last_updated: 2026-11-07T09:31:57.924Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 02 | unrun-verify | ui/src/features/PlanCycle/PlanBar.tsx |  | Backstop: Plan-mode Affix bar wraps to two lines under the header without covering the first row at 768px; needs a visual check | open |  | 2026-11-07T09:31:57.924Z |  |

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
  }
]
````
