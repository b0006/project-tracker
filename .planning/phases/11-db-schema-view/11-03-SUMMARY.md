---
phase: 11-db-schema-view
plan: 03
subsystem: api/docs storage (migration, models, docs_service, MCP docs tools)
status: complete
tags: [docs, migration, alembic, sqlite, read-only, mcp, visibility]
requires:
  - "0022_ticket_links (the migration head this plan builds on)"
provides:
  - "migration 0023_db_schema: doc_pages rebuilt with source IN ('repo', 'team', 'generated') and VARCHAR(16); the one-row db_schema_state table; a data-preserving downgrade"
  - "models.DbSchemaState (one row, id = 1, counters, last check, codes only)"
  - "docs_service.write_generated_page (created | updated | unchanged), GENERATED_SOURCE, GENERATED_READ_ONLY_DETAIL, GENERATED_BODY_MAX"
  - "doc_outline.GENERATED_ROOT and RESERVED_ROOTS"
  - "MCP author label Generator"
affects: [11-04 (the refresh job writes through write_generated_page and keeps its state in db_schema_state), 11-05 (UI mirrors RESERVED_ROOTS in docAnchor.ts, shows the Generated source), 11-07 (ADR 0029, ARCHITECTURE, CLAUDE.md)]
tech-stack:
  added: []
  patterns: ["batch recreate of a referenced table with foreign keys off, proven row-for-row by a migration test", "a downgrade that parks rows instead of dropping them, and an upgrade that brings them back"]
key-files:
  created:
    - api/alembic/versions/0023_db_schema.py
    - api/src/models/db_schema.py
    - api/src/tests/test_docs_generated.py
  modified:
    - api/src/models/doc.py
    - api/src/models/__init__.py
    - api/src/services/docs_service.py
    - api/src/core/doc_outline.py
    - api/src/mcp_server/tools/docs.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_docs_visibility.py
    - api/src/tests/test_mcp_docs.py
decisions:
  - "The generated root is reserved for team pages through doc_outline.RESERVED_ROOTS (repo roots plus generated); REPO_ROOTS is unchanged"
  - "write_generated_page compares only the title and the body: a new commit sha with the same content writes nothing (no version, no revision bump)"
  - "An archived generated page (left by a downgrade and a re-upgrade) is unarchived by the next write with one revision bump"
  - "The Phase 9 migration tests are pinned to their own revision (DEPS_REV) so they no longer move with HEAD"
metrics:
  duration: "~11 min (21:20-21:31 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 95000
  tasks: 3
actuals:
  tokens: 12400
  tasks: 3
  commits: 3
plan_head_before: 383f2b9187003c4bebe375c4ba9eb8f017cb9980
plan_head_after: 064edd7bab0ebe3c55a26580f36c5cccf2aa482f
---

# Phase 11 Plan 03: Generated doc pages: storage, the one writer, read-only everywhere Summary

The database schema page now has a home: migration 0023 rebuilds `doc_pages` so a third source,
`generated`, is allowed (team-visible only, through the unchanged visibility CHECK) and adds the
one-row `db_schema_state`. `docs_service.write_generated_page` is the only writer. Every REST and
MCP write path refuses the page with 409 `doc_read_only` and a detail that names the generator.
Nobody can create a page under `generated/`. Members read, search, comment on and browse the
history of the page like any other doc.

## What was built

- **Migration 0023** (`api/alembic/versions/0023_db_schema.py`): `batch_alter_table("doc_pages",
  recreate="always")` drops and re-creates `ck_doc_pages_source` with the new text and widens
  `source` to VARCHAR(16). It then turns any `repo` page under `generated/` back into a generated
  one (a page an earlier downgrade parked) and creates `db_schema_state` exactly as the model
  defines it. The downgrade drops the state table, turns generated pages into archived `repo`
  pages (`COALESCE` keeps an earlier archive time) and narrows the CHECK and the column. The
  docstring covers why the rebuild of a referenced table is safe (foreign keys off in env.py,
  children name `doc_pages` rather than the copy, no trigger or FTS on `doc_pages`) and why the
  migration is deploy-safe.
