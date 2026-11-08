---
phase: 05-team-docs-and-architecture-space
plan: 10
subsystem: ticket-doc-links
tags: [docs, tickets, doc-links, visibility, fastapi, react, antd, rtk-query, fsd]
status: complete

requires:
  - phase: 05-01
    provides: "docs_service.visible_clause(actor), DocPage / DocSection, doc_outline.PATH_RE (paths are [a-z0-9-] segments, 1-4)"
  - phase: 05-07
    provides: "team page create / archive over REST (used by the tests), lead-only visibility"
  - phase: 05-09
    provides: "archive / unarchive UI and the archived banner (a link to an archived page opens a page that says so)"
provides:
  - "docs_service.DOC_LINK_LIMIT = 20, extract_doc_links(texts), resolve_doc_links(db, *, actor, ticket) -> list[ResolvedDocLink] (frozen dataclass: path, anchor, page_title, section_heading, exists)"
  - "schemas.DocLink; TicketResponse.doc_links: list[DocLink] = [] (generated DocLink / TicketResponse.doc_links)"
  - "ticket_response(db, t, *, actor=None): with an actor it fills doc_links; GET and PATCH /tickets/{ref} pass current_user"
  - "UI: TicketDocLink type + Ticket.doc_links? (entities/Ticket), widgets/TicketDocLinks (TicketDocLinks card, local DocLinkRow), rendered on TicketPage between TicketSidebar and Activity"
  - "commentApi edit / delete invalidate {Ticket, ticketId}"
affects: [05-11, 05-12, 05-14, ticket-page, mcp-get-ticket]

estimate:
  tokens: 75000
  tasks: 2
actuals:
  tokens: 7750   # chars/4 over the added lines under api/ and ui/ incl. api/openapi.json and the generated client (RED evidence artifacts excluded)
  tasks: 2
  commits: 3
plan_head_before: 53697be58c17e38cc155283953a6b74e75b0097c
plan_head_after: 2b514987774c65178b9a44e2cd396c512170aac5

tech-stack:
  added: []
  patterns:
    - "Doc links are resolved on read, never stored: one compiled regex per PUBLIC_UI_URL (lru_cache), the comments query, then at most two queries (pages by path IN with visible_clause, sections by page_id IN and anchor IN)"
    - "Hidden == missing for doc links too: a lead-only page is simply not found for a member, so the row is exists:false with no title, identical to a missing page (D-19)"
    - "Single-ticket mappers take an optional actor; list mappers never resolve per-reader fields"

key-files:
  created:
    - api/src/tests/test_docs_links.py
    - ui/src/widgets/TicketDocLinks/TicketDocLinks.tsx
    - ui/src/widgets/TicketDocLinks/DocLinkRow.tsx
    - ui/src/widgets/TicketDocLinks/index.ts
    - ui/src/widgets/TicketDocLinks/TicketDocLinks.test.tsx
    - .planning/phases/05-team-docs-and-architecture-space/05-10-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-10-red-junit.xml
  modified:
    - api/src/services/docs_service.py
    - api/src/schemas/doc.py
    - api/src/schemas/__init__.py
    - api/src/schemas/ticket.py
    - api/src/api/v1/ticket_responses.py
    - api/src/api/v1/tickets.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/entities/Ticket/model/types.ts
    - ui/src/entities/Ticket/index.ts
    - ui/src/entities/Comment/api/commentApi.ts
    - ui/src/entities/Comment/api/commentApi.test.ts
    - ui/src/pages/TicketPage/TicketPage.tsx
    - ui/src/pages/TicketPage/TicketPage.test.tsx

key-decisions:
  - "Archived pages resolve as existing (plan / D-09: their URL works and the page shows its archived banner), contrary to the 05-02 handoff that said doc-link readers should filter archived_at; the plan is the contract"
  - "Sentence punctuation right after a link (`/docs/x#y.`) is trimmed from the anchor: the slugger drops punctuation, so a trailing . , ; : ! ? can never be part of a slug"
  - "A path followed by a word character or another segment matches nothing (`/docs/trackerX`, `/docs/a/b/c/d/e`, `/docs/Tracker/x`, `/docs/_new`), so a link is never silently truncated to a different page"
  - "A backtick is not a boundary: `` `/docs/x` `` in inline code is not a link and is not picked up"
  - "An empty fragment (`/docs/x#`) is a page link without an anchor"
  - "POST /tickets (create) and POST /tickets/{ref}/take keep doc_links empty, as the plan says (the UI refetches the ticket); only GET and PATCH resolve them"
  - "A missing row shows the path with its #anchor (only when there is one) and 'Missing section' when page_title is present, else 'Missing page'; the whole row is one router link wrapped in the UI-SPEC tooltip"

