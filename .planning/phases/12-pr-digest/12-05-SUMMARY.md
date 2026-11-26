---
phase: 12-pr-digest
plan: 05
subsystem: telegram, worker, publications
tags: [telegram, pr-digest, publications, quiet-hours, layering, tracer]
status: complete

requires:
  - phase: 12-pr-digest
    provides: "12-02: pr_digest_service.run, publication_service, queue_publication, pr_digest_helpers"
provides:
  - "pr_digest_service: the user_dm quiet-hours hold, the full in-flight table, the undeliverable advance, one counts-only log line per run"
  - "publication_service.sync_user_subscriptions -> Synced(subscribed, disabled): disable on demotion or deactivation (off not_eligible), re-enable with a fresh baseline, NOT_ELIGIBLE"
  - "telegram_outbox_service._stale_publications and UNSUBSCRIBED: waiting topic rows with no destination or no enabled subscription are skipped at claim"
  - "test_layering: one-writer rules for github_pull_requests, telegram_destinations, telegram_subscriptions; the no-chat-publication rule; purity and import locks"
affects: [12-06, 12-07]

actuals:
  tokens: 14436
  tasks: 3
  commits: 3
plan_head_before: 4908293b761a0ff7d5a69aae82168ba657f99231
plan_head_after: 791310bdc5557562263530ca8033ea4f024d94a8

tech-stack:
  added: []
  patterns:
    - "per-subscription run rules in order: destination hold, one in flight, deliverability, trigger; each run returns the count it falls under"
    - "the sync owns eligibility: a state_json.off marker separates a sync-disabled subscription from one a later control turns off"
    - "a correlated EXISTS over subscriptions inside the claim's UPDATE skips stale publications without writing the subscription"

key-files:
  created: []
  modified:
    - api/src/services/pr_digest_service.py
    - api/src/services/publication_service.py
    - api/src/services/telegram_outbox_service.py
    - api/src/tests/test_pr_digest_job.py
    - api/src/tests/test_publication_outbox.py
    - api/src/tests/test_layering.py

key-decisions:
  - "The quiet-hours hold comes before the in-flight resolution, so a run inside the window leaves state_json byte-for-byte unchanged; the sync (demotion) still runs at night"
  - "sync_user_subscriptions now returns Synced(subscribed, disabled) instead of a bare list, so the disabled count reaches the log line; the one other caller (test_publication_outbox._publish) reads .subscribed"
  - "The undeliverable advance commits the highest stored id and every waiting PR from the same digest_prs read (like the baseline), not only the PRs the lead may see"
  - "_stale_publications checks every pending topic row, due or still held, so a demoted lead's night-held digest is skipped at once"
  - "The no-chat-publication rule also catches .values(kind=...) on a TelegramDestination statement with any kind but the constant user_dm, not only TelegramDestination(...) rows"

patterns-established:
  - "a log sweep over caplog at DEBUG that checks the digest runs for user ids and every record (the send step included) for titles, logins, repo, PR numbers, chat ids and the token"

requirements-completed: []

coverage:
  - id: D1
    description: "A night of PRs is held by the quiet hours with the state untouched and arrives as one 09:00 digest covering all three; the sent digest becomes committed and nothing repeats"
    requirement: PRD-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_tracer_a_night_of_prs_arrives_as_one_morning_digest"
        status: pass
  - id: D2
    description: "One in flight: pending or sending before expiry holds; failed, skipped or pending past expiry is dropped and its PRs come back; a pruned sent row counts as sent; one lead's row never holds another's"
    requirement: PRD-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_a_pending_digest_holds_the_subscription"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_the_prs_of_a_failed_send_come_back_in_the_next_digest"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_one_leads_digest_in_flight_never_holds_another_leads"
        status: pass
  - id: D3
    description: "An undeliverable lead (unlinked, DMs off, no token) has committed advanced with no row, and relinking replays nothing"
    requirement: PRD-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_an_undeliverable_lead_gets_no_backlog_after_relinking"
        status: pass
  - id: D4
    description: "A demoted or deactivated lead is unsubscribed (off not_eligible) and their waiting digest is skipped unsubscribed at claim; re-promotion re-enables with a fresh baseline; a subscription off without the marker stays off; a NULL destination, a missing or disabled subscription is skipped at claim"
    requirement: PRD-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_a_former_lead_is_unsubscribed_and_their_waiting_digest_never_sent"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_a_lead_promoted_again_starts_from_a_fresh_baseline"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_publication_outbox.py#test_a_waiting_publication_nobody_subscribes_to_is_skipped_at_claim"
        status: pass
  - id: D5
    description: "One counts-only log line per run, INFO when queued or disabled, else DEBUG; no title, login, repo, PR number, chat id, user id or token in the records"
    requirement: PRD-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_each_run_logs_one_counts_only_line"
        status: pass
  - id: D6
    description: "Layering: one writer each for the PR store, destinations and subscriptions; no chat destination or pub row; pure modules and service import locks"
    requirement: PRD-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_layering.py"
        status: pass

duration: 25min
completed: 2026-11-25
---

# Phase 12 Plan 05: Delivery rules and layering locks Summary

**The PR digest now waits out the night and sends one morning digest. It keeps one digest in flight per lead and brings a failed send's PRs back in the next one. It replays nothing after a relink, stops for anyone who is no longer an active lead, and logs only counts. The PR store and the publication tables are locked to their one writer, and no code path can queue a publication to a chat.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-25
- **Tasks:** 3 (one tracer, two TDD)
- **Files:** 6 modified

## Accomplishments

