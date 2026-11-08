---
phase: 04-github-automation-and-background-worker
plan: 03
subsystem: infra
tags: [worker, scheduler, scheduled_runs, heartbeat, compose, sigterm, friday-report, prune]

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: ScheduledRun, GithubDelivery, notification_service.notify_user + REPORT_REMINDER, User.is_system"
  - phase: 04-github-automation-and-background-worker
    provides: "04-02: user_service.github_system_user; the report roster (_active_users) already excludes is_system"
provides:
  - "src/worker/scheduler.py: Job, JOBS (friday_drafts, prune), friday_due_at, friday_periods, run_due, RunOutcome, MAX_ATTEMPTS, RETRY_AFTER"
  - "src/worker/jobs.py: friday_drafts(db, *, cycle, now), prune(db, *, now), reminder_link"
  - "src/worker/loop.py: tick, TickResult, run_forever, main (SIGTERM/SIGINT -> stop)"
  - "src/worker/health.py: write_heartbeat, read_heartbeat, heartbeat_age, HEARTBEAT_MAX_AGE_SECONDS, main"
  - "python -m src.worker and python -m src.worker.health entry points"
  - "settings WORKER_TICK_SECONDS (5.0, 0 < x <= 60), WORKER_HEARTBEAT_PATH (/data/worker.heartbeat)"
  - "deploy/compose.yml: x-api-base anchor, migrate one-shot, worker service, api without alembic and with --workers 1"
  - "docker-compose.dev.yml: migrate + worker"
affects: [04-05, 04-12, 04-15, 04-18, 04-20, inbox-drain, network-jobs, deploy, runbook]

actuals:
  tokens: 14400
  tasks: 3
  commits: 5
plan_head_before: ce09cbf56a86773c152489c4429b809fc3ad17a6
plan_head_after: 9f6ac47cec15c5aa11bba777050cecafa72ce8de

tech-stack:
  added: []
  patterns:
    - "DB job claim: sqlite INSERT … ON CONFLICT(job, period_key) DO NOTHING RETURNING id as status done/attempts 1, work in the same session, one commit; failure -> rollback, then a fresh session upserts failed with attempts+1 (excluded.error / excluded.finished_at so UTCDateTime processing applies)"
    - "Retry claim: UPDATE … WHERE status='failed' AND attempts < 3 AND finished_at <= now - 60 s RETURNING id"
    - "Job periods return string keys; the run re-loads its rows in the claim session, so no ORM object crosses sessions"
    - "Worker tick steps are lambdas resolved at call time (monkeypatchable), each in try/except, heartbeat outside any session"
    - "Heartbeat: mkstemp in the same dir + os.replace; age from JSON ts, mtime fallback"

key-files:
  created:
    - api/src/worker/__init__.py
    - api/src/worker/__main__.py
    - api/src/worker/scheduler.py
    - api/src/worker/jobs.py
    - api/src/worker/loop.py
    - api/src/worker/health.py
    - api/src/tests/test_worker_scheduler.py
    - api/src/tests/test_worker_loop.py
    - api/src/tests/test_compose_worker.py
  modified:
    - api/src/core/config.py
    - deploy/compose.yml
    - docker-compose.dev.yml
    - .env.example

key-decisions:
  - "friday_periods considers the previous week's existing cycle on every tick (not only when its scheduled_runs row is missing) and leaves the decision to the claim: done -> skip, failed with attempts < 3 -> retry, absent -> catch-up. Same outcome as the plan for the absent/done cases, and a failed Friday run is still retried after the week rolls over"
  - "The Friday due time is checked for the previous cycle too: after a lead's early close the 'previous' cycle can be the current calendar week, whose Friday 15:00 has not come yet"
  - "run_due catches a job's due-rule exception, lets the other jobs run, then re-raises the first error so the tick records last_tick_ok false"
  - "Network-kind jobs are skipped by run_due for now; their running -> done claim lands with 04-12 as planned"
  - "health.main(path=None, now=None) takes optional arguments for in-process tests; the CLI form reads settings.WORKER_HEARTBEAT_PATH and imports nothing but config"
  - "A heartbeat exactly 60 s old is unhealthy (younger than 60 s is the healthy rule)"
  - ".env.example lists the worker keys commented out (`# WORKER_TICK_SECONDS=`): an uncommented empty value would fail float validation if someone copied the file to .env"
  - "Dev compose: migrate and worker use the api's image tag (skutickr-api:latest, pull_policy never) through an x-dev-api anchor; the worker has no --reload"
  - "Compose header and env comments avoid the word alembic so `grep alembic deploy/compose.yml` finds only the migrate command (acceptance criterion)"

