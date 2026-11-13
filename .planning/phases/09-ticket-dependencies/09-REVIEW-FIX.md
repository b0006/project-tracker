---
phase: 09-ticket-dependencies
fixed_at: 2026-11-13T05:45:00Z
review_path: .planning/phases/09-ticket-dependencies/09-REVIEW.md
iteration: 1
findings_in_scope: 9
fixed: 9
skipped: 0
status: all_fixed
---

# Phase 9: Code Review Fix Report

**Fixed at:** 2026-11-13
**Source review:** .planning/phases/09-ticket-dependencies/09-REVIEW.md
**Iteration:** 1
**Scope:** all (Critical, Warning and Info, the necessity finding IN-03 included)

**Summary:**
- Findings in scope: 9
- Fixed: 9 (CR-01, WR-01, WR-02, WR-03, WR-04, IN-01, IN-02, IN-03, IN-04)
- Skipped: 0

Worktree: none (`workflow.use_worktrees` is false and the project works on one branch). Every
commit is on `feat/ticket-deps` in the main checkout, and every gate below ran there.

## Fixed Issues

### CR-01: Backfill links plain items whose parenthetical hedges them

**Files modified:** `api/src/core/dependency_lines.py`, `api/src/core/dependency_backfill.py`, `api/src/tests/test_dependency_lines.py`, `api/src/tests/test_dependency_backfill.py`, `.planning/phases/09-ticket-dependencies/09-BACKFILL-DRYRUN.md`
**Commits:** 1e4c967f (rule and report), 2bb5bb9e (regenerated dry run)
**Applied fix:**
- The hedge check now reads the whole item, its parentheses included, before an item counts as plain.
- A hedged item suggests every key it names, so the alternative in `UL-7 (или UL-9)` is suggested too.
- The hedge list gains `либо`, `необязательн…`, `по/при возможности`, `вместо`, `взамен` and `альтернатив…`. The last three catch a key in the parentheses that is named as an alternative.
- A name quoted in «» or backticks is not a hedge. Without this exception, UL-206's `UL-87 («Не беспокоить» и рабочие часы)` would have been dropped.
- Parser tests cover the three examples from the review plus `необязательно`, `либо`, `по возможности`, `вместо` and the quoted-name case.
- The Will link table has a new "As written" column that shows each linked item with its note, and the JSON report has a new `as_written` field.
- I re-ran the dry run exactly as plan 09-03 did: `--from-json` on the scratchpad `tickets.json`, preview only, with no database file created. Then I regenerated `09-BACKFILL-DRYRUN.md` and added a preface on what changed.
**Status:** fixed: requires human verification (a backfill rule change; the lead reads the new As written column before the apply)

### WR-01: A status change or delete leaves dependent tickets' cached pages stale

**Files modified:** `ui/src/entities/Ticket/api/ticketApi.ts`, `ui/src/entities/Ticket/api/ticketApi.test.ts`
**Commit:** 0f9931e7
**Applied fix:**
- `getTicket` now also provides `'TicketDeps'`. Every ticket write and both single-link writes already invalidate that tag.
- When another ticket's status changes, an open ticket page refetches. A cached page nobody is watching is dropped, so Back reads it fresh.
- New test: a PATCH or DELETE of UL-7 refetches the open UL-12 page and drops the cached UL-13. It fails without the fix.

### WR-02: On update, the dependency 403 came after the label, phase and ТЗ 422s

**Files modified:** `api/src/services/ticket_service.py`, `api/src/mcp_server/tools/tickets.py`, `api/src/tests/test_ticket_dependencies.py`, `api/src/tests/test_mcp_dependencies.py`, `docs/ARCHITECTURE.md`, `CLAUDE.md`
**Commit:** 13c1a118
**Applied fix:**
- A new `ticket_service.ensure_dependency_patch_allowed` parses the list, compares it with the stored set and runs the rights check.
- `update_ticket` now follows `create_ticket`'s order:
  1. the assignment rule;
  2. the dependency right;
  3. the assignee lookup;
  4. the label, phase and ТЗ checks;
  5. `_check_dependencies`, whose loop check still comes last.
- MCP `update_ticket` calls the same helper before `_resolve_phase`.
- Tests: on REST, a member's changed list sent with an unknown phase, an over-long label or an unknown ТЗ code gets 403. On MCP, it gets 403 with an unknown or malformed `phase`. An unchanged list still gets the other field's own error.
- Residual (documented in the commit): Pydantic schema validation of the body still runs before the service on both REST and MCP.
**Status:** fixed: requires human verification (ordering logic)

### WR-03: A backfill re-run brought back links a lead removed

**Files modified:** `api/src/services/ticket_service.py`, `api/src/core/dependency_backfill.py`, `api/src/cli.py`, `api/src/tests/test_dependency_backfill.py`, `deploy/README.md`, `docs/ARCHITECTURE.md`, `CLAUDE.md`
**Commit:** a8190dba
**Applied fix:**
- No new table. `ticket_service.dependency_removals` reads every `DEPENDENCY_CHANGE` once.
- The planner skips a (ticket, dep) pair whose ticket ever listed the dep's key in `removed`, and reports it as the new skip reason `previously_removed`. This applies to the database preview and to `--apply`.
- The runbook's "always safe" sentence is replaced. It now says a re-run never brings a removed link back, and that such a link can only be re-added by hand.
- The CLI help and the report's How to apply say the same.
- Tests:
  - an apply, then a removal over REST, then a preview and a second apply: the removed link is reported as `previously_removed`, nothing is written and no event is logged;
  - a pure planner test for a removed pair next to a stored one.
**Status:** fixed: requires human verification (backfill behaviour)

### WR-04: `blocks_count` counted closed dependants

