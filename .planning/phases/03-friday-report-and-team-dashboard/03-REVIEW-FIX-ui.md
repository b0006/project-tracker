---
phase: 03-friday-report-and-team-dashboard
fixed_at: 2026-11-08
review_paths:
  - 03-REVIEW-ui1.md
  - 03-REVIEW-ui2.md
iteration: 1
findings_in_scope: 11
fixed: 11
skipped: 0
info_fixed: 5
status: all_fixed
---

# Phase 3: UI code-review fix report

Scope: every critical and warning finding of the two UI passes (3 critical, 8 warning; UI1-WR-03 and
UI2-WR-01 are the same defect), plus five cheap info items. The first five commits were made by the
gsd-code-fixer agent, which stopped on a usage limit after `e19a5ae`; the orchestrator finished the
rest inline with the same test-first discipline (each new test was run red against the old code
before the fix).

| Finding | Commit | Regression test |
|---|---|---|
| UI1-CR-01 stale cached draft on remount | `2f274a9` | `ReportPage.test.tsx` remount case |
| UI1-CR-02 submit used click-time text with the live revision | `77d0e55` | `EditReport.test.tsx` submit-flow freeze cases |
| UI1-WR-01 unmount save bypassed single-flight | `d62c61c` | `EditReport.test.tsx` unmount single-flight case |
| UI1-WR-02 week switch dropped unsaved text | `3b3c81c` | `ReportPage.test.tsx` leave-without-saving confirm |
| UI1-WR-03 + UI2-WR-01 refetchOnFocus never enabled | `e19a5ae` | focus refetch cases in `MyWorkPage.test.tsx`, `TeamPage.test.tsx`, `TeamReportPage.test.tsx` |
| UI2-CR-01 ticket/comment writes never invalidated `'team'` | `1970754` | `ticketApi.test.ts` (4 writes), new `commentApi.test.ts` (3 writes) |
| UI2-WR-02 mark-read guard released before the row left | `b9364ac` | `MyWork.test.tsx` "sends no second mark-read…", "lets me retry after a failed mark-read" (also UI2-IN-02) |
| UI2-WR-03 Drawer stayed open on Back / rotation | `c23bae2` | `AppShell.test.tsx` "closes the Drawer on any route change" |
| UI2-WR-04 StuckTag label unreadable | `6d4c06d` | `Team.test.tsx` role img with the meaning |
| UI2-WR-05 progress bars announced a percentage | `6d4c06d` | `Team.test.tsx` aria-valuetext, `TeamView.test.tsx` spec bar |

Info fixed: UI2-IN-01 (`getRouteRoot` targets; crash screen "Go to My work", `1e5463c`), UI2-IN-02
(`b9364ac`), UI2-IN-03 (Team cacheTags note now lists where `'team'` is invalidated, `1970754`),
UI2-IN-06 (`aria-expanded` + named Drawer, `c23bae2`), UI1 "1 person haven't" and "last saved ."
(`1e5463c`); the dead `widgets/MyTicketsPanel` was removed (`1e5463c`).

Deferred info (see 03-REVIEW-DISPOSITION.md): UI1 read-only cut-over without a Copy option,
autosave shows the generic save error for `report_too_long` (it does not loop; it retries on the next
keystroke and the submit path shows the specific alert), client vs server `UL-n` regex, UTF-16
counts, the phone layout flash on first paint, literal font sizes on the team report page, the bell
Drawer `width` / rgba / Enter-only key, every 429 shows the login copy; UI2-IN-04 (row duplication),
UI2-IN-05 (double refetch on `already_taken`), UI2-IN-07 (`entities/Team` → `entities/Cycle` import).

Final run: api 986 passed, ruff clean; ui 630 passed (70 files), lint and build clean; no route or
schema change, so no codegen.
