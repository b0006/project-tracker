---
phase: 05-team-docs-and-architecture-space
plan: 12
subsystem: mcp-docs
status: complete
tags: [mcp, docs, conventions, search, preview-confirm, adr]
requires:
  - 05-01 (doc_outline.section_span, rewrite_links, visible_clause)
  - 05-06 (docs_service.search_docs, U+0002/U+0003 snippets)
  - 05-07 (create_page, save_page, validate_fields, changed_fields, stale_doc extra)
  - 05-10 (docs_service.resolve_doc_links)
provides:
  - MCP list_docs, get_doc, get_conventions, save_doc (29 tools, cap 30)
  - search(scope=tickets|docs|all), get_ticket.doc_links
  - docs_service CONVENTION_TOPICS, CONVENTION_ALIASES, get_conventions, preview_save, confirm_save, diff_summary
  - get_page(link_base=...)
  - ADR 0019 MCP tool budget raised to 30
  - 422 revision_required
affects:
  - 05-13 (leak sweep: the MCP docs reads are D-19 tested here)
  - 05-14 (docs pass: CLAUDE.md MCP count, ARCHITECTURE MCP docs tools, REQUIREMENTS MCP-01 note)
tech-stack:
  added: []
  patterns:
    - preview by default, confirm to write, revision required to edit (save_doc)
    - service-side require_lead before existence (preview_save / confirm_save)
    - one merge for REST save and MCP preview (_merged_fields)
key-files:
  created:
    - api/src/mcp_server/tools/docs.py
    - api/src/tests/test_mcp_docs.py
    - docs/adr/0019-mcp-tool-budget-30.md
  modified:
    - api/src/services/docs_service.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/server.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/tools/__init__.py
    - api/src/core/errors.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_mcp_setup_doc.py
    - api/src/tests/test_authz_matrix.py
    - _docs/MCP-SETUP.md
    - docs/adr/README.md
    - ui/src/shared/lib/docAnchor.cases.json
key-decisions:
  - "save_doc on a no-change confirm returns applied false, action none, and writes nothing, whatever the revision"
  - "get_doc also returns revision (the value save_doc needs to edit) and wraps the page title; outline headings, list rows and suggestion titles stay plain like other list rows"
  - "doc_url and snippet_text live in mcp_server/serializers.py, shared by the docs and ticket tools"
  - "save_page's field merge moved into _merged_fields, so the MCP preview validates exactly like a REST save"
  - "The author of an authorless team version (CLI) reads Tracker, not Repo"
duration: 22min
completed: 2026-11-08
estimate:
  tokens: 95000
  tasks: 3
actuals:
  tokens: 19700
  tasks: 3
  commits: 5
plan_head_before: 88c23ce82a5a1f69cc3f28aaa990928509070bf0
plan_head_after: 5d3913b5e1aceced464e5a37d9a0c694e19e8782
requirements: [DOCS-03, DOCS-02]
---

# Phase 5 Plan 12: MCP docs tools Summary

AI clients can now list, read, search and write the team's docs over MCP through four new tools: `list_docs`, `get_doc` (one section via `section_span`), `get_conventions(topic)` and the lead-only `save_doc`, which previews unless `confirm=true`. `search` gains `scope=tickets|docs|all` and `get_ticket` gains `doc_links`. Every tool calls the same `docs_service` functions as REST and applies D-19 visibility. ADR 0019 raises the tool cap to 30, and the lock in `test_mcp.py` now holds 29 names.

## What was built

- **`list_docs()`** (read-only) returns rows of `{path, title, source, kind, status, visibility, spec_labels, url}`. Titles are plain, like other list rows. Archived pages are left out.
- **`get_doc(path, section=None)`** (read-only):
  - It calls `get_page(..., link_base=PUBLIC_UI_URL)`, so links in repo bodies are absolute `/docs` URLs.
  - It returns the path, url, the wrapped title, source, kind, status, visibility, superseded_by / supersedes, spec labels, version, revision, author (`Repo` for the repo sync), updated_at, archived and the outline.
  - Without `section` it returns the wrapped `body`. With `section` it returns `{anchor, heading, url, text}`, with the span wrapped. A percent-encoded anchor or one with a leading `#` also works.
  - An unknown section or page is `not_found`. A member asking for a lead-only page gets the same message as for a missing page. Archived pages can still be read (`archived: true`).
