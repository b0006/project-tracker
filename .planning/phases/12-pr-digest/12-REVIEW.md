---
phase: 12-pr-digest
reviewed: 2026-11-25T12:00:00Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - api/alembic/versions/0024_pr_digest.py
  - api/src/models/github.py
  - api/src/models/telegram.py
  - api/src/core/pr_digest.py
  - api/src/core/config.py
  - api/src/integrations/pr_digest_format.py
  - api/src/services/github_service.py
  - api/src/services/publication_service.py
  - api/src/services/pr_digest_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/worker/scheduler.py
  - api/src/worker/jobs.py
  - ui/src/widgets/GitHubStatus/jobCopy.ts
findings:
  critical: 0
  warning: 4
  info: 7
  total: 11
  necessity: 1
status: issues_found
---

# Phase 12: Code Review Report

**Reviewed:** 2026-11-25T12:00:00Z
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

I reviewed the Phase 12 diff (`d2e51d00..HEAD`, non-test source): the PR store and its writers, the selection rule and renderer, the publications schema and service, the hourly job, the outbox's topic handling, migration 0024 and the job copy. I read tests and the ADR only to check intent.

Several things hold up:
- **Who can get a DM.** The recipient checks are right for deactivated, system, unlinked and DMs-off users. `may_get_dms` runs at claim. `_eligible_user_ids` filters on active, not system and lead.
- **Watermark.** The store-id watermark is sound. The only writer is the worker's inbox and reconcile path, run one step after another inside the worker's tick, so no id lands below the watermark while the job runs. AUTOINCREMENT keeps pruned ids from coming back.
- **Rendering.** Escaping is safe: `cut_words`, then `safe`, then `esc`. Links come only from `org_pr_url` and `attr`, the number goes through `int()`, and the UTF-16 budget is checked on the visible text.
- **Topic-alone claim.** It cannot starve either side. Rows are ordered by id, so a topic row waits at most one bell digest plus one interval, and the reverse holds too.
- **Migration 0024.** The rebuild only widens the CHECK and adds nullable columns, so it works with the previous release. The downgrade removes only the rows the 0023 code could not handle.
- **Transactions.** The job is a pure DB job and makes no network call.

The defects are about whether the store tells the truth and how the job holds up:
- The store never learns reviews for PRs that name no ticket, so approved PRs show as "waiting for review" (WR-02).
- It cannot drop open PRs whose close it missed (WR-03).
- One bad subscription stops every lead's digest (WR-01).
- The claim-time skip for a demoted lead almost never fires, because the hourly sync that turns the subscription off runs at the moment the row expires (WR-04).

## Warnings

### WR-01: One failing subscription stops every lead's digest every hour (no isolation per subscription)

**File:** `api/src/services/pr_digest_service.py:134-135, 146-178`
**Issue:** `run` loops over every subscription inside the scheduler's single claim transaction, with no savepoint. Any exception in `_run_one` fails the whole run and rolls back the rows already queued for other leads. Examples:
- `state_json` with a non-dict `inflight` or `committed` (`.get` raises AttributeError);
- a non-int `seq` or `waiting` entry (`int()` raises ValueError);
- a malformed or naive `since` (`fromisoformat` raises ValueError, or comparing it with the aware `gh_created_at` raises TypeError);
- a renderer bug on one odd title;
- a `queue_publication` ValueError.

The scheduler retries the period at most 3 times. The next hour builds the same state and fails the same way, so no lead ever gets a digest again until someone repairs the row by hand. `meeting_notify` already solved this with a savepoint per unit and a rate-limited log line, which is the project's own pattern. The state is internal, but it is JSON stored in the DB and read back across releases (old or migrated shapes), so it should be read defensively.
**Fix:** Run each subscription in `async with db.begin_nested():`. On an exception, log `pr digest: subscription skipped: <Class>` (class only, no ids) and count it, for example as `failed N` in the run line. Also make the state read total, for example:
```python
def _read_state(raw: Any) -> tuple[dict, dict | None, datetime | None]:
    s = raw if isinstance(raw, dict) else {}
    c = s.get("committed") if isinstance(s.get("committed"), dict) else {}
    try:
        committed = _state(int(c.get("seq", 0)), [int(i) for i in c.get("waiting") or []])
    except (TypeError, ValueError):
        committed = None  # re-baseline
    ...
```
When the state is unreadable, re-baseline (as a new subscription does) rather than raise.

### WR-02: PRs approved before deploy, or with a lost review delivery, and naming no ticket are listed as "Waiting for review"

