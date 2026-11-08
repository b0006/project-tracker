---
phase: 04-github-automation-and-background-worker
plan: 05
subsystem: github-automation
tags: [github, worker, inbox, recompute, keys, gh-03, gh-04, d-15, d-16, d-17]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: TicketGitLink (uq_git_links_pr / uq_git_links_branch), GithubDelivery"
  - phase: 04-github-automation-and-background-worker
    provides: "04-02: user_service.github_system_user"
  - phase: 04-github-automation-and-background-worker
    provides: "04-03: worker.loop.tick and the scheduler's SessionFactory"
  - phase: 04-github-automation-and-background-worker
    provides: "04-04: the receiver, HANDLED_EVENTS, enqueue, github_helpers, the draft-PR fixture"
provides:
  - "core/github_keys.py (pure): keys_in, CLOSING_RE, closing_keys, is_revert, pr_keys, branch_drives, commit_keys"
  - "services/github_parser.py (pure): GhUser, GhRepoRef, GhBranchRef, GhPullRequest, PullRequestEvent (extra=ignore), ActorRef, actor_ref, PrSnapshot, parse_pull_request"
  - "github_service: next_pending, process_delivery, record_failure, apply_pr_snapshot, LinkFacts, FORWARD, UNTOUCHED, desired_status (pure), link_facts, recompute"
  - "ticket_service.update_ticket(event_extra=) merged into STATUS_CHANGE / CLOSE / REOPEN payloads"
  - "worker/inbox.py: drain_once, describe_error, MAX_DELIVERY_ATTEMPTS = 5, ERROR_MAX_CHARS = 500"
  - "worker/loop.py: the inbox drain is the first tick step (INBOX_BATCH = 50)"
affects: [04-06, 04-12, 04-15, 04-24, push-events, identity, reconcile]

actuals:
  tokens: 14000
  tasks: 2
  commits: 3
plan_head_before: 674835537a7f406baf5a4d11bec878615b1a1f9d
plan_head_after: 9be0c5360ae6d55da0db7abd630635647b678151

tech-stack:
  added: []
  patterns:
    - "One delivery = one fresh session: next_pending -> process_delivery -> commit; on any exception rollback, close, then a second session records the failure (never nested under BEGIN IMMEDIATE)"
    - "PR link upsert: sqlite insert ... on_conflict_do_update(index_elements=[ticket_id, repo_full_name, pr_number], index_where=text(\"kind = 'pr'\"), set_ from stmt.excluded) so UTCDateTime/JSON processing applies; source and created_at keep their first values"
    - "Links are re-read as plain columns (link_facts) after the Core upsert, never as identity-mapped ORM rows"
    - "Stored/logged errors: describe_error keeps ValidationError field paths + types only (include_input=False), StatementError only exc.orig, one line, <= 500 chars"

key-files:
  created:
    - api/src/core/github_keys.py
    - api/src/services/github_parser.py
    - api/src/worker/inbox.py
    - api/src/tests/test_github_keys.py
    - api/src/tests/test_github_recompute.py
  modified:
    - api/src/services/github_service.py
    - api/src/services/ticket_service.py
    - api/src/worker/loop.py
    - api/src/tests/test_github_webhook.py

key-decisions:
  - "The IN_REVIEW -> IN_PROGRESS backward move requires closed_unmerged_now AND a closed driving PR among the links; RESEARCH Pattern 3's extra 'and not open_prs' was dropped, so a ready PR closing unmerged while a draft PR stays open moves the ticket back to IN_PROGRESS (an open ready PR would make the target IN_REVIEW anyway)"
  - "Fork PRs and Bot-authored PRs are link-only already in apply_pr_snapshot (D-13), since the parser exposes is_fork and author.is_bot; 04-06 adds the fixtures and GIT_LINK events"
  - "ready_at is the snapshot's updated_at the first time the PR is seen open and not draft (deterministic, no service clock), kept afterwards"
  - "A stale (strictly older) snapshot skips both the upsert and the recompute for that ticket; an equal updated_at applies"
  - "A pending row for an event that is not handled is marked ignored (never retried) instead of failing"
  - "keys_in skips digit runs longer than the id cap before int(), so a hostile 'UL-<5000 digits>' body cannot raise Python's int digit-limit ValueError and poison the delivery"
  - "Logs carry the row id, delivery id, event and the sanitised error only; no traceback (a pydantic traceback would print input values)"

patterns-established:
  - "Status moves from GitHub go only through github_service.recompute -> ticket_service.update_ticket(event_extra={source: github, repo, pr, ref, delivery_id})"

requirements-completed: []
requirements-advanced: [GH-03, GH-04]

