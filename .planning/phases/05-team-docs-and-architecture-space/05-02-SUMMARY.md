---
phase: 05-team-docs-and-architecture-space
plan: 02
subsystem: api, deploy
status: complete
tags: [docs, worker, scheduled-jobs, cli, docker, dockerignore, deploy]

requires:
  - phase: 05-team-docs-and-architecture-space
    plan: 01
    provides: "docs_service.sync_repo_docs / SyncResult, doc_outline.read_bundle / FIXED_BUNDLE / ADR_GLOB / OUTLINE_VERSION, models DocPage / DocPageVersion / DocSection, migration 0013"
provides:
  - "JOBS['docs_sync'] (db job, last entry): period = docs_service.bundle_key(docs_source_dir()); _docs_bundle_key, _run_docs_sync"
  - "docs_service.DocsBundleError, bundle_key (memoized on relpath/size/mtime_ns + OUTLINE_VERSION), clear_bundle_key_memo, rebuild_team_sections"
  - "sync_repo_docs: fail-closed checks before any write (missing fixed file; empty ADR set while repo ADR pages exist); archive of vanished repo pages and unarchive of returning ones (SyncResult.archived)"
  - "python -m src.cli docs-sync (SYSTEM, no claim, commits, prints the counts line, exit 1 on DocsBundleError)"
  - "Settings.DOCS_SOURCE_DIR + core.config.docs_source_dir()"
  - "migration_guard.FTS_TABLES gains doc_sections"
  - "api image built from the repo root (compose context .. / ., dockerfile api/Dockerfile) behind the root .dockerignore allow-list; bundle in /app/repo-docs; ENV DOCS_SOURCE_DIR=/app/repo-docs"
  - "deploy.sh ships docs, _docs/MCP-SETUP.md and .dockerignore; deploy/README.md 'Docs bundle and sync' + 'Docs after a rollback'"
affects: [05-05, 05-07, 05-12, 05-14, deploy]

tech-stack:
  added: []
  patterns:
    - "Content-hash period key: a db job whose period is a hash of its inputs runs once per change and is a no-op on restart"
    - "Fail-closed bundle: every precondition is checked before the first write, so a wrong root can never archive data"
    - "Allow-list .dockerignore for a repo-root build context, env files re-excluded last"

key-files:
  created:
    - .dockerignore
    - api/src/tests/test_docs_sync.py
    - api/src/tests/test_docs_bundle.py
  modified:
    - api/src/core/config.py
    - api/src/services/docs_service.py
    - api/src/worker/scheduler.py
    - api/src/cli.py
    - api/src/core/migration_guard.py
    - api/src/tests/test_github_status.py
    - api/src/tests/test_migration_guard.py
    - api/Dockerfile
    - deploy/compose.yml
    - docker-compose.yml
    - deploy/scripts/deploy.sh
    - api/src/tests/test_compose_worker.py
    - deploy/README.md

key-decisions:
  - "An unarchive without a content change counts as `updated` (the page changed: archived_at cleared, revision bumped); SyncResult has no separate unarchived counter"
  - "Archived repo pages keep their doc_sections rows; readers filter archived_at (the tree already does)"
  - "The CLI test runs `python -m src.cli docs-sync` as a subprocess on an alembic-migrated temp file DB (the test_cli.py pattern) instead of typer CliRunner, because the CLI's asyncio.run cannot share the suite's StaticPool in-memory connection"
  - "The worker job stays repo-only (team pages are never read or written by the sync); only the CLI rebuilds team sections"

requirements-completed: []

duration: ~10 min (measured from the commit-ledger write)
completed: 2026-11-08

estimate:
  tokens: 75000
  tasks: 2
actuals:
  tokens: 8500   # chars/4 over the added lines of the code diff (34043 chars)
  tasks: 2
  commits: 2
plan_head_before: 3f8f93889fcee60c0900d48678b34d6f4b56c993
plan_head_after: 424698903062ae82a0760cf32bbf06d754ef68a5
---

# Phase 5 Plan 02: docs_sync job, docs-sync CLI and the docs bundle in the api image Summary

**The worker syncs the repo docs exactly once per content hash of the bundle (sha256 over the files plus `OUTLINE_VERSION`). A broken bundle fails before any write. The api image is built from an allow-listed repo-root context and carries the docs in `/app/repo-docs`. Operators can force a sync with `python -m src.cli docs-sync`.**

