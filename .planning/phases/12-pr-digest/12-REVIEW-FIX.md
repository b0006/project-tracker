---
phase: 12-pr-digest
fixed_at: 2026-11-25T18:00:00Z
review_path: .planning/phases/12-pr-digest/12-REVIEW.md
iteration: 1
findings_in_scope: 11
fixed: 9
skipped: 2
status: partial
---

# Phase 12: Code Review Fix Report

**Fixed at:** 2026-11-25
**Source review:** .planning/phases/12-pr-digest/12-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 11 (4 warnings, 7 info, scope "all")
- Fixed: 9 (IN-04 in part: its other half is accepted)
- Accepted, not changed: 2 (IN-01, IN-02)

`workflow.use_worktrees` is `false`, so every edit and commit was made in the main checkout on `feat/pr-digest`. No worktree was created. All verification also ran in the main checkout.

## Fixed Issues

### WR-01: One failing subscription stops every lead's digest
**Files modified:** `api/src/services/pr_digest_service.py`, `api/src/tests/test_pr_digest_job.py`
**Commit:** 85e67ede (the count was renamed in 4c949792)
**Applied fix:**
- Each subscription now runs in its own savepoint (`db.begin_nested()`).
- A subscription that raises is rolled back alone and logged `pr digest: subscription skipped: <Class>`, with the class only.
- The run line gained an `errors N` count. It was first named `failed N`, but other steps' tests filter log lines on the word "failed", so 4c949792 renamed it.
- `_read_state` reads `state_json` defensively. A state of the wrong shape (a non-object, a non-integer `seq` or `waiting` entry, a bad or naive `since`, an `inflight` without a `dedupe_key`) is re-baselined like a new subscription and logged `pr digest: subscription state unreadable, re-baselined`.

**Tests:**
- `test_an_unreadable_state_is_re_baselined_and_the_other_leads_still_get_theirs` (8 shapes)
- `test_a_subscription_that_raises_is_skipped_by_class_and_rolled_back_alone`

### WR-02: Unlinked PRs approved before deploy are listed as waiting
**Files modified:** `api/src/core/pr_digest.py`, `api/src/services/github_service.py`, tests in `test_github_pr_store.py`, `test_pr_digest.py`, `test_pr_digest_job.py`
**Commit:** 58849ba2
**Status:** fixed: requires human verification (logic)
**Applied fix:**
- `PrRow` has a new field, `review_known`. `digest_prs` sets it to true only when the store first saw the PR within `REVIEW_KNOWN_WINDOW` (6 h) of GitHub's `created_at`. It is computed from `first_seen_at`, so it needs no migration and no GitHub call.
- `is_waiting` now requires `review_known`. A PR that is opened before the deploy, found by discovery, or first seen after a lost `opened` delivery is never listed as waiting. It can still appear as New.
- ADR 0030 records why this was chosen over fetching reviews during discovery (a new GitHub call) and over a stored flag fed by the delivery's action (a migration). It also records the two edge cases the rule leaves:
  - a PR opened in the 6 h before the deploy and reviewed before it can still show as waiting;
  - a PR opened while the worker was down for more than 6 h is never listed as waiting.

**Tests:**
- `test_a_pr_first_seen_long_after_it_opened_has_unknown_reviews`
- `test_a_pr_first_seen_within_the_window_has_known_reviews`
- `test_a_pr_whose_reviews_the_store_cannot_vouch_for_never_waits`
- `test_a_pr_opened_before_the_deploy_never_triggers_or_shows_as_waiting`

### WR-03: Open PRs whose close was missed stay waiting forever
**Files modified:** `api/src/core/pr_digest.py`, `api/src/services/github_service.py`, `api/src/services/pr_digest_service.py`, tests in `test_github_pr_store.py`, `test_pr_digest.py`, `test_pr_digest_job.py`, `test_layering.py` (one pass-case string)
**Commit:** dd4c3cdf
**Status:** fixed: requires human verification (logic)
**Applied fix:**
- `digest_prs` now takes `now`. It marks an open row `stale` when `gh_updated_at` is older than `PR_STALE_AFTER` (30 days), and `is_waiting` excludes stale rows.
- Stale rows are flagged, not pruned. If the PR is still alive, its next delivery updates the same row: same id, reviews kept. Pruning it instead would let it come back with a new id and be announced as New a second time.

**Tests:**
- `test_an_open_pr_untouched_for_a_month_is_stale_never_waits_and_is_kept`
- `test_a_stale_open_pr_never_waits`
- `test_a_stale_open_pr_leaves_the_waiting_list`

### WR-04: A demoted lead can still receive a queued digest
**Files modified:** `api/src/services/publication_service.py`, `api/src/services/telegram_outbox_service.py`, `api/src/services/pr_digest_service.py`, `api/src/tests/test_publication_outbox.py`
**Commit:** 4c949792
**Applied fix:**
- `publication_service.TOPIC_RECIPIENTS` holds the rule for who may receive each topic. For `pr_digest` that is an active, non-system lead, defined in `recipients_clause`.
- The job subscribes exactly those users.
- `_stale_publications` checks the same condition at claim, so a waiting topic row is skipped as `unsubscribed` once its user stops matching, or when its topic is unknown to the build. The claim never writes the subscription.