coverage:
  - id: D1
    description: "A queued draft-PR delivery is drained on the next tick: branch+title and 'closes' keys move TODO -> IN_PROGRESS, 'see' only links, the STATUS_CHANGE payload carries source/repo/pr/ref/delivery_id and the actor is the github system user; a redelivery is 202 duplicate and moves nothing"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_a_queued_draft_pr_moves_its_tickets_on_the_next_tick"
        status: pass
    human_judgment: false
  - id: D2
    description: "A crash mid-unit rolls everything back, leaves the row pending with attempts 1, and the next tick applies it exactly once"
    requirement: GH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_a_crash_mid_unit_leaves_the_row_pending_and_the_next_tick_applies_it_once"
        status: pass
    human_judgment: false
  - id: D3
    description: "Key table: case forms, boundaries (XUL-9, UL-90, UL-9x), cap, huge numbers, closing keywords, link-only body keys, reverts, branch_drives, commit_keys"
    requirement: GH-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_github_keys.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "desired_status table (47 rows): precedence, Edge 10 multi-PR, non-default merges, guards, transition-gated backward move, link-only/unknown links ignored, replay no-op, order independence"
    requirement: GH-04
    verification:
      - kind: unit
        ref: "api/src/tests/test_github_recompute.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "A strictly older PR snapshot changes no field; an equal one applies"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_an_older_snapshot_changes_no_field_and_an_equal_one_applies"
        status: pass
    human_judgment: false
  - id: D6
    description: "End to end: only the closing delivery moves IN_REVIEW back; a person's later move wins over a replayed closed snapshot; BLOCKED is untouched by a reopened ready PR"
    requirement: GH-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_only_the_closing_delivery_moves_a_ticket_back_and_a_person_wins_after"
        status: pass
    human_judgment: false
  - id: D7
    description: "A PR naming no existing ticket (or no key) stores no link and moves nothing"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_a_pr_naming_no_existing_ticket_changes_nothing"
        status: pass
    human_judgment: false
  - id: D8
    description: "A poison delivery is retried, ends failed after 5 attempts with a single-line error <= 500 chars and no payload text (stored or logged), and the next pending delivery is processed on the same tick"
    requirement: GH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_webhook.py#test_a_poison_delivery_ends_failed_after_5_attempts_and_never_blocks_the_queue"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-11-08
---

# Phase 4 Plan 05: Inbox Drain, Key Matching and the Status Recompute Summary

**The worker now turns a stored pull-request delivery into ticket moves on its next tick. The inbox drain is the first step of every tick and runs one delivery per transaction. Head-ref, title and `closes UL-n` keys drive status; any other body key only links. Each ticket's target comes from a pure `desired_status` over all of its links, and the move goes through `ticket_service.update_ticket` with a `source: "github"` payload credited to the `github` system user. BLOCKED, WONTFIX, IDEA and DONE tickets are never touched. The only backward move happens in the delivery that saw the PR close unmerged. A poison delivery ends `failed` after 5 attempts and never blocks the queue.**

## Performance

- **Duration:** about 12 min
- **Tasks:** 2 of 2
- **Files:** 9 (5 created, 4 modified)

## Accomplishments

