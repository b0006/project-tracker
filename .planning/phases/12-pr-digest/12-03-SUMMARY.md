---
phase: 12-pr-digest
plan: 03
subsystem: github, worker
tags: [github, worker, pr-store, reviews, reconcile, prune, tracer]
status: complete

requires:
  - phase: 12-pr-digest
    provides: "12-02: record_pr_snapshot (the store writer), digest_prs, pr_digest_helpers"
provides:
  - "github_service.record_pr_review (newest review per reviewer, dismissal wins a tie), called first in apply_review_fact"
  - "record_pr_snapshot leaves the row untouched (updated_at included) when a snapshot changes no field"
  - "apply_discovered stores a PR that names no ticket (source reconcile)"
  - "github_service.PR_RETENTION (30 days) and prune_pull_requests, called from jobs.prune"
  - "api/src/tests/test_github_pr_store.py: the store's behaviour matrix (18 tests)"
affects: [12-04, 12-05, 12-06]

actuals:
  tokens: 9300
  tasks: 3
  commits: 5
plan_head_before: 9470a1985c8a1829725e7ff4bb58a3618c05ce58
plan_head_after: bc5066c02cfe991a9273566f829dfdefd26f30b8

tech-stack:
  added: []
  patterns:
    - "the store row is compared field by field before a write, so a redelivery is a true no-op"
    - "the worker prunes the PR table through a github_service function, never naming the model"

key-files:
  created:
    - api/src/tests/test_github_pr_store.py
  modified:
    - api/src/services/github_service.py
    - api/src/worker/jobs.py

key-decisions:
  - "record_pr_snapshot writes nothing, not even updated_at, when a snapshot equal in every stored field arrives. This keeps a redelivery from changing the row, and keeps an equal-second embedded PR in a commented review from changing it either"
  - "apply_review_fact passes datetime.now(UTC) to record_pr_review, the same way apply_pr_snapshot already does for record_pr_snapshot. Its signature is unchanged, so every caller stays as it was"
  - "The per-reviewer entry is built once, in _review_entry, and shared by the store and the ticket links, so both always hold the same reviews_json"

patterns-established:
  - "PR store feeds: webhook (apply_pr_snapshot, apply_review_fact), reconcile (apply_reconciled through the same two), discovery (apply_discovered, including its no-ticket branch); link_pr never writes it"

requirements-completed: []

coverage:
  - id: D1
    description: "Review deliveries decide a stored PR's review_state whether or not it names a ticket: newest per reviewer, changes_requested beats approved, dismissed and commented count for nothing, a tie goes to the dismissal"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_tracer_review_deliveries_decide_the_stored_review_state"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_reviews_json_keeps_the_newest_review_per_reviewer"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_a_dismissal_and_a_verdict_of_the_same_second_leave_the_dismissal"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_a_pr_naming_a_ticket_gets_its_link_and_its_store_row_with_one_review_state"
        status: pass
  - id: D2
    description: "Replays in order, in reverse and twice end in one identical row; ready_at, equal-second and strictly-older rules; a late review lands on a newer snapshot; bots, requested reviewers and no body stored"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_replays_in_any_order_and_any_number_of_times_end_in_the_same_row"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_ready_at_follows_opened_ready_and_marked_ready"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_an_equal_second_applies_and_a_strictly_older_snapshot_changes_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_a_late_review_still_lands_on_a_newer_snapshot"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_bot_authors_and_requested_reviewers_are_stored_as_github_reports_them"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_no_pr_body_is_stored"
        status: pass
  - id: D3
    description: "Reconcile stores the fetched PR and its reviews (source reconcile, first source kept); discovery stores a no-ticket PR; link_pr writes no store row"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_reconcile_stores_the_fetched_pr_and_its_reviews"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_reconcile_keeps_the_first_source_of_an_existing_row"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_discovery_stores_a_pr_that_names_no_ticket"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_link_pr_leaves_the_store_alone"
        status: pass
  - id: D4
    description: "The daily prune drops closed and merged PRs older than 30 days by gh_updated_at, keeps open ones, never reuses an id, and leaves destinations, subscriptions and pending outbox rows alone"
    requirement: PRD-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_the_prune_drops_month_old_closed_prs_and_keeps_every_open_one"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_a_pruned_top_id_is_never_reused"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_pr_store.py#test_the_prune_leaves_subscriptions_destinations_and_pending_rows_alone"
        status: pass

duration: 10min
completed: 2026-11-25
---

# Phase 12 Plan 03: The PR store complete Summary

**The PR store now records reviews too: `record_pr_review` keeps each reviewer's newest review, and a dismissal wins a tie. That decides `review_state` for every org PR, whether or not it names a ticket. A replayed delivery never moves a row backwards, in any order or any number of times. The nightly reconcile and discovery feed the store through the same writer. The daily prune removes closed and merged PRs 30 days after GitHub last touched them and never removes an open one.**

## Performance

- **Duration:** about 10 min
- **Completed:** 2026-11-25
- **Tasks:** 3 (one tracer, two TDD)
- **Files:** 1 created, 2 modified

