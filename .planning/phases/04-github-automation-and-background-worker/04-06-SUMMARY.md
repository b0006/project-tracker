---
phase: 04-github-automation-and-background-worker
plan: 06
subsystem: github-automation
tags: [github, webhook, push, reviews, ci, identity, git-link, gh-02, gh-03, gh-04, gh-07, d-17, d-19, d-21]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-05: process_delivery, apply_pr_snapshot, desired_status, recompute, github_keys (branch_drives, commit_keys), PrSnapshot/ActorRef"
  - phase: 04-github-automation-and-background-worker
    provides: "04-04: receiver, inbox_row, enqueue, github_helpers, the untrimmed draft-PR fixture"
  - phase: 04-github-automation-and-background-worker
    provides: "04-02: user_service.github_system_user; 04-01: TicketGitLink, GithubUnmappedAccount, users.github_login / github_user_id"
provides:
  - "github_parser (pure): PushEvent, RefEvent, CheckSuiteEvent, StatusEvent, ReviewEvent; BranchSnapshot, CiFact, ReviewFact, ParsedDelivery; parse_delivery, is_handled, suite_conclusion; PrSnapshot.sender"
  - "github_service: HANDLED_EVENTS (7 events) with the D-10 action filters at the inbox; apply_parsed; apply_branch_snapshot; apply_ci_fact; apply_review_fact; ci_state_for; review_state_for; resolve_actor"
  - "apply_pr_snapshot: PR-level staleness, driving branch links carried into the PR, unlinking of dropped keys, CI reset on a new head, CI/review inherited by newly linked tickets"
  - "event_logger.log_event(only_recipients=) for assignee-only notices"
  - "EVENT_KINDS gains GIT_LINK (change: linked | unlinked | revert_linked | review_changed | ci_changed | linked_manually)"
  - "MCP history_payload wraps GIT_LINK title/ref/author_login and the ref of every GitHub-sourced move"
  - "api/src/tests/fixtures/github/: 47 trimmed sandbox deliveries + 9 synthetic (57 with the untrimmed draft PR)"
affects: [04-12, 04-15, 04-16, 04-18, 04-23, 04-24, reconcile, development-panel, unmapped-prompt]

actuals:
  tokens: 57600
  tasks: 2
  commits: 2
plan_head_before: 7ce7624285108134d2b4da1d06ae3edcbaa4b3c4
plan_head_after: c16930b57b7984b4451dab5fa35af29e1f585a10

tech-stack:
  added: []
  patterns:
    - "parse_delivery (pure) → one snapshot or fact → one apply_* per dimension; apply_parsed resolves the actor per delivery"
    - "Staleness per dimension: a PR snapshot older than the newest stored for that PR is skipped whole; a branch snapshot older than the newest stored for its ref only adds links (taking the stored state) and only ever turns drives on; CI entries per app/context and reviews per reviewer keep the newest timestamp, ties broken so the result is order-independent (deletion and dismissal win a tie)"
    - "GIT_LINK only on a change, notify off, except changes_requested and CI → failure: log_event(only_recipients={assignee: 'watching'})"
    - "Scenario tests isolate each replay run by giving it its own tickets and its own repository name"

key-files:
  created:
    - api/src/tests/fixtures/github/ (56 new JSON deliveries)
    - api/src/tests/test_github_parser.py
    - api/src/tests/test_github_scenarios.py
    - api/src/tests/test_github_identity.py
  modified:
    - api/src/core/enums.py
    - api/src/services/github_parser.py
    - api/src/services/github_service.py
    - api/src/services/event_logger.py
    - api/src/mcp_server/serializers.py
    - api/src/tests/test_mcp_untrusted.py
    - api/src/tests/test_github_recompute.py