requirements-completed: []

duration: 12min
completed: 2026-11-08
---

# Phase 5 Plan 10: Ticket doc links and the Docs card Summary

**A ticket whose description or comments link to `/docs/<path>#<anchor>` (relative, or absolute on the configured `PUBLIC_UI_URL` only) now returns `doc_links` on `GET` and `PATCH /tickets/{ref}`. The links are deduplicated in first-appearance order (description first, then comments oldest first), capped at 20, percent-decoded and resolved in two queries through `visible_clause`. The ticket page shows them in a small Docs card before Activity as "{page} › {section}" router links. Stale links (missing section, missing page, or a lead-only page seen by a member) show a warning row that names the path and stays a link. Editing or deleting a comment now refetches the ticket, so the card never goes stale.**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-11-08T16:11:30Z
- **Completed:** 2026-11-08T16:23:00Z
- **Tasks:** 2
- **Files modified:** 21 (7 created incl. the RED artifacts, 14 modified)

## Accomplishments

- `docs_service.extract_doc_links` / `resolve_doc_links` and `DOC_LINK_LIMIT = 20`. The regex is a boundary (start, whitespace, `(`, `<`, `[`), an optional `re.escape(PUBLIC_UI_URL.rstrip('/'))`, `/docs/`, 1-4 `[a-z0-9-]+` segments not followed by another segment or a word character (a trailing `/` is fine), and an optional fragment up to whitespace, `)`, `>`, `]`, quotes or a backtick. It is compiled once per host (`lru_cache`), and the host never appears in the code.
- Resolution: the ticket's comments are read (`created_at, id`). If there are links, pages are read by `path IN` with `visible_clause(actor)`, then sections by `page_id IN` and `anchor IN`. `exists` is true when the page is found and either there is no anchor or the anchor is one of its sections. `page_title` is set only for found pages, `section_heading` only for found sections.
- `TicketResponse.doc_links` (default `[]`). List rows and the take / create responses keep it empty.
- `widgets/TicketDocLinks`: `Card size="small"` titled `ReadOutlined` + Docs, `Flex vertical gap={8}` of `DocLinkRow`, nothing for an empty list. Existing rows are one-line ellipsis links with `title`. Missing rows show `ExclamationCircleOutlined` (`colorWarning`, aria-hidden), the `/docs/…` path as secondary `Text code`, and a 12px secondary "Missing section" or "Missing page", inside the UI-SPEC tooltip.
- The comment edit and delete mutations invalidate `{ type: 'Ticket', id: ticketId }`, as add already did.

## Task Commits

1. **Task 1 (tracer): a ticket that links to a doc section shows it in a Docs card.** `0f7f6d1` (feat). Tracer gate: `<verify>` re-run end-to-end and passed (api suite 2206, ruff, codegen, the vitest paths, build, lint), then the plan expanded.
2. **Task 2 (TDD): stale, hidden, encoded and foreign links; comment edits refresh.** RED `662a6c7` (test), GREEN `2b51498` (feat).

## TDD Gate Compliance

