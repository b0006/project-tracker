---
phase: 04-github-automation-and-background-worker
plan: 12
subsystem: github-automation
tags: [github, reconcile, resync-all, delivery-sweep, worker, scheduler, cli, gh-06, d-22, d-23]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-11: runners.reconcile (scope, fetch with no session, per-ticket apply), ReconcileResult, fetch_pr; github_service.reconcile_scope / apply_reconciled / _settle"
  - phase: 04-github-automation-and-background-worker
    provides: "04-08: GitHubClient + maybe, error classes, the pinned public-method test"
  - phase: 04-github-automation-and-background-worker
    provides: "04-03/04-05: scheduler.Job(kind), JOBS, run_due(client=), loop.tick / run_forever / main, scheduled_runs"
provides:
  - "GitHubClient.list_open_pulls(repo); list_deliveries(scope, hook_id, *, since, org) -> list[HookDelivery]; redeliver(scope, hook_id, delivery_id, *, org); HookDelivery (id as str)"
  - "runners.reconcile gains clock= (injectable monotonic), resync-all open-PR discovery, a projected per-ticket budget check, a ticket pool under the request semaphore, distinct ticket counting"
  - "runners.OFFLINE_BUDGET_SECONDS = 600 (CLI + nightly); runners.SessionFactory (own alias, breaks the scheduler -> jobs -> runners cycle)"
  - "runners.sweep_deliveries(...) -> SweepResult{listed, eligible, redelivered, failed}; SWEEP_MAX_REDELIVERIES = 20, SWEEP_WINDOW = 3 d, SWEEP_QUIET = 30 min"
  - "github_service.apply_discovered(db, *, snap, now) -> list[TicketOutcome]; ReconcileScope.repos for resync all = every repo any stored link names"
  - "scheduler: network-job claim (running + commit -> work -> done/failed), STALE_RUNNING = 30 min reclaim, Job.enabled(client), run_due(keepalive=), half_hour_key(); jobs github_reconcile and github_delivery_sweep"
  - "loop.main opens GitHubClient.maybe(settings) once and passes it to every tick; tick passes the heartbeat writer as keepalive"
  - "CLI: python -m src.cli github-reconcile [--ticket UL-n] (SYSTEM, 600 s budget)"
  - "Settings GITHUB_HOOK_ID (digits or empty), GITHUB_HOOK_SCOPE ('' | org | repo:<owner>/<name>); .env.example: GITHUB_TOKEN=, GITHUB_HOOK_ID=, GITHUB_HOOK_SCOPE="
affects: [04-13, 04-14, 04-15, 04-16, resync-screen, system-jobs, deploy-readme]

actuals:
  tokens: 23500
  tasks: 2
  commits: 3
plan_head_before: 3663bace5db5c10733535929203a543f191b6267
plan_head_after: 526e486542fd29effe3d4ace7f5e16cb956313ac

tech-stack:
  added: []
  patterns:
    - "Network scheduled job: claim `running` and commit, run with no session open (the runner opens short ones), finish in a fresh session; a stale `running` row (30 min) is reclaimed; reclaims and retries count as attempts (max 3)"
    - "Long network job keeps the worker heartbeat fresh through a keepalive callback (every 15 s)"
    - "Paginated GitHub lists follow `Link rel=next` only to the API host (scheme, host, port), with a page cap; async generator closed with contextlib.aclosing"
    - "Injectable monotonic clock for budgets (never patch time.monotonic: asyncio uses it)"

key-files:
  created:
    - api/src/tests/test_github_sweep.py
  modified:
    - api/src/worker/runners.py
    - api/src/worker/scheduler.py
    - api/src/worker/jobs.py
    - api/src/worker/loop.py
    - api/src/integrations/github_client.py
    - api/src/services/github_service.py
    - api/src/cli.py
    - api/src/core/config.py
    - .env.example
    - api/src/tests/test_github_reconcile.py
    - api/src/tests/test_cli.py
    - api/src/tests/test_github_client.py