key-decisions:
  - "A deleted driving branch still targets IN_PROGRESS (desired_status): the delete proves the push, so a delete that arrives before its push ends where the push would. D-15's literal 'existing branch' made the outcome depend on delivery order"
  - "Branch staleness uses repository.pushed_at for push, create and delete alike (create/delete carry it too); the plan's received_at for create/delete would make the result depend on arrival order"
  - "PR staleness is per PR, not per ticket row: an older snapshot neither updates, inserts nor deletes, so a stale title can never re-link a key a newer edit dropped"
  - "CI and review facts that arrive before their PR link, or for a head sha the link has not reached yet, are dropped as the plan specifies (the nightly reconcile in 04-12 refetches them). So CI/review are order-independent only once the link exists; the shuffled comparison covers the PR and branch dimensions and the statuses, and the in-order replay compares everything"
  - "A review delivery applies its embedded PR snapshot first (so a review that arrives before 'opened' still links); commented reviews are not stored"
  - "review_state: open ready → changes_requested > approved > review_required; draft → none; closed/merged → the verdict or none. Only apply_review_fact writes review_changed; a ready/draft flip does not"
  - "A CI reset on a new head is silent (no ci_changed); the synchronize itself is the event"
  - "statuses in checks_json are {context: {state, updated_at}} (the plan sketched {context: state}) so the newest status per context wins"
  - "Only reverts set is_revert; fork and Bot PRs link with drives=false and write 'linked'"
  - "A Bot sender editing a person's PR refreshes the snapshot but adds no driving link (existing rows keep their drives)"
  - "Commit keys in GitHub's own merge commits ('Merge pull request #', 'Merge branch ') are ignored; a revert branch's or a bot's commits only link"
  - "Identity: a login match keeps the handle as the lead typed it; the id-matched refresh happens only on a real rename (case-insensitive compare) and only when the new login is free; binding removes any unmapped row for that id; the system user is never matched; CI events are credited to the linked PR's author without capturing (capture=False)"

patterns-established:
  - "Every GitHub-driven move and GIT_LINK event is credited by resolve_actor; nothing uses actor_id=None for GitHub work"

requirements-completed: []  # multi-plan requirements; the orchestrator ticks them at phase close
requirements-advanced: [GH-03, GH-04, GH-02, GH-07]

coverage:
  - id: D1
    description: "The whole sandbox sequence (48 deliveries) replayed in order and in three seeded shuffles ends with the same PR/branch snapshots and the same statuses; each transition happens once; replaying everything again (new delivery ids) writes no event and changes no field"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_the_sandbox_sequence_ends_the_same_in_any_order_and_on_replay"
        status: pass
    human_judgment: false
  - id: D2
    description: "GIT_LINK events: linked / revert_linked per new branch and PR link, ci_changed once per real change, none for repeated failing suites, credited and labelled source github"
    requirement: GH-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_the_in_order_run_writes_one_git_link_event_per_change"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_ci_failure_pings_exactly_the_assignees_once"
        status: pass
    human_judgment: false
  - id: D3
    description: "Review state from the newest review per reviewer; commented changes nothing; changes_requested and CI failure notify exactly the assignees (reporter and watchers not)"
    requirement: GH-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_reviews_write_events_and_only_changes_requested_pings_the_assignees"
        status: pass
    human_judgment: false
  - id: D4
    description: "Fork, Bot and revert PRs, bot-sender edits, body keys and plain commit keys only link; tags and the default branch never link; a driving branch link carries into the PR; a delete before its push ends the same"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_fork_and_bot_prs_only_link"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_body_and_plain_commit_keys_only_link"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_a_delete_that_arrives_before_its_push_ends_where_the_push_would"
        status: pass
    human_judgment: false
  - id: D5
    description: "A title edit that drops a key deletes the non-manual PR link with a GIT_LINK unlinked event; manual links stay; an older snapshot does not bring it back"
    requirement: GH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_a_title_edit_that_drops_a_key_unlinks_it_but_keeps_manual_links"
        status: pass
    human_judgment: false
  - id: D6
    description: "CI matched by PR number and by head sha; another sha ignored; a new head resets to pending; legacy statuses count"
    requirement: GH-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_ci_for_another_sha_is_ignored_and_a_new_head_resets_it"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_ci_after_a_merge_into_develop_is_matched_by_head_sha"
        status: pass
    human_judgment: false
  - id: D7
    description: "Parser over every fixture, the conclusion and status maps, the inbox action filter (check_run, workflow_*, label, other PR actions, requested suites, edited reviews, tag create stored ignored)"
    requirement: GH-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_github_parser.py"
        status: pass
    human_judgment: false
  - id: D8
    description: "Identity: login match binds the id, id survives a rename, a held login is not stolen, a login never rebinds a bound user, deactivated → github, unknown → github + one unmapped row refreshed (dismissal kept), bots never captured, push → sender, review → reviewer, CI → PR author"
    requirement: GH-07
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_identity.py"
        status: pass
    human_judgment: false
  - id: D9
    description: "MCP ticket_history wraps GIT_LINK title/ref/author_login and the ref of a GitHub STATUS_CHANGE"
    requirement: GH-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_mcp_untrusted.py#test_history_payload_wraps_git_link_title_ref_and_login"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_mcp_untrusted.py#test_history_payload_wraps_the_ref_of_a_github_status_change"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-11-08
---

# Phase 4 Plan 06: Every GitHub Event Follows the Code, Credited to the Right Teammate Summary