- **The run's rules, in order** (`pr_digest_service`, with the module docstring updated to match):
  1. **Quiet hours.** For a `user_dm` destination, `quiet_end(now, TELEGRAM_QUIET_HOURS, ZoneInfo(TEAM_TZ))` holds the subscription. The state is left untouched and nothing is queued, counted as `held`.
  2. **The in-flight row,** read by `dedupe_key`:
     - `pending` or `sending` before `expires_at` holds the subscription.
     - `sent`, or no row (pruned), is committed.
     - `failed`, `skipped`, or `pending` at or after `expires_at` is dropped and `committed` is kept.
  3. **An undeliverable lead** (Telegram off, unlinked, DMs off) gets no row. The committed state moves to the current one: the highest stored id and the PRs waiting now.
  4. **The trigger** decides whether a digest is queued.
  5. **One log line** per run on `tracker.worker`: `pr digest: queued N, nothing new N, held N, not deliverable N, disabled N`. It goes out at INFO when something was queued or disabled, otherwise at DEBUG.
- **Eligibility** (`publication_service.sync_user_subscriptions`):
  - It turns off the enabled subscriptions of anyone no longer in the eligible set: `enabled` false, `state_json.off` `not_eligible`, in-flight dropped.
  - It turns them back on with a fresh baseline when the user is a lead again.
  - It never re-enables a subscription that was disabled without the marker.
  - It returns `Synced(subscribed, disabled)`.
  - The docstring states D-16: Telegram code never writes subscriptions.
- **The claim** (`telegram_outbox_service._stale_publications`, called after `_stale_meeting_dms`): a pending topic row whose destination is gone, or whose subscription is missing or disabled, becomes `skipped` with `unsubscribed`. Its body and lease are cleared. The step only reads subscriptions.
- **Layering locks** (`test_layering.py`, 13 new test functions):
  - Three one-writer rules over `_link_writes`, each with 12 write forms, pass cases and a sees-the-writer test.
  - The no-chat-publication AST rule, with 7 caught forms and 5 passing forms. It also proves it inspects the real `user_dm` insert.
  - Purity allow-lists for `core/pr_digest` and `integrations/pr_digest_format`.
  - Import locks for `pr_digest_service` and `publication_service`.

## Task Commits

1. **Task 1 (tracer): a night of PRs becomes one morning digest; a failed send's PRs come back** - `d126a3df` (feat)
2. **Task 2: no backlog after relinking, former leads unsubscribed, counts-only log** - `e59b289f` (feat)
3. **Task 3: one-writer, no-chat-publication, purity and import locks** - `791310bd` (test)

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

None that change behaviour or scope. Notes:

- **The tracer feedback gate:** `<verify>` was re-run end to end after Task 1 and passed (63 tests, ruff clean) before Task 2 started.
- **TDD on Tasks 2 and 3:** the service change and the tests went into one commit per task, with no separate RED commit. To prove the tests guard the rules, I disabled three things and re-ran the tests: `_stale_publications`, the re-enable branch and the undeliverable advance. Ten tests failed, covering all three rules. Task 1 got the same check with the quiet hold and the expiry check disabled, and two tests failed. After each check I restored the code from a copy.
- **The user-id part of the log sweep covers only the digest runs.** The send step has logged `telegram: DM to user <id> sent` since Phase 6, and `telegram_outbox.py` is outside this plan's six files. The title, login, repo, PR number, chat id and token checks cover every record, the send step and the job lines included.
- **The return type of `sync_user_subscriptions` changed** from a list to `Synced`, because the run needs the disabled count. Its only other caller, the test helper `_publish` in `test_publication_outbox.py`, was updated in the same commit.
- **STATE.md and ROADMAP.md were updated.** The plan's executor rules say not to edit them, but the orchestrator's success criteria ask for both, so I followed the orchestrator, as 12-03 and 12-04 did.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. All five threats are mitigated and tested:

- **T-12-18:** the quiet-hours hold, one digest in flight per lead, and the undeliverable advance.
- **T-12-19:** the sync turns off a former lead's subscription, and `_stale_publications` skips their waiting row.
- **T-12-20:** the counts-only log line and the caplog sweep.
- **T-12-21:** the no-chat-publication rule.
- **T-12-22:** the three one-writer rules.

No package was installed.

## Verification

- Task 1: `test_pr_digest_job.py`, `test_publication_outbox.py` and `test_telegram_outbox.py` all passed (63 tests). `ruff check` and `ruff format --check` are clean.
- Task 2: the same suites plus `test_telegram_secrets.py` and `test_telegram_isolation.py` passed (102 tests). Ruff is clean.
- Task 3: `test_layering.py` passed (1725 tests). Ruff is clean. The file has 42 test functions, up from 29.
- Plan-level: `pytest -q src/tests -k "pr_digest or publication or telegram or layering"` passed (2427 passed, 5248 deselected). `git diff --exit-code 87149fd2 -- api/openapi.json ui/src/shared/api/generated` prints nothing, so there is no contract change.
- Acceptance greps all find their targets: `quiet_end` and `pr digest: queued` in the service; `def test_tracer_a_night_of_prs_arrives_as_one_morning_digest`; `async def _stale_publications` and `"unsubscribed"` in the outbox; `not_eligible` in the publication service; `GithubPullRequest`, `TelegramSubscription` and `pr_digest_format` in `test_layering.py`.

## Next Phase Readiness

12-06 (docs and the full gate) can document the delivery rules as built. Two of them run against this plan's docstrings, the module's rule list and the `Synced` return: the full api suite and the MCP-SETUP and ARCHITECTURE checks.

## Self-Check: PASSED

- FOUND: the 6 modified files
- FOUND: commits d126a3df, e59b289f, 791310bd (ancestors of HEAD)
- Acceptance greps, the plan-level suite and the contract check as listed under Verification