**File:** `api/src/services/github_service.py:646, 2633`; `api/src/worker/runners.py:362-400`
**Issue:** `record_pr_snapshot` creates a row with `reviews_json={}`, so `review_state_for` gives `review_required` for any open, ready PR. Reviews reach the store only through `record_pr_review`:
- **Webhook:** only reviews delivered after the deploy.
- **Nightly reconcile:** fetches reviews only for PRs that are linked to a ticket (`apply_reconciled`).
- **Discovery:** `_discover` / `apply_discovered` handles the org's other open PRs and feeds no reviews at all.

So an unlinked PR that was approved or had changes requested before the deploy is stored as `review_required` the first time any delivery arrives for it (`synchronize`, `edited`, `review_requested`) or the first nightly discovery lists it. The same happens when its review delivery went poison. Nothing ever corrects it. That PR then:
- appears in every digest's "Waiting for review";
- raises the header count;
- triggers a digest by itself, because it is "waiting" and not in `committed.waiting`. The first 09:00 digest after the first 03:00 discovery lists every such PR.

This goes against ADR 0030 §Consequences: "the first digests show only PRs GitHub delivers after the deploy." It also means the digest and the Team page disagree for unlinked PRs.
**Fix:** One of these:
- In discovery, fetch the reviews of each discovered PR (the runner already does this for linked PRs) and pass them through `record_pr_review`.
- Store an unknown review state (for example `review_state='none'`, plus a `reviews_known` flag) for a row first seen by any action other than `opened` or `ready_for_review`. Leave it out of Waiting until a review delivery or a reconcile with reviews confirms it.

### WR-03: Open PRs whose close was missed (lost delivery, renamed, transferred or deleted repo) stay "waiting" forever and are never pruned

**File:** `api/src/services/github_service.py:691-703` (`prune_pull_requests`), `706-716` (`digest_prs`)
**Issue:** Only these can close a store row:
- the PR's own `closed` webhook;
- the reconcile of a PR that is linked to a ticket.

Discovery lists only open PRs, so it can never close a row. The prune deletes only `closed` and `merged` rows. So any of these leaves a row stuck at `state='open'` forever:
- an unlinked PR whose `closed` delivery was lost (no token means no sweep; a poison delivery gets 5 attempts);
- a repo that was renamed or transferred, since later deliveries arrive under the new `repo_full_name` and create a new row;
- a repo that was deleted.

If the stuck row is ready and unreviewed, it shows in every digest's Waiting list with a growing age (`37d`, `120d`, …) and a link to a PR that is closed or under another name. The prune never removes it. The only way out is editing the DB by hand.
**Fix:** Add a staleness rule:
- In `prune_pull_requests`, delete open rows whose `gh_updated_at` is older than a long horizon (for example 90 days). A delivery for a living PR recreates the row; it gets a new id but is not New because its `gh_created_at` is old.
- Also, or instead, in `digest_prs` / `is_waiting`, leave out open rows not touched for N days.
- Optionally let discovery mark stored open rows of a known repo as closed when GitHub's open list no longer has them.

### WR-04: A demoted lead can still receive a digest that was queued before the demotion; the claim-time skip almost never fires

**File:** `api/src/services/telegram_outbox_service.py:699-727`; `api/src/services/pr_digest_service.py:65, 186-194`
**Issue:** `_stale_publications` skips a waiting topic row only once the subscription is disabled, and only the hourly job's sync disables it. The row is queued at hour H's first tick and expires one hour later (`DIGEST_EXPIRY`). The next sync runs at hour H+1's first tick, which is within seconds of that expiry. So the skip at claim covers a window of a few seconds.

In practice, a lead demoted (`PATCH /users/{id}` or MCP `set_user_role`) while their digest is still pending still gets the lead-only digest as a member. A pending row can wait up to the hour: a 429 hold, a refused-token hold, or the 30 s → 30 min retry backoff. `may_get_dms` checks only active, system, linked and DMs on, never the role. D-01 says "never a member", and the CLAUDE.md bullet says "a waiting digest skipped at claim (`unsubscribed`)", which this design does not deliver.
**Fix:** Re-check the topic's eligibility at claim. For example, in `_stale_publications`, also skip a `pr_digest` row whose `user_id` is no longer an active lead (join `users` on role, `is_active` and `is_system`), with the topic → eligibility predicate kept in `publication_service` or `pr_digest_service` next to `TOPICS`. Do not have `user_service` write subscriptions (one-writer rule).

## Info