- **`DbSchemaState`** (`api/src/models/db_schema.py`): `id = 1` CHECK, `request_seq` / `handled_seq`,
  `requested_at`, `checked_at`, `ok_at`, `commit_at`, `outcome` (CHECK `updated | unchanged |
  error`), `error` (a code, 40 characters), `source_key`, `commit_sha`, `blob_sha`,
  `generator_version`. Exported from `models/__init__.py` and truncated between tests.
- **`write_generated_page(db, *, path, title, body_md, source_ref, now)`**: refuses a path outside
  `generated/<...>` with ValueError and a body over 1,000,000 characters with 422 `doc_too_long`.
  A team or repo page at the path gets 409 `doc_path_taken` and is never overwritten. On a new
  path it creates the page (team, page, no author, version 1 with the sha in `source_ref`). It
  appends a version only when the title or body changed and unarchives an archived generated
  page. Sections are rebuilt through `_rebuild_sections` on every write. The function only flushes.
- **Read-only rule**: `_check_writable` refuses every non-team page: repo pages with the existing
  detail, generated pages with `GENERATED_READ_ONLY_DETAIL`. Save, MCP preview/confirm and
  archive/unarchive reach it after `require_lead` and the lookup, so a member gets 403 and a lead 409.
- **Reserved root**: `doc_outline.GENERATED_ROOT = "generated"`,
  `RESERVED_ROOTS = (*REPO_ROOTS, GENERATED_ROOT)`. `check_team_path` refuses them with "The roots
  conventions/, tracker/, guides/ and generated/ are reserved for repo and generated docs; pick
  another root, such as product/."
- **Outline rebuild**: `rebuild_team_sections` (docs_sync job, docs-sync CLI) now covers
  `source IN ('team', 'generated')`. `sync_repo_docs` still selects only `repo` rows, so it never
  sees a generated page.
- **MCP**: `_author` returns `Generator` for a generated page. The `list_docs`, `get_doc` and
  `save_doc` docstrings name the third source and the `generated/` root. No new tool (37 of 37).

## Tasks

| Task | Name | Commit | Files |
|---|---|---|---|
| 1 | Tracer: a written page is served read-only on REST | 4855f39c | 0023_db_schema.py, db_schema.py, doc.py, models/__init__.py, docs_service.py, doc_outline.py, conftest.py, test_docs_generated.py |
| 2 | Migration 0023 keeps every docs row, link, trigger and index, both ways | 00b3721b | test_migrations.py |
| 3 | Read-only on every surface, reserved root, MCP labels, outline rebuild, visibility sweep | 064edd7b | doc_outline.py, docs_service.py, tools/docs.py, test_docs_generated.py, test_docs_visibility.py, test_mcp_docs.py |

## Verification

- Scratch SQLite DB (scratchpad, never a production copy): `alembic upgrade head`,
  `alembic check` ("No new upgrade operations detected"), `alembic heads` = one head (`0023`),
  plus a manual downgrade and re-upgrade with the DDL inspected.
- `pytest -q src/tests/test_migrations.py`: 49 passed. The two new tests compare every docs
  row with ids, the child FK clauses and DDL, indexes, triggers, both docs FTS indexes,
  `PRAGMA foreign_key_check`, the new CHECKs, `db_schema_state`, the downgrade parking and the
  re-upgrade.
- A mutation check: removing the re-upgrade `UPDATE` from 0023 makes
  `test_db_schema_migration_downgrade_parks_the_generated_page` fail (file restored from git).
- Task 3 set (`test_docs_generated`, `test_docs_visibility`, `test_mcp_docs`, `test_docs_pages`,
  `test_docs_sync`, `test_docs_search`, `test_docs_comments`, `test_doc_outline`, `test_mcp`):
  290 passed. A wider check (`test_cli`, `test_layering`, `test_docs_read`, `test_docs_links`,
  `test_mcp_untrusted`, `test_mcp_setup_doc`, `test_github_status`, `test_meeting_*`,
  `test_deploy_worker`, `test_worker_loop`, `test_worker_scheduler`): 1,229 passed.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `git diff --exit-code 2db39f3c -- api/openapi.json ui/src/shared/api/generated`: empty. No
  contract change and no route change, so no codegen.
