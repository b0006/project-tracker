---
phase: 04-github-automation-and-background-worker
lane: engine
fixed_at: 2026-11-08T08:26:39Z
review_path: .planning/phases/04-github-automation-and-background-worker/04-REVIEW-engine.md
iteration: 1
findings_in_scope: 9
fixed: 9
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report (lane: engine)

**Fixed at:** 2026-11-08T08:26:39Z
**Source review:** `.planning/phases/04-github-automation-and-background-worker/04-REVIEW-engine.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 9 (WR-01..WR-07, plus IN-03 and IN-05 by request)
- Fixed: 9
- Skipped: 0
- Deferred (not in scope): IN-01, IN-02, IN-04, IN-06, IN-07, IN-08

**Verification:** all gates ran in the main checkout on `main` (`workflow.use_worktrees` was not used; the caller asked for direct commits on main):
- `cd api && .venv/bin/python -m pytest -q`: 1962 passed, 3 deselected.
- `uvx ruff@0.17.2 check .` and `uvx ruff@0.17.2 format --check .`: clean.
- `pytest -m load -q src/tests/load`: 3 passed (run after the last code commit).
- No route or schema changed, so OpenAPI and codegen were not needed.

Every fix has a regression test. The WR-01 / WR-02 / WR-05 tests were also checked to fail with the fix turned off (WR-01 by stubbing `_stored_ci_facts`).

## Fixed Issues

### WR-01: A CI fact that arrives before the PR link knows its head sha is dropped for good

**Files modified:** `api/src/services/github_service.py`, `api/src/tests/test_github_scenarios.py`
**Commit:** ddecf2d (together with WR-02; they share the `apply_pr_snapshot` CI block and the new `fold_ci_fact`)
**Applied fix:** I did not add a `github_ci_facts` table, because that would need migration 0013 and the lane's scope excludes Alembic. The inbox already keeps every handled `check_suite` / `status` payload for 30 days, so I used it instead. When `apply_pr_snapshot` creates a row or moves it to a new head sha, the new `_stored_ci_facts(db, repo, head_sha)` reads the `done` CI deliveries of that repo from the last 7 days (`CI_SEED_WINDOW`) whose payload contains the sha (escaped `LIKE`). It parses them with `github_parser.parse_delivery`, skips any it cannot read, and folds them in with the same newest-per-app/context rule (`fold_ci_fact`). If that changes `ci_state`, a `ci_changed` GIT_LINK event is written, and a failure notifies the assignees (D-17), the same as the live path. A replay does not reseed (same head), so it adds no events.
**Tests:**
- `test_ci_that_finished_before_the_pr_opened_is_kept_and_notifies`: the suite fails before the PR opens. The PR ends `failure`, the assignees get exactly one ping, and replaying the PR delivery or redelivering the suite adds nothing.
- `test_ci_for_another_sha_waits_for_its_head_and_a_new_head_resets_it` replaces the old "not ours yet" drop assertion: the early suite now applies at the synchronize.
- The sandbox shuffle test now also compares `_snapshot(..., full=True)` (CI and reviews). It fails without the fix.

### WR-02: `ci_state` can stay `pending` forever, and reconcile cannot clear it

**Files modified:** `api/src/services/github_service.py`, `api/src/worker/runners.py`, `api/src/tests/test_github_reconcile.py`, `api/src/tests/test_github_scenarios.py`
**Commit:** ddecf2d
**Applied fix:** I applied both of the reviewer's options:
1. A new head sha now sets `ci_state = "none"`, no longer `"pending"`, until a fact for that sha arrives (`_had_ci` removed). This covers the default deploy, which has no token.
2. `FetchedPr` gained `ci_complete` (true when check suites were readable; the runner sets it from `suites is not None`). When it is true, `apply_reconciled` calls the new `replace_ci`. That rebuilds the head's checks from GitHub's answer alone, updates every PR row at that head, and writes `ci_changed` events. When suites answer 403, the old fold-in behaviour stays.

**Tests:**
- `test_a_new_head_with_no_ci_yet_is_none_not_pending`
- `test_reconcile_replaces_a_stale_pending_ci_wholesale`: a stale `pending` status becomes `none` when GitHub reports no status and only a queued suite, and then `failure` once a failed suite exists, with `ci_changed` events `["none", "failure"]`.
- The existing `test_check_suites_403_keeps_the_stored_ci_state` still passes.

**Status:** fixed, requires human verification. The UI no longer shows "CI pending" between a push and its first CI result on GitHub Actions repos (`check_suite` arrives only on `completed`). `pending` now appears only from a commit status that says pending. The reviewer offered this trade-off; the lead should confirm it.

### WR-03: The leading-zero guard in `_ids` does not work

**Files modified:** `api/src/core/github_keys.py`, `api/src/core/report_format.py`, `api/src/tests/test_github_keys.py`
**Commit:** 858fb8b (together with IN-05; both use the new helper)
**Applied fix:** The new pure `report_format.key_number(digits, max_digits=)` strips leading zeros first, then checks the length, then calls `int()` on the significant digits only. `github_keys._ids` uses it. `UL-` followed by 5000 zeros and `1` is now ticket 1, which matches the existing leading-zero rule (`UL-007` is 7). Longer junk is dropped. The regex is unchanged, so the documented key semantics stay the same.
**Tests:** `test_keys_in` gained the cases `huge-leading-zeros-no-error` and `huge-zeros-then-too-long`. The new `test_leading_zero_flood_does_not_poison_a_pr` covers `pr_keys` and `commit_keys` with 5000- and 9000-zero keys.

### WR-04: Permanently failing deliveries are redelivered every hour for 3 days and starve real misses

**Files modified:** `api/src/worker/runners.py`, `api/src/tests/test_github_sweep.py`
**Commit:** 9409548
**Applied fix:** `sweep_deliveries` now gives up on a guid in two cases:
- Its newest attempt got one of our receiver's deterministic refusals, `SWEEP_PERMANENT_STATUSES = {400, 413, 415}`.
- It was already redelivered `SWEEP_MAX_REDELIVERIES_PER_GUID = 6` times. I picked 6 instead of the suggested 3 so that a guid survives about six hours of sweeps through an outage (corrected in R2 IN-03: a guid is redelivered about once an hour, because its own redelivery is younger than `SWEEP_QUIET` at the next sweep).

401 (a secret being rotated) and 503 (webhook disabled) stay eligible. `SweepResult.given_up` counts the skipped guids, and the log line includes the count.
**Tests:** `test_deterministic_refusals_and_worn_out_guids_never_crowd_out_new_misses` sets up 30 old 400/413/415 guids, one worn-out guid and one guid that was redelivered and then refused with 413. Only the 401, 503, 500 and 502 misses are redelivered: `eligible=4`, `given_up=32`.

### WR-05: Reconcile treats a repository the token cannot see as "branch deleted" (or blocks the ticket)

**Files modified:** `api/src/integrations/github_client.py`, `api/src/worker/runners.py`, `api/src/tests/test_github_reconcile.py`, `api/src/tests/test_github_client.py`
**Commits:** 8eac738, a57631b (adds `repo_visible` to the client's write-back guard test)
**Applied fix:**
- New read `GitHubClient.repo_visible(repo)` (`GET /repos/{repo}`): True on 200, False on 404/410, and any other error is raised.
- `_Fetcher._branch` trusts a branch 404 as a deletion only after `repo_visible` says the repo is visible. That call is made once per repo per run, and only when a branch 404s, so the common path costs no extra request. Otherwise the repo's branches are skipped with a warning.
- `_Fetcher._pr` now catches `GitHubNotFound` per PR, keeps the stored snapshot and goes on with the ticket's other links. A one-ticket resync with a deleted, transferred or invisible PR no longer answers 502.
- **`GitHubNotFound` itself is unchanged:** same class, same parent (`GitHubError`), same `code = "github_unavailable"`. The surface finding that MCP `link_pr` returns 502 for a missing PR still stands and belongs to the surface fixer. A suggested fix there: map `GitHubNotFound` to a 4xx (for example 422 `invalid_pr_url` or a new `pr_not_found`) in `api/src/mcp_server/tools/github.py`, or give `GitHubNotFound` its own code in `github_client.py` once the surface adapters handle it.

**Tests:**
- `test_branches_of_a_repo_the_token_cannot_see_are_not_marked_deleted`: branches stay open, the repo is asked once, and a real 404 closes them again once the repo is visible.
- `test_a_deleted_pr_is_skipped_and_the_ticket_still_reconciles`: 200, the ticket moves on the other PR, and the missing PR's stored row is unchanged.
- `test_repo_visible` (200, 404, 410) and `test_repo_visible_raises_for_a_rejected_token`.

### WR-06: A network job ignores SIGTERM

**Files modified:** `api/src/worker/errors.py`, `api/src/worker/runners.py`, `api/src/worker/jobs.py`, `api/src/worker/scheduler.py`, `api/src/tests/test_github_reconcile.py`, `api/src/tests/test_github_sweep.py`
**Commit:** d7e778b
**Applied fix:**
- `run_due` passes `stop` to the network jobs (`Job.run(..., stop=)`, then `jobs.github_reconcile` / `github_delivery_sweep`, then `runners.reconcile` / `sweep_deliveries`).
- The new `_until_stopped` races the network phases (discovery, the per-ticket fetches, the delivery listing, each redelivery) against `stop`. It cancels in-flight requests, so one slow 10 s request cannot outlast the 30 s grace period. `stop` is also checked before every per-ticket write and every discovered-PR write.
- On stop the runner raises the new `Interrupted` (in `worker/errors.py`). The scheduler records the run as `failed` with `Interrupted: the worker stopped before the run finished`, logged at INFO and not as an exception. The next worker then retries after `RETRY_AFTER` (one attempt used) and does not wait 30 minutes for a stale `running` row. Tickets already written stay committed.
- REST and CLI callers pass no event, so their behaviour is unchanged.

**Tests:**
- `test_sigterm_interrupts_the_nightly_reconcile_and_the_next_worker_retries`: SIGTERM arrives during a hung `GET /pulls/7`. `run_due` returns within 5 s, the row is `failed` with attempt 1, the ticket is untouched, and the retry two minutes later ends `done`, attempt 2, IN_REVIEW.
- `test_stop_between_ticket_writes_keeps_the_written_ones`
- `test_sigterm_mid_sweep_stops_redelivering_and_records_an_interrupted_run`
- `test_a_sweep_with_stop_already_set_sends_nothing`

### WR-07: Network job runs record the tick's start time as `finished_at`

**Files modified:** `api/src/worker/scheduler.py`, `api/src/tests/test_worker_scheduler.py`
**Commit:** 122b35b (together with IN-03; both change the same failure paths)
**Applied fix:** `_finished_at(now) = max(now, datetime.now(UTC))` is now stamped as `finished_at` for network runs that end `done` or `failed`, and for DB-job failures. The `max` keeps a test's or a caller's future `now` from producing a finish before the start. `_record_failure` now takes `started_at` (the claim instant) and `finished_at` separately, and refreshes `started_at` on a retry.
**Tests:**
- `test_a_long_failed_run_records_its_real_finish_and_waits_before_retrying[db|network]`: time-machine shifts 10 minutes inside the job. `finished_at` is `start + 10 min`, there is no retry 30 s after the finish, and the retry happens at `finish + RETRY_AFTER`.
- `test_a_network_run_that_succeeds_records_its_real_finish`

### IN-03: Scheduled-job errors are stored as `repr(exc)` without the inbox's sanitising

**Files modified:** `api/src/worker/errors.py` (new), `api/src/worker/inbox.py`, `api/src/worker/scheduler.py`, `api/src/tests/test_worker_scheduler.py`
**Commit:** 122b35b
**Applied fix:** I moved `describe_error` (and `ERROR_MAX_CHARS`) out of `inbox.py` into the new shared module `api/src/worker/errors.py`. A module of its own was needed because `inbox` imports `scheduler`, so the scheduler could not import from `inbox` without a cycle. `inbox` still exposes `describe_error`. Both scheduler failure paths now store `describe_error(exc)`: no `[SQL: …] [parameters: …]`, and still the GitHub error code.
**Tests:** The same parametrized test runs `SELECT :draft + no_such_column` with a secret parameter. The stored error contains `OperationalError` and `no_such_column`, and contains neither the parameter nor the word "parameters". The existing `test_a_failed_nightly_run_records_the_code_never_the_token` still finds `github_token_rejected`.

### IN-05: `find_ticket_keys` has the same int-digit crash

**Files modified:** `api/src/core/report_format.py`, `api/src/tests/test_report_format.py`, `api/src/tests/test_reports.py`
**Commit:** 858fb8b
**Applied fix:** `find_ticket_keys` now parses with `key_number`:
- Leading zeros are ignored before `int()`.
- A number of up to 32 significant digits is kept exactly, so `UL-1234567890` is still reported as typed.
- Anything longer becomes `_TOO_LONG = _MAX_ID + 1`, which is still a 422 `unknown_ticket_keys` (shown as `UL-1000000000`) and never a `ValueError`.

The regex is unchanged; the reviewer's bounded regex would have silently accepted 10+ digit keys that are a 422 today.

On the REST path the crash was not actually reachable: `SECTION_MAX = 4000` keeps any single key under CPython's 4300-digit limit. The pure function was unsafe, though, and is fixed for every caller.
**Tests:**
- `test_find_ticket_keys`: a 5000-zero padded key, `UL-1234567890`, and two oversized keys collapsing into one.
- `test_submit_validation`: a 3900-zero padded key submits, and a 3990-digit key is 422 `unknown_ticket_keys` with `keys == ["UL-1000000000"]`.

## Deferred (out of scope by request)

These Info items were left as they are:

- **IN-01:** equal-second last-writer-wins.
- **IN-02:** fork PR authors and outside reviewers are queued as unmapped accounts.
- **IN-04:** an unbounded `IN (…)` on a key-flooded body.
- **IN-06:** the worker calls private helpers of other services.
- **IN-07:** the heartbeat stays healthy while every tick fails.
- **IN-08:** the whitespace-only token check, the invalid-repo value in a log line, and the manual-link `drives` flip.

## Notes for other lanes

- **Surface fixer (MCP `link_pr`):** `GitHubNotFound` still carries `github_unavailable`, so the 502-for-a-missing-PR surface finding is still open. See WR-05 above for a suggested fix in `api/src/mcp_server/tools/github.py`.
- **Docs:** ADR 0017's "a new head sha resets CI" still holds. If ARCHITECTURE or the UI copy promises "CI pending" right after a push, it no longer matches WR-02; I found no such sentence.

---

_Fixed: 2026-11-08T08:26:39Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