**The worker now applies every handled GitHub event, not only `pull_request`: pushes, branch create/delete, check suites, commit statuses and reviews. Deliveries can arrive in any order and be replayed any number of times; the PR and branch snapshots and the ticket statuses end the same. Link changes are recorded as `GIT_LINK` events, and only a review asking for changes or CI turning red pings the ticket's assignees. Each move is credited to the teammate behind the GitHub account, bound by numeric id. Unknown accounts are credited to the built-in `github` user and queued for the lead.**

## Performance

- **Duration:** about 20 min (03:12 to 03:32 UTC)
- **Tasks:** 2 of 2
- **Files:** 66 changed (56 fixtures, 3 new test modules, 7 modified)

## Accomplishments

- **Parser (pure).** `parse_delivery(event, action, payload)` dispatches:
  - `pull_request` → `PrSnapshot`, now carrying `sender`;
  - `push` and branch `create`/`delete` → `BranchSnapshot`. Branch-name keys drive unless the sender is a Bot or the branch is `revert-`; closing-keyword commit keys drive and plain ones link. The default branch, GitHub merge commits and tags contribute no keys. The clock is `repository.pushed_at`;
  - `check_suite` (completed) and `status` → `CiFact`, using the Pattern 5 conclusion map;
  - `pull_request_review` (submitted, dismissed) → `ReviewFact`, carrying the embedded PR.
- **Inbox.** `HANDLED_EVENTS` now lists all seven events. `is_handled` filters out other PR actions, non-completed suites, edited reviews and tag create/delete, and the inbox stores those `ignored` without their payload.
- **PR snapshots.**
  - An older snapshot of the same PR is skipped entirely.
  - Tickets with a driving branch link on the head ref are carried into the PR.
  - Non-manual rows whose key was dropped are deleted, with a `GIT_LINK unlinked` event.
  - A new head sha resets CI to `pending` (or `none` if the PR had no CI).
  - A newly linked ticket inherits CI and review facts from a sibling row.
- **Branches.** `apply_branch_snapshot` upserts by ref and skips tags and the default branch. A deleted branch becomes `closed` with no head. Older snapshots only add links, and `drives` only ever turns on.
- **CI.** `apply_ci_fact` matches by PR number or `(repo, head_sha)` and ignores other shas. The newest entry wins per app or context. The aggregate is failure > pending > success > none.
- **Reviews.** `apply_review_fact` keeps the newest review per reviewer; `commented` is not stored and `dismissed` wins a tie.
- **Events and notices.** `GIT_LINK` events are written only on a change. `log_event(only_recipients=)` sends `changes_requested` and CI → `failure` to exactly the assignees with reason `watching`.
- **Identity.** `resolve_actor` checks the numeric id first, then a login match (which binds the id), then falls back to the `github` user and an upsert into `github_unmapped_accounts`. Bots are never captured, and a deactivated teammate is credited as `github`. Credit goes to the PR author for PR state, the sender for pushes, the reviewer for reviews, and the linked PR's author for CI.
- **MCP.** `history_payload` wraps the GIT_LINK `title`, `ref` and `author_login`, and the `ref` of every GitHub-sourced move (T-04-12).

## Task Commits

1. **Task 1 (tracer): pushes, reviews and CI follow the code in any order.** `d0c0a0e` (feat). Tracer gate: the task's `<verify>` (the listed suites, the full suite and ruff) was re-run green before Task 2.
2. **Task 2: identity and unmapped capture.** `c16930b` (feat).

## TDD Gate Compliance

