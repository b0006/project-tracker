---
phase: 02-weekly-cycles-and-ticket-keys
plan: 01
subsystem: api
status: complete
tags: [ticket-keys, mcp, prompt-injection, search, fastapi, pydantic]

requires:
  - phase: 01-secure-team-onboarding
    provides: AppError codes, mcp_adapter, _actor gate, shared search_service, forced-change matrix
provides:
  - "core/ticket_keys.py: TICKET_KEY_PREFIX, format_ticket_key, parse_ticket_ref, branch_name"
  - "UnprocessableError (422) with code invalid_ticket_key"
  - "ticket_service.get_ticket_by_ref (404 not_found with a code)"
  - "api/v1/ticket_responses.ticket_to_response: the one REST ticket mapper (key, branch_name)"
  - "/tickets/{ticket_ref}… and /tickets/{ticket_ref}/comments accept UL-42 / ul-42 / 42 / #42"
  - "EventResponse.ticket_key (computed), SearchHit.ticket_key + exact, exact-ref search hit first"
  - "MCP ticket tools take ticket: str | int; key-first shapes; UL-42 urls; branch_name in full view"
  - "serializers.untrusted() / history_payload(); server instructions for keys, preview/confirm, untrusted data"
  - "_docs/MCP-SETUP.md rewrite under test_mcp_setup_doc.py"
affects: [02-02, 02-03, 02-04, 02-05, 02-06, phase-4-github]

actuals:
  tokens: 26300
  tasks: 3
  commits: 3
plan_head_before: b3930f0bc9040b34b27ed5ff7124d05a3482a460
plan_head_after: 8277466976affe54efa169f421cc6880b7752f37

tech-stack:
  added: []
  patterns:
    - "Derived key projection: UL-{id} is computed on output and parsed on input, never stored"
    - "One REST mapper per resource (ticket_to_response) so derived fields land everywhere at once"
    - "MCP user text wrapped by untrusted(); brief rows stay plain"
    - "File-contract test keeps the Russian MCP guide in sync with the registered tools"

key-files:
  created:
    - api/src/core/ticket_keys.py
    - api/src/api/v1/ticket_responses.py
    - api/src/tests/test_ticket_keys.py
    - api/src/tests/test_mcp_untrusted.py
    - api/src/tests/test_mcp_setup_doc.py
  modified:
    - api/src/core/errors.py
    - api/src/services/ticket_service.py
    - api/src/services/search_service.py
    - api/src/schemas/ticket.py
    - api/src/schemas/event.py
    - api/src/schemas/search.py
    - api/src/api/v1/tickets.py
    - api/src/api/v1/comments.py
    - api/src/api/v1/dashboard.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/server.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/tests/test_mcp.py
    - api/openapi.json
    - _docs/MCP-SETUP.md
    - docs/ARCHITECTURE.md
    - CLAUDE.md
    - CHANGELOG.md

key-decisions:
  - "invalid_ticket_key is 422 through UnprocessableError (not the research's 400 BadRequestError), shared later with invalid_cycle_key"
  - "untrusted() always returns a wrapper; None and empty string give an empty wrapper, never null"
  - "The untrusted marker regex also neutralises tags with attributes (<untrusted-data foo=...>), not only case/spacing variants"
  - "search_ticket_ids truncates to limit after prepending the exact hit, so MCP search never returns more than limit ids"
  - "add_comment now checks the empty body after _actor(db), so _actor is the first statement of every tool"

patterns-established:
  - "Ticket-taking MCP tool: async with SessionLocal() as db: me = await _actor(db); t = await _get_ticket(db, ticket)"
  - "REST ticket route: ticket_ref: str = Path(max_length=32) → ticket_service.get_ticket_by_ref"

requirements-completed: [KEY-01, KEY-02, MCP-01, MCP-03]