## Performance

- **Duration:** ~10 min of execution (plus reading)
- **Completed:** 2026-11-08
- **Tasks:** 2 of 2
- **Files:** 16 (3 created, 13 modified)

## Accomplishments

- `JOBS["docs_sync"]` is the last registry entry (db kind, always enabled). Its period key is `docs_service.bundle_key(docs_source_dir())`. The first tick records `scheduled_runs(job='docs_sync', period_key=<12 hex>)` as `done`. A second tick, or a restart with the same files, is a no-op. The scheduler commits the claim and the synced pages together.
- `sync_repo_docs` fails closed. It raises `DocsBundleError` before any write when a `FIXED_BUNDLE` file is missing (the message names the files), or when no ADR file is present while repo ADR pages exist. The job is then recorded `failed`, it archives nothing, and after a rollback no page has changed. It archives vanished repo pages (`archived_at`, `revision + 1`, counted in `archived`) and unarchives a page whose file returns. Team rows are never selected.
- `bundle_key` is memoized on a stat-only signature, `(relpath, size, mtime_ns)` per file plus `OUTLINE_VERSION`, so the 5 s tick does not rehash the bundle (T-05-11).
- `rebuild_team_sections(db)` rebuilds the derived sections of every team page from its current version.
- `python -m src.cli docs-sync` takes no claim and always runs. It syncs and rebuilds team sections, commits, and prints `docs-sync: N created, N updated, N unchanged, N archived (bundle <key>)`. On a broken bundle it prints `docs-sync: <reason>` to stderr and exits 1.
- `DOCS_SOURCE_DIR` (empty means the repo root, resolved as `parents[3]` of `config.py`) and `docs_source_dir()`. `FTS_TABLES` now also covers `doc_sections`, and the migration-guard tests are parametrized over it.
- `api/Dockerfile` uses the repo-root context (`api/`-prefixed COPYs, same hash-pinned install). It copies the 4 bundle paths to `/app/repo-docs/...` and sets `ENV DOCS_SOURCE_DIR=/app/repo-docs`.
- The root `.dockerignore` is an allow-list: `*` first, then the 5 api sources and the 4 bundle paths, then `**/.env` and `**/.env.*` re-excluded last.
- `deploy/compose.yml` builds with `{context: .., dockerfile: api/Dockerfile}` and `docker-compose.yml` with `{context: ., dockerfile: api/Dockerfile}`. The ui keeps `../ui`.
- `deploy.sh` ships `api ui deploy docs _docs/MCP-SETUP.md .dockerignore`. The header, the dry-run echo, the log line and the `--help` range were updated.
- `deploy/README.md` gained "Docs bundle and sync" under Worker and migrations, and "Docs after a rollback" (the `exec worker python -m src.cli docs-sync` recipe) under Rollback and removal.

## Task Commits

1. **Task 1 (tracer): worker job, CLI, setting, fail-closed sync**: `46cd015` (feat)
2. **Task 2: image carries the docs, repo-root build context, deploy tarball, runbook**: `4246989` (feat)

Tracer gate: the Task 1 `<verify>` was re-run end to end before expanding (4 listed test files, then the full suite at 2051 passed, ruff clean). Then Task 2 ran.

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **2060 passed**, 3 deselected (baseline 2035: +15 `test_docs_sync.py`, +9 `test_docs_bundle.py`, +1 `doc_sections` migration-guard case).
- `uvx ruff@0.17.2 check .` and `format --check .`: clean. `bash -n deploy/scripts/deploy.sh`: OK.
- **Local image check (Docker 29.9.2):** `docker build -f api/Dockerfile -t ulbi-tracker-api:docs-check .` succeeded. In the container: no `/app/.env` and no `/app/repo-docs/.env`; the bundle files are present; `alembic upgrade head` reached 0013; `python -m src.cli docs-sync` printed `docs-sync: 22 created, 0 updated, 0 unchanged, 0 archived (bundle 06d6c0c78802)`. That is the same key as the repo-root sync in the tests, so the image bundle matches the repo byte for byte. `/app` holds only `alembic alembic.ini pyproject.toml repo-docs src uv.lock`. A filesystem `find` for `.env`, `_secrets`, `.planning` and `._*` found nothing. The test image was removed afterwards (`docker rmi`). Nothing was pushed or deployed.
- No UI files were touched, so the UI suite, lint and build were not run (baseline ui 937 unchanged). MCP stays at 25 tools, and alembic head stays 0013 (no migration).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test design] Restoring an ADR with its original bytes gives an already-done period**
- **Found during:** Task 1 (`test_a_vanished_adr_is_archived_and_its_return_unarchives_it`)
- **Issue:** The planned case expected the next tick to unarchive. But identical bytes give the first bundle key, whose run is already `done`, so the worker correctly skips it. This is the Pitfall 6 rollback case.
- **Fix:** The test now asserts that the tick is a no-op and the page stays archived. It then changes another bundle file (a new key) and asserts that the page is unarchived with no new version (`revision` 3). The runbook documents the CLI recipe for the rollback case.
- **Commit:** `46cd015`