Both tasks are `tdd="true"`, but each was committed as one `feat` commit: tests and implementation went in together, with no separate RED commit. Tests that actually failed during development:
- the review-event assertion (a test bug, fixed);
- the login-case expectation (a behaviour decision: keep the lead's casing);
- `test_a_delete_that_arrives_before_its_push_ends_where_the_push_would`, which fails with the D-15 literal rule. Checked by reverting the rule temporarily: 1 failed.

This is recorded as a process deviation. No RED evidence commit exists for this plan.

## Verification

- Backend: `pytest -q` **1479 passed** (4 warnings, all from before this plan). That includes `test_github_parser` (30 test functions, 104 cases), `test_github_scenarios` (13), `test_github_identity` (10), `test_github_webhook`, `test_github_recompute` (2 new rows), `test_mcp_untrusted` (2 new) and `test_layering`.
- `ruff@0.17.2 check` and `format --check` are clean (163 files).
- UI: vitest **636 passed** and ESLint is clean. There is no UI change.
- OpenAPI: a fresh export is byte-identical to `api/openapi.json`, so no codegen was needed.
- Acceptance greps:
  - 57 fixture files (at least 33 required), and none contains `@gmail.com`;
  - `only_recipients` is in `event_logger.py` and `github_service.py`;
  - `"GIT_LINK"` is in `serializers.py` and `enums.py`;
  - `def parse_delivery`, `async def resolve_actor` and `GithubUnmappedAccount` (the upsert) are all found.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Statuses depended on delivery order for a deleted branch**
- **Found during:** Task 1 (designing the shuffled replay)
- **Issue:** with D-15's "a driving branch that exists" rule, a branch delete that arrived before its push left the ticket TODO, while the normal order left it IN_PROGRESS (truth: any order ends the same).
- **Fix:** a deleted driving branch also targets IN_PROGRESS in `desired_status`. The backward move is still gated on a closed PR. Two new `test_github_recompute` rows plus an end-to-end test cover it.
- **Commit:** d0c0a0e

**2. [Rule 1 - Bug] Branch staleness clock for create/delete**
- The plan said to use the delivery's `received_at` for create/delete. That would make shuffled replays diverge. `repository.pushed_at`, which GitHub sends on all three events, is used instead. On a tie a deletion wins.
- **Commit:** d0c0a0e

**3. [Rule 1 - Bug] Per-row PR staleness could re-link a dropped key**
- An older snapshot naming a key that a newer edit removed would insert the row again. Staleness is now checked against the newest stored snapshot of the PR, for inserts and deletes too.
- **Commit:** d0c0a0e

**4. [Rule 2 - Correctness] A review that arrives first is not lost**
- The review delivery applies its embedded PR snapshot first, so the link exists when the review is recorded.
- **Commit:** d0c0a0e

**5. [Rule 2 - Security] A Bot sender cannot add a driving link to a person's PR**
- D-13 says Bot senders only link. A bot's edit refreshes the snapshot, keeps the stored `drives` of existing rows, and inserts new rows link-only. It does not flip the existing driving links off.
- **Commit:** d0c0a0e

**6. [Rule 2 - Correctness] Binding a login removes the stale unmapped row**
- Otherwise the lead's prompt would keep listing an account that is now mapped.
- **Commit:** c16930b

**7. [Plan detail] `checks_json.statuses` stores `{state, updated_at}` per context**
- The plan sketched `{context: state}`; the timestamp is needed so the newest status per context wins.

**8. [Plan detail] Extra fixtures**
- 47 trimmed real deliveries instead of 25: every handled sandbox delivery, so the scenario test replays the whole run. The 9 synthetic fixtures are as listed.

**9. [Process] TDD tasks committed without a separate RED commit**
- See TDD Gate Compliance above.

**Total deviations:** 9 (3 bugs, 3 correctness/security, 2 plan details, 1 process). **Impact:** the interfaces are as planned, plus `apply_parsed`, `is_handled`, `ci_state_for`, `review_state_for` and `resolve_actor(capture=)`.

## Known Limits (not stubs)

- CI and review facts that arrive before their PR link exists, or for a head sha the link has not reached yet, are dropped as the plan specifies. The nightly reconcile (04-12) restores them. The shuffled test therefore compares the PR and branch dimensions and the statuses; the in-order replay compares everything.
- A branch that only commit keys name (no key in its name), if deleted before its first push arrives, is created `open` by the late push. This is rare: there is no sibling row to take the newer state from.
- If a ticket's driving branch link appears after the PR snapshot (push delivered late), the PR link for that ticket appears with the next PR delivery.

## Known Stubs

None.

## Threat Flags

None new. There is no endpoint and no network code. T-04-12 (history wrapping), T-04-14 (fork/bot/revert link-only, bot senders cannot add driving links) and T-04-16 (an id that is already bound wins, a login binds only a user with no id, a login refresh never steals a handle, deactivated users are never credited) are mitigated and tested.

## Next Phase Readiness

- 04-12 reconcile: feed synthesized snapshots through `apply_pr_snapshot`, `apply_branch_snapshot`, `apply_ci_fact` and `apply_review_fact`. `resolve_actor(capture=False)` is there when no delivery actor exists.
- 04-15 UI: the GIT_LINK `change` values are `linked`, `unlinked`, `revert_linked`, `review_changed` and `ci_changed`. A branch move's STATUS_CHANGE payload has `pr: null` and `ref` set.
- 04-16 / 04-18: changing a user's login must clear `github_user_id` (D-19). Mapping from the prompt sets both fields and deletes the unmapped row; `resolve_actor` already deletes the row when it binds by login.

## Self-Check: PASSED

- FOUND: api/src/tests/test_github_parser.py, api/src/tests/test_github_scenarios.py, api/src/tests/test_github_identity.py, api/src/tests/fixtures/github/ (57 files)
- FOUND: d0c0a0e, c16930b (ancestors of HEAD)
