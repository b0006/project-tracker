---
phase: 03-friday-report-and-team-dashboard
fixed_at: 2026-11-07T00:00:00Z
review_path: .planning/phases/03-friday-report-and-team-dashboard/03-REVIEW-api.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
deferred: 6
status: all_fixed
---

# Phase 3: Code Review Fix Report (API)

**Fixed at:** 2026-11-07
**Source review:** `.planning/phases/03-friday-report-and-team-dashboard/03-REVIEW-api.md`
**Iteration:** 1

**Scope:** the 3 warnings, plus the cheap Info items IN-01 and IN-07. Info items IN-02, IN-03, IN-04, IN-05, IN-06 and IN-08 are deferred (see below).

**Summary:**
- Findings in scope: 5
- Fixed: 5
- Skipped: 0

**Where verification ran:** in the main checkout on `main` (`workflow.use_worktrees: false`, so no worktree was created). Every fix commit has a regression test, and each of these tests failed before its fix. Final gates, run after the last fix:
- `cd api && .venv/bin/python -m pytest -q`: 986 passed
- `uvx ruff@0.17.2 check .` and `uvx ruff@0.17.2 format --check .`: clean
- `npm --prefix ui test`: 605 passed
- `npm --prefix ui run build` and `npm --prefix ui run lint`: clean
- The contract check (OpenAPI export plus codegen) leaves no diff.

## Fixed Issues

### API-WR-01: «Что сделано» listed tickets the user only moved into IN_REVIEW

**Commit:** `001e265`
**Files modified:** `api/src/services/report_service.py`, `api/src/tests/test_reports_draft.py`, `docs/ARCHITECTURE.md`
**Applied fix:**
- The IN_REVIEW path now has the same `Ticket.id.in_(_mine(user))` check as the DONE path.
- `_moved_into` lost its actor branch. It now finds moves by anyone, so moves driven by GitHub in Phase 4 still count for the assignee.
- This replaces the earlier "actor OR assignee" reading. The docstring and the architecture doc are updated to match.

**Test:** `test_reports_draft.py::test_in_review_counts_for_the_assignee_and_done_wins`. It now asserts that bob, who moved alice's ticket but is not an assignee, gets an empty «Что сделано». Before the fix the line appeared in his draft.
**Status:** fixed: requires human verification (this is a logic rule change)

### API-WR-02: Regenerate overwrote the draft without the revision check

**Commit:** `f186ab0`
**Files modified:** `api/src/services/report_service.py`, `api/src/schemas/report.py`, `api/src/schemas/__init__.py`, `api/src/api/v1/reports.py`, `api/src/mcp_server/tools/reports.py`, `_docs/MCP-SETUP.md`, `docs/ARCHITECTURE.md`, `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`, `ui/src/features/EditReport/ReportEditor.tsx`, `ui/src/features/EditReport/EditReport.test.tsx`, `ui/src/pages/MyWorkPage/MyWorkPage.test.tsx`, `api/src/tests/test_reports.py`, `api/src/tests/test_mcp_reports.py`
**Applied fix:**
- **Service:** `regenerate_report(..., revision)` checks ownership, then that the week is editable, then `_check_revision`, and only then rebuilds the draft.
- **Service, MCP path:** `draft_for(..., regenerate, revision=None)` checks the revision before it regenerates an existing draft.
- **REST:** `POST /reports/{report_id}/regenerate` now requires a `ReportRegenerateRequest {revision: int}` body. A missing body is 422. A stale revision is 409 `stale_draft`.
- **MCP:** `draft_weekly_report(cycle, regenerate=False, revision: int | None = None)`.
  - `regenerate=True` without `revision` raises a ToolError that names `revision` and says how to get it.
  - A stale revision returns `stale_draft`.
  - The tool description and the `_docs/MCP-SETUP.md` row (in Russian) explain this.
- **Contract:** OpenAPI is re-exported and the client regenerated. Both are in the same commit.
- **UI:** the confirm handler in `ReportEditor` sends `{ revision: autosave.getRevision() }`, read when the user confirms (after the flush). A stale response goes through the existing `markStale` path.