**Files modified:** `api/src/services/dependency_service.py`, `api/src/schemas/ticket.py`, `api/openapi.json`, `api/src/mcp_server/server.py`, `api/src/mcp_server/tools/roadmap.py`, `api/src/tests/test_ticket_dependency_reads.py`, `api/src/tests/test_mcp_dependencies.py`, `ui/src/entities/Ticket/model/types.ts`, `_docs/MCP-SETUP.md`, `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/adr/0027-ticket-dependency-links.md`, `CHANGELOG.md`
**Commit:** f84336a1
**Applied fix:**
- `blocks_count` now counts only open dependants (status not DONE or WONTFIX).
  - `row_summaries` joins the dependant ticket and filters on its status.
  - `phase_graph` counts only open dependants.
  - REST rows, the phase graph and MCP `get_phase` therefore agree.
- The card's Blocks list still names every dependant.
- `openapi.json` was re-exported because the schema docstring changed. Codegen produced no diff.
- New tests:
  - DONE and WONTFIX dependants are not counted on REST, on `/phases/{num}`, on `/graph` or on MCP `get_phase`;
  - the count drops to 0 once the last open dependant closes.
**Status:** fixed: requires human verification (definition change)

### IN-01: The tree's "(see above)" note could point down; the cut notice hard-coded the caps

**Files modified:** `ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.tsx`, `ui/src/entities/Ticket/ui/DependencyTree/DependencyTree.test.tsx`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`
**Commit:** 8456e64a
**Applied fix:**
- A repeat now reads "(shown elsewhere)". Its note says the ticket is shown in full elsewhere in this tree, with its own links.
- The cut notice uses the answer's `max_nodes` and `max_depth`.
- A new test checks the notice with non-default caps.

### IN-02: A pick made while a request runs was cleared and dropped

**Files modified:** `ui/src/features/EditTicketDependencies/DependencyPicker.tsx`, `ui/src/features/EditTicketDependencies/EditTicketDependencies.test.tsx`
**Commit:** 17f3fa8d
**Applied fix:**
- While the card is busy, the picker ignores a pick and keeps its search text and popup, so the same pick works once the request is done.
- New test: a second pick while the PUT is held keeps the text `57` and sends no second PUT. It fails without the fix.

### IN-03: The card's readiness fallback for an answer without `readiness` (necessity)

**Files modified:** `ui/src/features/EditTicketDependencies/EditTicketDependencies.tsx`
**Commit:** a08edece
**Applied fix:**
- The fallback is unreachable, so I removed it. Every `TicketResponse` carries `readiness`, which has a default factory on the server. The only writers of the `getTicket` cache are the GET answer and the PATCH answer, and both are full server answers.
- The card now passes `ticket.readiness` to the tag, which renders nothing without it.
- This also removes the second `blocks_count` definition (WR-04).
**Status:** fixed: requires human verification (a removal of code, per the necessity rule)

### IN-04: An abbreviation ended the needs clause early

**Files modified:** `api/src/core/dependency_lines.py`, `api/src/tests/test_dependency_lines.py`
**Commit:** b138eb46
**Applied fix:**
- A `.` that closes an abbreviation no longer ends the clause. This covers one lower-case Cyrillic letter, a chain such as `т. д.` or `т.е.`, and `см`, `ср`, `др`, `пр`, `стр`, `напр`, `рис`, `табл`, `гл` and `прим`.
- The needs clause now stops before the abbreviation. There is no stray one-letter `no_key_item`, and a dangling `и` is dropped.
- Keys from the abbreviation to the real sentence end become a new ambiguous `keys_after_abbreviation` suggestion, never a link, and stop the Разблокирует sentence from absorbing them.
- Tests cover four line shapes, plus an abbreviation after the needs sentence, which changes nothing.
- The live data has no such case, so the dry run's numbers are unchanged.
**Status:** fixed: requires human verification (parser logic)

## Backfill dry run, regenerated (CR-01)

Same live copy (169 tickets, 2026-11-12), same command, preview only:

- Links: **423 to add on 163 tickets**, unchanged.
- Skipped: 0 for every reason (`self_link`, `missing_target`, `already_linked`, the new `previously_removed`, `would_loop`, `too_many`).
- Ambiguous: 16 findings on 14 tickets, unchanged: 1 hedged_item, 9 keys_after_semicolon, 2 no_key_item, 1 no_needs_clause, 3 prose_item.
- Info: 2 explicit_none, 1 key_in_parentheses, 39 mentioned_elsewhere, 2 no_dependency_line.
- Разблокирует cross-check: 84 unblocks_not_mirrored, 176 need_not_claimed, 1 unblocks_missing_target, 2 unblocks_range.

No live parenthetical hedges a linked item. The report's preface names two items the lead may want to read before saying yes. Both are still linked:

- UL-62's `UL-189 / UL-192 (лента и композер)`: a slash joins two needs, as the locked rule already allowed.
- UL-75's `UL-78 (… до него группа может быть пустой)`: the note suggests UL-75 can start without UL-78.

## Verification

All gates ran in the main checkout on `feat/ticket-deps` after the last fix:

- api: `.venv/bin/python -m pytest -q`: 6088 passed, 3 deselected (the load tests), in 12 min 48 s.
- api: `uvx ruff@0.17.2 check .` passed; `uvx ruff@0.17.2 format --check .` reports 330 files already formatted.
- ui: `npx tsc -b` is clean and `npx eslint .` is clean. `npx vitest run`: 158 files, 3249 tests passed.
- Contract: `openapi.json` changed once (the WR-04 docstring) and is committed with it. A fresh export after the last fix matches the committed file, and `npm --prefix ui run codegen` leaves no diff.
- Nothing ran `--apply` outside the test suite. No production API was called, and no deploy, merge or push happened.

---

_Fixed: 2026-11-13_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
