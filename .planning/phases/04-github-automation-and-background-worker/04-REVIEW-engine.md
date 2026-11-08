---
phase: 04-github-automation-and-background-worker
lane: engine
reviewed: 2026-11-08T08:05:14Z
depth: standard
files_reviewed: 25
files_reviewed_list:
  - api/alembic/versions/0012_github_and_worker.py
  - api/src/core/config.py
  - api/src/core/deps.py
  - api/src/core/enums.py
  - api/src/core/errors.py
  - api/src/core/github_keys.py
  - api/src/core/report_format.py
  - api/src/integrations/__init__.py
  - api/src/integrations/github_client.py
  - api/src/models/__init__.py
  - api/src/models/github.py
  - api/src/models/notification.py
  - api/src/models/scheduled_run.py
  - api/src/models/user.py
  - api/src/services/github_parser.py
  - api/src/services/github_service.py
  - api/src/services/notification_service.py
  - api/src/worker/__init__.py
  - api/src/worker/__main__.py
  - api/src/worker/health.py
  - api/src/worker/inbox.py
  - api/src/worker/jobs.py
  - api/src/worker/loop.py
  - api/src/worker/runners.py
  - api/src/worker/scheduler.py
findings:
  critical: 0
  warning: 7
  info: 8
  total: 15
status: issues_found
---

# Phase 4: Code Review Report (lane: engine)

**Reviewed:** 2026-11-08T08:05:14Z
**Depth:** standard, with cross-file checks along parser → github_service → ticket_service / log_event and worker loop / inbox / scheduler / runners → sessions and transactions
**Files Reviewed:** 25
**Status:** issues_found

## Summary

I read every listed file in full. For context I also read the callees: `ticket_service.update_ticket`, `event_logger.log_event`, `user_service.github_system_user` / `set_github_login`, `cycle_service` helpers, `report_service.create_missing_drafts` / `_active_users`, `core/db.py`, `alembic/env.py`, `deploy/compose.yml` (worker) and the scenario tests.

The status engine holds up under tracing. I found no Critical issue in it:
- `desired_status` / `unguarded_target` follow D-15 and D-16 as amended. The amendments are: only the unit that sees a PR go from open to closed-unmerged may move a ticket back, and a deleted driving branch still counts for IN_PROGRESS (ADR 0017).
- Replaying the same PR, branch, review or CI delivery makes no change. PR and branch snapshots do not depend on delivery order.
- Moves always go through `update_ticket` with `event_extra`, and are credited to a real `User` (the PR author, the pusher or `github`), never `actor_id=None`.
- The worker opens one fresh session per unit, runs no network I/O inside a transaction, and commits a network job's `running` claim before calling GitHub.
- Migration 0012 has no batch mode on tickets or comments. Its downgrade is ordered correctly: indexes are dropped before columns, and event-less rows are deleted before `event_id` becomes NOT NULL again.
- The HTTP client checks every path segment, never follows redirects, refuses `rel=next` links to another host and keeps the token out of every error and log line.

The real defects are at the edges:
- The CI dimension depends on delivery order and can get stuck at `pending`.
- One crafted `UL-000…` key poisons every delivery of its PR. The code comment says this case is guarded; it is not.
- The delivery sweep can be starved by permanently failing deliveries.
- Reconcile reads "repository not visible to the token" (404) as "branch deleted" or as a hard failure.
- Network jobs ignore SIGTERM.
- Network job runs record wrong `finished_at` times.

## Warnings

### WR-01: A CI fact that arrives before the PR link knows its head sha is dropped for good (CI depends on delivery order)

**File:** `api/src/services/github_service.py:1064-1066` (with `:578-593` and `api/src/worker/runners.py`/`apply_reconciled`)
**Issue:** `apply_ci_fact` only updates PR rows whose stored `head_sha` already equals the fact's sha (`if r.head_sha != fact.head_sha: continue`). It stores nothing for a sha it does not know yet. Two common cases lose the CI result for good:
- A developer pushes a branch, CI (`on: push`) completes, and only then opens the PR. The `check_suite`/`status` deliveries were processed while no PR row existed. The new PR row starts with `ci_state = "none"` (`base is None` → `_empty_checks`).
- A `synchronize` delivery is processed after the suite for the new head. Either it failed once (`next_pending` orders by attempts first) or the sweep redelivered it. `apply_pr_snapshot` then resets the row to `pending` with empty checks, and nothing ever sets it back.