- RED: `662a6c7`, evidence in `05-10-red-evidence.json` / `05-10-red-junit.xml` (`gsd-tools check tdd-red-evidence` → `RED_EVIDENCE_OK`). 5 of 13 targets failed on their planned assertions: 3 missing-row tests ("Unable to find … link … /Missing section/") and the edit/delete invalidation tests ("expected [...] to include '/tickets/9'"). The modules loaded, and 8 other tests in the same files passed.
- The backend Task 2 behaviours (encoded Cyrillic anchor on `PUBLIC_UI_URL`, missing section/page, lead vs member on a lead-only page, archived page, dedupe, order, limit 20, foreign host, boundaries, 5 segments, trailing slash) passed on their first run. Task 1's resolver already held the full rule set the plan's action specified. They are regression locks, not RED evidence (recorded in the evidence's `semanticAssessment`).
- GREEN: `2b51498`. REFACTOR: none needed.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2224 passed**, 3 deselected (baseline 2202, +22 in `test_docs_links.py`).
- `uvx ruff@0.17.2 check .` → All checks passed; `format --check .` → 197 files already formatted.
- Contract: `export_openapi` + `npm --prefix ui run codegen` → `git diff --exit-code` clean after the Task 1 commit and at the end.
- `npm --prefix ui test`: **1235 passed** (90 files; baseline 1223, +12). `npm --prefix ui run build` ✓, `npm --prefix ui run lint` clean.
- Acceptance greps: `async def resolve_doc_links` and `DOC_LINK_LIMIT = 20` found; `PUBLIC_UI_URL` found in docs_service; `ulbi.soadap.com` count in docs_service = 0; `doc_links` in `schemas/ticket.py` and `entities/Ticket/model/types.ts`; `TicketDocLinks` between `TicketSidebar` and `title="Activity"`; "Missing section" / "Missing page" in DocLinkRow; `type: 'Ticket'` inside add, edit and delete; `unquote` in docs_service.
- Unchanged: alembic head 0013 (no migration), MCP tools 25 (the `get_ticket` field is 05-12).

## Decisions Made

See `key-decisions` in the frontmatter. The two that refine the plan's regex are trimming trailing sentence punctuation from anchors and rejecting a path that runs on into a word character. Both keep a link from resolving to something other than what it says.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Trailing sentence punctuation would make every "see /docs/x#y." link a Missing section**
- **Found during:** Task 1
- **Issue:** The planned fragment character class stops only at whitespace, `)`, `>`, `]`, quotes and a backtick, so a link that ends a sentence captured `data-model.` as the anchor.
- **Fix:** Trailing `.,;:!?` are trimmed from the decoded anchor. The slugger drops punctuation, so a real slug never ends with them.
- **Files modified:** `api/src/services/docs_service.py`
- **Commit:** `0f7f6d1` (test `test_extraction_rules` locks it)

**2. [Rule 1 - Bug] A path running on into another character was matched as a shorter path**
- **Found during:** Task 1
- **Issue:** The plan's "not followed by another segment" alone would resolve `/docs/trackerX/…` or `/docs/tracker/Architecture` to a different page (`tracker`).
- **Fix:** The negative lookahead is `(?![\w/-])` after an optional trailing `/`, so a link either matches whole or not at all.
- **Files modified:** `api/src/services/docs_service.py`
- **Commit:** `0f7f6d1`

**3. [Rule 3 - Blocking] `DocLink` had to be exported from `schemas/__init__.py` and `TicketDocLink` from `entities/Ticket/index.ts`**
- These two barrel files were not in the plan's file list but are required by the project's import rules (package re-exports, FSD barrels). `TicketPage.test.tsx` and `commentApi.test.ts` also gained tests. The commentApi test uses a local `probeTicket` endpoint with the same `Ticket` tag, so the Comment entity test does not import another entity.

---

**Total deviations:** 3 auto-fixed (2 bugs, 1 blocking). **Impact:** links resolve exactly as written. No scope added.

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register. T-05-43: hidden pages are filtered by `visible_clause` in the page query, and the member/lead test passes. T-05-44: one bounded regex, at most 20 links, two queries, and the list routes skip resolution. T-05-45: only `settings.PUBLIC_UI_URL` is accepted as an absolute origin (tests for a foreign host and the default host). T-05-46: titles render as React text (markup-title test).

## Handoffs

- **05-12 (MCP `get_ticket`):** call `docs_service.resolve_doc_links(db, actor=actor, ticket=ticket)`. It returns `ResolvedDocLink` dataclasses (path, anchor, page_title, section_heading, exists). Page titles and headings are user text, so wrap them with `untrusted()`. A member's link to a lead-only page already comes back as `exists: False` with no title.
- **05-11 ("Linked from" on the doc page):** `docs_service.extract_doc_links(texts)` is the same parser. Use it to confirm the `LIKE` candidates, so `/docs/product/login` never matches `/docs/product/login-flow`. Filter on `(path)` and ignore the anchor. Its host comes from `settings.PUBLIC_UI_URL`.
- **05-14 (docs pass):** add `widgets/TicketDocLinks` (ticket Docs card) to the CLAUDE.md key-paths table and ARCHITECTURE.md, and note that `doc_links` is resolved only on `GET` / `PATCH /tickets/{ref}` (create, take and list rows carry `[]`).
- **Visual check:** verified by tests only. Neither a 200-character title nor a 120-character heading has been looked at in the Docs card at 320 px, and neither has the missing row with a long path (UI-SPEC long-text backstop). A copied percent-encoded Cyrillic link has not been checked by hand in a real ticket.

## Next Phase Readiness

Ready for 05-11. No blockers.

## Self-Check: PASSED
