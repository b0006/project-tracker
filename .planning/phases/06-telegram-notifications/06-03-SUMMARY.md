---
phase: 06-telegram-notifications
plan: 03
subsystem: notifications
tags: [github, notifications, bell, reasons, react, antd]

requires:
  - phase: 06-01
    provides: "the 0016 models the suite runs on"
provides:
  - "event_logger.REASON_RANK: mention 0 < review_requested 1 < blocked_on_you 2 < assigned 3 < watching 4"
  - "github_service._git_link_event(..., notify_assignees=, recipients=): D-17 assignee notices carry blocked_on_you; recipients={uid: reason} sends to exactly those people"
  - "github_service.new_reviewers (pure diff of requested_reviewers) and _review_requested_events: the review_requested producer inside apply_pr_snapshot (webhook and reconcile)"
  - "github_service._match_accounts: the read-only _authors mapping rule, reusable"
  - "GIT_LINK payload change value review_requested {kind, repo, pr, ref, title, source, delivery_id}"
  - "UI: NotificationReason 'blocked_on_you', REASON_TAG in NotificationsPanel, describeGitLink case 'review_requested'"
affects: [06-07, 06-10]

actuals:
  tokens: 10700
  tasks: 2
  commits: 3
plan_head_before: 9148a77ded5754fc03489fe1d43006a0a61f6ac8
plan_head_after: 6040eed8538dca79589221aabf718908d4a1556d

tech-stack:
  added: []
  patterns:
    - "A notice producer as a diff of the stored snapshot (replays and equal-second redeliveries stay silent, reconcile still notifies)"
    - "Read-only GitHub account mapping (_match_accounts) for anything that must not bind ids or capture unmapped accounts"
    - "Bell reason tags from one REASON_TAG map; reasons outside it render unchanged"

key-files:
  created:
    - api/src/tests/test_github_review_requested.py
  modified:
    - api/src/services/event_logger.py
    - api/src/services/github_service.py
    - api/src/schemas/event.py
    - api/src/tests/test_github_scenarios.py
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/lib/describeEvent.ts
    - ui/src/entities/Notification/lib/describeEvent.test.ts
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx

key-decisions:
  - "_authors' mapping body moved into _match_accounts(db, [(id, login)]) -> [User | None], shared by _authors and the producer, so the A16 rule exists once; _authors' behaviour is unchanged"
  - "A ticket whose only mapped new reviewer is the actor (the PR author) gets no review_requested event at all, not an event with zero notifications"
  - "Bot reviewers are dropped in new_reviewers; inactive users are skipped after matching (a deactivated id-bound user never falls through to a login match)"
  - "A ticket linked for the first time with no sibling row treats every requested reviewer as new (they are asked to review this ticket's PR now)"

patterns-established:
  - "review_requested tests drive signed pull_request deliveries built from the pull_request_review_requested fixture (_pr(keys, reviewers=, updated_at=, state=, author=, teams=)) through the worker inbox"

requirements-completed: [TG-02]

coverage:
  - id: D1
    description: "CI failure and changes_requested notices reach exactly the assignees with reason blocked_on_you, readable through GET /notifications; REASON_RANK order"
    requirement: TG-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_ci_failure_pings_exactly_the_assignees_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_scenarios.py#test_reviews_write_events_and_only_changes_requested_pings_the_assignees"
        status: pass
    human_judgment: false
  - id: D2
    description: "A mapped reviewer (by id, by unbound login, by login with the same id) gets one review_requested notice per linked ticket; nobody else; nothing bound or queued"
    requirement: TG-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_review_requested.py#test_a_requested_teammate_gets_one_notice_per_linked_ticket"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_review_requested.py#test_a_reviewer_mapped_by_login_is_notified_and_nothing_is_bound"
        status: pass
    human_judgment: false
  - id: D3
    description: "Replays, equal snapshots, unmapped / inactive / system / foreign-bound / team reviewers, closed and merged PRs and the author themselves produce nothing; only new reviewers are notified; reconcile notifies once"
    requirement: TG-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_review_requested.py (8 more tests, 10 cases)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Bell: blocked_on_you row shows key tag, neutral WarningOutlined 'Blocked on you' tag, actor, summary; review_requested row shows EyeOutlined 'Review requested' and 'PR #12: review requested'; watching rows have no reason tag; click opens the ticket"
    requirement: TG-02
    verification:
      - kind: unit
        ref: "ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx#GitHub reason tags"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Notification/lib/describeEvent.test.ts#GIT_LINK review_requested"
        status: pass
    human_judgment: false

duration: 40min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 03: blocked_on_you and review_requested Summary

**The D-17 GitHub notices to assignees now carry reason `blocked_on_you`. A new `review_requested` producer in `apply_pr_snapshot` diffs `requested_reviewers` against the stored list and notifies only the mapped teammate, once per linked ticket. Both reasons get a neutral tag in the bell. `log_event` is still the only writer, and no route or schema changed.**

## Performance

- **Duration:** about 40 min
- **Started:** 2026-11-09T01:53Z
- **Completed:** 2026-11-09
- **Tasks:** 2 (3 commits: Task 1 feat, then Task 2 RED test and GREEN feat)
- **Files:** 1 created, 9 modified

