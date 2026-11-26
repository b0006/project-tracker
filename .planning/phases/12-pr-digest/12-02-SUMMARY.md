---
phase: 12-pr-digest
plan: 02
subsystem: telegram, github, worker
tags: [telegram, github, worker, publications, pr-digest, tracer]
status: complete

requires:
  - phase: 12-pr-digest
    provides: "12-01: github_pull_requests, telegram_destinations, telegram_subscriptions, outbound_telegram destination_id/topic"
provides:
  - "github_service.record_pr_snapshot (the one store writer, first in apply_pr_snapshot) and digest_prs"
  - "pure core/pr_digest (PrRow, Recipient, Selection, is_waiting, select, org_pr_url) and integrations/pr_digest_format.render"
  - "publication_service (TOPICS, ensure_user_dm, sync_user_subscriptions, record_state)"
  - "pr_digest_service (TOPIC, DIGEST_EXPIRY, hour_key, run)"
  - "telegram_outbox_service.queue_publication and the topic-alone claim in claim_next_dm"
  - "the hourly pr_digest DB job (last in JOBS) behind PR_DIGEST_ENABLED, shown on GET /system/jobs"
  - "api/src/tests/pr_digest_helpers.py, complete for 12-03..12-05"
affects: [12-03, 12-04, 12-05, 12-06]

actuals:
  tokens: 14078
  tasks: 3
  commits: 4
plan_head_before: ffc202bc8322e5481443db468d8d28153c4d27d6
plan_head_after: 5b652c51a66e1121fe41b1edf4429bf4467e4016

tech-stack:
  added: []
  patterns:
    - "a user_dm publication is an ordinary dm outbox row with destination_id and topic; the claim sends it alone"
    - "subscription state_json {since, committed {seq, waiting}, inflight {dedupe_key, seq, waiting}}; inflight tracked by dedupe_key, never a row id"
    - "a new subscription is baselined at the current store, so a deploy sends nothing"

key-files:
  created:
    - api/src/core/pr_digest.py
    - api/src/integrations/pr_digest_format.py
    - api/src/services/publication_service.py
    - api/src/services/pr_digest_service.py
    - api/src/tests/pr_digest_helpers.py
    - api/src/tests/test_pr_digest_job.py
    - api/src/tests/test_publication_outbox.py
  modified:
    - api/src/core/config.py
    - api/src/services/github_service.py
    - api/src/services/telegram_outbox_service.py
    - api/src/worker/scheduler.py
    - api/src/worker/jobs.py
    - api/src/tests/test_github_status.py
    - api/src/tests/test_meeting_notify.py

key-decisions:
  - "The hour key reads ZoneInfo(settings.TEAM_TZ) directly instead of the private cycle_service._tz (same zone, no private import across services)"
  - "A failed or skipped inflight row is dropped and committed kept (the research rule), so a digest's content comes again next hour; 12-05 owns refining failed rows"
  - "The header counts the Waiting section as shown (waiting PRs not already in New)"
  - "pr_digest_helpers exposes a pr_digest_worker fixture (heartbeat, worker state reset, webhook secret, public URL) that test modules import with noqa F401"

patterns-established:
  - "queue_publication validates topic, destination kind and ownership before any write; ValueError writes nothing"

requirements-completed: []

coverage:
  - id: D1
    description: "A webhook PR that names no ticket becomes one store row and, on the next TEAM_TZ hour, one HTML DM to the linked lead only; the next hour sends nothing"
    requirement: PRD-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_tracer_a_webhook_pr_reaches_the_lead_as_one_digest_and_nobody_else"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_a_hostile_title_reaches_the_dm_escaped"
        status: pass
  - id: D2
    description: "PR_DIGEST_ENABLED off skips the job (no claim, destination, subscription or row) and the jobs view says turned_off; the period is the TEAM_TZ hour and a stale period does nothing"
    requirement: PRD-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_status.py#test_the_pr_digest_shows_as_turned_off_by_its_setting"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_with_the_switch_off_the_job_writes_nothing"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_pr_digest_job.py#test_the_period_is_the_team_hour"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_pr_digest_job.py#test_a_stale_period_does_nothing"
        status: pass
  - id: D3
    description: "A topic row is sent alone in either order, under the interval, quiet hours, 403 unlink and expiry; queue_publication refuses chat destinations and unknown topics and dedupes"
    requirement: PRD-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_publication_outbox.py"
        status: pass

duration: 15min
completed: 2026-11-25
---

# Phase 12 Plan 02: The PR digest tracer Summary

**A PR the webhook delivers lands in `github_pull_requests`. The next `TEAM_TZ` hour's `pr_digest` job sends it as one escaped HTML Telegram DM to each linked lead, and to no one else. The DM goes through a new publication path: a `dm` outbox row with a topic, claimed alone, under every existing DM rule.**

## Performance

- **Duration:** about 15 min
- **Completed:** 2026-11-25
- **Tasks:** 3 (one tracer, two TDD)
- **Files:** 7 created, 7 modified

## Accomplishments

