---
phase: 04-github-automation-and-background-worker
plan: 18
subsystem: api
tags: [github, worker, status, jobs, deliveries, unmapped, d-07, d-09, d-21, d-23, d-24, gh-06, gh-07, plat-06, rest]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: GithubDelivery, GithubUnmappedAccount, ScheduledRun; 04-03: worker.health read_heartbeat, scheduler JOBS; 04-06: resolve_actor + unmapped upsert; 04-12: github_reconcile / github_delivery_sweep jobs; 04-16: user_service.set_github_login"
provides:
  - "GET /api/v1/github/status (get_github_status): org, webhook/token/sweep booleans, worker {age_seconds, last_tick_ok}, queue {pending, failed}, unmapped_count, last_delivery"
  - "GET /api/v1/system/jobs (list_system_jobs): every registered job, enabled, off_reason needs_token | needs_token_and_hook, last_run"
  - "GET /api/v1/github/deliveries?limit=1..20 (list_github_deliveries): newest first, no payload"
  - "GET /api/v1/github/unmapped, POST /github/unmapped/{account_id}/map (UserResponse), POST /github/unmapped/{account_id}/dismiss (204)"
  - "github_service: status, GithubStatusView, worker_health, token_configured, sweep_configured, JobSpec, job_states, recent_deliveries, levenshtein, suggest_users, list_unmapped, UnmappedAccountView, map_unmapped, dismiss_unmapped, UnmappedAccountNotFoundError (404 unmapped_account_not_found)"
  - "scheduler.Job.needs: 'token' | 'token_and_hook' | None"
  - "Schemas: WorkerHealth, QueueCounts, LastDelivery, GithubStatusResponse, JobRun, JobState, DeliveryRow, UnmappedSuggestion, UnmappedAccountRow, MapUnmappedRequest"
  - "Generated hooks: useGetGithubStatusQuery, useListSystemJobsQuery, useListGithubDeliveriesQuery, useListUnmappedAccountsQuery, useMapUnmappedAccountMutation, useDismissUnmappedAccountMutation"
affects: [04-19, 04-21, 04-23, architecture-doc, claude-md]

actuals:
  tokens: 19800
  tasks: 3
  commits: 6
plan_head_before: 78fa10d6e42738ffd103d87026842d92fb56a275
plan_head_after: 1dd793467cf43f3b6d67983ec77572ce9310b4f9

tech-stack:
  added: []
  patterns:
    - "Adapter feeds the service what lives in the worker package: the status handler reads the heartbeat file, the jobs handler turns scheduler.JOBS into JobSpec(name, needs); github_service never imports src/worker/"
    - "Latest row per group in one query: row_number() over (partition by job order by started_at desc, id desc) joined back on id"
    - "Lead-only writes on a row id in the authz matrix: LEAD_ONLY_REST_BY_ID with MISSING_ID (member 403 forbidden before any lookup, lead 404 with the row's code)"

key-files:
  created:
    - api/src/tests/test_github_status.py
    - api/src/tests/test_github_unmapped.py
  modified:
    - api/src/services/github_service.py
    - api/src/schemas/github.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/github.py
    - api/src/worker/scheduler.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Job prerequisites live on the scheduler registry as Job.needs ('token' / 'token_and_hook'); the off_reason is computed from the settings (token_configured, sweep_configured), so the jobs view and the status flags use one rule"
  - "The sweep's off_reason stays needs_token_and_hook whenever any of the token, GITHUB_HOOK_ID or GITHUB_HOOK_SCOPE is missing (the reason names the whole prerequisite)"
  - "A heartbeat whose ts is missing or unreadable reports age_seconds null (with last_tick_ok if present); a ts in the future reports 0"
  - "Suggestion tiers: exact token (whole login / username, or a name token; tokens of 2+ letters), then prefix or substring either way (3+ letters) or a shared prefix of 4+ letters, then Levenshtein <= 2 on tokens of 4+ letters; ties by casefolded name then id"
  - "map_unmapped deletes the row before calling set_github_login (so its own unmapped binding cannot pick the row up), then binds the account's numeric id; a case-only match onto a user with another bound id rebinds to the mapped account (the lead's explicit choice)"
  - "Mapping onto a user id that another user already holds as github_user_id is 409 github_login_taken; a missing target user is 404 not_found"
  - "Map and dismiss go into a new LEAD_ONLY_REST_BY_ID list rather than LEAD_ONLY_REST, whose lead case must be < 400 (a MISSING_ID lead call is a 404)"

patterns-established:
  - "Status payloads carry booleans and counts only; the test asserts the throwaway secret, token, hook id and heartbeat path are absent from the response text"

requirements-completed: []

duration: 12min
completed: 2026-11-08
---

# Phase 4 Plan 18: Lead GitHub status, jobs, deliveries and unmapped accounts (REST) Summary

**The lead can see through the REST API whether the worker is alive and what is configured: webhook, token and sweep, as booleans only. They also see how the inbox looks, each scheduled job's last run (or why the job is off) and the last 20 deliveries. They can list unknown GitHub accounts with up to 3 likely teammates and map or dismiss each one in one call. Past activity stays credited to GitHub.**

## Performance

- **Duration:** about 12 min
- **Started:** 2026-11-08T06:13:30Z
- **Completed:** 2026-11-08T06:25Z
- **Tasks:** 3 (each TDD: a RED commit, then a GREEN commit)
- **Files modified:** 10 (2 created)