patterns-established:
  - "Every worker module is an adapter: it commits; services stay flush-only and offline"
  - "A worker test drives scheduler.run_due / loop.tick directly with a pinned clock; one subprocess test covers the real process and SIGTERM"

requirements-completed: []
requirements-advanced: [REP-05, PLAT-06]

coverage:
  - id: D1
    description: "At Fri 14:59:59 MSK nothing runs; at 15:00:00 friday_drafts runs once for 2026-W46: drafts for every member without one, one report_reminder (event null, link /report) per member without a submission; lead, submitted member and system user get none; the bell REST lists and marks it read"
    requirement: REP-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_friday_job_drafts_and_reminds_each_member_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_a_system_user_row_is_never_reminded"
        status: pass
    human_judgment: false
  - id: D2
    description: "A second run, a later run the same day or a restart writes nothing (UNIQUE claim); an existing draft is never overwritten"
    requirement: REP-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_friday_job_drafts_and_reminds_each_member_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_an_existing_draft_is_not_overwritten"
        status: pass
    human_judgment: false
  - id: D3
    description: "A failing run rolls back drafts and reminders, records failed with attempts and a truncated error, retries no sooner than 60 s, stops after 3 attempts; a successful retry ends done"
    requirement: REP-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_a_failing_run_rolls_back_and_retries_at_most_three_times"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_a_retry_that_succeeds_ends_done"
        status: pass
    human_judgment: false
  - id: D4
    description: "Monday catch-up: a worker starting 2026-11-16 with no W46 row runs it once with link /report?cycle=2026-W46; W45 never"
    requirement: REP-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_scheduler.py#test_monday_catch_up_runs_last_week_once_and_never_older"
        status: pass
    human_judgment: false
  - id: D5
    description: "tick closes a due week with no request (carry-over once, successor active), a second tick changes nothing; a failing step is logged, sets last_tick_ok false and never stops the loop; a set stop skips the remaining steps"
    requirement: PLAT-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_tick_closes_a_due_week_once_with_no_request"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_a_failing_step_is_logged_and_never_stops_the_loop"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_worker_loop.py#test_a_set_stop_skips_the_remaining_steps"
        status: pass
    human_judgment: false
  - id: D6
    description: "api and worker sessions on one file DB running ensure_current concurrently close a due cycle exactly once"
    requirement: PLAT-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_api_and_worker_close_a_due_week_exactly_once"
        status: pass
    human_judgment: false
  - id: D7
    description: "Atomic JSON heartbeat; healthcheck exits 0 at 59 s, 1 at 61 s or missing; python -m src.worker writes it and exits 0 within 10 s of SIGTERM"
    requirement: PLAT-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_worker_loop.py#test_write_heartbeat_is_atomic_json"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_worker_loop.py#test_healthcheck_exit_codes"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_healthcheck_module_reads_the_setting"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_worker_process_writes_the_heartbeat_and_exits_0_on_sigterm"
        status: pass
    human_judgment: false
  - id: D8
    description: "prune (once per TEAM_TZ day) deletes done/ignored deliveries older than 30 days and scheduled runs older than 180 days, keeps pending/failed and newer rows"
    verification:
      - kind: integration
        ref: "api/src/tests/test_worker_loop.py#test_prune_keeps_the_inbox_small_once_a_day"
        status: pass
    human_judgment: false
  - id: D9
    description: "Compose topology: migrate one-shot, api and worker depend on service_completed_successfully, api exec-form with --workers 1 and no alembic, one worker with heartbeat healthcheck and 30 s grace, shared image/env/data, no replicas; dev compose has migrate + worker"
    requirement: PLAT-06
    verification:
      - kind: unit
        ref: "api/src/tests/test_compose_worker.py"
        status: pass
      - kind: other
        ref: "docker compose -f deploy/compose.yml config --no-env-resolution (resolved commands and depends_on checked)"
        status: pass
    human_judgment: false
  - id: D10
    description: "Real deploy ordering: compose runs migrate before recreating api, image-only services do not try to pull, a failed migration keeps api and worker down"
    requirement: PLAT-06
    verification: []
    human_judgment: true
    rationale: "Needs a docker compose up on the box or a local container stack (RESEARCH A5); planned for the 04-20 deploy dry run"