As a result, a failing CI never notifies the assignees (D-17), the PR badge and Development panel show `none`/`pending`, and the Friday hint «CI падает» (D-27) is missing. Without `GITHUB_TOKEN` (the documented default deploy) nothing repairs it. `test_github_scenarios.py:595` asserts the drop ("not ours yet"), and the shuffle test at `:355` compares `_snapshot(run_keys)` without `full=True`, so the CI and review dimensions are never checked for order independence.
**Fix:** Keep CI facts by `(repo, head_sha)` instead of only on PR rows that already know the sha. The cheapest version uses the branch link that already carries `head_sha`:
```python
# apply_ci_fact: also match branch rows of the same repo+sha and store the checks there
rows = select(...).where(TicketGitLink.repo_full_name == fact.repo,
                         TicketGitLink.head_sha == fact.head_sha)  # kind pr OR branch
# apply_pr_snapshot, when base is None or the head changed: seed from a branch row
seed = await db.execute(select(TicketGitLink.checks_json).where(
    TicketGitLink.kind == "branch", TicketGitLink.repo_full_name == snap.repo,
    TicketGitLink.ref == snap.head_ref, TicketGitLink.head_sha == snap.head_sha).limit(1))
checks = seed or _empty_checks(snap.head_sha); ci_state = ci_state_for(checks)
```
A small `github_ci_facts(repo, head_sha, name, source, conclusion, updated_at)` table would also work. Then extend the shuffle test to compare `full=True`.

### WR-02: `ci_state` can stay `pending` forever, and reconcile cannot clear it

**File:** `api/src/services/github_service.py:585-591`, `:2106-2107`; `api/src/services/github_parser.py:522-523`
**Issue:** A new head sha sets `ci_state = "pending"` whenever the PR ever had CI (`_had_ci`). Some pushes never produce a completed suite or a status: a docs-only push under a `paths:` filter, `[skip ci]`, an app whose suite stays `queued`. On those PRs the badge says "CI pending" for good. Reconcile cannot fix it either. `ci_facts_from_rest` skips suites that are not completed and `total_count == 0` statuses, so `apply_reconciled` receives no facts and never touches the row ("with no check-suite facts the stored suites stay").
**Fix:** After a head change, keep `ci_state = "none"` until a fact for the new sha arrives. Or have reconcile replace the CI dimension wholesale when it fetched successfully:
```python
# apply_reconciled, per fetched PR (suites is not None, i.e. the token may read them)
checks = _empty_checks(snap.head_sha)  # then fold the fetched facts in
await db.execute(update(TicketGitLink).where(...kind=="pr", repo, pr_number)
                 .values(checks_json=checks, ci_state=ci_state_for(checks)))
```

### WR-03: The leading-zero guard in `_ids` does not work, so one crafted key poisons every delivery of a PR

**File:** `api/src/core/github_keys.py:35-48`
**Issue:** The comment says the length check stops "a hostile body" from tripping Python's int-from-string digit limit. But the check measures `d.lstrip("0")` while `int(d)` parses the whole string, and CPython counts leading zeros toward the 4300-digit limit. I verified it: `keys_in("UL-" + "0"*5000 + "1")` raises `ValueError: Exceeds the limit (4300 digits)`.

The bad text sits in the PR body. `pull_request` (edited, synchronize, closed …) and `pull_request_review` deliveries embed that body, so every one of them for that PR fails 5 times and ends `failed`. The PR's tickets never move, not even to DONE on merge. Resync-all's `apply_discovered` fails on the same text. A fork PR on a public org repo is enough to trigger it (forks are parsed before they are demoted to link-only).
**Fix:**
```python
def _ids(digits: Iterable[str]) -> set[int]:
    out: set[int] = set()
    for d in digits:
        d = d.lstrip("0") or "0"
        if len(d) > _MAX_DIGITS:
            continue
        n = int(d)
        ...
```
Or bound the regex itself: `UL-0*([0-9]{1,9})(?![0-9])`. Add the 5000-zero case to `test_github_keys.py`.

### WR-04: Permanently failing deliveries are redelivered every hour for 3 days and starve real misses

**File:** `api/src/worker/runners.py:480-505`
**Issue:** A guid qualifies when it has no 2xx attempt and every attempt is older than 30 minutes. A delivery our receiver refuses deterministically never gets a 2xx and never enters the inbox. Examples: 413 for a push over 5 MB, 400 `invalid_delivery`, 415. Each such delivery is redelivered about every second sweep until it leaves GitHub's 3-day window. Candidates are sorted oldest first and capped at `SWEEP_MAX_REDELIVERIES = 20`. So 20 such deliveries crowd out every newer, really missed delivery for up to 3 days, and each run also spends GitHub's secondary rate limit on them.
**Fix:** Skip guids whose last attempt got a deterministic client-error answer from us, and cap redeliveries per guid:
```python
_PERMANENT = {400, 413, 415}
newest = max(tries, key=lambda t: (t.delivered_at, int(t.id)))
if newest.status_code in _PERMANENT or sum(t.redelivery for t in tries) >= 3:
    continue
```

