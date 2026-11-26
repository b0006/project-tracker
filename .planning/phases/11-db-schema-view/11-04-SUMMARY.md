---
phase: 11-db-schema-view
plan: 04
subsystem: api worker, GitHub client, settings, CLI
status: complete
tags: [github, worker, network-job, prisma, docs, generated-page, cli, webhook]
requires:
  - "11-02: core/prisma_schema.parse, MAX_SCHEMA_BYTES, core/schema_doc.render, SourceInfo, page_title, GENERATOR_VERSION"
  - "11-03: docs_service.write_generated_page, models.DbSchemaState (migration 0023)"
provides:
  - "settings DB_SCHEMA_REPO (default ulbi-project-group-12/planktonic, empty = off), DB_SCHEMA_BRANCH, DB_SCHEMA_PATH, validated at start"
  - "GitHubClient: token-optional constructor, public(settings), latest_commit_for_path, get_file, CommitRef, FileContent, FileRefused, _quote_path"
  - "services/db_schema_service: PAGE_PATH, JOB_NAME, ERROR_CODES, DbSchemaRefreshError, enabled, source_key, state, pending, bump, CheckPlan, begin_check, finish_check, record_error, note_push, apply_local_file"
  - "worker: runners.refresh_db_schema (DbSchemaResult), jobs.db_schema_refresh + jobs.public_client seam, JOBS['db_schema_refresh'] (network, needs db_schema_enabled)"
  - "github_parser.push_touches; github_service.process_delivery -> note_push; _off_reason turned_off for an empty repo"
  - "cli db-schema-refresh [--file]"