- **The store's writer.** `github_service.record_pr_snapshot` is now the first statement of `apply_pr_snapshot`. It runs before the ticket links' stale return and has its own stale guard on `gh_updated_at` (equal seconds still apply). It sets `review_state` from `review_state_for` and follows the `ready_at` rule. A PR that names no ticket is therefore stored, with no `ticket_git_links` row. `digest_prs` reads every open PR plus every PR above a given id, in one query.
- **Pure modules.** `core/pr_digest` builds New (id above the committed `seq`, opened at or after `since`) and Waiting (open, ready, `review_required`, minus anything already in New). The trigger fires when New has a row or a PR has newly started waiting. `org_pr_url` builds links only for `GITHUB_ORG` repos. `integrations/pr_digest_format.render` produces the header, the two bold sections and one row per PR. Every people-written string goes through `safe` and then `esc`, and every href is built through `attr`.
- **Publications.** `publication_service` is the one writer of destinations and subscriptions (`TOPICS = {"pr_digest": {"user_dm"}}`). `pr_digest_service.run` subscribes active, non-system leads and baselines each new subscription at the current store. It skips a subscription while its inflight row is pending or sending, commits the inflight state once that row is sent or gone, and queues only when the trigger fires (`p:<sub id>:h:<hour>`, expiring after one hour).
- **The outbox.** `telegram_outbox_service.queue_publication` is the only entry point. It writes a `dm` row with `destination_id` and `topic`, sets `not_before` from `dm_not_before`, and inserts or ignores on `dedupe_key`. It raises for any other destination kind and for unknown topics. `claim_next_dm` sends a topic row alone and never merges it into the bell digest.
- **The job.** `pr_digest` is an hourly DB job, listed last in `JOBS` and run for the current period only. `PR_DIGEST_ENABLED` (default true) turns it off, and `GET /system/jobs` then shows `turned_off`.

## Task Commits

1. **Task 1 (tracer): webhook PR → store → hourly job → one DM to the linked lead** - `c4be74ff` (feat)
2. **Task 2: the switch, the jobs view, the hourly period** - `a59ab2b3` (test, RED) and `caea1447` (feat, GREEN)
3. **Task 3: a publication rides the DM path alone** - `5b652c51` (test)

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

None that change behaviour or scope. Notes:

- **Task 3 TDD:** the topic-alone claim and `queue_publication` were written in Task 1, as the plan's action list required. So the Task 3 tests passed as soon as they were written. To prove they guard the claim, I removed the topic-alone line, ran them, and two of them failed (both ordering cases). I then restored the line from the commit.
- **Task 2 TDD:** the hour-key and stale-period tests passed already at RED, because Task 1 built `hour_key` and `_run_pr_digest`. The RED failure came from the switch tests (`Settings has no attribute 'PR_DIGEST_ENABLED'`).
- **Inflight rows that failed or were skipped** are dropped and `committed` is kept. That is the research's rule, so the job never sticks on a dead row. 12-05 owns the finer handling of failed rows.
- `render` takes `now` and `budget`, and `select` takes `recipient`, but none of them uses these yet. This is on purpose: 12-04 adds ages, caps, the budget and the own-PR and bot rules inside the pure modules without changing their signatures.
- `.env.example` and the docs are not touched. Documentation belongs to 12-06 (PRD-04).

## Known Stubs

None that block this plan's goal. The unused parameters above are 12-04's planned extension points.

## Threat Flags

None beyond the plan's threat model. T-12-05 (only leads, and `may_get_dms` checked at both queue and claim), T-12-06 (`safe` + `esc`, tested with a hostile title), T-12-07 (hrefs only from `org_pr_url` through `attr`), T-12-08 (`queue_publication` refuses every kind except `user_dm`, tested) and T-12-09 (baseline, plus the topic row sent alone, tested in both orders) are all mitigated here.

## Verification

- Task 1: tracer + the GitHub, outbox, fan-out, job-list and layering suites passed (1416). Task 2: its verify set passed (118). Task 3: its verify set passed (120). `ruff check` and `ruff format --check` are clean on tracked files (`--extend-exclude '* 2.py'`).
- Plan-level: `pytest -q src/tests -k "telegram or github or layering or worker or pr_digest or publication"`: 2751 passed (4206 deselected).
- `git diff --exit-code 87149fd2 -- api/openapi.json ui/src/shared/api/generated` is empty: no contract change.

## Next Phase Readiness

12-03 (store: reviews, discovery, prune), 12-04 (content) and 12-05 (delivery state machine and layering locks) can build on these module boundaries and on `pr_digest_helpers` without editing a shared file.

## Self-Check: PASSED

- FOUND: the 7 created files (core/pr_digest.py, integrations/pr_digest_format.py, services/publication_service.py, services/pr_digest_service.py, tests/pr_digest_helpers.py, tests/test_pr_digest_job.py, tests/test_publication_outbox.py)
- FOUND: commits c4be74ff, a59ab2b3, caea1447, 5b652c51 (ancestors of HEAD)
- Acceptance greps: record_pr_snapshot and digest_prs in github_service, queue_publication in the outbox, the `"pr_digest": Job` entry, `"pr_digest"` in both job-list tests, `def test_tracer`, PR_DIGEST_ENABLED in config, scheduler and both test files, `pr_digest_enabled` in github_service and scheduler, at least five tests in test_publication_outbox.py (9), and `.topic` on 2 lines of the outbox
- Plan-level suite 2751 passed; contract unchanged; ruff clean
