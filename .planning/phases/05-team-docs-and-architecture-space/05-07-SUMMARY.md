---
phase: 05-team-docs-and-architecture-space
plan: 07
subsystem: docs-team-writes
tags: [docs, versioning, optimistic-concurrency, authz, adr, spec-labels, fastapi, sqlite]
status: complete

requires:
  - phase: 05-01
    provides: "DocPage / DocPageVersion (append-only triggers), _rebuild_sections, check_path, visible_clause, get_page, REPO_ROOTS"
  - phase: 05-02
    provides: "repo sync (source='repo', author_id NULL, source_ref); archived repo pages"
  - phase: 05-06
    provides: "search_docs filters archived_at IS NULL + visible_clause (archive hides from search with no extra work)"
provides:
  - "docs_service.create_page(db, *, actor, path, title, body_md, status=None, superseded_by=None, spec_labels=None, visibility='team', change_note=None) -> DocPage"
  - "docs_service.save_page(db, *, actor, page_id, revision, title=None, body_md=None, status=None, superseded_by=None, spec_labels=None, visibility=None, change_note=None) -> SaveResult(page, changed); None keeps, '' clears status/superseded_by"
  - "docs_service.list_versions -> (page, [VersionRow(version, author)]) newest first; get_version -> VersionView(page, version, body_md, sections, author, superseded_by)"
  - "docs_service.archive_page / unarchive_page (idempotent; revision bump only on a state change)"
  - "docs_service.validate_fields(db, *, kind, page_path, title, body_md, status, superseded_by, spec_labels, visibility, change_note) -> ValidatedFields; changed_fields(current_version, fields) -> list[str]"
  - "docs_service.check_team_path(path): D-03 rule + repo roots reserved (invalid_doc_path)"
  - "Constants: DOC_BODY_MAX=200_000, ADR_STATUSES, SPEC_LABEL_RE, MAX_SPEC_LABELS=10, VISIBILITIES, CHANGE_NOTE_MAX=200, VERSIONED_FIELDS, READ_ONLY_DETAIL, STALE_DETAIL"
  - "REST: POST /docs/pages (create_doc_page, 201), PUT /docs/pages/{page_id:int} (save_doc_page), GET …/versions (list_doc_versions), GET …/versions/{version:int} (get_doc_version), POST …/archive (archive_doc_page), POST …/unarchive (unarchive_doc_page)"
  - "Schemas: DocCreateRequest, DocSaveRequest, DocSaveResponse, DocVersionRow, DocVersionListResponse, DocVersionResponse"
  - "Generated hooks: useCreateDocPageMutation, useSaveDocPageMutation, useListDocVersionsQuery, useGetDocVersionQuery, useArchiveDocPageMutation, useUnarchiveDocPageMutation"
affects: [05-08, 05-09, 05-10, 05-11, 05-12, 05-14, docs-editor, docs-history, mcp-save-doc]

actuals:
  tokens: 18600   # chars/4 over the added lines of api/ and ui/ incl. api/openapi.json and the generated client (RED evidence artifacts excluded)
  tasks: 3
  commits: 5
plan_head_before: 92eeb31ec5729a1aff384e613797ff710c208196
plan_head_after: 1cedeabcb2a3283756654ee600f6f49f1df64bf2

tech-stack:
  added: []
  patterns:
    - "Write order (RESEARCH Pattern 1): require_lead → load with visible_clause (404) → doc_read_only → stale_doc → validate_fields → changed_fields (no-change = no write)"
    - "Save semantics: None keeps a field, '' clears status / superseded_by; superseded_by is dropped whenever the resulting status is not superseded"
    - "Responses are built before commit (page_to_response over get_page), then the handler commits"
    - "stale_doc carries the current revision as an ADR 0015 extra field"

key-files:
  created:
    - api/src/tests/test_docs_pages.py
    - .planning/phases/05-team-docs-and-architecture-space/05-07-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-07-red-junit.xml
    - .planning/phases/05-team-docs-and-architecture-space/05-07-task3-red-evidence.json
    - .planning/phases/05-team-docs-and-architecture-space/05-07-task3-red-junit.xml
  modified:
    - api/src/services/docs_service.py
    - api/src/api/v1/docs.py
    - api/src/schemas/doc.py
    - api/src/schemas/__init__.py
    - api/src/core/errors.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Kind is fixed at creation: a status makes an ADR; on save None keeps a field and '' clears status/superseded_by (so an ADR losing its status, or a page gaining one, is 422 invalid_doc_status)"
  - "superseded_by must be the path of another existing ADR page, repo or team (archived ones included); it is silently dropped when the resulting status is not superseded"
  - "Spec labels are deduplicated in order before the 10-label cap is counted"
  - "Archive/unarchive take no revision, are idempotent, bump revision/updated_at/updated_by only on a real state change, and write no version"
  - "A missing version is 404 not_found 'Version not found.'; a hidden or missing page stays 'Page not found.' on every path (by path, versions list, version read)"
  - "The CLI SYSTEM actor passes require_lead and writes with author_id NULL; the github system user is a member, so require_lead refuses it"