duration: 11min
completed: 2026-11-08
status: complete
---

# Phase 4 Plan 03: Worker, Scheduler and Compose Topology Summary

**There is now one background worker process, `python -m src.worker`, with its own compose service, plus a one-shot `migrate` step. Each tick, every 5 s, it closes a due week and runs the claimed `scheduled_runs` jobs: `friday_drafts` at Fri 15:00 MSK drafts every member's report and puts one bell reminder in front of each member who has not submitted, and a daily `prune` keeps the inbox small. After each tick it writes an atomic heartbeat, and SIGTERM stops it with exit 0.**

## Performance

- **Duration:** about 11 min
- **Started:** 2026-11-08T02:38:45Z
- **Completed:** 2026-11-08T02:49:31Z
- **Tasks:** 3 (5 commits: tracer feat, then RED test + GREEN feat for each TDD task)
- **Files modified:** 13

## Accomplishments

- **The Friday job (REP-05, backend side):**
  - It runs exactly once per cycle, and nothing runs at 14:59:59 MSK.
  - It catches up the previous week once, never older weeks.
  - A failing run is rolled back completely, then retried no sooner than 60 s later, at most 3 attempts in total.
  - Leads, members who already submitted and system users never get a reminder.
- **The week closes on time without traffic:** `tick` runs `ensure_current` in its own transaction before the jobs. When the api and the worker close the same week at the same moment, it closes exactly once.
- **Health and shutdown:**
  - The heartbeat is JSON `{ts, pid, last_tick_ok}`, written atomically.
  - `python -m src.worker.health` exits 0 while the heartbeat is younger than 60 s, and 1 when it is older or missing.
  - SIGTERM finishes the current unit of work, then the process exits 0. A subprocess test runs this against a migrated file DB.
- **Compose (PLAT-06 topology):**
  - The api, migrate and worker services share one `x-api-base` anchor.
  - `migrate` runs `alembic upgrade head` once, with `restart: "no"`, and `api` and `worker` both wait for it to succeed.
  - The api command is exec form with `--workers 1` and no longer runs alembic.
  - There is exactly one worker, with a heartbeat healthcheck and a 30 s stop grace period.
- **Tests:** the backend suite went from 1109 to 1142 passed tests: 27 new tests in the three new test files, plus 6 `test_layering` cases that now also cover the six `src/worker/` modules. Ruff is clean. The UI suite passes 636 tests in 70 files, and the build and lint are clean.

## Task Commits

1. **Task 1: Friday 15:00 MSK scheduler, drafts and reminders (tracer)**: `0699d9a` (feat)
2. **Task 2: Worker loop, heartbeat, SIGTERM, prune**: `7d75047` (test, RED), then `6f7292f` (feat, GREEN)
3. **Task 3: Compose migrate one-shot and single worker**: `3e02c26` (test, RED), then `9f6ac47` (feat, GREEN)

**Plan metadata:** recorded in the docs commit that adds this SUMMARY.

## Files Created/Modified

- `api/src/worker/__init__.py`: package docstring. The worker is an adapter that owns its commits; services stay flush-only and offline.
- `api/src/worker/scheduler.py`:
  - `Job` and the `JOBS` registry (`friday_drafts`, `prune`).
  - `friday_due_at` and `friday_periods`.
  - The claim, retry and failure-upsert logic, and `run_due`.