affects: [11-06 (the lead's Resync route calls db_schema_service.bump; the status block reads db_schema_state), 11-07 (ADR, ARCHITECTURE, CLAUDE.md, .env.example names, deploy README)]
tech-stack:
  added: []
  patterns: ["a network job that needs no token (opens an anonymous client when the loop has none)", "request/handled sequence counters so request bursts coalesce into one run", "a coded failure exception whose text is the code only"]
key-files:
  created:
    - api/src/services/db_schema_service.py
    - api/src/tests/db_schema_helpers.py
    - api/src/tests/test_db_schema_refresh.py
  modified:
    - api/src/core/config.py
    - api/src/integrations/github_client.py
    - api/src/worker/runners.py
    - api/src/worker/jobs.py
    - api/src/worker/scheduler.py
    - api/src/services/github_parser.py
    - api/src/services/github_service.py
    - api/src/services/docs_service.py
    - api/src/cli.py
    - api/src/tests/conftest.py
    - api/src/tests/test_github_client.py
    - api/src/tests/test_github_parser.py
    - api/src/tests/test_github_status.py
    - api/src/tests/test_cli.py
    - api/src/tests/test_layering.py
    - api/src/tests/test_docs_sync.py
decisions:
  - "runners.refresh_db_schema returns DbSchemaResult(outcome, commit_sha) rather than a bare string, so the job logs the short sha without opening a session for it"
  - "DbSchemaRefreshError lives in db_schema_service (pure), shared by the runner, the scheduler and the CLI"
  - "An r:<seq> period whose request an earlier run already handled makes no GitHub call (the nightly period and a pending request due in the same tick cost one check, not two)"
  - "A DbSchemaRefreshError is logged by the scheduler at INFO with its code and no traceback; the runner's one warning line carries the code"
  - "Unexpected exceptions (bugs) propagate as they are and are not mapped to a GitHub code"
  - "--file is refused in production before the file is read or the DB opened; with DB_SCHEMA_REPO empty the --file page is titled 'Database schema (local file)'"
metrics:
  duration: "~20 min (21:33-21:53 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 120000
  tasks: 3
actuals:
  tokens: 20100
  tasks: 3
  commits: 3
plan_head_before: 2cbe73ed8f547b3c31cd8b80e853fa06c136ca6c
plan_head_after: abf78b7a60b5524abba52f48981a49f9153b58b8
---

# Phase 11 Plan 04: The schema page keeps itself current Summary

The worker now reads planktonic's `schema.prisma` from GitHub on its own. It needs no token,
runs nightly and after a push that touches the file, and writes the read-only page
`generated/db-schema` only when the schema, the generator or the settings changed. Every failure
keeps the last good page and records one of seven error codes. The CLI `db-schema-refresh` runs a
check on demand, or loads a local file in development.

## What was built

- **Settings** (`core/config.py`): `DB_SCHEMA_REPO` (default `ulbi-project-group-12/planktonic`;
  empty turns the feature off), `DB_SCHEMA_BRANCH` (empty means the default branch) and
  `DB_SCHEMA_PATH` (default `apps/api/prisma/schema.prisma`). Validators run at start: the repo
  must match owner/name, the path must be relative `[A-Za-z0-9._-]` segments with no `.` or `..`
  (at most 255), and the branch must have no control characters and no `..` (at most 255). A
  non-empty repo with an empty path is an error. The `GITHUB_TOKEN` comment now says the tracker
  reads the schema file anonymously when no token is set.
- **GitHub client**: the constructor takes `token: str | None` and sends an Authorization header
  only for a non-empty token. `public(settings)` always yields a client on the fixed `API_URL`.
  `maybe` is unchanged. Two new reads:
  - `latest_commit_for_path`: commits `?path=&per_page=1[&sha=branch]`, returning `CommitRef` or None.
  - `get_file`: contents at the commit sha, path segments quoted. It refuses a non-file
    (`schema_not_text`), checks `size` and then the raw `content` length before decoding
    (`schema_too_large`), and then requires base64 encoding, strict base64 and strict UTF-8
    (`schema_not_text`).

  `FileRefused(code)` carries only the code.
- **`db_schema_service`** (flush only, no HTTP client or worker import):
  - the state row is created on first use;
  - `bump` does nothing while a request is pending;
  - `begin_check` returns a frozen `CheckPlan` with its `unchanged(sha)` test (same sha,
    `GENERATOR_VERSION`, `source_key`, and the page exists unarchived);
  - `finish_check` writes the page through `write_generated_page` only when it got a body;
  - `record_error` writes only the state, keeping the page and the last good commit facts.
    Both mark `handled_seq`;
  - `note_push` compares the repo (case-insensitive), the ref and `push_touches` against the
    settings;
  - `apply_local_file` covers `--file` (`source_key = "file"`, commit and generator facts
    cleared, so the next real check refetches).
- **Worker**:
  - `runners.refresh_db_schema` makes one short read session, calls GitHub, parses and renders
    with no session open, then makes one short write session. On failure it records the code in
    a fresh session, logs `db schema check failed: <code>` and raises `DbSchemaRefreshError(code)`.
  - `jobs.db_schema_refresh` uses the loop's client or `jobs.public_client()`.
  - `JOBS["db_schema_refresh"]` is a network job with periods `n:<TEAM_TZ date>` (from 03:00)
    plus `r:<request_seq>` while a request is pending.
- **Push trigger**: `github_service.process_delivery` parses the payload once. For every `push`
  it calls `note_push` in the same transaction. There is no network call, and the hook is a
  no-op for other repos and branches.
- **Jobs view**: `db_schema_refresh` is listed last. It shows `turned_off` when the repo is empty
  and needs no token.
- **CLI** `db-schema-refresh [--file PATH]`:
  - with no option it prints `updated` or `unchanged`, or `failed: <code>` with exit 1; with the
    feature off it prints `off (DB_SCHEMA_REPO is empty)` and exits 1;
  - `--file` prints `<outcome> from <file name>` and is refused in production;
  - it shares one 512 KB / UTF-8 file reader with `db-schema-preview`.

## Tasks

| Task | Name | Commit | Files |
|---|---|---|---|
| 1 | Tracer: nightly job, no token, member reads the page | dc666d4f | config.py, github_client.py, db_schema_service.py, runners.py, jobs.py, scheduler.py, conftest.py, db_schema_helpers.py, test_db_schema_refresh.py, test_github_client.py |
| 2 | Unchanged writes nothing; failures keep the page; hygiene; jobs view | 376dfe9b | runners.py, github_service.py, test_db_schema_refresh.py, test_github_client.py, test_github_status.py, test_layering.py |
| 3 | Push asks for a refresh; db-schema-refresh CLI | abf78b7a | github_parser.py, github_service.py, db_schema_service.py, docs_service.py, cli.py, scheduler.py, test_github_parser.py, test_db_schema_refresh.py, test_cli.py, test_docs_sync.py |

## Verification

- Each task's verify command passed. Task 1 (refresh, client, scheduler, loop): 140 passed.
  Task 2 (refresh, client, status, layering, scheduler): 1,242 passed. Task 3 (parser, refresh,
  CLI, webhook, scenarios, docs_sync): 296 passed. `uvx ruff@0.17.2 check .` and
  `format --check .` were clean each time.
- Wider families (every `test_worker_*`, `test_github_*`, `test_docs_*`, `test_layering`,
  `test_cli`, `test_settings_guard`, `test_deploy_worker`, `test_mcp_docs`, `test_schema_doc`,
  `test_prisma_schema`): 2,361 passed and 1 failed. The failure was
  `test_docs_sync_is_the_last_registered_db_job` (see Deviations), which was fixed and re-run green.
- `git diff 2cbe73ed..HEAD -- api/openapi.json ui/src/shared/api/generated api/src/mcp_server api/alembic`
  is empty: this plan changed no route, schema, MCP tool or migration, so codegen was not needed.
  The plan's `2db39f3c` baseline shows only 11-03's planned MCP docstring and label change.
- No test reaches the network: every GitHub call runs on `httpx.MockTransport`, and the CLI
  subprocess tests force `DB_SCHEMA_REPO=""`.
- Tracer feedback gate (interactive, `end-of-phase`, automated-only verify): re-ran green before
  Tasks 2 and 3.

## TDD notes

Tasks 2 and 3 are `tdd="true"`. The Task 1 tracer had built the runner end to end, and Task 2's
error mapping was written before its tests, so those tests passed on their first run with no
observable RED. Task 3 had one real RED: `test_a_request_the_nightly_run_already_handled_makes_no_call`
failed until the scheduler learned to skip an already-handled `r:` period. A second test failed
because of a wrong test value (`"main\n"` is stripped to a valid branch). It was changed to
`"ma\nin"`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The client's method lock test updated in Task 1**
- **Found during:** Task 1
- **Issue:** `test_the_client_has_no_write_back_methods` lists every public client method, so
  `public`, `latest_commit_for_path` and `get_file` failed it. The plan puts client tests in Task 2.
- **Fix:** the three reads were added to the lock list with comments.
- **Commit:** dc666d4f

**2. [Rule 1 - Bug] A request the nightly run already handled made a second GitHub call**
- **Found during:** Task 3 (end-to-end inbox test)
- **Issue:** when the nightly period and a pending request were due in the same tick, both ran:
  two commits calls against a shared anonymous quota of 60 an hour (T-11-21).
- **Fix:** `scheduler._run_db_schema` reads `handled_seq` first and returns without a network
  call for an `r:<seq>` that is already handled. The period is still claimed and marked `done`.
- **Files modified:** api/src/worker/scheduler.py
- **Commit:** abf78b7a

**3. [Rule 1 - Bug] `test_docs_sync_is_the_last_registered_db_job` asserted list order**
- **Found during:** Task 3 (wider run)
- **Issue:** the plan places `db_schema_refresh` (a network job) after `docs_sync`. The test name
  says "the last db job", but it checked the last entry of the whole registry.
- **Fix:** it now checks the last `kind == "db"` entry.
- **Files modified:** api/src/tests/test_docs_sync.py (not in the plan's list)
- **Commit:** abf78b7a

**4. [Rule 3 - Blocking] `write_generated_page(source_ref=None)`**
- **Found during:** Task 3
- **Issue:** `apply_local_file` passes `source_ref=None` (plan), but the 11-03 writer typed it
  `str` and sliced it.
- **Fix:** `source_ref: str | None`. The column is already nullable.
- **Files modified:** api/src/services/docs_service.py (not in the plan's list)
- **Commit:** abf78b7a

**5. [Rule 2 - Hygiene] Coded failures log without a traceback; CLI subprocesses never reach GitHub**
- The scheduler's generic failure path logs `log.exception`, which prints a traceback.
  `DbSchemaRefreshError` now logs one INFO line with the code instead. The code is raised outside
  the `except` block, so no GitHub exception chain is attached.
- `test_cli._env` sets `DB_SCHEMA_REPO=""`, so no CLI subprocess test can use the planktonic
  default and call GitHub.
- **Commits:** dc666d4f, abf78b7a

**6. Return type:** `refresh_db_schema` returns `DbSchemaResult(outcome, commit_sha)` instead of
`str` (see decisions). The CLI's `_db_schema_refresh()` still returns the outcome string as
planned.

The plan's executor rule "do not edit STATE.md / ROADMAP.md / REQUIREMENTS.md" conflicts with the
orchestrator's success criteria. As in 11-02 and 11-03, the orchestrator's instruction was
followed.

**DBV-04 is marked complete.** 11-03 delivered the read-only, team-visible, searchable,
commentable MCP-readable page. This plan adds the source commit and its time, shown through the
live path. **DBV-03 stays pending:** the push and nightly refresh, the unchanged no-op and the
kept last good page are done, but "on a lead Resync" and "shows on the lead's status view" arrive
with 11-06. DBV-02 was left as 11-02 left it (not this plan's requirement).

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-11-18..T-11-25 are mitigated and tested:
- **T-11-18:** host, paths and query are asserted, redirects are not followed, path segments are
  quoted, and bad paths and refs are refused before any request.
- **T-11-19:** the token appears only in the header, and a caplog test at DEBUG finds no token,
  host, `/repos/` or `Bearer`.
- **T-11-20:** size and raw length are checked before decoding.
- **T-11-21:** one commits call when unchanged, coalesced requests, and handled requests skipped.
- **T-11-22:** the sessions-open counter is 0 on every request.
- **T-11-23:** the page's version, revision and body are unchanged after 12 failure answers.
- **T-11-24:** `page_path_taken`.
- **T-11-25:** `--file` is refused in production.
- **T-11-SC:** no package was installed.

## Notes for later plans

- 11-06: the lead's Resync should call `db_schema_service.bump(db, now=...)` and commit. A bump
  while a request is pending is a no-op that returns False. The status block reads `state(db)`:
  `checked_at`, `ok_at`, `outcome`, `error` (one of `ERROR_CODES`), `commit_sha`, `commit_at`,
  `requested_at` and `pending(st)`.
- 11-07: document the three `DB_SCHEMA_*` keys (names only) and `db-schema-refresh`. Also note
  that the model comment on `DbSchemaState.source_key` (`"<repo>@<branch>:<path>"`) is out of date:
  the stored key is `repo|branch|path`, or `file` after `--file`. Mention Pitfall 11
  (a schema folder makes the path 404, which records `schema_not_found`).

## Self-Check: PASSED

- FOUND: api/src/services/db_schema_service.py, api/src/tests/db_schema_helpers.py, api/src/tests/test_db_schema_refresh.py
- FOUND commits: dc666d4f, 376dfe9b, abf78b7a (all ancestors of HEAD)
