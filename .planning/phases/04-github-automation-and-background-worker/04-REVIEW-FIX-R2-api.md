---
phase: 04-github-automation-and-background-worker
lane: R2-api
fixed_at: 2026-11-08T12:00:00Z
review_path: .planning/phases/04-github-automation-and-background-worker/04-REVIEW-R2-api.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
deferred_info: 4
status: all_fixed
---

# Phase 4: Code Review Fix Report (R2, lane: api, deploy)

**Fixed at:** 2026-11-08
**Source review:** `04-REVIEW-R2-api.md`
**Scope:** every Warning (WR-01, WR-02, WR-03; there were no Criticals) and the Info items IN-02, IN-03, IN-05 and IN-07. IN-01, IN-04, IN-06 and IN-08 are deferred (see below).
**Where verification ran:** in the main checkout, on `main`. No worktree was used, because the caller asked for commits directly on `main`.

**Summary:**
- Findings in scope: 7
- Fixed: 7, each with a regression test that fails on the pre-fix code (checked by swapping the fixed file for `HEAD`'s and running the test, then restoring it)
- Skipped: 0

## Fixed Issues

### WR-01: Seeded CI was compared with the old head's state, so `ci_changed` and the D-17 ping depended on delivery order

**Status:** fixed, requires human verification (logic change)
**Files:** `api/src/services/github_service.py`, `api/src/tests/test_github_scenarios.py`
**Commit:** `ddc7649`
**Fix:** `apply_pr_snapshot` now compares the resulting CI state with `base_ci`, the state the live path would compare with:
- `none` for a row linked only now
- `none` after a head reset
- the stored state otherwise

The first version of the fix covered only the seed after a reset. The extended shuffle test then showed the same order dependence in a second place. A ticket linked later (for example by the title edit), whose row takes its sibling's CI, got no `ci_changed` in one order and one in the other. The baseline therefore applies to every row, not only to seeded ones.
**Tests:**
- New `test_a_push_that_fails_again_pings_in_either_delivery_order`. This is the reviewer's scenario: fail, push, fail again, with the suite either after or before the `synchronize`. Both orders give exactly `["failure", "failure"]` and ping Bob and Carol on each event.
- The sandbox shuffle test now gives every ticket an assignee (Bob), so failure pings are counted. Next to the link state it compares three things across the in-order run and the three seeded shuffles:
  - the distinct `ci_changed` states per (key, PR)
  - the newest `ci_changed` per (key, PR)
  - the number of GIT_LINK notifications (pinned at 2)
- **Why distinct states and not counts:** seed 2 delivers `pull_request_closed_merged` first. That run never sees PR #1's earlier head, so it rightly writes one `success` instead of two. The exact per-order count is pinned by the new two-order test.

### WR-02: `replace_ci` overwrote CI facts that arrived after the reconcile fetched

**Status:** fixed, requires human verification (logic change)
**Files:** `api/src/services/github_service.py`, `api/src/worker/runners.py`, `api/src/tests/test_github_reconcile.py`
**Commit:** `808ad01`
**Fix:**
- `FetchedPr.fetched_at` is the moment taken just before the check-suites and status calls.
- `replace_ci(..., fetched_at=)` merges GitHub's answer with every stored entry for the same head whose `updated_at` is later than `fetched_at`, newest wins per app or context (`_newer_than_fetch`, a pure function). It then computes `ci_state` per row.
- **The related path the reviewer flagged** (the seed pings a failure that `replace_ci` overwrites right away): when the answer is complete, `apply_reconciled` passes `ci_seed_after=fetched_at`. The snapshot then seeds a new head only from inbox facts newer than the fetch, and GitHub's answer covers the older ones.
- When the token cannot read check suites, the seed works as before.

**Tests:**
- `test_a_suite_the_worker_applies_during_the_fetch_is_not_overwritten`: a `FakeGitHub.before` hook applies a live `failure` suite between the check-suites and status answers. The row stays `failure` with only one `ci_changed: failure` and no `none`. A later answer that is genuinely newer still wins.
- `test_a_new_head_seeds_only_ci_newer_than_the_fetch_so_no_superseded_ping`: a stored inbox failure for the new head, and a green answer from GitHub. Result: one `ci_changed: success`. With suites unreadable, the seed still applies.

### WR-03: The rollback recipe moved `current` back even when the older release's `up` failed

**Status:** fixed
**Files:** `deploy/README.md`, `api/src/tests/test_deploy_worker.py`
**Commit:** `00c785a`
**Fix:**
- The `up -d --build --remove-orphans`, `ln -sfn … current` and `echo RELEASE=… >release.env` steps are now one `&&` chain.
- Both rollback items stop containers by name (`docker stop ulbi-tracker-worker-1`, and `docker stop ulbi-tracker-api-1 ulbi-tracker-worker-1` before the snapshot copy). Neither item uses `$DC` any more, so neither depends on which compose file `current` names.
- The text now says that `current` still names the failed release after a failed `up`, and adds a `docker ps` check before the copy.

**Test:** new `test_the_rollback_flips_current_only_when_the_older_release_came_up`. It parses the bash blocks (continuation lines joined, comments dropped) and asserts:
- `ln -sfn` and the `echo` join the `up` with `&&`
- no `ln` stands on its own line
- the restore item uses the name-based stop
- no `$DC` remains

The WR-04 test was updated to the name-based stop.

### IN-02: a 404 from reviews, suites or status threw away a valid PR snapshot

**Status:** fixed
**Files:** `api/src/worker/runners.py`, `api/src/tests/test_github_reconcile.py`
**Commit:** `338d830`
**Fix:**
- `GitHubNotFound` skips the PR only when it comes from `fetch_pr`.
- A 404 from one of the other calls (`_unless_missing`) gives no reviews, or no facts from that CI side. `ci_complete` is then false, so the CI is folded in rather than replaced and the stored CI stays.
- `InvalidRepoError` handling is unchanged.

**Test:** `test_a_404_from_a_side_call_keeps_the_fresh_pr_state`, run for `/reviews`, `/check-suites` and `/status`. A PR merged on GitHub still lands as `merged`, the ticket moves to DONE and the CI stays `success`.

### IN-03: the per-guid sweep cap lasts about 6 hours, not 3

**Status:** fixed (comment and report)
**Files:** `api/src/worker/runners.py`, `.planning/phases/04-github-automation-and-background-worker/04-REVIEW-FIX-engine.md`
**Commit:** `6a275ee`
**Fix:** the comment on `SWEEP_MAX_REDELIVERIES_PER_GUID` now explains the hourly rhythm (a guid's own redelivery is younger than `SWEEP_QUIET` at the next sweep) and the six-hour reach. It also says that 401 and 503 attempts count toward the cap. The engine fix report line was corrected. The optional "count only 5xx/0" change was not made, so the behaviour is unchanged.
**Test:** none (comment only).

### IN-05: the invite catch-all logged neither a traceback nor a sanitised message

**Status:** fixed
**Files:** `api/src/api/v1/users.py`, `api/src/tests/test_github_invite.py`
**Commit:** `af55456`
**Fix:** the log line now carries `_sanitized_trace(exc)`: the class and stack frames (file, line, function, source line) of the exception and its cause chain (at most 4), with every message replaced by "(message withheld)".
- `logging.exception` / `exc_info` was deliberately not used: it prints `str(exc)`, which may quote a token, a header or a GitHub response body.
- `describe_error` was not used either, for the same reason.
- Source lines are repository code (an f-string's template, never its value), so they carry no runtime data.

**Tests:**
- New `test_an_invite_crash_logs_its_stack_but_no_token_or_response_body`. A `RuntimeError` whose message holds `Bearer <TOKEN>` is raised from a `ValueError` whose message holds a fake response body. The log has both class names, both function names and the test file, and has no `exc_info`. The token value, the body text and the temporary password are all absent from `caplog.text`.
- The existing crash test also checks that the temporary password is not logged.

### IN-07: the secret preflight did not read values the way compose's dotenv does

**Status:** fixed (the remaining gap is documented)
**Files:** `deploy/scripts/remote-install.sh`, `api/src/tests/test_deploy_worker.py`
**Commit:** `fc67a77`
**Fix:** the value is still read with `sed` from the file, never from argv, and is never printed. It is now parsed like compose-go's dotenv:
- the last line wins and CR is stripped (as before)
- leading whitespace is removed
- a value starting with `"` or `'` is what lies up to the first matching closing quote, and anything after it is ignored; with no closing quote it is measured as written
- an unquoted value ends at the first ` #` and loses trailing whitespace

`$VAR` expansion and backslash escapes inside double quotes are not modelled. A comment in the script says so and recommends a plain `KEY=value`.
**Tests:** `test_a_short_secret_stops_the_deploy_and_is_never_printed` gained 5 cases:
- an inline ` #` comment
- trailing padding
- leading padding
- a quoted value with a comment after it
- text after the closing quote

`test_a_secret_of_32_or_more_characters_passes` gained 4 cases:
- a comment after a long value
- a padded value
- a `#` without a space before it, which stays part of the value
- ` #` inside quotes, which stays

The 5 new short cases fail on the old script.

## Deferred Info

| Finding | Why deferred |
|---|---|
| IN-01 CI backfill scans the inbox inside the write transaction | It needs migration `0013` (an index on `(repo_full_name, event, received_at)`, or a `head_sha` column). That is outside a cheap fix and should be planned with the next migration. Today's cost is milliseconds at team scale. |
| IN-04 an `Interrupted` run uses up one of three attempts | Behaviour is acceptable per the review. Documenting it or changing `_finish_network` was not requested in this pass. |
| IN-06 oversized report keys are shown as `UL-1000000000` | This is a report-format UX choice (truncate as typed, or a fixed label). It also touches the UI copy, which a parallel fixer owns. |
| IN-08 migration 0012 and the "previous release on the new schema" rule | This is a deploy-time decision (check whether prod is already on 0012 before the Phase-4 deploy). No code change, and no deploy was run here. |

## Verification (main checkout, `api/`)

- `.venv/bin/python -m pytest -q`: 1999 passed, 3 deselected
- `.venv/bin/python -m pytest -m load -q src/tests/load`: 3 passed
- `uvx ruff@0.17.2 check .` and `uvx ruff@0.17.2 format --check .`: clean
- `bash -n deploy/scripts/*.sh`: clean
- No route or schema changed, so OpenAPI export and codegen were not needed. `ui/` was not touched.

---

_Fixed: 2026-11-08_
_Fixer: Claude (gsd-code-fixer, R2 lane: api, deploy)_
_Iteration: 1_