- Tracer feedback gate (interactive, `end-of-phase`, automated-only verify): re-ran green before
  Tasks 2-3.

## TDD notes

Tasks 2 and 3 are `tdd="true"`, but the Task 1 tracer had already built the migration and the
writer end to end (as the plan's tracer intends). Task 2's tests passed on their first run, so no
RED phase was observable. The mutation check above shows they catch a broken migration. Task 3's
code changes (reserved root, outline rebuild, MCP label) were made before its tests, which
passed on their first run.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `db_schema_state` added to the test truncate list**
- **Found during:** Task 1
- **Issue:** `tests/conftest.py` wipes every non-FTS table between tests by an explicit list. Without the new table, a state row written by one test (11-04's) would leak into the next.
- **Fix:** added `"db_schema_state"` next to `telegram_state`.
- **Files modified:** api/src/tests/conftest.py (not in the plan's file list)
- **Commit:** 4855f39c

**2. [Rule 3 - Blocking] `GENERATED_ROOT` added in Task 1 rather than Task 3**
- **Found during:** Task 1
- **Issue:** `write_generated_page` (Task 1) validates the root, and the plan puts the constant in Task 3.
- **Fix:** `GENERATED_ROOT` landed in Task 1's commit and `RESERVED_ROOTS` in Task 3's, as planned.
- **Commit:** 4855f39c

**3. [Rule 1 - Bug] Phase 9 migration tests pinned to their own revision**
- **Found during:** Task 2
- **Issue:** `test_deps_migration_*` upgraded to `HEAD` and asserted the exact table set, so a new head that adds a table would break them.
- **Fix:** they now use `DEPS_REV = _DEPS.revision` (the plan asked for this: "keep the deps tests on their own revisions").
- **Commit:** 00b3721b

Otherwise the plan was executed as written. The plan's executor rule "do not edit STATE.md /
ROADMAP.md / REQUIREMENTS.md" conflicts with the orchestrator's success criteria. As in 11-02,
the orchestrator's instruction was followed for STATE.md and ROADMAP.md. **DBV-04 is not marked
complete:** the storage, read-only rule, visibility, search, comments and MCP reads are done, but
"showing its source commit and time" also needs the page to be written from a fetched commit,
which happens in 11-04.

## Known Stubs

None. `db_schema_state` has no reader or writer yet. That is intended: 11-04 owns the refresh job
and the status block.

## Threat Flags

None beyond the plan's threat model. T-11-11..T-11-15 are mitigated and tested as planned
(`_check_writable` on every write path with 403 before 409, the reserved root, the
`doc_path_taken` guard in the writer, the migration proof both ways, the visibility sweep case,
`GENERATED_BODY_MAX`). No package was installed.

## Notes for later plans

- 11-04: call `write_generated_page(db, path="generated/db-schema", title=schema_doc.page_title(...),
  body_md=..., source_ref=<commit sha>, now=...)` in the short write session, and create the
  `db_schema_state` row on first use (insert-or-ignore `id = 1`, like `telegram_service.state`).
  The writer ignores the sha when the content is equal, so `GENERATOR_VERSION` and the
  commit/blob shas must live in `db_schema_state` for change detection.
- 11-05: mirror `RESERVED_ROOTS` in `ui/src/shared/lib/docAnchor.ts` (today it has only
  `REPO_ROOTS`); `DocView`'s `isTeam` check already hides Edit/Archive/Restore for a generated page.
- 11-07: ADR 0029 records the referenced-table rebuild. The batch rebuild reflects `users`
  (a FK target) and prints the existing SAWarnings about its expression indexes; nothing on
  `users` changes.

## Self-Check: PASSED

- FOUND: api/alembic/versions/0023_db_schema.py, api/src/models/db_schema.py, api/src/tests/test_docs_generated.py
- FOUND commits: 4855f39c, 00b3721b, 064edd7b (all ancestors of HEAD)
