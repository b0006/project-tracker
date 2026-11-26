---
phase: 11-db-schema-view
plan: 06
subsystem: api REST (github router, db_schema_service), contract, ui (/github Status card, ResyncGitHub feature)
status: complete
tags: [github, db-schema, resync, status, rate-limit, contract, codegen, ui]
requires:
  - "11-04: db_schema_service.state / pending / bump / enabled / PAGE_PATH / ERROR_CODES, the worker's db_schema_refresh job and its r:<seq> periods, db_schema_helpers (the fake GitHub)"
  - "11-03: db_schema_state (migration 0023)"
provides:
  - "POST /api/v1/github/schema/resync (lead, 202 DbSchemaStatus; 409 db_schema_off; 429 rate_limited)"
  - "GET /api/v1/github/status db_schema block (DbSchemaStatus)"
  - "db_schema_service.request_refresh, status_view, DbSchemaStatusView, RESYNC_MIN_INTERVAL, OFF_DETAIL, TOO_SOON_DETAIL"
  - "generated client: useResyncDbSchemaMutation, DbSchemaStatus (re-exported from entities/GitHub)"
  - "features/ResyncGitHub: ResyncSchemaButton"
  - "widgets/GitHubStatus: the DB schema line (DbSchemaLine) and the db_schema_refresh job copy"
affects: [11-07 (ARCHITECTURE flow, CLAUDE.md, deploy README and ADR describe the route, the status block and the button), 11-08 (UAT: the human-check below at 320 px)]
tech-stack:
  added: []
  patterns:
    - "a lead route that only asks the worker (state row bump) and never calls GitHub"
    - "a DB-counted floor (requested_at + 30 s) raising RateLimitedError, the twin of slowapi's 429"
    - "cache tags invalidated only on success (function form), as resyncGithub does"
key-files:
  created:
    - ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx
  modified:
    - api/src/services/db_schema_service.py
    - api/src/core/errors.py
    - api/src/schemas/github.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/github.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - api/src/tests/test_github_status.py
    - api/src/tests/test_db_schema_refresh.py
    - api/src/tests/test_authz_matrix.py
    - ui/src/widgets/GitHubStatus/StatusCard.tsx
    - ui/src/widgets/GitHubStatus/jobCopy.ts
    - ui/src/features/ResyncGitHub/index.ts
    - ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx
    - ui/src/entities/GitHub/api/cacheTags.ts
    - ui/src/entities/GitHub/index.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/pages/GitHubPage/GitHubPage.test.tsx
    - ui/src/app/providers/router/AppRouter.test.tsx
decisions:
  - "While the page is off the status block says pending: false whatever the counters hold (the worker never runs the job then); repo, path and branch are null; the last-check fields still come from the state row"
  - "branch is null when DB_SCHEMA_BRANCH is empty (the repository's default branch)"
  - "status_view also maps an unknown stored error to null, so the response's Literal never fails on a stray value"
  - "The up-to-date line drops the 'with <path> at <sha> (<time>)' part when the last good check had no commit (the dev CLI's --file run), and the parentheses when commit_at is null"
  - "The Resync schema button is a small default button with SyncOutlined (no confirm: it only queues a check); the row is a wrapping Flex with the words in a flex 1 1 16rem, min-width 0 box, so at 320 px the button drops below the words"
  - "resyncDbSchema invalidates GitHubStatus and GitHubJobs only on success; a 409 or 429 changed nothing and refetches nothing"
metrics:
  duration: "~11 min (22:05-22:17 UTC)"
  completed: 2026-11-14
estimate:
  tokens: 100000
  tasks: 3
actuals:
  tokens: 17244    # chars/4 over the realized diff, the regenerated openapi.json and client included
  tasks: 3
  commits: 4
plan_head_before: 5326da546bf095380ccc49fa26d52a34ffb930f4
plan_head_after: d96cf6efe9a4b175b23ceb9e98928b211c8988a1
---

# Phase 11 Plan 06: The lead's DB schema Resync and status line Summary

The lead now has one route and one line for the DB schema page. `POST /github/schema/resync` is lead-only (`require_lead` first). It only bumps the worker's request counter and never calls GitHub. Repeated asks are held back: a click while a check is pending gets the same answer and asks nothing new, and a click under 30 s after the last request gets a 429. `GET /github/status` now carries a `db_schema` block with the configured public names, `pending`, and the last check (codes only). On `/github` the Status card has a `DB schema page:` line with the outcome in words and a `Resync schema` button. The OpenAPI file and the generated client were regenerated and committed with the route.

## What was built

- **Service** (`db_schema_service`): `request_refresh(db, *, actor, now)` runs its checks in this order:
  1. the role: 403 `forbidden`, before anything is read;
  2. the page is on: 409 `db_schema_off`, with the detail naming `DB_SCHEMA_REPO`;
  3. a pending check: the current view comes back unchanged;
  4. the floor: `RESYNC_MIN_INTERVAL` of 30 s after `requested_at`, which a push also sets, else 429 `rate_limited`;
  5. `bump`.

  `status_view(db, *, actor)` is `require_lead` first, then the frozen `DbSchemaStatusView`. Both only flush.