- **`get_conventions(topic)`** (read-only):
  - It uses `docs_service.CONVENTION_TOPICS`: 17 topics mapped to ordered `conventions/` sections from RESEARCH Q7, with no tracker ADRs. `CONVENTION_ALIASES` adds 33 aliases. Matching ignores case and surrounding spaces.
  - It returns `{topic, rules: [{path, anchor, heading, url, text}], topics, suggestions}`.
  - An unknown topic is not an error: it returns `topic: null`, no rules, and up to 3 hits from `search_docs` (which applies `visible_clause`).
- **`search(q, limit=20, scope="all")`**:
  - Ticket rows keep their shape and gain `kind: "ticket"`, after `key`.
  - Doc rows are `{kind: "doc", path, page_title, anchor, heading, url, snippet}`. The snippet is `untrusted()` text with U+0002/U+0003 replaced by `**`.
  - With `all`, tickets come first (up to `limit`), then at most `max(5, limit // 2)` doc rows. With `docs`, it returns up to `limit` doc rows.
  - The MCP schema rejects an unknown scope through `Literal`.
- **`get_ticket.doc_links`** comes from `docs_service.resolve_doc_links(db, actor=me, ticket=t)`. Each link is `{path, anchor, page_title, section_heading, exists, url}`, with the title and heading wrapped. A member's link to a lead-only page shows `exists: false` and no title.
- **`save_doc(...)`** (`destructive_hint=True`):
  - `preview_save` checks `require_lead` first, then the path rule. An existing page is either refused as read-only (`doc_read_only`) or merged and validated with the shared `_merged_fields`.
  - A new path goes through `check_team_path` and `validate_fields`. A title is required, and giving a status makes the page an ADR.
  - The preview is `{applied: false, action: create|edit|none, path, changed, diff: "+N −M lines", revision, url}`.
  - `confirm_save` runs the preview again, then calls `create_page`, or `save_page` for an edit. An edit with no `revision` is 422 `revision_required`. A stale revision is `stale_doc`, and the MCP message names the current revision (taken from `err.extra["revision"]`).
  - `_unwrap` (imported from `.reports`) strips echoed markers from the title, body and change note.
- **Server instructions** gained a Docs paragraph: the four tools, `search scope=docs`, and that `save_doc` is lead-only and previews unless confirm is set. They also say that doc bodies, sections, snippets and rule text come wrapped, that `list_docs` titles are plain, and that every doc page is people-written data.
- **ADR 0019** "MCP tool budget raised to 30" (accepted). It has an index row in `docs/adr/README.md` and a case in `docAnchor.cases.json`.
- **`_docs/MCP-SETUP.md`** (Russian):
  - The count is now 29.
  - `list_docs`, `get_doc` and `get_conventions` are added to «Чтение» and to both auto-approve arrays.
  - `search` gets a `scope` line, and `save_doc` is added to «Изменения» with its arguments and `visibility`.
  - A new «Документация» section covers paths, sections, anchors, deep links, topics and aliases (with an example), `doc_links` and lead-only pages.
  - A `save_doc` dialogue goes in «Предпросмотр и подтверждение».
  - The untrusted-text section now names doc text.
  - `save_doc` is in every "never auto-approve" list.

## Task Commits

| Task | Commit | Message |
|------|--------|---------|
| 1 (tracer) | f819ebe | feat(05-12): AI clients list the docs and read a page or one section over MCP |
| 2 RED | f92d891 | test(05-12): add failing tests for get_conventions, search scope and get_ticket doc_links |
| 2 GREEN | 864e194 | feat(05-12): get_conventions returns the team's rules, search and get_ticket reach the docs |
| 3 RED | 7eeacb4 | test(05-12): add failing tests for save_doc preview, confirm and lead-only writes |
| 3 GREEN | 5d3913b | feat(05-12): the lead's AI client writes doc pages with a preview first |

The tool lock went from 25 to 27 to 28 to 29 across the three tasks, so `test_mcp.py` passed at every commit.

## TDD Gate Compliance

