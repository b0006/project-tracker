---
phase: 03-friday-report-and-team-dashboard
review: 03-REVIEW.md (passes 03-REVIEW-api.md, 03-REVIEW-ui1.md, 03-REVIEW-ui2.md) + 03-REVIEW-R2.md
iterations: 2
critical: 3
warning: 15
info: 29
fixed_critical_warning: 18
open_critical_warning: 0
---

# Phase 3: Review disposition

Every critical and warning finding is fixed with a regression test (see 03-REVIEW-FIX-api.md,
03-REVIEW-FIX-ui.md, 03-REVIEW-FIX-R2.md). Info items are fixed or deferred as listed.

| ID | Severity | Disposition | Where |
|---|---|---|---|
| API-WR-01 IN_REVIEW «Сделано» without assignment | warning | fixed | `001e265` |
| API-WR-02 regenerate without `revision` | warning | fixed | `f186ab0` |
| API-WR-03 future cycle reported as past | warning | fixed | `734b7b4` |
| UI1-CR-01 stale cached draft on remount | critical | fixed (completed by R2-WR-01) | `2f274a9`, `f413f4e` |
| UI1-CR-02 submit used click-time text | critical | fixed | `77d0e55` |
| UI1-WR-01 unmount save bypassed single-flight | warning | fixed | `d62c61c` |
| UI1-WR-02 week switch dropped unsaved text | warning | fixed | `3b3c81c` |
| UI1-WR-03 / UI2-WR-01 refetchOnFocus never enabled | warning | fixed | `e19a5ae` |
| UI2-CR-01 writes never invalidated `'team'` | critical | fixed | `1970754` |
| UI2-WR-02 mark-read guard released early | warning | fixed | `b9364ac` |
| UI2-WR-03 Drawer open after Back / rotation | warning | fixed (completed by R2-WR-02 and `65db09d`) | `c23bae2`, `65db09d`, `f413f4e` |
| UI2-WR-04 StuckTag label unreadable | warning | fixed | `6d4c06d` |
| UI2-WR-05 progress bars announce a percentage | warning | fixed | `6d4c06d` |
| R2-WR-01 report latch settles on cached copy | warning | fixed | `f413f4e` |
| R2-WR-02 Back then Forward reopens the Drawer | warning | fixed | `f413f4e` |
| R2-WR-03 Regenerate inside the submit flow | warning | fixed | `f413f4e` |
| R2-WR-04 future-week 422 shown as connection error | warning | fixed | `f413f4e` |

## Info

Fixed: API-IN-01 (`cd121fe`), API-IN-07 (`50a4f8f`), UI2-IN-01, UI1 "1 person haven't", UI1
"last saved ." (`1e5463c`), UI2-IN-02 (`b9364ac`), UI2-IN-03 (`1970754`), UI2-IN-06 (`c23bae2`),
R2-IN-02, R2-IN-03, R2-IN-04 (`f413f4e`), dead `widgets/MyTicketsPanel` removed (`1e5463c`).

Deferred (low risk, recorded for a later cleanup):
- API-IN-02 an untouched draft can fail its own validation when a ticket title contains a deleted ticket's key.
- API-IN-03 the team report and the team view break name ties differently (id vs username).
- API-IN-04 cross-module use of private helpers (`cycle_service._active`, `_find`, `_unowned`, `ticket_keys._MAX_ID`).
- API-IN-05 test trigger DDL is a hand copy of the migration (no equality check; `file_db` has no triggers).
- API-IN-06 mention excerpt is the first 120 characters; an edit that removes the mention keeps the notification.
- API-IN-08 `_unwrap` does not undo `&lt;` from `untrusted()`.
- UI1 info: read-only cut-over without Copy; `report_too_long` on autosave shows the generic save error (no loop); client vs server `UL-n` regex; UTF-16 counts; phone layout flash on first paint; literal font sizes on the team report page; bell Drawer `width` deprecation, raw rgba, Enter-only key; every 429 shows the login copy.
- UI2-IN-04 duplicated ticket row; UI2-IN-05 double refetch on `already_taken`; UI2-IN-07 `entities/Team` → `entities/Cycle` import.
- R2-IN-01 mark-read guard ids never pruned (a failed refetch keeps the row spinning until reload).