coverage:
  - id: D1
    description: "parse_ticket_ref accepts UL-42/ul-42/42/#42/42 and rejects malformed, Unicode, oversized, zero and boolean refs with 422 invalid_ticket_key"
    requirement: KEY-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_ticket_keys.py#test_parse_accepts, test_parse_rejects"
        status: pass
  - id: D2
    description: "branch_name feat/UL-42-<slug> (fix/ for BUG), Russian transliteration, 40-char slug, shell-safe"
    requirement: KEY-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_ticket_keys.py#test_branch_*, test_branch_is_shell_safe"
        status: pass
  - id: D3
    description: "REST ticket, comment, event, watcher, attachment routes take UL-42 or 42; 404 not_found / 422 invalid_ticket_key; list, dashboard, events, notifications carry the key"
    requirement: KEY-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_ticket_keys.py#test_get_by_key_variants_return_same_body, test_malformed_ref_is_422, test_comments_by_key, test_events_and_notifications_carry_ticket_key"
        status: pass
  - id: D4
    description: "Search query UL-42 / 42 returns that ticket first with exact: true and no duplicate (REST and MCP)"
    requirement: KEY-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_ticket_keys.py#test_search_exact_key_hit_first; api/src/tests/test_mcp.py#test_search_tool_exact_key_first"
        status: pass
  - id: D5
    description: "MCP get_ticket/update_ticket/add_comment/ticket_history take ticket: str | int, key-first results with UL-42 urls, codes reported"
    requirement: MCP-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mcp.py#test_tools_accept_ticket_keys, test_bad_and_missing_keys_report_codes, test_brief_rows_are_key_first; api/src/tests/test_forced_change.py"
        status: pass
  - id: D6
    description: "User text in MCP results wrapped in untrusted-data markers that user text cannot forge; null actor shows Tracker; instructions name keys, confirm rule and marker"
    requirement: MCP-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp_untrusted.py"
        status: pass
  - id: D7
    description: "Russian MCP guide lists every tool; auto-approve arrays read-only; no action= args"
    requirement: MCP-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp_setup_doc.py"
        status: pass

duration: ~25min
completed: 2026-11-07
---

# Phase 2 Plan 01: Ticket Keys and MCP Conventions Summary

**Every ticket now has the derived key `UL-{id}`, and every REST route and MCP ticket tool accepts it. REST responses carry a server-computed, shell-safe branch name. Searching an exact key puts that ticket first. MCP results wrap user-written text in `<untrusted-data>` markers that the text cannot forge, and the Russian MCP guide is under a test that fails when a tool is undocumented or a write tool is auto-approved.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-07
- **Tasks:** 3 of 3
- **Files:** 23 changed (5 created), +1300 / -211
- **Backend suite:** 416 → 549 passing

## Accomplishments

- `api/src/core/ticket_keys.py` is a pure module: `TICKET_KEY_PREFIX = "UL"`, `format_ticket_key`, `parse_ticket_ref` and `branch_name`.
  - `parse_ticket_ref` matches ASCII `[0-9]{1,9}` only and rejects `bool` first.
  - `branch_name` transliterates Russian titles and cuts the slug on a word boundary at 40 characters.
- New `UnprocessableError` (422) carries `invalid_ticket_key`. `get_ticket_by_ref` raises a 404 with code `not_found`, so ticket 404s now have a `code`.
- `ticket_to_response` is now the only REST ticket mapper. The two copies of `_ticket_to_response` in `tickets.py` and `dashboard.py` are deleted.
- Every `/tickets/{ticket_ref}` route and both `/tickets/{ticket_ref}/comments` routes take `UL-42`, `ul-42`, `42` or `#42`, with `Path(max_length=32)`. Missing comments now 404 with code `not_found`.
- `EventResponse.ticket_key` is a computed field, so notifications carry it too. `SearchHit` gains `ticket_key` and `exact`.
- In `search_service`, the exact-ref hit goes first with a finite rank (best FTS rank minus 1). The same ticket's FTS ticket row is dropped; its comment rows stay. The MCP `search` tool gets the same ordering through `search_ticket_ids`.
- MCP:
  - `get_ticket`, `update_ticket`, `add_comment` and `ticket_history` take `ticket: str | int`.
  - Brief and full shapes list `key` first, and urls end `/tickets/UL-42`.
  - The full view has `branch_name`, and `whoami` has `ticket_key_format`.
- Untrusted text:
  - `untrusted()` wraps the full-view title, body and comment bodies.
  - `history_payload()` wraps comment excerpts, attachment filenames, CREATE titles and title/body_md edit text.
  - A null actor shows as `Tracker`.
  - The server instructions now cover keys, preview/confirm and the marker.
- `_docs/MCP-SETUP.md` is rewritten in Russian:
  - a tool reference giving each tool's arguments and an example;
  - new sections «Ключи задач», «Предпросмотр и подтверждение» and «Недоверенный текст»;
  - the autoApprove/alwaysAllow arrays stay read-only.
- `docs/ARCHITECTURE.md` gains rules 12 and 13 and two security-model bullets. `CLAUDE.md` updates the Tickets, MCP and Errors bullets. `CHANGELOG.md` opens a 0.8.0 section.