key-decisions:
  - "04-12: the budget check is projected: a ticket is not started when now + the slowest ticket so far would pass the deadline (15 s tickets, 40 s budget -> the third is not started), so the call ends inside the proxy timeout rather than starting a ticket at 39 s"
  - "04-12: discovery runs before the ticket fetch (one list call per repo, under the same semaphore); PRs the scope already covers are skipped; discovered PRs are applied after the tickets, one short transaction each; a listing error other than 401 skips that repo; tickets touched twice count once (first -> last move)"
  - "04-12: apply_discovered does not report tickets that were DONE or WONTFIX before (resync all leaves them out), though the snapshot is still stored on their links"
  - "04-12: resync-all scope.repos = every repo in ticket_git_links, so discovery still runs when all linked tickets are settled"
  - "04-12: the CLI and the nightly job use a 600 s budget (OFFLINE_BUDGET_SECONDS); the REST button keeps 40 s"
  - "04-12: the sweep redelivers oldest first (they leave GitHub's 3-day window first) through the guid's newest attempt id; a 401, a 403 or a rate limit ends the run, any other refused redelivery is counted and the rest go on"
  - "04-12: a crashed network run is reclaimed after 30 min only while attempts < 3 (a job that keeps killing the worker stops)"
  - "04-12: GITHUB_HOOK_SCOPE 'org' means the GITHUB_ORG org hook; the client takes the org name as a keyword"

requirements-completed: []

duration: 17min
completed: 2026-11-08
---

# Phase 4 Plan 12: Resync all, nightly reconcile, delivery sweep, CLI Summary

**Resync all now also lists every known repo's open PRs and links the ones whose delivery was lost. It stops starting tickets before the 40 s budget would run out. The worker runs the same reconcile every night after 03:00 MSK, and every 30 minutes it re-requests up to 20 failed hook deliveries. Both jobs commit their `running` claim before calling GitHub. Operators get `python -m src.cli github-reconcile`.**

## Performance

- **Duration:** ~17 min
- **Started:** 2026-11-08T04:39Z
- **Completed:** 2026-11-08T04:56Z
- **Tasks:** 2 (Task 1 tracer; Task 2 TDD RED → GREEN)
- **Files modified:** 13 (1 created)

## Accomplishments