- `api/src/worker/jobs.py`: `friday_drafts`, `prune` and `reminder_link`.
- `api/src/worker/loop.py`: `tick`, `TickResult`, `run_forever`, and `main` with the SIGTERM/SIGINT handlers.
- `api/src/worker/health.py`: the heartbeat writer and reader, its age, and the healthcheck entry point.
- `api/src/worker/__main__.py`: `asyncio.run(main())`.
- `api/src/core/config.py`: the `WORKER_TICK_SECONDS` and `WORKER_HEARTBEAT_PATH` settings.
- `deploy/compose.yml`: the `x-api-base` anchor, the `migrate` and `worker` services, and the new api command.
- `docker-compose.dev.yml`: `migrate` and `worker` services (no `--reload` on the worker). The dev api no longer migrates.
- `.env.example`: names the worker keys, commented out, with their defaults in the comment.
- `api/src/tests/test_worker_scheduler.py` (8 tests), `test_worker_loop.py` (10 tests), `test_compose_worker.py` (9 tests).

## Decisions Made

See `key-decisions` in the frontmatter. The two that change behaviour:
- **Previous week on every tick:** the previous week's cycle is passed to the claim on every tick, and the claim decides what happens. A failed Friday run therefore still gets its retries after the week has rolled over.
- **Due time checked for both weeks:** the Friday 15:00 due time is checked for the previous cycle as well, because after an early close the "previous" cycle can be this calendar week.

**Reversibility (costly door, Task 3):** this compose topology is what `deploy.sh` and the box will run. Changing it later means another deploy-script and runbook change, and a second replica would run jobs twice that are idempotent only per period. The gate was off for this unattended run, so it was recorded here with no checkpoint. A structure test locks "no replicas, no scale".

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Scheduler tests had to filter by job once `prune` was registered**
- **Found during:** Task 2
- **Issue:** `prune` is due at any time of day, so it appeared in `run_due`'s outcomes and in `scheduled_runs` beside `friday_drafts`. That broke the exact-list assertions in the Task 1 tests.
- **Fix:** the `_run` and `_runs` helpers in `test_worker_scheduler.py` now filter to `friday_drafts`. `prune` has its own test in `test_worker_loop.py`.
- **Files modified:** `api/src/tests/test_worker_scheduler.py`
- **Committed in:** `6f7292f`

**2. [Rule 2 - Correctness] Due-time check on the previous cycle**
- **Found during:** Task 1
- **Issue:** the plan would run `friday_drafts` for the previous cycle whenever it had no row. After a lead's early close on a Thursday, that "previous" cycle is the current calendar week, so its drafts and reminders would go out before Friday 15:00.
- **Fix:** `friday_periods` keeps a cycle only when `now >= friday_due_at(cycle)`, for both cycles.
- **Committed in:** `0699d9a`

---

**Total deviations:** 2 auto-fixed (1 test-helper bug, 1 correctness guard)
**Impact on plan:** none on scope. Every acceptance grep and verify command passes.

## Issues Encountered

None. The tracer gate re-ran Task 1's `<verify>` end to end and it passed before expansion.

## Known Stubs

None. Network-kind jobs are skipped in `run_due` by design (the `kind != "db"` branch); 04-12 adds their claim.

## User Setup Required

None. No external service configuration is required, and nothing was deployed.

## Next Phase Readiness

- **04-05:** put the inbox drain first in `loop.tick`'s `steps` list.
- **04-12:** add the network-job claim to `scheduler.run_due`, and have `loop.main` open `GitHubClient.maybe`.
- **04-15:** renders the `report_reminder` bell row (`link` `/report` or `/report?cycle=<key>`).
- **04-18:** `JOBS`, `read_heartbeat`, `heartbeat_age` and `HEARTBEAT_MAX_AGE_SECONDS` are ready for the `/github` status page.
- **04-20:** must update
  - `remote-install.sh`: add a worker health wait, check the migrate exit code, and reword the snapshot comment, which still says the api runs `alembic upgrade head`.
  - The runbook, CLAUDE.md ("The api command runs `alembic upgrade head`… (until Phase 4)") and ADR 0016.
  - It should also confirm compose's recreate order and that `pull_policy: never` works on the box (D10).

## Self-Check: PASSED

- All 9 created and 4 modified files are present.
- Commits `0699d9a`, `7d75047`, `6f7292f`, `3e02c26` and `9f6ac47` are ancestors of HEAD.

---
*Phase: 04-github-automation-and-background-worker*
*Completed: 2026-11-08*