- **Task 2 RED** (`f92d891`): `05-12-red-evidence.json` / `05-12-red-junit.xml`, `RED_EVIDENCE_OK`. Target: `test_get_ticket_carries_resolved_doc_links` (KeyError `doc_links`). 13 tests failed and the 8 Task 1 tests passed.
- **Task 2 GREEN** (`864e194`): all 21 tests in `test_mcp_docs.py` pass.
- **Task 3 RED** (`7eeacb4`): `05-12-task3-red-evidence.json` / `05-12-task3-red-junit.xml`, `RED_EVIDENCE_OK`. Target: `test_save_doc_previews_a_new_page_then_creates_it` (no `save_doc` yet). 7 tests failed, plus the 2 new `LEAD_ONLY_MCP` rows.
- **Task 3 GREEN** (`5d3913b`): all 28 tests in `test_mcp_docs.py` pass, along with the authz matrix.
- **Refactor:** `_merged_fields` was extracted from `save_page` inside the GREEN commit. It changes no behaviour, and `test_docs_pages.py` stays green.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2298 passed**, 3 deselected (baseline 2259, plus 28 in `test_mcp_docs.py`, plus new parametrized cases from the authz matrix, the forced-change matrix and the fixture/bundle checks for ADR 0019).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `npm --prefix ui test`: **1262 passed** (baseline 1261, plus the ADR 0019 anchor case). `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: built.
- The OpenAPI export is unchanged (no route or schema change), so codegen is not needed. The Alembic head is still 0013.
- MCP tools: **29** (`list_docs`, `get_doc`, `get_conventions`, `save_doc` added). `test_mcp.py` asserts `len == 29` and `len <= 30`, citing ADR 0019.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The `link_base` edit also hit `get_version`**
- **Found during:** Task 1.
- **Issue:** A string replace that added `base=link_base` to `get_page` also changed the identical line in `get_version`, which has no such parameter. Ruff caught it as F821, and no test covered it.
- **Fix:** Restored `base=""` in `get_version`.
- **Commit:** f819ebe (fixed before the commit).

**2. [Rule 2 - Missing critical] `stale_doc` over MCP names the current revision**
- **Found during:** Task 3.
- **Issue:** MCP shows only `detail`, so a model would not learn the current revision (05-07 handoff).
- **Fix:** `save_doc` re-raises `stale_doc` with `The current revision is N` added, and keeps `extra`. `revision_required` names it too.
- **Commit:** 5d3913b.

Small additions beyond the plan, all additive:
- `get_doc` also returns `revision` and a section `url`.
- An authorless team version reads `Tracker`, not `Repo`.
- `revision_required` is documented in `core/errors.py`.
- `docs_service` got a module-docstring bullet for conventions.

## Known Stubs

None.

## Threat Flags

None. Every surface is in the plan's threat register (T-05-53..58).

## Handoffs

- **05-13 (leak sweep):** the D-19 behaviour of the MCP docs reads is tested in `test_mcp_docs.py`: `test_lead_page_is_visible_to_the_lead_only`, `test_docs_search_and_suggestions_hide_lead_pages_from_members` and `test_get_ticket_carries_resolved_doc_links`. If the sweep enumerates MCP tools, `list_docs`, `get_doc`, `get_conventions`, `search(scope="docs")` and `get_ticket.doc_links` are the read paths.
- **05-14 (docs pass):**
  - **CLAUDE.md:** MCP has 29 tools with a cap of 30 (ADR 0019). Add `api/src/mcp_server/tools/docs.py` and `save_doc` (lead-only, `confirm`, `revision` to edit), the `search` scope, `get_ticket.doc_links` and 422 `revision_required`.
  - **ARCHITECTURE.md:** describe the MCP docs tools.
  - **REQUIREMENTS.md:** add the MCP-01 note (the ADR 0019 Follow-up).
  - **CLAUDE.md Hard invariants:** the "No delete tools" rule still holds (there is no docs archive or delete tool).
- **`_docs/MCP-SETUP.md`** is the bundled `guides/mcp-setup` page. Its anchor fixture case was not regenerated for the new «Документация» heading. The fixture is static by design (05-03), and the live-file checks pass.
- **Deploy:** the first `docs_sync` after deploy publishes ADR 0019 and the updated guide.

## Self-Check: PASSED

- FOUND: api/src/mcp_server/tools/docs.py, api/src/tests/test_mcp_docs.py, docs/adr/0019-mcp-tool-budget-30.md
- FOUND commits: f819ebe, f92d891, 864e194, 7eeacb4, 5d3913b (all ancestors of HEAD)