## Accomplishments

- `GET /github/status`. The handler reads `health.read_heartbeat(settings.WORKER_HEARTBEAT_PATH)`, and `github_service.status` checks `require_lead` first. It counts pending and failed deliveries in one grouped query, finds the newest delivery (a ping counts) and counts the undismissed unmapped accounts. Configuration is reported as `bool(...)` only. The worker age is whole seconds, rounded down and never negative, and it is null without a heartbeat.
- `GET /system/jobs` lists the four jobs in registry order (`friday_drafts`, `prune`, `github_reconcile`, `github_delivery_sweep`). Each job shows `enabled`, `off_reason` and the newest run by `started_at`. The run error is capped at 500 characters.
- `GET /github/deliveries` uses `limit` from 1 to 20 (default 20; 0 or 21 is 422) and returns the newest rows first. It returns `delivery_id` as a string and never the payload.
- The unmapped prompt: `GET /github/unmapped` returns undismissed accounts with the newest `last_seen` first, each with `suggestions [{user_id, name, username, github_login}]`. Map sets the handle and the numeric id, then deletes the row. Dismiss sets `dismissed_at`. A missing, mapped or dismissed id is 404 `unmapped_account_not_found`, and members get 403 before any lookup.
- An end-to-end test runs a delivery from an unknown account (credited to GitHub, row queued), then the lead maps it to bob. The earlier STATUS_CHANGE is still credited to GitHub, and the next delivery from the same account is credited to bob and is not queued again. After a dismiss, later deliveries refresh `last_seen`, but the row stays hidden.

## Task Commits

1. **Task 1 (tracer): GitHub status.** RED `b5e81de`, GREEN `6126c07`. The tracer gate re-ran the listed suites (208 passed), the full suite (1876 passed), ruff and export/codegen/build before expanding.
2. **Task 2: jobs and recent deliveries.** RED `dd3e5b9`, GREEN `42e6afb`.
3. **Task 3: unmapped accounts with suggestions, map, dismiss.** RED `11f9255`, GREEN `1dd7934`.

## Verification

- Backend: `pytest -q` gives **1928 passed** (4 warnings, all pre-existing). `ruff@0.17.2 check` and `format --check` are clean (180 files).
- Contract: the export and codegen are committed, and a re-run leaves `git diff --exit-code` clean.
- UI: `npm --prefix ui run build` passes. `npm --prefix ui test` gives **763 passed** (75 files). `npm --prefix ui run lint` is clean.
- Acceptance greps: all six routes are in `api/v1/github.py`. `github_service.py` has no `src/worker` import, no `UPDATE activity_events` and no `ActivityEvent.actor_id ==`. The schemas have no `GITHUB_TOKEN` or `GITHUB_WEBHOOK_SECRET` field. `/github/unmapped` appears 3 times in `test_authz_matrix.py`. All six generated hooks are present.
- No GitHub call, no deploy. The secret, token and hook id in the tests are throwaway strings.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `Job.needs` added to the scheduler registry**
- **Found during:** Task 2
- **Issue:** The registry exposed each prerequisite only as an `enabled(client)` callable. The adapter could not tell `needs_token` from `needs_token_and_hook` without calling it with a fake client.
- **Fix:** Added a `needs: Literal["token", "token_and_hook"] | None = None` field to `Job` and set it on the two GitHub jobs. `scheduler.py` was not in the plan's file list. The run loop does not change.
- **Files modified:** api/src/worker/scheduler.py
- **Commit:** 42e6afb

**2. [Rule 1 - Test contract] Map and dismiss are in a separate matrix list**
- **Found during:** Task 3
- **Issue:** The plan says to add map and dismiss to `LEAD_ONLY_REST` with `MISSING_ID`. That list's `test_lead_is_allowed_on_rest` requires the lead call to return < 400, but a lead call with a missing id is 404.
- **Fix:** Added `LEAD_ONLY_REST_BY_ID` (method, path, body, code) and a test that checks a member gets 403 `forbidden` before the lookup and a lead gets 404 `unmapped_account_not_found`. `GET /github/unmapped` stays in `LEAD_ONLY_REST`.
- **Files modified:** api/src/tests/test_authz_matrix.py
- **Commit:** 11f9255

**3. [Rule 1 - Spec reading] `petra.dev` also suggests Ivan Petrov**
- **Found during:** Task 3 (my own RED table)
- **Issue:** The 4-letter shared-prefix rule that puts Petra second for `ivan-petrov` (via `petr`) also matches `petra` with `petrov`.
- **Fix:** I updated the expected value in the table to `["Petra", "Ivan Petrov"]`: the exact match comes first and the prefix match second.
- **Commit:** 11f9255

## Known Stubs

None.

## Threat Flags

None. The new surface is the six lead-only routes from the plan's threat model (T-04-34, T-04-40, T-04-43). Each one calls `require_lead` first in the service, and the status, jobs and delivery responses carry only booleans, counts and inbox metadata.

## Self-Check: PASSED

- FOUND: api/src/tests/test_github_status.py, api/src/tests/test_github_unmapped.py
- FOUND commits: b5e81de, 6126c07, dd3e5b9, 42e6afb, 11f9255, 1dd7934