**Tests:**
- `test_reports.py::test_regenerate_checks_revision`: a stale revision is 409 and the saved «Сложности» is kept; a missing body is 422; the current revision regenerates.
- `test_reports.py::test_regenerate_rebuilds_and_keeps_submissions`: updated to pass `revision`.
- `test_mcp_reports.py::test_regenerate_needs_the_current_revision`: no revision gives a ToolError; a stale one gives `stale_draft` and the text is kept; a fresh one works.
- `test_mcp_reports.py::test_regenerate_and_blocked_hints`: updated to pass `revision`.
- UI, `EditReport.test.tsx`: the existing regenerate test now asserts the body `{revision: 1}`. A new test checks that after a pending edit is flushed, the regenerate sends `{revision: 2}`, and that a 409 shows Reload draft and keeps the text.
- `MyWorkPage.test.tsx`: its harness call is updated to the new argument type.

**Status:** fixed

### API-WR-03: `resolve_report_cycle` labelled a planned next week as `past`

**Commit:** `734b7b4`
**Files modified:** `api/src/services/cycle_service.py`, `api/src/tests/test_reports.py`, `api/src/tests/test_mcp_reports.py`, `docs/ARCHITECTURE.md`
**Applied fix:**
- Any parsed key after the active `(iso_year, iso_week)` is now 422 `invalid_cycle_key` with the detail "Reports exist only for this week and earlier.", whether or not the week has a row.
- The key is compared as a tuple. The check runs after the current and previous checks and before the row lookup, so a future week can never come back as `past` (or as 404).

**Tests:**
- `test_reports.py::test_a_week_after_the_active_one_is_never_a_report_week`: plans 2026-W47, then checks 2026-W47, 2026-w48 and 2027-W10 on `GET /reports/me`, `GET /reports/team` and `POST /reports/team/drafts`. All return 422 with that detail, and no report rows are created. Before the fix, W47 came back as 200 `past`.
- `test_mcp_reports.py::test_next_week_is_refused_not_past`: `team_report` and `draft_weekly_report` refuse a planned next week.

**Status:** fixed: requires human verification (the cycle-resolution rule changed)

### API-IN-01: Report key regex accepted non-ASCII digits

**Commit:** `cd121fe`
**Files modified:** `api/src/core/report_format.py`, `api/src/tests/test_report_format.py`
**Applied fix:**
- `TICKET_KEY_IN_TEXT` now captures `UL-([0-9]+)`.
- The trailing `(?!\d)` lookahead still uses Unicode digits, so `UL-12٣` is not read as UL-12.
- Leading zeros are still accepted (`UL-0042` is ticket 42), the same as `parse_ticket_ref`.

**Test:** `test_report_format.py::test_find_ticket_keys` has new cases:
- `UL-٤٢`, full-width `UL-４２` and `UL-12٣` give no keys. This case failed before the fix.
- `UL-0042 then UL-42` gives `[42]`.

**Status:** fixed

### API-IN-07: MCP `team_status` description hardcoded "Moscow-time"

**Commit:** `50a4f8f`
**Files modified:** `api/src/mcp_server/tools/team.py`, `api/src/tests/test_mcp.py`
**Applied fix:** the description now says "the team-time (TEAM_TZ) day".
**Test:** `test_mcp.py::test_team_status_names_team_time_not_a_hardcoded_zone`. It failed before the fix.
**Status:** fixed

## Deferred Issues (out of scope for this pass)

These are left as they are, as instructed.

- **API-IN-02:** a generated draft can fail its own validation when a title names a deleted `UL-n`.
- **API-IN-03:** there are two "roster order" tie-breaks (`id` and `username`).
- **API-IN-04:** modules use each other's private helpers: `cycle_service._active`, `_find`, `_unowned` and `ticket_keys._MAX_ID`.
- **API-IN-05:** the test trigger DDL is a hand copy of the migration, and `file_db` has no triggers.
- **API-IN-06:** the mention excerpt may not contain the mention, and editing the comment later doesn't clear it.
- **API-IN-08:** `_unwrap` doesn't reverse the `untrusted()` neutralisation.

Related note, also out of scope: other MCP descriptions still say "Moscow" for the cycle boundaries (`server.py` instructions, `tools/cycles.py`). IN-07 was only about `team_status`.

---

_Fixed: 2026-11-07_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