- `core/github_keys.py` (pure) reuses `TICKET_KEY_IN_TEXT` and adds `CLOSING_RE` (the plan's closing-keyword regex), `pr_keys` (revert check first), `branch_drives` (none for bots and `revert-` branches) and `commit_keys` for 04-06's pushes.
- `services/github_parser.py` (pure) holds the Pydantic models with `extra = "ignore"`. `parse_pull_request` returns a frozen `PrSnapshot`: state `merged` when `merged` is set or `merged_at` is present, plus `is_fork` and the author's `ActorRef`.
- `github_service`:
  - `next_pending` orders rows by attempts, then id.
  - `process_delivery` parses the payload, calls `apply_pr_snapshot`, then marks the row `done`.
  - `apply_pr_snapshot` upserts one link per existing named ticket on the PR partial index and skips strictly older snapshots. It reports `closed_unmerged_now` per ticket, and `recompute` then runs for each ticket.
  - `desired_status` and `LinkFacts` are pure.
- `ticket_service.update_ticket(event_extra=)` adds the GitHub keys to the STATUS_CHANGE, CLOSE and REOPEN payloads. The extra keys never override `field`, `from` or `to`.
- `worker/inbox.drain_once` opens a fresh session per delivery. On failure it rolls back, closes that session, and records the failure in a second session. Each row is tried at most once per call. `loop.tick` runs it first, with a limit of 50.

## Task Commits

1. **Task 1 (tracer): a queued draft-PR delivery moves its tickets on the next worker tick** - `db1d03e` (feat). The tracer gate passed: `<verify>` was re-run end to end before expanding.
2. **Task 2 (TDD): key and recompute tables, staleness, poison**
   - RED `238eb78` (test). `test_desired_status[branch-only-never-back]` failed: `closed_unmerged_now=True` with only a branch link still moved IN_REVIEW back to IN_PROGRESS.
   - GREEN `9be0c53` (fix). The backward move now also needs a closed driving PR among the links.

## TDD Gate Compliance

The RED commit `238eb78` holds tests only and had one genuine failing assertion (above). The GREEN commit `9be0c53` changes only `desired_status`. No refactor commit was needed. Most of Task 2's table rows passed at RED because Task 1 already implemented `branch_drives`, `commit_keys` and the error sanitiser. The plan listed those under Task 2, but the tracer needed them, so Task 2's rows pin behaviour that already existed.

## Verification

- Backend: `pytest -q` **1330 passed** (4 warnings, all from before this plan). The listed suites pass: `test_github_webhook`, `test_github_keys`, `test_github_recompute`, `test_worker_loop` and `test_layering` (services still never commit).
- `ruff@0.17.2 check` and `format --check` are clean.
- UI: vitest **636 passed** and ESLint is clean. There is no UI change, so the build was not re-run.
- OpenAPI: a fresh export is byte-identical to `api/openapi.json` (no route or schema change), so no codegen was needed.
- Acceptance greps:
  - `def desired_status`, `event_extra`, `TICKET_KEY_IN_TEXT` in github_keys, `drain_once` in loop.py, `MAX_DELIVERY_ATTEMPTS = 5`, `def branch_drives` and `def commit_keys` are all found.
  - There is no second plain `UL` regex, and no httpx import in the three pure or offline modules.
  - The `test_github_recompute.py` count is 51 (at least 30 required).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A stray `closed_unmerged_now` could move a ticket backwards**
- **Found during:** Task 2 (the RED table)
- **Fix:** the backward move also requires a driving PR in state `closed`.
- **Files:** api/src/services/github_service.py
- **Commit:** 9be0c53

**2. [Plan detail] `desired_status` differs from RESEARCH Pattern 3 on purpose**
- Pattern 3 gated the backward move on `not open_prs`. That would leave a ticket IN_REVIEW after its only ready PR closed unmerged while a draft PR is still open. Dropping the gate matches the plan's truth ("nothing moves backwards except IN_REVIEW → IN_PROGRESS in the one unit that saw a driving PR go open → closed-unmerged"). Row `closed-now-draft-left` pins this.
- **Commit:** db1d03e

**3. [Rule 2 - Correctness] Huge key numbers could poison a delivery**
- A digit run beyond Python's int-from-string limit would raise `ValueError` inside the parser. `keys_in` now skips any run longer than the id cap. Row `huge-number-no-error` pins this.
- **Commit:** db1d03e

**4. [Rule 2 - Security] Errors and logs never carry payload text**
- A plain `repr(exc)` or `log.exception` would include payload values: pydantic prints `input_value=…` and SQLAlchemy prints its parameters. `describe_error` keeps only field paths and error types, or the driver message, and the drain logs no traceback. The poison test asserts that the payload text is absent from both the stored error and the captured logs.
- **Commit:** db1d03e

**5. [Scope] Fork and bot PRs are link-only now**
- D-13 says forks and bots only link. Because the parser exposes `is_fork` and `author.is_bot`, `apply_pr_snapshot` already sets `drives=False` for them. 04-06 brings the fixtures, tests and `GIT_LINK` events.

**Total deviations:** 5 (1 bug, 2 correctness/security, 1 plan-detail, 1 scope note). **Impact:** none on the plan's interfaces; 04-06 can build on them as listed.

## Known Stubs

None.

## Threat Flags

None. There is no new endpoint and no network code. The worker only reads rows the receiver already verified. T-04-09 and T-04-11 are mitigated as planned (tracer duplicate test, poison test).

## Next Phase Readiness (04-06)

- Widen `HANDLED_EVENTS` and `process_delivery`'s event switch. `apply_pr_snapshot`, `recompute` and `desired_status` are the call sites to reuse.
- Swap `user_service.github_system_user(db)` in `process_delivery` for `resolve_actor`.
- Still to add in 04-06:
  - Deleting non-manual PR links whose ticket is no longer mentioned (title edits).
  - Carrying driving branch links into the PR's drive set.
  - `GIT_LINK` events.
- `LinkFacts` for branch links expects state `open` while the branch exists and `closed` once it is deleted.

## Self-Check: PASSED

- FOUND: api/src/core/github_keys.py, api/src/services/github_parser.py, api/src/worker/inbox.py, api/src/tests/test_github_keys.py, api/src/tests/test_github_recompute.py
- FOUND: db1d03e, 238eb78, 9be0c53 (ancestors of HEAD)
