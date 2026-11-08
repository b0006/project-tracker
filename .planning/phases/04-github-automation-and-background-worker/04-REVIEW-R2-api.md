---
phase: 04-github-automation-and-background-worker
lane: R2-api
reviewed: 2026-11-08T09:30:00Z
depth: standard
diff_base: b956f49
files_reviewed: 31
files_reviewed_list:
  - .github/workflows/ci.yml
  - CLAUDE.md
  - _docs/MIGRATIONS.md
  - api/src/api/v1/users.py
  - api/src/core/errors.py
  - api/src/core/github_keys.py
  - api/src/core/report_format.py
  - api/src/integrations/github_client.py
  - api/src/mcp_server/tools/github.py
  - api/src/services/github_service.py
  - api/src/tests/test_ci_contract.py
  - api/src/tests/test_deploy_worker.py
  - api/src/tests/test_github_client.py
  - api/src/tests/test_github_invite.py
  - api/src/tests/test_github_keys.py
  - api/src/tests/test_github_reconcile.py
  - api/src/tests/test_github_scenarios.py
  - api/src/tests/test_github_sweep.py
  - api/src/tests/test_mcp_github.py
  - api/src/tests/test_report_format.py
  - api/src/tests/test_reports.py
  - api/src/tests/test_worker_scheduler.py
  - api/src/worker/errors.py
  - api/src/worker/inbox.py
  - api/src/worker/jobs.py
  - api/src/worker/runners.py
  - api/src/worker/scheduler.py
  - deploy/README.md
  - deploy/scripts/remote-install.sh
  - docs/ARCHITECTURE.md
  - docs/adr/0016-worker-container-and-migrate-one-shot.md
findings:
  critical: 0
  warning: 3
  info: 8
  total: 11
status: issues_found
---

# Phase 4: Code Review Report (R2, lane: api, deploy, docs)

**Reviewed:** 2026-11-08T09:30:00Z
**Depth:** standard. Scope is the diff `b956f49..HEAD`. To trace behaviour I also read `github_service.inbox_row` / `process_delivery` / `apply_parsed`, `github_parser.ci_facts_from_rest`, `github_client.check_suites` / `combined_status`, `worker/loop.py`, `jobs.prune`, `report_service` key validation, `core/ticket_keys.py`, `core/config.py` (secret guard), `deploy/compose.yml`, `deploy/cron/ulbi-tracker-backup`, `deploy/scripts/deploy.sh` and migration 0012.
**Files Reviewed:** 31
**Status:** issues_found

## Summary

All 13 R1 Warnings in scope (engine WR-01..WR-07, surface WR-01..WR-06) are fixed as claimed, and so are the Info items the fixers took on (engine IN-03 and IN-05, surface IN-02, IN-03, IN-04 and IN-07). I found no Critical issue. The fixes introduced three new Warnings:

1. **The CI backfill makes the timeline and the D-17 failure ping depend on delivery order again.** The seeded state is compared with the old head's `ci_state`, not with the reset `none` that the live path compares against.
2. **`replace_ci` drops the newest-wins guard.** A REST or CLI resync can overwrite a CI fact that the worker applied while the resync was fetching.
3. **The new rollback recipe flips `current` / `release.env` back even when the older release's `up` failed.** That breaks the next recipe, which relies on `current` still naming the failed release.

Checks that hold up:

- **SIGTERM cancellation.** `_until_stopped` cancels and reaps the inner task. `fetcher.discard()` now also cancels the `repo_visible` tasks. `_check_stop` sits outside the per-unit `try`, so `Interrupted` is never counted as a failed ticket. The sweep's `except GitHubError` does not swallow it.
- **Leading zeros in keys.** Handling is consistent with the existing `UL-007 == 7` rule and cannot alias a different ticket. Oversized report ids never reach SQLite (`queryable` filter, `report_service.py:308`).
- **`link_pr`.** `except GitHubNotFound` comes before `except GitHubError`, `NotFoundError(code, detail)` matches `AppError.__init__`, and `_actor` returns `User`.
- **Secret preflight.** It never echoes the value: it is read with `sed` from the file, not from argv, and there is no `set -x`.
- **Release names.** `REL` carries a timestamp (`deploy.sh:44`), so every deploy's `up` recreates the ui and nginx re-resolves `api`.

## R1 verdicts