**2. [Rule 3 - Blocking] The CLI test uses a subprocess, not `typer.testing.CliRunner`**
- **Issue:** The command calls `asyncio.run` inside the suite's session event loop, against a StaticPool in-memory aiosqlite connection, and that does not work in-process.
- **Fix:** It now follows the `test_cli.py` pattern: `alembic upgrade head` on a temp file DB, then `python -m src.cli docs-sync` with `DOCS_SOURCE_DIR` set to the tmp bundle copy. It covers the counts line (exit 0), a second run (`0 created`, all unchanged) and a broken bundle (exit 1, the reason on stderr, no traceback).
- **Commit:** `46cd015`

**3. [Rule 2 - Missing piece] `deploy.sh --help` range**
- **Issue:** The header grew by 2 lines, so `sed -n '2,24p'` would have cut it.
- **Fix:** Changed to `'2,25p'`.
- **Commit:** `4246989`

**4. [Rule 2] `test_migration_guard.py` follows `FTS_TABLES`**
- **Fix:** The per-revision batch check now uses `FTS_TABLES` instead of the literal pair, and the refuse-rebuild case is parametrized over `doc_sections` too.
- **Commit:** `46cd015`

## Threat Flags

None. No new network endpoint or auth path. The only new surface is the build context, and it is covered by T-05-08: an allow-list, a static test, and the in-image check above.

## Known Stubs

None.

## Handoffs

- **05-14 (GitHub page copy):** `docs_sync` is now listed by `GET /system/jobs` (`needs: null`, always enabled). `jobCopy.ts` does not render it until 05-14 adds a row. Its `period_key` is a 12-hex bundle key, not a date.
- **05-05 (search) and every later reader:** repo pages can now be archived (`archived_at` set). Their `doc_sections` rows remain, so search and doc-link readers must filter `DocPage.archived_at IS NULL` (as `list_tree` does).
- **05-07 (team writes):** `rebuild_team_sections` exists for the CLI. A team save should call `_rebuild_sections` directly. The sync never selects `source='team'` rows.
- **Docs update (root CLAUDE.md / ARCHITECTURE.md, whichever plan owns the Phase 5 docs pass):** add `docs_sync` to the worker job list and `docs-sync` to the CLI quick commands, and note the repo-root api build context and the `.dockerignore` allow-list.
- **Dev compose:** the dev image bakes `DOCS_SOURCE_DIR=/app/repo-docs`, and `docker-compose.dev.yml` bind-mounts only `api/src` and `alembic`. The dev worker syncs the docs as of the last image build. Rebuild the image, or set `DOCS_SOURCE_DIR` and mount the docs, to see doc edits in the dev stack.
- **Deploy (orchestrator):** the first deploy after this plan builds from the release root. `remote-install.sh`'s `$DC build` needs no change (the compose file carries the context). The first worker tick then creates every repo page.

## User Setup Required

None.

## Self-Check: PASSED

- Created files exist: `.dockerignore`, `api/src/tests/test_docs_sync.py`, `api/src/tests/test_docs_bundle.py`.
- Commits `46cd015` and `4246989` are ancestors of HEAD. `git rev-list --count 3f8f938..HEAD` = 2.
- All acceptance-criteria greps of both tasks pass. `docs_sync` is the last `": Job("` line, the `.dockerignore` first rule is `*`, no admitted line names a forbidden path, and the last two rules are `**/.env` and `**/.env.*`.

---
*Phase: 05-team-docs-and-architecture-space*
*Completed: 2026-11-08*
