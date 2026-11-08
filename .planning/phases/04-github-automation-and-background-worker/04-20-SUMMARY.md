---
phase: 04-github-automation-and-background-worker
plan: 20
subsystem: testing, infra
tags: [load-test, sqlite, begin-immediate, busy-timeout, worker, migrate, deploy, webhook-secret, runbook, plat-05, plat-06, d-24, d-28, d-30]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-03 compose migrate/worker services + healthcheck; 04-04/04-05 receiver, inbox drain and worker loop; 04-06+ scheduler (friday_drafts, prune); 04-12 GITHUB_HOOK_ID / GITHUB_HOOK_SCOPE settings and the sweep; 04-18 the last backend write paths"
provides:
  - "api/src/tests/load/: PLAT-05 load test on a migrated file DB with the real worker process, plus two negative controls"
  - "pytest marker `load`, addopts `-m 'not load'` (pytest -m load overrides it: RESEARCH A8 holds, no RUN_LOAD gate)"
  - "CI api step `Load test` after `Tests`; test_ci_contract asserts it"
  - "test_sqlite_supports_returning (sqlite3 >= 3.35)"
  - "remote-install.sh: idempotent GITHUB_WEBHOOK_SECRET / GITHUB_ORG append, migrate exit check, worker health wait, webhook 401 smoke"
  - "test_deploy_worker.py: the env block run for real + static deploy order"
  - "deploy/README.md sections 'Worker and migrations' and 'GitHub'; README.md local worker line"
affects: [04-21, 04-22, 04-23, 04-24, phase-4-deploy, architecture-doc, claude-md]

actuals:
  tokens: 14500
  tasks: 2
  commits: 2
plan_head_before: 72f0d55588ae83d05b8ff58563b8ebfff82f4452
plan_head_after: d9432f27a53220405821a9983395cf9974c7ca7d

tech-stack:
  added: []
  patterns:
    - "Load tests live under src/tests/load with pytestmark = pytest.mark.load; each test copies a module-scoped alembic-built template DB"
    - "A deploy-script block that must run for real in tests sits between `# --- <name>` / `# --- end <name>` markers and is extracted into a bash harness"
    - "New box env keys are append-only: `grep -q '^KEY='` guard, value generated into a variable, validated, appended with printf >>\"$ENV_FILE\", only the key name logged"

key-files:
  created:
    - api/src/tests/load/__init__.py
    - api/src/tests/load/conftest.py
    - api/src/tests/load/test_concurrency.py
    - api/src/tests/test_deploy_worker.py
  modified:
    - api/pyproject.toml
    - api/src/tests/test_sqlite_txn.py
    - api/src/tests/test_ci_contract.py
    - .github/workflows/ci.yml
    - deploy/scripts/remote-install.sh
    - deploy/README.md
    - README.md

key-decisions:
  - "04-20: the load test paces writers (0.1 s after each commit) and readers (0.2 s after each request); unpaced, ~290 commits/s starved a waiter past busy_timeout even though no transaction held the lock over 0.25 s (SQLite's busy handler is not fair)"
  - "04-20: the 50-delivery burst is the 48-delivery sandbox sequence plus push_tag and push_other_owner; queued deliveries must end done, the receiver's ignored ones (ping, check_run, another owner) stay ignored"
  - "04-20: compose up failure is caught (`|| up_rc=$?`) so a migrate that did not reach 'exited 0' dies with its last 60 log lines before compose's own error"
  - "04-20: Compose v5 (local dry run) recreates all containers before starting migrate, so a deploy is a short outage and a failed migration leaves api, worker and ui down until rollback; RESEARCH A5 (old api keeps serving during migrate) does not hold; documented in the script and the runbook"
  - "04-20: an existing GITHUB_WEBHOOK_SECRET line is never touched, even when empty (the lead's explicit off switch)"
  - "04-20: the runbook sets the hook secret by piping it from the box into `gh api … -F 'secret=@-'`, so it is never shown on screen"

patterns-established:
  - "Load test negative controls: the same assertion is proven to fire on a deliberately broken setup (deferred BEGIN; a transaction held across a sleep)"

requirements-completed: [PLAT-05, PLAT-06]