requirements-completed: [DOCS-02, DOCS-04]

duration: 16min
completed: 2026-11-08
---

# Phase 5 Plan 07: Team-page writes, versions, stale_doc, ADR status and archive Summary

**Leads can now create, save, archive and unarchive team pages over REST. Each content change adds a version with the author and change note. A save with an old `revision` is refused with 409 `stale_doc`, and the body carries the current revision. Anyone can list and read versions. Restore is just a save of an old version's fields. The ADR status, spec label, size and visibility rules are in `docs_service.validate_fields`, so MCP `save_doc` gets them too.**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-08T15:19:17Z
- **Completed:** 2026-11-08T15:35Z
- **Tasks:** 3 (one tracer, two TDD)
- **Files modified:** 9 in api/ and ui/ (1 new test file), plus 4 RED evidence artifacts

## Accomplishments

- `POST /api/v1/docs/pages` creates a team page with version 1 authored by the lead, its sections and a 201 `DocPageResponse`.
  - A member gets 403. A taken path is 409 `doc_path_taken`.
  - `conventions/`, `tracker/` and `guides/` are 422 `invalid_doc_path`.
  - D-20: `project/tz` with «3 поток. ТЗ – Аналог Slack» and a Russian body, and `lead/teamlead-memo` (visibility lead), are stored exactly as written.
- `PUT /api/v1/docs/pages/{id}` adds a version and bumps the revision.
  - A stale revision is 409 `stale_doc` with `revision` in the body.
  - A save that changes nothing returns `changed: false` and writes nothing.
  - Visibility is a versioned field. After team → lead, a member's GET by path, versions list and version read return the same 404 body as a missing page.
- `GET …/versions` lists versions newest first. `GET …/versions/{n}` returns that version's own body and sections; repo bodies get links rewritten on read.
- `POST …/archive` and `…/unarchive` take the page out of the tree and search and bring it back. The URL still answers, with `archived: true`. Repo pages answer 409 `doc_read_only` to save, archive and unarchive. There is no delete route.
- The authz matrix has the create route in `LEAD_ONLY_REST` and save, archive and unarchive in `LEAD_ONLY_REST_BY_ID`. A member gets 403, a lead gets 404 `not_found` on a missing id.

## Task Commits

1. **Task 1 (tracer): lead creates a page, everyone reads v1:** `e9442fa` (feat)
2. **Task 2: saves, stale_doc, versions, restore:** RED `aa363fe` (test), GREEN `f65d7e8` (feat)
3. **Task 3: ADR status, spec labels, limits, archive, matrix:** RED `f2bb6bf` (test), GREEN `1cedeab` (feat)

## TDD Gate Compliance

- **Task 2 RED** `aa363fe`: 12 tests in `test_docs_pages.py`, 7 failing. All 7 are the planned save, version and visibility behaviours. The target `test_a_save_appends_version_2_by_the_lead` failed with `assert 404 == 200` because the PUT route did not exist yet. `check tdd-red-evidence` returned `RED_EVIDENCE_OK` (`05-07-red-evidence.json` / `05-07-red-junit.xml`). The 5 tests that passed are Task 1's.
- **Task 2 GREEN** `f65d7e8`: all pass, and so does the full suite.
- **Task 3 RED** `f2bb6bf`: 9 failing across `test_docs_pages.py` and `test_authz_matrix.py`. The target `test_spec_labels` failed with `['spec:login', 'spec:login'] == ['spec:login']`. Two status cases reached the DB CHECK constraints instead of a 422, which is what this task fixes. `RED_EVIDENCE_OK` (`05-07-task3-red-evidence.json`). The new create and save matrix rows already passed in RED, because Tasks 1 and 2 already call `require_lead` first.
- **Task 3 GREEN** `1cedeab`: all pass.
- **REFACTOR:** nothing separate. `_author()` was pulled out in GREEN 2 so the page and version mappers share one author mapper.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2202 passed**, 3 deselected (baseline 2164, +38: 21 in `test_docs_pages.py`, 7 authz-matrix cases, and route-enumerating cases in `test_forced_change.py`).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `npm --prefix ui test`: **1119 passed** (unchanged; only the generated client changed). `npm --prefix ui run lint`: clean. `npm --prefix ui run build`: OK.
- Contract: `api/openapi.json` was exported and the client regenerated after each task. `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated` was clean after each commit.
- Acceptance greps: `@router.delete` count is 0. `visible_clause(actor)` appears 9 times. `extra={"revision"` and every error code are present. The 4 matrix rows contain `/api/v1/docs/pages`. The three constants are present.
- Alembic head is still 0013 (no migration). There are still 25 MCP tools.