### WR-05: Reconcile treats a repository the token cannot see as "branch deleted" (or blocks the ticket)

**File:** `api/src/integrations/github_client.py:385-392`; `api/src/worker/runners.py:150-168`, `:244-248`
**Issue:** GitHub answers 404 both for a missing branch and for a repository the token cannot see. A fine-grained PAT scoped to selected repositories (D-24 recommends a fine-grained token) gets 404 for every other repository.
- `branch_exists` maps every 404 to `False`. `_apply_branch_existence` then writes every branch link of an unseen repo as `closed` with `updated_at=now` on each nightly run, and the Development panel shows live branches as "Deleted".
- For PRs, `GitHubNotFound` (code `github_unavailable`) from one linked PR fails the whole ticket. A one-ticket resync then always answers 502 "GitHub is not reachable right now", even when only one of several PRs moved or was deleted. A PR in a deleted or transferred repository blocks that ticket's reconcile for good.
**Fix:** Check repository access once per repo (`GET /repos/{repo}`; 404 → skip every link of that repo and log it) before reading branch 404s as deletions. In `_Fetcher._pr`, catch `GitHubNotFound` per PR and skip that PR, as is done for `InvalidRepoError`, instead of failing the ticket:
```python
except (InvalidRepoError, GitHubNotFound):
    log.warning("reconcile skipped %s#%s: not visible to the token", pr.repo, pr.number)
    return None
```

### WR-06: A network job ignores SIGTERM, so a deploy during the nightly reconcile ends in SIGKILL and a stale `running` claim

**File:** `api/src/worker/scheduler.py:362-377`, `:395-397`; `api/src/worker/runners.py:358-417`; `deploy/compose.yml:70`
**Issue:** D-02 and the loop docstring say SIGTERM finishes the current unit and exits 0. But `run_due` checks `stop` only between jobs. `_keeping_alive` waits for the whole network job: `github_reconcile` has a 600 s budget plus the writes. Neither `reconcile` nor `sweep_deliveries` receives `stop`. With `stop_grace_period: 30s`, Docker SIGKILLs the worker mid-reconcile: the exit code is 137, not 0, and the `scheduled_runs` row stays `running`. It is reclaimed only after `STALE_RUNNING` (30 min), as attempt 2 of 3. No inbox deliveries are drained during that time either.
**Fix:** Pass `stop` into the network runners and check it before each fetch and each per-ticket write unit, the same way `_apply_each` already checks the deadline. On stop, mark the run `done` with `incomplete` (or `failed` with "interrupted"), so the next tick does not wait 30 minutes:
```python
for ticket, unit in units:
    if stop.is_set() or (deadline is not None and clock() > deadline):
        result.incomplete = True
        break
```

### WR-07: Network job runs record the tick's start time as `finished_at`, which breaks `RETRY_AFTER` and the jobs view

**File:** `api/src/worker/scheduler.py:402-404`, `:356`
**Issue:** `_finish_network(..., now, ...)` writes `finished_at=now`, and `now` is the tick's start instant, which is also `started_at`. Every network run therefore shows `finished_at == started_at` in `GET /system/jobs` and on the `/github` page. A 10-minute reconcile that fails has `finished_at` 10 minutes in the past, so `finished_at <= now - RETRY_AFTER` is already true and the retry claims on the next tick. The 60 s back-off is skipped, and all three attempts can be used up in quick succession, for example with a token rejected at the end of the run.
**Fix:** Stamp the real finish instant:
```python
await _finish_network(session_factory, job.name, period_key, datetime.now(UTC), error=error)
```
Use `datetime.now(UTC)` likewise for `_record_failure` in `_run_db_job`. Leave `started_at` as the claim instant.

## Info

### IN-01: Equal-second snapshots are applied last-writer-wins, so order still matters inside one second

**File:** `api/src/services/github_service.py:546-547`, `:1072-1076`; `api/src/services/github_parser.py:53`
**Issue:** PR snapshots apply on `>=` the stored second, and CI entries do too (`fact.updated_at < current_at`). Two different states of one PR within the same second therefore end in whichever is processed last. Examples: `ready_for_review` and `converted_to_draft`, or `closed` and `reopened`. Pushes use `repository.pushed_at` (whole epoch seconds, repository-wide). `ready_at`/`requested_at` also keep the first value *seen*, not the earliest. This is documented and rare at team scale.
**Fix:** Break ties with the delivery's arrival order (`github_deliveries.id`, stored on the link as `gh_delivery_seq`), or accept it and note it in ADR 0017.

