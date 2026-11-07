---
phase: 03-friday-report-and-team-dashboard
reviewed: 2026-11-07T00:00:00Z
depth: standard
files_reviewed: 46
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
findings:
  critical: 0
  warning: 3
  info: 8
  total: 11
status: issues_found
---

# Phase 3: Code Review Report (API)

**Reviewed:** 2026-11-07
**Depth:** standard (plus cross-file checks on the REST, MCP and test call paths)
**Files Reviewed:** 46
**Status:** issues_found

## Summary

I reviewed the Phase 3 backend: the report service (draft, save, regenerate, submit, team report, missing drafts), the team read model, mentions and `log_event` reasons, the REST and MCP adapters, migration 0011 and the test fixtures. I also ran the full suite with `pytest -q`: 979 passed.

The checks the request named hold up:
- **Time windows:** every window bound is UTC. `bounds()` returns UTC, and `ActivityEvent.created_at` and `Notification.created_at` are compared using UTC digits. Day math happens only in `team_date()`. `_aware()` covers every naive value read back.
- **Concurrency:** the `revision` read-check-write runs inside one BEGIN IMMEDIATE transaction. The two-engine race test proves it (`v1` and `stale_draft`).
- **Authorization:** `require_lead` is the first statement in `team_report` and `create_missing_drafts`, before any cycle parsing. Another user's report is 404 before the week or revision checks. The authz and forced-change matrices are built from `app.routes`, so the new routes are covered automatically.
- **MCP conventions:** every new tool calls `_actor(db)` first and commits, previews included. Report sections, hint titles, the rendered block, the team text and mention excerpts are all wrapped with `untrusted()`.
- **Migration 0011:** it is additive with no batch mode, so a rollback to the 0010 code still runs against the new schema. Both triggers and the `reason` default are tested on upgrade, and the downgrade is tested.
- **Test triggers:** `conftest.py` mirrors the triggers and drops and re-creates them around the per-test wipe.
- **Notification reasons:** the precedence is applied correctly, and the actor is removed after the extras are merged.
- **Mention parser:** I probed it with adversarial bodies up to 100k characters (backtick runs, fences, 20k tokens) and it stayed linear.

I found no blockers. There are three warnings, all about report correctness: a reviewer or lead gets other people's tickets in «Что сделано»; regenerate skips the revision check that the module says every write has; and a planned next week is labelled `past`.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: «Что сделано» lists tickets the user only moved into IN_REVIEW, including other people's tickets

**File:** `api/src/services/report_service.py:139-152, 196-204`
**Issue:** The two «Сделано» paths use different rules:
- **DONE path:** requires that the user is assigned to the ticket now (`Ticket.id.in_(_mine(user))`).
- **IN_REVIEW path:** `_moved_into("IN_REVIEW", cycle, user=user)` also accepts any ticket the user was merely the actor on (`ActivityEvent.actor_id == user.id`). It has no assignment check.

As a result, a reviewer or a lead who drags a teammate's ticket into IN_REVIEW on the board gets `- UL-n Title (на ревью)` in their own «Что сделано». `test_reports_draft.py::test_in_review_counts_for_the_assignee_and_done_wins` pins this explicitly: bob moved alice's ticket, and it appears in bob's draft.

Two other effects:
- The lead's block in the team text can claim the team's work.
- The MCP rule "never add tickets or work that are not in the draft" pushes the AI to keep the line, not remove it.

It also breaks the "deduplicated against «Сделано»" logic for the real assignee only when both users report the same ticket.

**Fix:** Require a current assignment on both paths and keep the "moved by anyone while assigned" rule (RESEARCH A2):
```python
review_rows = (
    await db.execute(
        select(Ticket.id, Ticket.title)
        .join(review_ev, review_ev.c.ticket_id == Ticket.id)
        .where(Ticket.id.in_(_mine(user)), Ticket.status == "IN_REVIEW")
        .order_by(review_ev.c.at, Ticket.id)
    )
).all()
```
Then drop the `actor_id` branch from `_moved_into`, and update the test so that bob, who is not an assignee, gets an empty draft.

### WR-02: Regenerate overwrites the draft and clears «Сложности» without the revision check

**File:** `api/src/services/report_service.py:397-406, 442-443, 497-506`; `api/src/api/v1/reports.py:177-186`; `api/src/mcp_server/tools/reports.py:56-57`
**Issue:** The module docstring (lines 16-18) says every write checks ownership, then the editable week, then `revision`. `regenerate_report` and `draft_for(regenerate=True)` take no `revision` at all.

The failure case: the member has the editor open in two places (web tab A, and web tab B or an AI client). A's autosave lands just before B regenerates. The text A just saved, including a «Сложности» the member wrote, is then discarded. B never saw that version and confirmed the regenerate against an older one.

On MCP there is also no preview step. The only gate is the client's per-call approval, which the setup doc tells users never to auto-approve. The text survives only if it was already submitted.

**Fix:**
- Accept an optional `revision` on `POST /reports/{id}/regenerate` and on `draft_weekly_report(regenerate=True)`, and call `_check_revision` before `_regenerate`. Make it required on REST, since the UI always has it.
- Alternatively, at least refuse to regenerate when `problems_text` is non-empty unless the caller passes `confirm=true`, matching the preview/confirm convention for irreversible MCP actions:
```python
async def regenerate_report(db, *, actor, report_id, revision: int, now=None):
    now = _at(now)
    report = await _load_own(db, actor, report_id)
    cycle, week = await _ensure_editable(db, report, now)
    _check_revision(report, revision)
    await _regenerate(db, user=actor, report=report, cycle=cycle, now=now)
    ...
```