**Tests:**
- `test_a_digest_queued_for_a_lead_who_stops_being_one_is_skipped_at_claim` (demoted, deactivated, system; with the job off, so only the claim can stop it)
- `test_a_digest_for_a_lead_who_is_still_one_goes_out`
- `test_a_waiting_row_of_a_topic_this_build_does_not_know_is_skipped`
- `test_every_topic_names_who_may_receive_it`

### IN-03: A PR that leaves Waiting and comes back does not trigger
**Files modified:** `api/src/services/pr_digest_service.py`, `api/src/tests/test_pr_digest_job.py`
**Commit:** 858ca568
**Status:** fixed: requires human verification (logic)
**Applied fix:** A run with nothing new now removes from `committed.waiting` the PRs that no longer wait. It only ever shrinks that set, so a PR that leaves Waiting and comes back between digests triggers one. Checks are hourly, so a PR that leaves and returns within the same hour is not noticed.
**Tests:**
- `test_a_pr_that_leaves_waiting_and_comes_back_triggers_a_digest`
- `test_a_nothing_new_run_never_adds_to_the_committed_waiting_set`

### IN-04: The `queue_publication` result was ignored (fixed); a missing in-flight row counts as sent (accepted)
**Files modified:** `api/src/services/pr_digest_service.py`, `api/src/tests/test_pr_digest_job.py`
**Commit:** 03b01a05
**Applied fix:**
- When `queue_publication` returns False, no `inflight` is recorded and the run counts the subscription as `held`.
- The missing-row half is accepted, with the reason written in the code and in ADR 0030. A row is pruned only after the job has been off for more than 7 days. A row queued before such a pause was most likely sent, so treating a missing row as dropped would resend every one of those digests, while treating it as sent only loses the rarer failed one's New PRs.

**Test:** `test_a_taken_dedupe_key_records_no_inflight`

### IN-05: The model docstring describes `first_seen_at` wrongly
**Files modified:** `api/src/models/github.py`
**Commit:** 99a70653
**Applied fix:** The docstring now says the id is the watermark. `first_seen_at` is read only for the WR-02 rule.

### IN-06: `expires_at: datetime | None` on `queue_publication` (necessity)
**Files modified:** `api/src/services/telegram_outbox_service.py`, `api/src/services/pr_digest_service.py`, `api/src/tests/test_publication_outbox.py`
**Commit:** 6946e02d
**Status:** fixed: requires human verification (necessity)
**Applied fix:**
- `expires_at` is now required on `queue_publication`.
- The "held forever" arm is gone. A row with a NULL expiry, which only a hand edit could create, is now treated as past its expiry instead of raising.
- The test helpers pass an explicit expiry.

### IN-07: The next hour's run can come seconds before the previous row expires
**Files modified:** `api/src/services/pr_digest_service.py`, `api/src/tests/test_pr_digest_job.py`
**Commit:** 94ebc9e4
**Applied fix:**
- `DIGEST_EXPIRY` is now 55 minutes.
- Some hold tests used to run at 14:00:20 against a 14:00:30 expiry. They now run at 13:50, or set a later expiry explicitly.

**Test:** `test_a_next_hour_run_a_few_seconds_early_still_sends`

## Skipped Issues (accepted)

### IN-01: Equal-second snapshots apply
**File:** `api/src/services/github_service.py` (`record_pr_snapshot`)
**Reason:** accepted. `record_pr_snapshot` does not know the order in which deliveries were received, so there is no safe tie-breaker without threading that order through the inbox path. `ticket_git_links` already behaves the same way, and the next delivery corrects the row. Recorded in ADR 0030, Consequences.
**Original issue:** an out-of-order delivery in the same second can flip the draft flag and `ready_at` back.

### IN-02: `ready_at` for a PR first seen already ready
**File:** `api/src/services/github_service.py` (`record_pr_snapshot`)
**Reason:** accepted, and mostly moot after WR-02. A PR first seen more than 6 h after it opened is never listed as waiting, so its `ready_at` is never shown. Inside the window the overstatement is under 6 h. Recorded in ADR 0030, Consequences.
**Original issue:** the Waiting age and order overstate the wait for a PR opened as a draft before it was first seen.

## Docs

Commit dcb21cdc updates `CLAUDE.md` (the PR digest bullet and the GitHub prune clause), ADR 0030 (the store, rules 2, 4, 5 and a new rule 6, content, eligibility, the WR-02 choice, and Consequences), `docs/ARCHITECTURE.md` flow 33 (steps 1, 4, 6, 8 and 9), `deploy/README.md` "PR digest" (Waiting, the 55-minute expiry, demotion, and the new log lines), and `CHANGELOG.md`.

## Verification (ran in the main checkout)

- `pytest -q --ignore-glob='* 2.py' src/tests -k "pr_digest or publication or github or telegram or layering or worker or migrations"`: **3553 passed**.
- `src/tests/test_doc_outline.py src/tests/test_docs_bundle.py`: 138 passed.
- `uvx ruff@0.17.2 check . --extend-exclude '* 2.py'` and `format --check`: clean.

No REST, OpenAPI, MCP or migration change.

---

_Fixed: 2026-11-25_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