### IN-02: Fork PR authors and outside reviewers are queued as "unmapped org accounts"

**File:** `api/src/services/github_service.py:231-245`, `:321-335`
**Issue:** `apply_parsed` resolves (and captures) the PR author and the reviewer before the fork check in `apply_pr_snapshot`. On a public org repo, every outside contributor lands in the lead's "Unmapped GitHub accounts" prompt. D-21 is about org accounts.
**Fix:** Pass `capture=not snap.is_fork` when resolving the author of a fork PR.

### IN-03: Scheduled-job errors are stored as `repr(exc)` without the inbox's sanitising

**File:** `api/src/worker/scheduler.py:280`, `:400`
**Issue:** `inbox.describe_error` removes payload text and SQL parameters. The scheduler instead stores `repr(exc)`, which for SQLAlchemy errors includes `[SQL: …] [parameters: …]` (for example draft text). The lead can read it through `GET /system/jobs`. It contains no secrets (GitHub errors carry only code and status), but the policy is inconsistent.
**Fix:** Reuse `inbox.describe_error(exc)` (move it to a shared module) for `scheduled_runs.error`.

### IN-04: A key-flooded body produces an `IN (…)` with an unbounded number of bind variables

**File:** `api/src/services/github_service.py:342-347`
**Issue:** A 5 MB PR body or commit list can name hundreds of thousands of distinct `UL-n`. `_existing_ticket_ids` binds them all, which hits SQLite's variable limit (`too many SQL variables`) and poisons the delivery.
**Fix:** Cap the named ids per delivery (for example the first 200), or query in chunks of 500.

### IN-05: `find_ticket_keys` has the same int-digit crash (pre-existing, Phase 3)

**File:** `api/src/core/report_format.py:149-155`
**Issue:** `int(match.group(1))` on a key of more than 4300 digits raises `ValueError`. Report fields allow 50 000 characters, so saving a report with such a key returns 500 instead of 422 `unknown_ticket_keys`. This predates the phase but sits in a reviewed file and shares WR-03's cause.
**Fix:** Bound the digits (`UL-0*([0-9]{1,9})(?![0-9])`) in `TICKET_KEY_IN_TEXT`, which fixes both callers.

### IN-06: The worker calls private helpers of other services

**File:** `api/src/worker/jobs.py:59` (`report_service._active_users`); `api/src/worker/scheduler.py:104,112,123,131,140` (`cycle_service._tz`, `cycle_service._find`)
**Issue:** The adapter depends on underscore-private functions, so renaming them inside a service breaks the worker silently. `test_layering` does not catch it.
**Fix:** Expose `report_service.roster_members(db)`, `cycle_service.find_cycle(...)` and `cycle_service.team_tz()` as public functions.

### IN-07: The heartbeat reports healthy while every tick fails

**File:** `api/src/worker/loop.py:87-92`; `api/src/worker/health.py:68-78`
**Issue:** The heartbeat is written after every tick with `last_tick_ok`, but the healthcheck reads only the age. A worker whose DB steps all fail (a locked DB or a broken migration) stays "healthy" in compose and in `remote-install.sh`.
**Fix:** Optionally fail the healthcheck after N consecutive ticks with `last_tick_ok: false` (keep a counter in the file), or at least show `last_tick_ok` prominently on `/github`.

### IN-08: Small consistency gaps

**File:** `api/src/services/github_service.py:2171`; `api/src/integrations/github_client.py:269`; `api/src/worker/runners.py:159`; `api/src/services/github_service.py:568-573`
**Issue:**
- `token_configured()` tests `bool(settings.GITHUB_TOKEN)`, while `GitHubClient.maybe` strips it first. A whitespace-only token then shows "token configured" while every token job is off.
- `runners.py:159` logs `pr.repo` exactly when that value failed validation, against the "never repeats the value" note on `InvalidRepoError`.
- When a PR body mentions a manually linked ticket, the manual link's `drives` flips to False (the `ticket_id in link` branch). This is surprising after a lead ran `link_pr` on purpose.
**Fix:**
- Strip the token in a `field_validator`.
- Log a fixed message without the value.
- Keep `drives = prev.drives` when `prev.source == "manual"`, unless revert, fork or bot.

---

_Reviewed: 2026-11-08T08:05:14Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