- **Resync all (D-22):** with a token, the runner first lists each known repo's open PRs (`GET /repos/{o}/{r}/pulls?state=open&per_page=100`, `rel="next"` followed only to the API host, at most 10 pages). It then fetches the scope's tickets, up to `concurrency` at a time, with at most 4 requests in flight. Before each ticket starts it checks `clock() + slowest > deadline`. Writes happen after every fetch: one transaction per ticket, then one per discovered PR through `github_service.apply_discovered`. That function uses the same `apply_pr_snapshot` path as a delivery (`source: reconcile`, `via: reconcile`, credited to the PR author) and settles every ticket the PR touched.
- **Failures:** a per-ticket `GitHubUnavailable` / `GitHubRateLimited` (500, 429, 403 + `retry-after`) counts in `tickets_failed` and the run goes on. A 401 anywhere (discovery included) aborts before any write, because every fetch finishes before the first write.
- **CLI:** `github-reconcile [--ticket UL-n]` runs as `SYSTEM` inside `GitHubClient.maybe(settings)` and prints `checked N, moved M, failed F`, plus `, incomplete` and `, recompute only (…)` when they apply, then one line per move and per held ticket. Errors go through `_fail` (exit 1 with the code).
- **Scheduler network jobs:** `github_reconcile` runs once per `TEAM_TZ` date from 03:00, only with a client. `github_delivery_sweep` runs once per UTC half-hour (`2026-11-11T09:30Z`), only with a client plus `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE`. Each run claims `running` and commits before GitHub is called (a test checks the committed row from inside the fake GitHub), works with no session open, then ends `done` or `failed` (error = `repr`, code and status only).
- **Delivery sweep (D-23):** `sweep_deliveries` lists deliveries newest first by cursor and stops at the first page holding one older than 3 days. It groups attempts by guid and keeps a guid only if it has no 2xx attempt and no attempt in the last 30 min. One short read drops the guids already in `github_deliveries`. Up to 20 POSTs to `…/deliveries/{id}/attempts` follow, oldest first. Ids stay exact strings (`3852794686070587401` tested). Repo and org hook paths are both supported; every path segment is checked before any request.
- **Settings:** `GITHUB_HOOK_ID` takes ASCII digits or empty; `GITHUB_HOOK_SCOPE` takes `''`, `org` or `repo:<owner>/<name>` (GitHub's character limits). Errors are clear and never repeat the value. `.env.example` lists the three keys with no values.
- `loop.main` opens one client for the process (it logs once when there is no token) and passes it to every tick.

## Task Commits

1. **Task 1 (tracer): resync all inside the proxy timeout, plus the CLI.** `4c6129d` feat(04-12): a lead resyncs every open ticket with links inside the proxy timeout, and an operator can run it from the CLI
   - Tracer gate (interactive, end-of-phase, automated-only verify): I re-ran the `<verify>` commands before expanding: the three listed files gave 142 passed, the full suite 1676 passed, ruff was clean.
2. **Task 2 (TDD): nightly reconcile and delivery sweep.**
   - RED `69acfd8` test(04-12): the worker must resync nightly and re-request the deliveries GitHub failed to send (RED)
   - GREEN `526e486` feat(04-12): the worker resyncs nightly and re-requests the deliveries GitHub failed to send

## TDD Gate Compliance

- **Task 2:** RED → GREEN. In the RED commit, 30 tests failed and 7 errored for the intended reasons: no `GITHUB_HOOK_ID` / `GITHUB_HOOK_SCOPE` settings, no `list_deliveries` / `redeliver` / `sweep_deliveries`, and no network jobs in `JOBS`. The trivially-true "not due without a token" case passed. After GREEN all of them pass. No refactor commit.
- **Task 1** is the tracer. Its tests were written with the implementation and committed together, with no separate RED commit (see Deviations).

## Verification

- `test_github_reconcile.py`: **37 passed** (24 from 04-11, plus discovery, a discovery listing failure, the budget with a fake clock, a generous budget, max 4 in flight, distinct counting, the failed ticket at 500/429/403 rate-limit, and 4 nightly-job cases: not due without a token, once a night after 03:00 with `running` committed before the fetch, reclaim after 30 min but not at 10, failed with a code-only error and then a retry).
- `test_github_sweep.py`: **36 passed** (filters and paging stop, the cap of 20 oldest first, the org path, ids beyond 2^53, 401 not echoed, a refused redelivery counted, 5 unsafe paths refused before any request, the job's half-hour period, the job needing hook settings and a token, settings validation, the keepalive during a slow job, `loop.main` handing over one client).
- `test_github_client.py`: **97 passed** (+5 `list_open_pulls`: next link, off-host link refused, 10-page cap, error mapping without the body, repo checked first; the pinned method list now adds `list_open_pulls`, `list_deliveries`, `redeliver`).
- `test_cli.py`: **13 passed** (+4: recompute-only counts on an empty and a seeded DB, `invalid_ticket_key`, `not_found`, and the fetched path in-process crediting the PR author). The subprocess env now sets `GITHUB_TOKEN=""`, so a developer's `api/.env` can never send a CLI test to GitHub.
- The scheduler, loop and settings-guard suites pass unchanged.
- **Full backend suite: 1716 passed**, 4 pre-existing warnings. `uvx ruff@0.17.2 check .` and `format --check` pass (174 files).
- **UI:** vitest 652 passed (71 files). No route or schema changed; re-exporting `api/openapi.json` gives no diff, so codegen was not needed.
- Acceptance greps all match: `@app.command("github-reconcile")`, `def list_open_pulls`, `incomplete` in runners, both job names in `scheduler.py`, `SWEEP_MAX_REDELIVERIES = 20`, the three `.env.example` keys with nothing after `=`, and `GitHubClient.maybe` in `loop.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Worker heartbeat during long network jobs**
- **Found during:** Task 2
- **Issue:** The compose healthcheck calls the worker unhealthy once the heartbeat is 60 s old. A nightly reconcile with a 600 s budget runs inside one tick, so the worker would look dead during every nightly run.
- **Fix:** `run_due(keepalive=)`. While a network job runs, `_keeping_alive` calls it every `KEEPALIVE_SECONDS` (15 s), and `loop.tick` passes the heartbeat writer. Covered by `test_a_long_network_job_keeps_the_heartbeat_fresh`.
- **Commit:** 526e486

**2. [Rule 2 - Missing critical] Pagination links stay on the API host**
- **Issue:** Following `Link rel="next"` as given would send the `Authorization` header wherever the link points.
- **Fix:** `_next_url` accepts only a link with the same scheme, host and port as `api.github.com`; anything else is `GitHubUnavailable`. Pages are capped at 10 for pulls and 30 for deliveries.
- **Commit:** 4c6129d (pulls), 526e486 (deliveries)

**3. [Rule 3 - Blocking] Import cycle scheduler → jobs → runners → scheduler**
- **Issue:** The jobs now call the runners, and the runners imported `SessionFactory` from the scheduler.
- **Fix:** The runners define their own `SessionFactory` alias.
- **Commit:** 526e486

**4. [Rule 1 - Bug] Resync-all discovery when every linked ticket is settled**
- **Issue:** `ReconcileScope.repos` came only from the in-scope tickets' links. With every linked ticket DONE, no repo was listed and a lost-delivery PR for a new ticket was never found.
- **Fix:** For resync all, `repos` is every distinct repo in `ticket_git_links`.
- **Commit:** 4c6129d

**5. [Process] Task 1 had no separate RED commit**
- Task 1 is `type="tracer"` with `tdd="true"`. Its tests and implementation went into one commit, and the tracer gate re-ran `<verify>` before Task 2. Task 2 followed RED → GREEN.

### Interpretation choices (YOLO, recommended option)

- "The third ticket is not started" with 15 s tickets and a 40 s budget only holds if the check is projected. A plain `now > deadline` check would start the third ticket at 30 s, so the check is `now + slowest > deadline`.
- `tickets_checked == 3` in the discovery case counts distinct tickets: two linked tickets plus one found only through the discovered PR. The DONE ticket is not checked.
- Redelivery goes oldest first, and "redeliver" uses the guid's newest attempt id.
- A crashed run left `running` is reclaimed only while `attempts < 3`, the same cap as retries.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat register. The sweep's redelivery POST is the planned GitHub write (T-04-29: only guids missing from the inbox, with no 2xx attempt and no attempt in the last 30 min, at most 20 per run). T-04-25 is covered by `Semaphore(4)` (tested at exactly 4 in flight), the projected 40 s budget with `incomplete`, and the cap of 20. T-04-SC: no package added and `uv.lock` is untouched.

## Next Phase Readiness

- 04-13 (UI): the resync screen can show "Missed deliveries are recovered only by resync." when `GITHUB_HOOK_ID` or `GITHUB_HOOK_SCOPE` is empty (D-23). The `GET /system/jobs` last-run rows now include `github_reconcile` and `github_delivery_sweep`.
- Deploy README (later plan): document `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE`. The token needs Webhooks read/write for the sweep (RESEARCH §Permissions). The worker needs no compose change because it shares the env file.
- Known limitation: on SIGTERM, a running nightly reconcile is not interrupted. If docker kills it, the `running` row is reclaimed after 30 min on a later tick.

## Self-Check: PASSED