## Accomplishments

- **Reviews.** `github_service.record_pr_review(db, fact, *, now)` reads the store row by repo and number. It builds the same per-reviewer entry as the ticket links (`_review_entry`: state, ISO `submitted_at`, login, keyed by the reviewer's GitHub id), and it skips the write when the entry is equal or `_review_supersedes` rejects it. Otherwise it writes `reviews_json` and recomputes `review_state` with `review_state_for`. `apply_review_fact` calls it right after the `commented` return and before the ticket-link query, so a review of a PR that names no ticket still reaches the store.
- **Replay safety.** `record_pr_snapshot` compares each field it would set with the stored value. When a snapshot changes nothing it returns without touching `updated_at`. The `gh_updated_at` guard is unchanged: a strictly older snapshot is ignored, and one with equal seconds applies. The replay test applies six deliveries (draft opened, ready, edited, converted to draft, ready again, merged) in order, then in reverse, then in order again, and every pass ends in a row equal in every column.
- **Reconcile and discovery.** `apply_discovered` now calls `record_pr_snapshot(db, snap, now=now, source="reconcile")` in its early-return branch for a PR that names no ticket. `apply_reconciled` already reached the store through `apply_pr_snapshot` and `apply_review_fact`, and the new tests prove it. The module docstring now lists every feed and records that `link_pr`, which runs in the api process, leaves the store alone.
- **Prune.** `PR_RETENTION = timedelta(days=30)` and `prune_pull_requests` in `github_service` delete only rows that are `closed` or `merged` and whose `gh_updated_at` is older than the retention. `jobs.prune` calls it, and its docstring has a Phase 12 paragraph.

## Task Commits

1. **Task 1 (tracer): review deliveries decide a stored PR's review state** - `ea4c7d72` (feat)
2. **Task 2: replay safety, reconcile and discovery** - `76efded9` (test, RED) and `e9d0d8df` (feat, GREEN)
3. **Task 3: the daily prune** - `a9207934` (test, RED) and `bc5066c0` (feat, GREEN)

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A redelivery rewrote the store row's `updated_at`**
- **Found during:** Task 1 (the plan's line "a `commented` review changes nothing, row and `updated_at` untouched")
- **Issue:** `record_pr_snapshot` from 12-02 applied every snapshot whose `updated_at` equalled the stored one and always set `updated_at = now`. A redelivery, or a review whose embedded PR matched the stored one, therefore changed the row even though nothing was new. That breaks the "a redelivery changes nothing" truth.
- **Fix:** the function now builds the new values, keeps only the ones that differ from the stored row, and returns without a write when nothing differs. The equal-second rule still holds: an equal-second snapshot that changes a field (the title test) is applied.
- **Files modified:** `api/src/services/github_service.py`
- **Commit:** `ea4c7d72`

Other notes:
- **Task 2 RED:** only the discovery test failed before the fix. The other replay, `ready_at`, bot, reviewer, reconcile and `link_pr` tests passed at RED, because 12-02's writer and Task 1's no-op change already handled those cases. They are kept as regression locks.
- The plan's executor rules said not to edit STATE.md or ROADMAP.md. The orchestrator's success criteria for this run ask for both to be updated, so I followed the orchestrator.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-12-11 is covered by the replay, equal-second, late-review and tie tests. T-12-12 is covered by the age and state tests and the untouched-tables test. T-12-13 is covered by the no-body column and value test, and T-12-14 by the discovery test. Nothing was installed.

## Verification

- Task 1 verify set (the store, scenarios, review requests, recompute and the pr_digest job): 136 passed. Task 2 set (the store, reconcile, sweep, MCP GitHub, the pr_digest job): 167 passed. Task 3 set (the store, worker loop, meeting notify, layering): 1153 passed.
- Plan-level: `pytest -q src/tests -k "github or worker or layering or pr_store"` gave 2164 passed (4811 deselected). `ruff check` and `ruff format --check` are clean (`--extend-exclude '* 2.py'`).
- `git diff --exit-code 87149fd2 -- api/openapi.json ui/src/shared/api/generated` is empty: no contract change.

## Next Phase Readiness

12-04 can read the real `review_state` and `ready_at`. 12-05's one-writer layering rule will find every write to `github_pull_requests` inside `github_service` (`record_pr_snapshot`, `record_pr_review`, `prune_pull_requests`).

## Self-Check: PASSED

- FOUND: api/src/tests/test_github_pr_store.py (18 tests, including `test_tracer_review_deliveries_decide_the_stored_review_state`)
- FOUND: commits ea4c7d72, 76efded9, e9d0d8df, a9207934, bc5066c0 (ancestors of HEAD)
- Acceptance greps: `async def record_pr_review` and `await record_pr_review` in github_service; `record_pr_snapshot(db, snap, now=now, source="reconcile")` in the discovery branch; `async def prune_pull_requests` and `PR_RETENTION` in github_service; `prune_pull_requests` in jobs.py