## Accomplishments
- `REASON_RANK` is now `mention 0, review_requested 1, blocked_on_you 2, assigned 3, watching 4`, and the module docstring says so.
- `_git_link_event` gained `recipients=`. With `notify_assignees=True`, the assignee map uses `blocked_on_you`. This covers all three D-17 callers (CI in `apply_pr_snapshot`, CI in `apply_ci_fact`, review `changes_requested`).
- The producer: inside the per-ticket loop, `new_reviewers(snap.requested_reviewers, base.requested_reviewers_json)` collects the reviewers who were not requested before. A reviewer counts as already requested when the numeric id matches, or else when the login matches ignoring case; bots are dropped. After the existing GIT_LINK writes, and only when `snap.state == "open"`, `_review_requested_events` maps the reviewers read-only with `_match_accounts`. It skips inactive users and the actor, and the system user is never matched. Each ticket that still has a recipient then gets one `{"change": "review_requested", **base_payload}` event with `recipients={uid: "review_requested"}`.
- Bell: a `REASON_TAG` map renders a neutral `Tag` (`WarningOutlined` "Blocked on you", `EyeOutlined` "Review requested") between the key tag and the actor. All other reasons render as before. `describeGitLink` reads "PR #N: review requested".

## Task Commits

1. **Task 1: "Blocked on you" in the bell (tracer)**: `6a37974` (feat)
2. **Task 2 RED: producer, describeEvent and panel tests**: `5b5ed6f` (test)
3. **Task 2 GREEN: the review_requested producer and describeGitLink case**: `6040eed` (feat)

## Test counts
- `test_github_review_requested.py`: 10 passed (9 test functions, one parametrized closed/merged). In the RED run 5 failed. The 5 that passed were the "nothing is produced" cases, as expected.
- `test_github_scenarios.py` + `test_layering.py`: 200 passed. Listed GitHub set (review_requested + scenarios + reconcile): 76 passed.
- Full api suite: **2785 passed, 3 deselected** (was 2775; +10 here). It was also 2775 after Task 1, which changed existing tests only.
- ruff 0.17.2 check and format are clean.
- UI: the full vitest run gives 105 files and 1622 tests passed (Notification + NotificationsPanel: 86). ESLint and `tsc -b` + `vite build` are clean.
- Contract: I exported `api/openapi.json` and ran codegen, and `git diff --exit-code` shows no change.

## Tracer feedback gate
This ran in interactive mode with `human_verify_mode: end-of-phase` and an automated-only `<verify>`. After Task 1 I ran it end to end (scenarios + layering, the full suite at 2775, ruff, panel tests, lint, build). Everything passed, so I went on to Task 2 without a checkpoint.

## TDD Gate Compliance
- RED `5b5ed6f`: the 5 positive behaviours failed, plus the describeEvent case and the panel's Review requested row. The negative cases passed because nothing emitted the reason yet.
- GREEN `6040eed`: all pass. No refactor commit was needed.

## Decisions Made
See `key-decisions` in the frontmatter. One choice was made beyond the plan: when the only mapped new reviewer is the PR author (the actor), the ticket gets no event at all. Writing a "PR #1: review requested" row into the timeline with nobody notified seemed like noise.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Hardening] A login bound to another id is never borrowed, and there is a test for it**
- **Found during:** Task 2
- **Issue:** the plan's matrix didn't name this case, but it is the core of T-06-05 (spoofing by login).
- **Fix:** nothing new in the code (the `_authors` rule already refuses it). `test_unmapped_inactive_system_and_foreign_bound_reviewers_get_nothing` now covers it.
- **Commit:** 5b5ed6f

**2. [Scope, small] Refactor `_authors` into `_match_accounts`**
- The plan said "map with the `_authors` rule". I moved the rule into one shared helper rather than copying it. `_authors` keeps its output, and the read-side tests are green.
- **Commit:** 6040eed

**3. [Scope, small] Extra tests**
- I added a reconcile-path test (a missed webhook still notifies once) and a re-request after removal. A16 promises both.

**Total deviations:** 1 hardening test and 2 small scope items. **Impact:** no route, schema or migration change.

## Hand-offs for later plans
- **06-07 (fan-out):** `review_requested` and `blocked_on_you` bell rows now exist, both on `GIT_LINK` events.
  - `blocked_on_you` payloads carry `change: ci_changed` with `ci: failure`, or `change: review_changed` with `review: changes_requested`.
  - `review_requested` payloads carry `change: review_requested` and `pr`. They have no `review` or `ci` key.
  - A1's event-kind filter must let `GIT_LINK` through for these two reasons. Every other GIT_LINK notice is still `watching`, which is bell-only.
- **06-07 / DM wording:** the UI reads "PR #12: review requested", "PR #12: CI failing" and "PR #12: changes requested". Reuse these words in the DM line (RESEARCH Pattern 7).
- **06-10 (docs/ADR):** document `blocked_on_you` in `REASON_RANK` and `NotificationResponse.reason`, and the diff-based producer. A first link with no sibling treats every requested reviewer as new, and a re-request after a removal notifies again.
- **Tests:** `_pr(...)` in `test_github_review_requested.py` builds any requested-reviewer delivery. The fake GitHub ids 9101..9106 and 9200 are used there.

## Issues Encountered
None.

## User Setup Required
None.

## Next Phase Readiness
06-07 can fan out both reasons from the bell as they are. Nothing blocks it.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: test_github_review_requested.py and this SUMMARY exist; the 9 modified files are in the 3 commits.
- Commits: 6a37974, 5b5ed6f, 6040eed are ancestors of HEAD (3 commits since 9148a77, measured).
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule).