### WR-03: `resolve_report_cycle` labels next week (or any future cycle row) as `past`

**File:** `api/src/services/cycle_service.py:375-384`
**Issue:** Any parsed key other than the active week or the week before it falls through to `return existing, "past"`. When a lead has planned next week (`plan_cycle` creates the `planned` row), these calls return `week: "past"`:
- `GET /reports/me?cycle=<next key>`
- `GET /reports/team?cycle=<next key>`
- `team_report` / `draft_weekly_report` with that key

For that week, `editable` is false, the UI shows a read-only past week, and `draft_weekly_report` says "Past cycles can't be changed." The docstring says next week "is not a report week", but the response contract (`Literal["current", "previous", "past"]`) then carries a false value.

**Fix:** Refuse cycles after the active one explicitly:
```python
if parsed is not None and parsed > (active.iso_year, active.iso_week):
    raise UnprocessableError("invalid_cycle_key", "Reports exist only for this week and earlier.")
```
Tuple comparison is correct for ISO (year, week) pairs. Add a test that plans next week and requests its key.

## Info

### IN-01: Report key regex accepts non-ASCII digits and leading zeros

**File:** `api/src/core/report_format.py:47, 125-130`
**Issue:** In a Python `str` pattern, `\d` matches every Unicode decimal digit, and `int()` accepts them. So `UL-٤٢` and `UL-0042` both validate as ticket 42 and are stored in `ticket_refs_json` as `UL-42`. The submitted `rendered_text`, though, keeps the non-canonical spelling, so the team text and the later Phase 6 post name a key that `parse_ticket_ref` may not accept.
**Fix:** Use `UL-([0-9]+)` or add `re.ASCII`. Optionally reject leading zeros with `UL-([1-9][0-9]*)`.

### IN-02: A freshly generated draft can fail its own validation

**File:** `api/src/services/report_service.py:205-237`, `api/src/services/report_service.py:264-279`
**Issue:** Draft lines embed ticket titles verbatim. If a title contains a `UL-n` key of a deleted ticket, for example "Revert UL-15" after UL-15 was deleted, an untouched draft fails submit with `unknown_ticket_keys`, and the member has to edit text the system wrote. Titles that name other existing tickets also add those tickets to `ticket_refs`.
**Fix:** Accept this as a known edge, or validate only the key at the start of each `- UL-n` line plus keys outside the generated title span. At minimum, document it in the error copy.

### IN-03: Two different "roster order" definitions

**File:** `api/src/services/report_service.py:603-604` vs `api/src/services/team_query_service.py:74-75`
**Issue:** The team report breaks ties by `(name.casefold(), id)`, but the team view breaks them by `(name.casefold(), username.casefold())`. Two people with the same name can appear in different orders on `/team` and in the team text.
**Fix:** Define one `roster_order(user)` helper, for example in `authz` or a small shared module, and use it in both places.

### IN-04: Cross-module use of private helpers

**File:** `api/src/services/report_service.py:39, 212-215`; `api/src/services/team_query_service.py:216`
**Issue:** These modules call `cycle_service._active`, `cycle_service._find`, `cycle_service._unowned` and `ticket_keys._MAX_ID` from outside their own modules. Renaming or refactoring those "private" helpers would silently break reports and the team view.
**Fix:** Promote them to public names (`active_cycle`, `find_cycle`, `unowned_clause`, `MAX_TICKET_ID`) or wrap them in a public accessor.

### IN-05: Test trigger DDL is a hand copy of the migration, and `file_db` has no triggers

**File:** `api/src/tests/conftest.py:76-88, 130-145`
**Issue:** `_APPEND_ONLY_DDL` duplicates the migration's SQL text, and nothing asserts that the two are the same. The `file_db` race fixture uses `create_all` only, so race tests run without the append-only triggers or FTS. Today's race test doesn't need them, but a future one could pass for the wrong reason.
**Fix:** Import the DDL strings from one shared constant, or add a test that compares `sqlite_master.sql` for both triggers after `alembic upgrade head` with the conftest strings. Install `_APPEND_ONLY_DDL` in `file_db` too.

### IN-06: The mention excerpt may not contain the mention, and a later edit doesn't clear it

**File:** `api/src/services/comment_service.py:37, 64`; `api/src/services/team_query_service.py:474`
**Issue:**
- `excerpt` is always `body_md[:120]`. In a long comment where `@ivan` appears after character 120, "Waiting on you" shows text without the mention, and it may show raw code-fence markup.
- If an edit removes the mention, the unread mention notification still lists the excerpt from the time of the mention.

**Fix:** Build the excerpt around the first resolved mention (about 60 characters on each side, taken from the `strip_code` view). Accept the second point as a known gap.

### IN-07: The MCP `team_status` description hardcodes "Moscow-time"

**File:** `api/src/mcp_server/tools/team.py:28`
**Issue:** `TEAM_TZ` is a deploy setting, but the tool description says "the Moscow-time day". It drifts if the setting changes.
**Fix:** Say "team time (TEAM_TZ)".

### IN-08: `_unwrap` doesn't undo `untrusted()` neutralisation

**File:** `api/src/mcp_server/tools/reports.py:37-43`
**Issue:** `untrusted()` rewrites any `<untrusted-data` opener inside the text to `&lt;…`. When the AI echoes a wrapped section back, `_unwrap` removes only the outer pair, so the stored submission keeps the literal `&lt;`. That makes it differ byte-for-byte from what the member typed. This is harmless for normal text.
**Fix:** Document it, or reverse the single known substitution on unwrap.

---

_Reviewed: 2026-11-07_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