## Task Commits

1. **Task 1 (tracer): GET /tickets/UL-42 end to end.** `916bfd9` (feat). The tracer gate was re-run end to end and passed before expanding.
2. **Task 2: keys on comments, events, notifications, search and the MCP ticket tools.** `8512e54` (feat)
3. **Task 3: MCP untrusted-data wrapping, instructions, and the guide under test.** `8277466` (feat)

Tasks 2 and 3 were TDD: the new tests were written first and failed (12 failing for Task 2, an ImportError for Task 3) before the implementation.

## Decisions Made

- 422 `UnprocessableError` for `invalid_ticket_key`, as the plan flagged. The UI maps errors by `code`, so the status does not change any UI copy.
- `untrusted()` always returns a wrapper. `None` and `""` both give `<untrusted-data></untrusted-data>`.
- The marker regex is `<\s*/?\s*untrusted-data\b[^>]*>` (case-insensitive). Besides the case and spacing variants the plan named, it also neutralises a forged tag with attributes.
- `search_ticket_ids` truncates to `limit` after the exact id is prepended.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] OpenAPI export also run in Task 1**
- **Found during:** Task 1
- **Issue:** Task 1 changes routes and `TicketResponse`, but the plan only exports the contract in Task 2. A Task 1 commit without the export would fail the CI `contract` job on that commit.
- **Fix:** I exported `api/openapi.json` and ran codegen in Task 1 and committed the export. `trackerApi.ts` was unchanged.
- **Commit:** 916bfd9

**2. [Rule 2 - Critical] `_actor(db)` first in `add_comment`**
- **Found during:** Task 2
- **Issue:** `add_comment` checked for an empty body before `_actor(db)`. That breaks the D-24 rule that `_actor` is the first statement of every tool.
- **Fix:** I moved the empty-body check inside the session, after `_actor(db)`. The existing "empty" test still passes.
- **Commit:** 8512e54

**3. [Rule 3 - Blocking] RUF001 on the Cyrillic transliteration table**
- **Found during:** Task 1
- **Issue:** ruff flags the deliberately Cyrillic keys of `_TRANSLIT` as ambiguous characters.
- **Fix:** Per-line `# noqa: RUF001` on the eight flagged letters, with a comment explaining why. No rule config was changed.
- **Commit:** 916bfd9

**4. [Note] `api/src/api/v1/search.py` was not modified**
- The plan lists it, but `SearchHit(**r)` picks up the new `ticket_key` and `exact` keys from the service rows, and the handler already truncates after the exact hit is prepended. No change was needed.

---

**Total deviations:** 3 auto-fixed (2 blocking, 1 critical) plus 1 note. No scope creep.

## Issues Encountered

None. The comment event kind is `COMMENT_ADD`, not `COMMENT`. I corrected the new test's expectation; the code was unchanged.

## Threat Flags

None. The threat surface stays within the plan's `<threat_model>`.
- T-02-01: parser cap and `Path(max_length=32)`, tested.
- T-02-02: `untrusted()` plus the instructions, tested with an injection string.
- T-02-03: the guide test.
- T-02-04: a property test on `branch_name`.
- T-02-06: the forced-change matrix is still green with the new `ticket` arguments.
- T-02-SC: no package added; `uv lock --check` is clean.

## Known Stubs

None.

## User Setup Required

None. No deploy was done in this plan.

## Next Phase Readiness

- Plan 02-02 (UI keys and the copy-branch button) can read `key` and `branch_name` from `TicketResponse` and `ticket_key` from events and search hits.
- Plans 02-03 and 02-04 extend `ticket_to_response` with cycle fields, reuse `UnprocessableError` for `invalid_cycle_key`, follow the `ticket: str | int` / `_actor`-first tool skeleton, and must add their new tools to `_docs/MCP-SETUP.md`, or `test_mcp_setup_doc.py` fails.
- The MCP tool-count test still pins 12 tools; it changes when 02-03 adds the cycle tools.

## Self-Check: PASSED

- All 5 created files exist: `ticket_keys.py`, `ticket_responses.py`, `test_ticket_keys.py`, `test_mcp_untrusted.py`, `test_mcp_setup_doc.py`.
- Commits `916bfd9`, `8512e54` and `8277466` are ancestors of HEAD.
- Gates:
  - backend suite: 549 passed;
  - ruff check and format: clean;
  - `uv lock --check`: clean;
  - UI build: clean;
  - contract re-export and codegen: no drift.
