---
phase: 03-friday-report-and-team-dashboard
fixed_at: 2026-11-08
review_path: 03-REVIEW-R2.md
iteration: 2
findings_in_scope: 4
fixed: 4
skipped: 0
info_fixed: 3
status: all_fixed
---

# Phase 3: R2 re-review fix report

R2 confirmed 12 of 14 original critical/warning findings resolved and 2 partly resolved
(UI1-CR-01, UI2-WR-03), and found 4 new warnings. All 4 are fixed below; the 2 partial ones close
with R2-WR-01 and R2-WR-02. Each regression test was run red against the previous code first.

| Finding | Fix | Regression test |
|---|---|---|
| R2-WR-01 report latch settled on the cached copy (completes UI1-CR-01) | `ReportPage.tsx`: settle only on a copy fulfilled after the first render (`fulfilledTimeStamp` newer than the cached one), or the cached copy when the refetch failed | `ReportPage.test.tsx` "coming back mounts the copy another writer saved meanwhile, not the cached one" |
| R2-WR-02 Back then Forward reopened the Drawer (completes UI2-WR-03) | `AppShell.tsx`: any location change clears the open entry (render-phase) | `AppShell.test.tsx` "does not reopen the Drawer on Back then Forward" |
| R2-WR-03 Regenerate inside the submit flow | `ReportEditor.tsx`: Regenerate disabled and refused while submitting | `EditReport.test.tsx` "Regenerate is disabled while the submit flow runs" |
| R2-WR-04 future week 422 shown as a connection error | `ReportPage.tsx`, `TeamReportPage.tsx`: `invalid_cycle_key` shows "Reports exist only for this week and earlier." with Show this week; `parseReportCycleRef` comment updated | `ReportPage.test.tsx`, `TeamReportPage.test.tsx` "a week after this one …" |

Info fixed: R2-IN-02 (`draft_weekly_report` annotated `destructive_hint=True, idempotent_hint=False`),
R2-IN-03 (Team status and Specs refetch on mount), R2-IN-04 (`draft_for` raises `UnprocessableError`
`invalid_input`, not `ValueError`) — `test_mcp_reports.py::test_draft_tool_is_not_marked_idempotent_and_service_refuses_regenerate_without_revision`.
Deferred: R2-IN-01 (mark-read guard ids never pruned; a failed /me/work refetch keeps the row
spinning until the next successful refetch or reload).

Also found and fixed during browser UAT (same file): the phone Drawer is keyed on the URL as well as
the history entry (`65db09d`), because entries created outside the router share the key `default`.

No further re-review: the R2 fixes touch 7 source files with one regression test each.