coverage:
  - id: D1
    description: "20 s of concurrent MCP-style writers, a 50-delivery signed webhook burst, the real worker process, a Friday 15:05 scheduler run and 3 readers on a migrated file DB: no OperationalError, no lock in the worker log, every delivery applied, every write < 5 s, expected final statuses"
    requirement: PLAT-05
    verification:
      - kind: integration
        ref: "api/src/tests/load/test_concurrency.py::test_concurrent_ui_mcp_webhook_and_worker_writes_never_lock"
        status: pass
  - id: D2
    description: "Negative controls: deferred transactions raise 'database is locked' on the read-to-write upgrade at once; a transaction held 6 s makes a second writer fail after busy_timeout"
    requirement: PLAT-05
    verification:
      - kind: integration
        ref: "api/src/tests/load/test_concurrency.py::test_control_a_deferred_transactions_lock_on_the_read_to_write_upgrade"
        status: pass
      - kind: integration
        ref: "api/src/tests/load/test_concurrency.py::test_control_b_a_slow_call_inside_a_transaction_locks_out_other_writers"
        status: pass
  - id: D3
    description: "Default suite deselects the load tests; CI runs them as the 'Load test' step after 'Tests'; sqlite >= 3.35 asserted"
    requirement: PLAT-05
    verification:
      - kind: unit
        ref: "api/src/tests/test_ci_contract.py::test_api_job_runs_the_load_test_after_the_tests"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_sqlite_txn.py::test_sqlite_supports_returning"
        status: pass
  - id: D4
    description: "remote-install.sh adds GITHUB_WEBHOOK_SECRET and GITHUB_ORG once, keeps an existing secret byte for byte, never prints it; checks migrate exited 0, waits for api and worker health, smokes the webhook expecting 401"
    requirement: PLAT-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_deploy_worker.py"
        status: pass
      - kind: manual_procedural
        ref: "first real deploy by the orchestrator (deploy.sh --dry-run, then deploy.sh)"
        status: unknown
  - id: D5
    description: "Runbook: worker and migrations, GitHub hook setup, secret, sandbox caution, repo vs org hook, optional fine-grained token, GITHUB_HOOK_ID / GITHUB_HOOK_SCOPE, Cloudflare"
    requirement: PLAT-06
    verification:
      - kind: other
        ref: "grep -n 'admin:org_hook\\|GITHUB_HOOK_SCOPE\\|Bot Fight Mode\\|smoke-test ticket' deploy/README.md"
        status: pass

duration: 25min
completed: 2026-11-08
---

# Phase 4 Plan 20: Load test and deploy for the worker topology Summary

**A 20-second file-DB load test (5 writers on their own engines, a 50-delivery signed webhook burst, the real `python -m src.worker` process, a Friday scheduler run and 3 readers) with two negative controls that prove it can fail, a CI step for it, and a `remote-install.sh` that appends the webhook secret on the box without ever printing it, stops on a failed `migrate`, waits for the worker and proves the webhook refuses unsigned requests.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-08
- **Tasks:** 2 of 2
- **Files:** 11 (4 created, 7 modified)

## Accomplishments