## Decisions Made

See `key-decisions` in the frontmatter. The one with the most effect downstream: **on save, `None` keeps a field and `""` clears `status`/`superseded_by`.** The 05-08 editor can send its whole form, and MCP `save_doc` (05-12) can send only the fields it changes.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Error-code contract docstring**
- **Found during:** Task 3
- **Issue:** `core/errors.py` lists every code as a contract, but the new docs codes were not in that list.
- **Fix:** Added `doc_path_taken`, `doc_read_only`, `stale_doc` (+ `revision`), `invalid_doc_title`, `doc_too_long`, `invalid_doc_status`, `invalid_spec_labels`, `invalid_doc_visibility` and `invalid_change_note` to the list. The `invalid_doc_path` entry also notes the reserved repo roots. Docstring only.
- **Files modified:** api/src/core/errors.py
- **Commit:** 1cedeab

**2. [Acceptance grep] `grep -n -A3 "async def create_page" … | grep "require_lead(actor)"` returns nothing**
- ruff wraps the keyword-only signature over 12 lines, so the first body statement is more than 3 lines below `async def`. What the check is after still holds. An AST check shows `require_lead(actor)` is the first statement after the docstring in `create_page` (l. 572), `save_page` (l. 692) and `_set_archived` (l. 734, used by archive and unarchive).

**3. [Lint] RUF001 on the D-20 Cyrillic fixture**
- The mixed Cyrillic/Latin title and the en dash are intentional. They are silenced with `# noqa: RUF001` on those two test lines, the same way `core/ticket_keys.py` does it.

**Total deviations:** 1 auto-fixed, 2 notes. No scope change.

## Known Stubs

None.

## Threat Flags

None. Every new surface (the 6 routes) is covered by T-05-28..T-05-34 in the plan's threat model, and each mitigation has a test.

## Handoffs

- **05-08 (editor):**
  - Create with `useCreateDocPageMutation` (send `status` only for an ADR). Save with `useSaveDocPageMutation({page_id, docSaveRequest: {..., revision}})`.
  - On 409 `stale_doc`, `error.data.revision` holds the current revision.
  - After a save, invalidate `{type: 'Doc', id: path}` and `'DocTree'`. Search results are tag-less.
  - `changed: false` means nothing was written, so show a toast like "No changes to save".
  - Codes that need one copy line each (not in the UI-SPEC map): `invalid_doc_title`, `invalid_doc_visibility`, `invalid_change_note`, `doc_too_long`.
  - `isReservedDocPath` / `isValidDocPath` mirror `check_team_path`.
- **05-09 (History):**
  - `useListDocVersionsQuery({pageId})` and `useGetDocVersionQuery({pageId, version})`. Rows carry `author` (null = Repo), `change_note`, `status`, `visibility` and `source_ref`.
  - Restore: save the version's `title`, `body_md`, `status` (as stored in that version), `superseded_by` (the `superseded_by.path` of the version response), `spec_labels` and `visibility`, with the note "Restored version N" and the page's current `revision`.
  - The version response's `sections` feed the outline while `?version=n` is shown.
- **05-10 (archive UI):** use `useArchiveDocPageMutation({pageId})` / `useUnarchiveDocPageMutation({pageId})`. Both return the `DocPageResponse` (with `archived`, `archived_at` and the new `revision`). Both are idempotent. Invalidate the page and the tree.
- **05-12 (MCP `save_doc`):**
  - Build the preview from `changed_fields(await docs_service._current_version(db, page), await validate_fields(...))`, then write with `create_page` / `save_page`. Expose `_current_version` publicly if needed.
  - Every rule and code is in the service. `stale_doc`'s `detail` does not name the revision, so the MCP message should add it from `err.extra["revision"]`.
- **05-14 (docs pass):** add the new codes and the six routes to CLAUDE.md / ARCHITECTURE.md. `core/errors.py` already lists the codes.
- **D-20 seeding (orchestrator):** `project/` and `lead/` are open roots, and Cyrillic titles and bodies are stored exactly as written. The body cap is 200,000 characters (422 `doc_too_long`). Check the `project/stream-3-kickoff` transcript length before posting it.

## User Setup Required

None.

## Self-Check: PASSED

- FOUND: api/src/tests/test_docs_pages.py, 05-07-red-evidence.json, 05-07-red-junit.xml, 05-07-task3-red-evidence.json, 05-07-task3-red-junit.xml
- FOUND commits: e9442fa, aa363fe, f65d7e8, f2bb6bf, 1cedeab