| R1 finding | Verdict | Notes |
|---|---|---|
| engine WR-01 CI before PR link dropped | **fixed** | `_stored_ci_facts` + seeding in `apply_pr_snapshot`. Replaying the same head does not reseed. See new WR-01 (the events and the ping still depend on order) and IN-01 (cost). |
| engine WR-02 stale `pending` | **fixed** | A new head resets to `none`. `replace_ci` runs on `ci_complete`. See new WR-02 (a race with a live delivery). |
| engine WR-03 leading-zero guard | **fixed** | `key_number` strips zeros before `int()`. `int()` never sees more than 9 digits. |
| engine WR-04 sweep starvation | **fixed** | Permanent statuses and a per-guid cap. See IN-03. |
| engine WR-05 invisible repo = deleted | **fixed** | `repo_visible` is asked once per repo, lazily. `_pr` skips on `GitHubNotFound`. See IN-02 (the catch is too wide). |
| engine WR-06 SIGTERM ignored | **fixed** | See IN-04 (an interrupt uses up a retry attempt). |
| engine WR-07 `finished_at` | **fixed** | `_finished_at` is used on every failure and done path. |
| engine IN-03 / IN-05 | **fixed** | See IN-06 for how an oversized key is displayed. |
| surface WR-01 secret preflight | **fixed** | It runs before build, snapshot and `up`. See IN-07 (the dotenv parser differs from compose's). |
| surface WR-02 stale `current` | **fixed** | `current` and `release.env` switch after migrate exits 0, before `up`. Every later failure uses `die_current`. |
| surface WR-03 nginx stale upstream | **fixed** | Every `--force-recreate api…` recipe ends with `&& $DC restart ui`. No other doc has an api-recreate recipe. |
| surface WR-04 rollback orphans | **partially fixed** | `stop worker` and `--remove-orphans` are in. The new `ln` line runs unconditionally (new WR-03). |
| surface WR-05 `link_pr` 502 | **fixed** | 404 `pr_not_found`. |
| surface WR-06 invite loses password | **fixed** | `_invite` never raises. See IN-05 (the log line has no traceback). |
| surface IN-02 / IN-03 / IN-04 / IN-07 | **fixed** | — |

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: The seeded CI state is compared with the old head's state, so `ci_changed` events and the D-17 failure ping still depend on delivery order

**File:** `api/src/services/github_service.py:661`, `:670-673`, `:750-757`
**Issue:** On a head change, line 661 resets the row to `ci_state = "none"`. The seeding block then decides whether to emit `ci_changed` with `ci_state != (prev.ci_state if prev is not None else "none")`, which compares with the old head's state, not with the reset state. The live path compares with the reset state. Take a developer whose PR fails, who pushes a fix that still fails:

- **Order A (synchronize first, then the suite).** The row resets to `none`. `apply_ci_fact` sees `none → failure` (`_ci_changed_events`). The timeline gets a `ci_changed: failure` event and the assignees are pinged.
- **Order B (the suite first, then synchronize; this is the case WR-01 was fixed for).** The seed folds to `failure`. `prev.ci_state` is `failure` (the old head), so nothing is appended to `ci_seeded`. No event and no ping.

The same happens for `success → success` across a push: order A writes an event, order B does not. The stored link state is now order-independent (the shuffle test compares `full=True`), but the GIT_LINK history and the notifications are not. The shuffle test does not compare events or notifications, so it cannot catch this.
**Fix:** Compare with the state the row had after the reset, the same baseline the live path uses:
```python
base_ci = ci_state  # "none" after a reset or for a new row; the stored state otherwise
for fact in seed:
    checks = fold_ci_fact(checks, fact) or checks
if seed:
    ci_state = ci_state_for(checks)
    if ci_state != base_ci:
        ci_seeded.append((ticket_id, ci_state))
```
Extend the shuffle test so it also compares the sorted `ci_changed` payloads and the notification count.

### WR-02: `replace_ci` overwrites CI facts that arrived after the reconcile fetched, with no newest-wins guard

**File:** `api/src/services/github_service.py:1165-1217` (called from `:2255-2258`; the fetch is in `api/src/worker/runners.py:187-215`)
**Issue:** `replace_ci` builds the checks from the fetched facts alone and writes them over the stored `checks_json`. The fold path it replaces never let an older `updated_at` win; this path ignores timestamps. The fetch and the write are separated by the whole fetch phase: up to 40 s for REST Resync all, and up to 600 s for `cli github-reconcile`. Both run in the api container, while the worker keeps draining the inbox in its own process. A sequence that goes wrong:

1. Resync all fetches PR #7 at T. Its suite is still running, so no completed suite is fetched (`ci_facts_from_rest` skips it).
2. At T+5 the suite completes with `failure`. The worker applies the delivery, so the row becomes `failure` and the assignees are pinged.
3. At T+30 the resync's apply phase calls `replace_ci` with the T answer. The row becomes `none`, with a `ci_changed: none` event.

The badge and the Friday hint «CI падает» then say `none` until the next nightly reconcile. The live delivery is never re-applied (it is `done`). A related path: `apply_pr_snapshot` in the same reconcile may first seed from stored deliveries and ping on `failure`, and `replace_ci` then immediately overwrites that with GitHub's answer. That gives two events, and possibly a ping for a failure GitHub already superseded.
**Fix:** Keep any stored entry newer than the fetch. Record the fetch instant on `FetchedPr` (`fetched_at`) and fold the stored entries that postdate it back in:
```python
for bucket in ("by_app", "statuses"):
    for name, entry in (r.checks_json or {}).get(bucket, {}).items():
        at = _parse_iso(entry.get("updated_at")) if isinstance(entry, dict) else None
        if r.checks_json.get("head_sha") == head_sha and at is not None and at > fetched_at:
            row_checks[bucket][name] = entry
```
Do this per row, then compute `ci_state` from the merged checks. Alternatively, skip `replace_ci` for a row whose `checks_json` holds any entry with `updated_at > fetched_at`.

### WR-03: The new rollback recipe points `current` back at the older release even when that release's `up` failed

**File:** `deploy/README.md:117-124` (and the follow-up item at `:125-135`)
**Issue:** The "Previous release" block is three separate shell lines. The `ln -sfn … current && echo RELEASE=… >release.env` line is not chained to the `up -d --build --remove-orphans` line before it, so pasting the block runs it even when `up` fails. The README itself names that failure as expected ("If the older release's own `migrate` fails with 'Can't locate revision' … use the next item"). The next item then relies on `current` still naming the failed release ("`current` points at the failed release here"). After the unconditional flip, `current` names the older release instead, and two things go wrong:

- **`$DC` resolves to the older compose file.** For a pre-Phase-4 release that file has no `worker` service, so `$DC stop api worker` errors with "no such service: worker" and may stop nothing. The snapshot is then copied over `tracker.db` while that release's api can still be running or restarting (`restart: unless-stopped`).
- **WR-02 regresses.** `current` and `release.env` name an image older than the schema, which is the state surface WR-02 was fixed to prevent.

**Fix:** Flip `current` only when `up` succeeded, for example by chaining the lines:
```bash
cd "/opt/ulbi-tracker/releases/$OLD" \
  && RELEASE="$OLD" docker compose -p ulbi-tracker -f deploy/compose.yml \
       --env-file /etc/ulbi-tracker/ulbi-tracker.env up -d --build --remove-orphans \
  && ln -sfn "/opt/ulbi-tracker/releases/$OLD" /opt/ulbi-tracker/current \
  && echo "RELEASE=$OLD" >/etc/ulbi-tracker/release.env
```
In the snapshot-restore item, stop the containers by name (`docker stop ulbi-tracker-api-1 ulbi-tracker-worker-1`), so it does not depend on which compose file `current` points at. Add a README test that the `ln` line is joined to the `up` line with `&&`.

## Info

### IN-01: The CI backfill scans the inbox inside the write transaction on every new head

**File:** `api/src/services/github_service.py:433-462`, called from `:664-667`
**Issue:** Every `opened` or `synchronize` delivery, every review delivery for a new head, and every reconcile or discovered PR at a new head runs this query while holding the SQLite write lock (`BEGIN IMMEDIATE`). The query is `status='done' AND event IN (…) AND repo=… AND received_at>=… AND payload_json LIKE '%<sha>%'`. The only index is `ix_github_deliveries_status_id (status, id)`, so SQLite walks every `done` row of the last 30 days (pushes and PR payloads included) and runs `LIKE` over the CI payloads in the 7-day window. At team scale this is milliseconds to low seconds. It grows with retention, though, and it blocks the api's writers (`busy_timeout` 5 s) while it runs.
**Fix:** In the next migration, add `Index("ix_github_deliveries_ci", "repo_full_name", "event", "received_at")` (or a partial index on `event IN ('check_suite','status')`). Alternatively, store `head_sha` as its own column on CI rows at `inbox_row` time and match on that instead of `LIKE`.

### IN-02: `_Fetcher._pr` drops a valid PR snapshot when only the reviews, suites or status call answers 404

**File:** `api/src/worker/runners.py:189-202`
**Issue:** The new `except GitHubNotFound` wraps all four calls. If `get_pull` succeeded but `combined_status` or `check_suites` answers 404 (for example a head commit GitHub no longer resolves), the fresh PR state is thrown away and the stored one is kept. A merge or close then never applies through reconcile.
**Fix:** Catch `GitHubNotFound` around `fetch_pr` only. On a 404 from the other calls, keep the snapshot with empty reviews or CI and `ci_complete=False`.

### IN-03: The per-guid sweep cap lasts about 6 hours, not "about three hours"

**File:** `api/src/worker/runners.py:507-510`
**Issue:** A guid's own redelivery is an attempt younger than `SWEEP_QUIET` for the next half-hour sweep, so a guid is redelivered about once an hour. Six redeliveries therefore cover about 6 hours. Any outage longer than that (for example 401s during a botched secret rotation, which count toward the cap) gives those deliveries up for good. Only the nightly reconcile heals them.
**Fix:** Correct the comment and the fix report. Optionally count only redeliveries whose attempt got a 5xx or 0 status, so a 401 or 503 caused by our own configuration does not wear a guid out.

### IN-04: An `Interrupted` run uses up one of the three attempts

**File:** `api/src/worker/scheduler.py:436-444`
**Issue:** SIGTERM is recorded as `failed` with `attempts + 1`. Two deploys during the 03:00 window plus one real failure end that night's reconcile for good. That is acceptable, but nothing documents it.
**Fix:** Record an interrupt without incrementing `attempts` (for example a `_finish_network(..., count_attempt=False)` variant), or document it in the scheduler docstring.

### IN-05: The invite catch-all logs neither a traceback nor a sanitised message

**File:** `api/src/api/v1/users.py:61-63`
**Issue:** `log.error("…: %s", type(exc).__name__)` keeps the temporary password safe. But a runner bug (the `RuntimeError` case the fix was written for) then leaves only a class name, so the bug cannot be diagnosed from the logs.
**Fix:** Log `worker.errors.describe_error(exc)` (single line, no payload) together with the innermost frame (`traceback.extract_tb(exc.__traceback__)[-1]`: file and line only).

### IN-06: Oversized report keys are reported as `UL-1000000000`, a key the user never typed

**File:** `api/src/core/report_format.py:50-55`, `:165-174`
**Issue:** Every key with more than 32 significant digits collapses into `_TOO_LONG` and comes back as `keys: ["UL-1000000000"]`. A user searching their text for that key finds nothing, and two distinct bad keys merge into one entry. The 10..32-digit keys are reported as typed, so the behaviour is inconsistent.
**Fix:** Report the oversized key truncated as typed (for example `UL-123456789…`, with significant digits only), or use a fixed label such as `UL-…` in `unknown`.

### IN-07: The secret preflight does not parse values the way compose's dotenv does

**File:** `deploy/scripts/remote-install.sh:75-86`
**Issue:** For an unquoted value, compose drops an inline comment introduced by ` #` and trims surrounding whitespace. The check does neither. For example, `GITHUB_WEBHOOK_SECRET=short  # rotated 2026-11` measures as 32 or more characters, while compose hands the api `short`. The production guard then stops `migrate`. Because migrate now runs first, nothing is replaced, so the failure is safe, but the message is a pydantic traceback instead of the preflight's message.
**Fix:** For unquoted values, strip `[[:space:]]+#.*$` and surrounding whitespace before measuring. Or document that the line must be exactly `KEY=value`.

### IN-08: Migration 0012 was written before the "previous release runs on the new schema" rule

**File:** `_docs/MIGRATIONS.md` (new rules), `api/alembic/versions/0012_github_and_worker.py` (upgrade: the `github` system-user insert, the `notifications` rebuild)
**Issue:** If production still runs a pre-Phase-4 release, the first deploy with the new order runs 0012 while that release keeps serving. 0012 inserts an active `github` user (`is_system=1`). The old code does not know `is_system`, so it shows that user in the user list, assignee pickers and team rosters until the swap. If `up` then fails before it replaces the containers, the old release keeps showing it indefinitely. The impact is small, but it is exactly the kind of expand/contract violation the new rule warns about.
**Fix:** Before the Phase-4 deploy, check whether production is already on 0012. If it is not, accept the window explicitly in the deploy notes, or deploy that one release with the old outage semantics.

---

_Reviewed: 2026-11-08T09:30:00Z_
_Reviewer: Claude (gsd-code-reviewer, R2 lane: api, deploy, docs)_
_Depth: standard_