- **PLAT-05 load test** (`api/src/tests/load/`). The module builds one template DB with `alembic upgrade head` in a subprocess (the real schema, triggers and the `github` system user), and each test gets a copy. `load_db` points the app's `get_db` and `core.db.SessionLocal` at it and restores both afterwards. `worker_process` starts the real worker with a 0.2 s tick and its output in a log file, and stops it with SIGTERM (exit 0 required). In a typical local run: 935 commits in 20 s, max write latency 0.23 s, 96 reads per reader, 47 deliveries queued and applied plus 3 stored ignored, sandbox tickets end at `EXPECTED_STATUSES`, and every writer ticket ends IN_PROGRESS taken by its writer.
- **Negative controls.** A: two engines with a plain deferred `BEGIN` both read, then both write; one raises `database is locked` in under 5 s. B: a production session writes, sleeps 6 s and commits; a second writer fails with `database is locked` after waiting out busy_timeout.
- **Default suite and CI.** `markers` + `addopts = "-m 'not load'"`: the default run deselects the 3 load tests and `pytest -m load` selects them (A8 holds, so no `RUN_LOAD` gate was needed). CI step `Load test` runs `uv run pytest -m load -q src/tests/load` after `Tests`. `test_sqlite_supports_returning` checks SQLite 3.35 or newer.
- **Deploy script.** The GitHub env keys block sits between markers after the first-deploy block and its 0600 check. Under `umask 077` it adds a newline if the file lacks one, generates the secret into a variable, checks it is 64 hex characters, appends it, unsets it and logs only "added GITHUB_WEBHOOK_SECRET". `GITHUB_ORG=ulbi-project-group-12` is added the same way, and root 0600 is checked again. After `$DC up -d` (its failure is caught), `ulbi-tracker-migrate-1` must be `exited 0`, otherwise the script prints the migrate logs and dies with the rollback pointer. Then come the api health loop and a worker health loop (60 × 2 s, dies with the worker logs). Next to the `/mcp/` check, an unsigned POST to `/api/v1/github/webhook` through nginx must answer 401; a 503 dies as "GITHUB_WEBHOOK_SECRET missing" and any other code also dies.
- **Runbook.** New `deploy/README.md` sections "Worker and migrations" (the three roles, `$DC ps/logs/exec … src.worker.health/restart`, the heartbeat, exactly one worker, what a failed migrate means) and "GitHub" (URL, content type, the 7 events, ping 202 and what 401/503 mean, the secret by key name and piped from the box into `gh api … -F 'secret=@-'`, the sandbox caution with the smoke-test-ticket procedure, repo hook now and org hook after `gh auth refresh -s admin:org_hook`, the fine-grained `GITHUB_TOKEN` permissions table including Webhooks read/write for the sweep, `GITHUB_HOOK_ID` + `GITHUB_HOOK_SCOPE`, never the lead's personal gh token, and the Cloudflare note). Rollback now stops the api and the worker. `README.md` covers the local `python -m src.worker`, the load-test command, the dev compose services and the GitHub keys.

## Task Commits

1. **Task 1: load test, negative controls, CI step** - `a1d50b5` (test)
2. **Task 2: deploy script, its tests, runbook** - `d9432f2` (feat)

## Verification

- `pytest -m load -q src/tests/load`: 3 passed in 27.5 s (5 consecutive green runs after pacing)
- `pytest -q --collect-only src/tests/load`: "no tests collected (3 deselected)"
- Full backend suite: **1938 passed, 3 deselected** (117 s); ruff 0.17.2 check and format clean
- `test_deploy_worker.py` + `test_predeploy_snapshot.py` + `test_compose_worker.py`: 21 passed; `bash -n` clean
- RED proof for Task 2: against the pre-change `remote-install.sh` (`git show HEAD:`), 6 of the 8 new tests failed (only `bash -n` and the no-echo check passed, as expected)
- UI unchanged and still green: vitest 800/800 (77 files), `tsc -b` + vite build, ESLint
- Acceptance greps: guard `grep -q '^GITHUB_WEBHOOK_SECRET='` found; no `(log|echo|printf).*openssl` line outside the append; the migrate, worker and webhook lines found; all four runbook terms found; no `GITHUB_(TOKEN|WEBHOOK_SECRET)=<value>` in either README

### Local deploy-ordering dry run (handoff from 04-03)

Nothing touched production. `RELEASE=dry docker compose -f deploy/compose.yml config` resolves, with `migrate` and `worker` on `pull_policy: never` and both depending on `migrate: service_completed_successfully`. The env file is missing locally, which `config` reports as a warning. A scratch compose with the same dependency shape (`migrate` → `api` (healthcheck) + `worker` → `ui` on `service_healthy`, image-only and `pull_policy: never`, locally tagged images, Compose v5.6.1, Docker 29.9.2) gave these results:

| Scenario | `up -d` exit | Result |
|---|---|---|
| First deploy, migrate exits 1 | 1 | api, worker, ui `Created`, never started |
| Deploy ok | 0 | migrate finished at :04.06, worker started :04.16, api :04.22: migrate strictly first |
| Old stack running, new migrate exits 1 | 1 | old api, worker and ui **stopped and replaced** by new `Created` containers; tracker down |
| Timeline (6 s migrate) | — | the new containers are created and the old ones stopped *before* migrate even starts |

No image was pulled in any run. All dry-run containers and tags were removed afterwards.

## Decisions Made

See `key-decisions` in the frontmatter. The main ones: pacing in the load test, the 48 + 2 burst, catching the `compose up` error so the migrate logs show, and documenting that Compose recreates everything before `migrate`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug, in the test design] An unpaced load test failed on SQLite lock starvation, not on a long transaction**
- **Found during:** Task 1
- **Issue:** with writers and readers in tight loops (about 290 commits a second), random tasks (readers on their first auth query, writers, the worker's `prune` claim) failed with `database is locked` after 5 s. With instrumentation on every in-process engine, no transaction held the lock longer than 0.25 s. The cause is SQLite's busy handler: it backs off and is not fair, so a long waiter keeps losing to fresh callers.
- **Fix:** writers pause 0.1 s after each commit (an MCP call is a network round trip) and readers pause 0.2 s after each request. That is still about 935 commits in 20 s, roughly 100 times the real team's rate. The finding is written into the test docstring.
- **Files modified:** `api/src/tests/load/test_concurrency.py`
- **Commit:** `a1d50b5`

**2. [Rule 2 - Missing critical] `compose up` failure would exit under `set -e` before any diagnosis**
- **Found during:** Task 2 (local dry run). When `migrate` fails, `docker compose up -d` itself exits 1, so the planned "check the migrate exit code" step would never run.
- **Fix:** `RELEASE="$REL" $DC up -d --remove-orphans || up_rc=$?`, then the check requires `docker inspect` State.Status + ExitCode to be `exited 0` (a still-running container reports ExitCode 0), prints the logs and dies, and only then dies on any other `up` error.
- **Commit:** `d9432f2`

**3. [Rule 2 - Missing critical] Secret generation could write an empty key**
- **Issue:** a bare `printf … "$(openssl rand -hex 32)"` writes `GITHUB_WEBHOOK_SECRET=` when openssl fails, and later deploys would never repair it, because the key then exists.
- **Fix:** generate into a variable, require `^[0-9a-f]{64}$`, die otherwise, and add a newline first if the env file lacks a trailing one (otherwise the key would be glued onto the last line). Both cases are covered by `test_deploy_worker.py`.
- **Commit:** `d9432f2`

**4. [Scope note] The webhook burst targets dedicated sandbox tickets, not the writers' own tickets**
- The plan said to rewrite fixtures "to the writers' ticket ids". The writers' tickets have their own expected end state (IN_PROGRESS, taken). So the burst targets 11 seeded tickets mapped to the sandbox keys, whose final statuses are already pinned by `test_github_scenarios.EXPECTED_STATUSES`. That gives a stronger assertion: order-independent recompute under real concurrency.

**5. [Scope note] "All 50 deliveries done"**
- `ping`, `check_run` and another owner's push are stored as `ignored` by design and never become `done`. The test therefore requires 50 rows, 0 pending, 0 failed, `done` == the number answered `queued`, and `ignored` == the rest.

**6. [Scope note] The in-process Friday run may find the job already claimed**
- When the real clock is past this week's Friday 15:00 (as it was during execution, a Sunday), the worker process claims `friday_drafts` on its first tick. The in-process `run_due` at the frozen Friday 15:05 then runs only `prune`. The test requires no failed outcome and exactly one `done` `friday_drafts` row for the active cycle, whoever ran it.

**7. [TDD] Task 2 was written test and script together, not as separate RED and GREEN commits**
- The RED evidence was produced afterwards by running the new tests against `git show HEAD:deploy/scripts/remote-install.sh`: 6 of 8 failed. One `feat` commit holds both.

**Total deviations:** 3 auto-fixed (1 test design, 2 missing-critical in the deploy script) and 4 scope notes. No architectural change.

## Issues Encountered

- **RESEARCH A5 does not hold on Compose v5.6.1.** The old api is not kept serving while `migrate` runs: compose recreates (stops) the api, worker and ui first. Effects: every deploy is a short outage that lasts about as long as the migration plus startup (before Phase 4 the api migrated on start, so it was an outage then too). Nothing writes to the DB during the migration, which is safer for SQLite. A failed migration leaves the whole tracker down until a fix or a rollback. This is documented in the script comments, the die message and the runbook. **The orchestrator should expect this on the first Phase 4 deploy.** The droplet's compose version may differ, so `docker compose version` there is worth checking.
- **SQLite starvation ceiling:** above about 290 commits a second, a waiter can lose the lock for the full busy_timeout. This is far beyond a 9-person team. A fair in-process write queue would raise the ceiling, but that would be an architecture change and was not made.

## Known Stubs

None.

## Threat Flags

None. T-04-45, 46, 47, 48, 49 and 50 are mitigated as planned, plus the empty-secret and the `set -e` gaps above.

## User Setup Required

None for this plan. The lead's hook wiring, the optional `GITHUB_TOKEN`, `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE` follow `deploy/README.md` "GitHub" after the orchestrator's deploy.

## Next Phase Readiness

- The orchestrator's phase gate can run `pytest -m load`, then `deploy.sh --dry-run`, `deploy.sh`, the hook wiring and the smoke-test ticket from the runbook.
- 04-24 (docs) should carry the Compose behaviour into `docs/ARCHITECTURE.md` / ADR 0016 and fix CLAUDE.md's "the api command runs alembic upgrade head (until Phase 4)" line.

## Self-Check: PASSED

- FOUND: api/src/tests/load/__init__.py, api/src/tests/load/conftest.py, api/src/tests/load/test_concurrency.py, api/src/tests/test_deploy_worker.py
- FOUND: a1d50b5, d9432f2 (ancestors of HEAD)