### IN-01: Equal-second snapshots apply, so an out-of-order same-second delivery can flip draft and ready back

**File:** `api/src/services/github_service.py:659`
**Issue:** `snap.updated_at < stored.gh_updated_at` lets an equal-second older snapshot overwrite a newer one (for example `converted_to_draft` and `ready_for_review` in the same second, delivered out of order). The PR's draft state and `ready_at` regress until the next delivery. This is documented as intended and matches `ticket_git_links`, but the store has no tie-breaker.
**Fix:** Accept it as documented, or break ties with the delivery's received order (for example skip an equal-second snapshot whose `draft` and `state` differ when the stored row was written by a later delivery).

### IN-02: `ready_at` for a PR first seen already ready is its creation time, not when it was marked ready

**File:** `api/src/services/github_service.py:651`
**Issue:** A PR opened as a draft before the deploy (or before discovery) and marked ready later is stored with `ready_at = gh_created_at` the first time it is seen. The Waiting age and order ("oldest first by `ready_at`") then overstate the wait. This is the same pattern WR-02 describes for pre-deploy and discovered PRs.
**Fix:** Use `ready_at = snap.updated_at` when the first sighting's action is `ready_for_review`, or accept it and document it next to the ADR's "starts empty" note.

### IN-03: A PR that leaves Waiting and comes back between two digests does not trigger one

**File:** `api/src/core/pr_digest.py:167-168`
**Issue:** `committed.waiting` changes only when a digest is delivered (or by rule 3). A PR that was waiting at the last digest, was then approved or turned back into a draft, and then went back into review (dismissal, ready again) is still in `committed.waiting`, so `trigger` stays false. D-03's "a PR that entered Waiting since then" suggests it should count.
**Fix:** Accept and document it, or store the `ready_at` / review timestamp in the committed state and trigger on a change.

### IN-04: An in-flight row that is missing counts as sent; the result of `queue_publication` is ignored

**File:** `api/src/services/pr_digest_service.py:112-113, 186-201`
**Issue:**
- `row is None` → `"sent"`. With `PR_DIGEST_ENABLED=false` for longer than `OUTBOX_RETENTION` (7 days), a failed or expired in-flight row is pruned, so its PRs are committed without ever being delivered.
- `queue_publication` returns False on a `dedupe_key` conflict, but `_run_one` still records `inflight` and counts `queued`. This is unreachable today because the period is unique, but nothing in the code guards it.

**Fix:** Keep the outcome in `state_json` when the row is settled, or treat a missing row as `dropped` when `inflight` is older than the outbox retention. Use the boolean returned by `queue_publication`.

### IN-05: The model docstring says `first_seen_at` drives "new since the last digest"; nothing reads it

**File:** `api/src/models/github.py:17-19`
**Issue:** The digest's New rule reads the AUTOINCREMENT id (`core/pr_digest.py`, ADR 0030), not `first_seen_at`. That column is written and never read, and the docstring describes a rule the code does not use.
**Fix:** Fix the docstring ("the id is the watermark; `first_seen_at` is kept for audit").

### IN-06: Generality without instantiation — `expires_at: datetime | None` on `queue_publication` and the `expires_at is None` branch in `_inflight_outcome`

**File:** `api/src/services/telegram_outbox_service.py:946`; `api/src/services/pr_digest_service.py:114`
**Category:** necessity
**Issue:** The only caller always passes `expires_at=now + DIGEST_EXPIRY` (`pr_digest_service.py:193`), and `queue_publication` is the only way a publication enters the outbox. So a topic row with a NULL `expires_at`, and the "held forever" branch that comes with it, cannot happen today. It rests on judgment whether later topics (D-12) need it, so this is Info.
**Fix:** Make `expires_at` required until a topic without an expiry exists, and drop the `is None` arm.

### IN-07: The next hour's run can come seconds before the previous row expires and skip a whole hour

**File:** `api/src/services/pr_digest_service.py:65, 114`
**Issue:** The row expires exactly one hour after hour H's run. Hour H+1's run happens at about the same instant, a few seconds either way. If it runs just before the expiry and the row is still pending (429, backoff), the subscription counts as `held` and that hour sends nothing. A digest is lost for one hour.
**Fix:** Use `DIGEST_EXPIRY = timedelta(minutes=55)`, or expire at the end of the period (the next hour's start minus a margin).

---

**Counts by severity:** critical 0 · warning 4 · info 7 (total 11; necessity 1, among the info items)

_Reviewed: 2026-11-25T12:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