- **REST** (`api/v1/github.py`): the handler `resync_db_schema` answers 202 with `DbSchemaStatus`, and the adapter commits. `get_github_status` adds `db_schema` after `github_service.status`, which does the lead check, and before its commit. The module docstring says `/github/resync` is still the only route that reaches GitHub.
- **Schema**: `DbSchemaStatus` has `outcome` as a Literal of 3 values and `error` as a Literal of the 7 codes, and it becomes `GithubStatusResponse.db_schema`. `errors.py` documents `db_schema_off` under 409 and adds the Resync floor to the 429 line.
- **Contract**: the export and codegen were committed with the route. The client has `useResyncDbSchemaMutation` and `DbSchemaStatus`. Re-running both after the last commit gives no diff.
- **UI**:
  - `DbSchemaLine` comes after the Telegram line and uses `DatabaseOutlined` (`aria-hidden`). Its states:
    - off and not checked yet: secondary colour;
    - `checking for changes…`: secondary colour, button disabled;
    - up to date: success colour, with the short sha, the commit time, the check time and `Open the page` → `/docs/generated/db-schema`;
    - the last check failed: error colour, with the reason in words and "The page keeps its last good version."
  - `ResyncSchemaButton` lets one request through at a time, has no confirm, and shows `Schema check queued.` on success.
  - Other additions: the error copy for `db_schema_off`, the `DB schema page` row in the jobs copy (after the missed delivery sweep), and the barrel exports.

## Tracer gate (Task 1)

Auto mode is off and `<verify>` is fully automated. I re-ran it after the commit and it passed: 325 tests in `test_github_status.py` + `test_forced_change.py`, ruff clean, export and codegen with no drift, and the greps match. The tracer test drives the whole path: a lead's REST Resync → state → `scheduler.run_due` runs `r:1` → `GET /github/status` shows `pending: false`, `outcome: updated` and the fake's sha. `test_forced_change.py` picked the new route up from `app.routes` with no change to its allow-list.

## TDD Gate Compliance

- **Task 2 (api guards):** the plan put `request_refresh` in Task 1 (the tracer), so the guard tests were green as soon as they were written. This RED was not a real failing step. Every behaviour line has a test, and commit `1f9ac0aa` is the `test(...)` commit. No change to `request_refresh` was needed.
- **Task 3 (UI):** this RED was real. `2eba3915` committed the tests while they failed: 18 GitHubPage tests failed, and the ResyncGitHub file did not resolve its import. GREEN is `d96cf6ef`, with 110/110 in the two suites. No refactor commit was needed.

## Verification

- `pytest src/tests/test_github_status.py src/tests/test_db_schema_refresh.py src/tests/test_authz_matrix.py src/tests/test_forced_change.py`: 710 passed. `test_mcp.py` + `test_layering.py`: 1066 passed, so MCP still has 37 tools. `ruff check` and `ruff format --check` are clean.
- The contract export and codegen give no diff after the commit.
- `vitest` over GitHubPage, ResyncGitHub, AppRouter, shared/api, GitHubStatus, UserForm and UnmappedAccountsPanel: 356 passed. `tsc -b` is clean and `eslint .` is clean.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] AppRouter test fixture lacked the new required `db_schema` block**
- **Found during:** Task 3 (the related-suites run).
- **Issue:** `AppRouter.test.tsx` "opens the GitHub page for a lead" serves a hand-written `/github/status` body. Without `db_schema` the new line read `undefined.enabled` and the page failed to render.
- **Fix:** I added an off `db_schema` block to that fixture. The file was not in the plan's list.
- **Files modified:** `ui/src/app/providers/router/AppRouter.test.tsx`.
- **Commit:** d96cf6ef.

**2. [Process] Tests use explicit fixtures instead of `request.getfixturevalue`**
- The conftest fixtures are async, and pytest-asyncio cannot resolve them through `getfixturevalue` from a running loop. The parametrised tests now take `member`, `sub_lead`, `member_auth` and `sub_lead_auth` directly. Coverage is unchanged.

Otherwise the plan ran as written. On planning files: the plan's executor rules said not to edit `STATE.md`, `ROADMAP.md` or `REQUIREMENTS.md`, but the orchestrator's dispatch asked for them to be updated. I followed the dispatch, as earlier plans in this phase did.

## Human check (deferred to 11-08 UAT)

On a local stack with the worker running and `DB_SCHEMA_REPO` set, open `/github` as the lead at 320 px and at desktop width, then press Resync schema. Expected: the line reads `checking for changes…` and the button is disabled. Within one poll it shows the result with the short commit and a working `Open the page` link. At 320 px the line and the button wrap inside the card, with no sideways scroll.

## Known Stubs

None.

## Threat Flags

None. The new route and the status block are T-11-30..33 in the plan's threat model, and each is covered:

- T-11-30 (only a lead): `require_lead` first, plus the authz and forced-change matrices.
- T-11-31 (quota abuse): the pending coalescing, the 30 s floor and the disabled button.
- T-11-32 (leaks): a test checks the status JSON for the token, `api.github.com` and GitHub's message text.
- T-11-33 (contract drift): a no-diff check after the commit.

No package was installed.

## Self-Check: PASSED

- FOUND: ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx, api/src/api/v1/github.py (`/github/schema/resync`), api/src/schemas/github.py (`class DbSchemaStatus`), ui/src/widgets/GitHubStatus/StatusCard.tsx (`DB schema page`)
- FOUND commits: 3a20c965, 1f9ac0aa, 2eba3915, d96cf6ef
