---
phase: 04-github-automation-and-background-worker
plan: 09
subsystem: team-read-model
tags: [github, team-status, my-work, mcp, untrusted, contract, codegen, dash-01, dash-03, d-25, d-26]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-07: schemas/github.GitAuthor, github_service._authors (bound id first, else unbound case-insensitive login), _stamp, _pr_phase, _repo_name"
  - phase: 04-github-automation-and-background-worker
    provides: "04-02: _active_users excludes the github system user"
provides:
  - "schemas/github.TeamPr {repo, repo_name, number, title, url, state open|draft, review_state, ci_state, head_ref, ticket_keys, author, waiting_days, requested_on, updated_at}"
  - "TeamPerson.open_prs, TeamStatusResponse.prs_waiting_review, MyWorkResponse.reviews typed list[TeamPr]; converter schemas.team.team_pr"
  - "github_service: TeamPrRow, open_prs_by_user(db, users), prs_waiting_review(db, *, today), review_requests_for(db, user), reviewer_entries(reviewers, previous, *, at)"
  - "requested_reviewers_json entries now [{login, id, requested_at}] (requested_at kept from the first sighting)"
  - "UserResponse.github_login and github_linked on GET /auth/me, GET /users, GET /users/{id}, login and temp-password responses; the numeric id is never exposed"
  - "mcp_server.serializers.untrusted_pr_rows; MCP team_status and my_work wrap PR title, head_ref and author.login"
  - "Generated client: type TeamPr; UserResponse.github_login / github_linked"
affects: [04-10, 04-17, team-page, my-work, mcp-team-status, mcp-my-work]

actuals:
  tokens: 13300
  tasks: 2
  commits: 4
plan_head_before: e0f9ef735ccba2b75a202715e4cf4d400a5290f1
plan_head_after: 47e1dc4964cc99200179d95e417a3ceb65a38ebe

tech-stack:
  added: []
  patterns:
    - "Open PRs are grouped per (repo, number) from one ticket_git_links query; the freshest link is the representative, ticket_keys are driving-first then by ticket id, ready_at is the earliest across links"
    - "github_service reads team days through a function-local import of team_query_service.team_date (team_query_service imports github_service at module level), so day math stays in one place"
    - "UserResponse derives github_linked in a before-validator from the ORM object and drops github_user_id, so from_attributes callers need no change"

key-files:
  created:
    - api/src/tests/test_team_prs.py
  modified:
    - api/src/schemas/github.py
    - api/src/schemas/team.py
    - api/src/schemas/auth.py
    - api/src/schemas/__init__.py
    - api/src/services/github_service.py
    - api/src/services/team_query_service.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/tools/team.py
    - api/src/mcp_server/tools/tickets.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "04-09: requested_reviewers_json stores requested_at (kept from the first snapshot that listed the reviewer, else the snapshot's updated_at); legacy entries without it fall back to the PR snapshot day for requested_on"
  - "04-09: a review request matches the caller by bound numeric id, or by github_login ignoring case when the entry or the caller is unbound; no handle means no reviews (never a username fallback)"
  - "04-09: reviews include draft PRs (GitHub allows review requests on drafts); prs_waiting_review excludes drafts and any PR with a verdict"
  - "04-09: a person's open_prs order is ready before draft, newest update first; prs_waiting_review and reviews are oldest first (ready_at / requested_at), ties by repo and number"
  - "04-09: waiting_days falls back to the link's created_at when ready_at is missing, and is clamped at 0"

patterns-established:
  - "PR rows on the team read model are TeamPr rows on work; tests lock the person key set and that id is the only integer on a person"

requirements-completed: []  # DASH-01 / DASH-03 are multi-plan (04-17 renders them); the orchestrator ticks them at phase close

coverage:
  - id: D1
    description: "GET /team/status fills each person's open_prs (ready and draft, once each, ticket keys driving-first; bound id or pre-binding login match)"
    requirement: DASH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_a_person_lists_their_open_and_draft_prs_once_with_ticket_keys"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_before_binding_a_login_matches_case_insensitively"
        status: pass
    human_judgment: false
  - id: D2
    description: "prs_waiting_review lists ready review_required PRs oldest first with waiting_days in TEAM_TZ days, unmapped authors included"
    requirement: DASH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_prs_waiting_review_are_ready_review_required_oldest_first"
        status: pass
    human_judgment: false
  - id: D3
    description: "No per-person PR numbers; people stay in name order"
    requirement: DASH-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_people_stay_in_name_order_and_gain_no_pr_numbers"
        status: pass
    human_judgment: false
  - id: D4
    description: "GET /me/work fills reviews (requested of the caller, requested_on), empty without a handle"
    requirement: DASH-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_my_work_lists_the_reviews_asked_of_me"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_without_a_handle_no_review_is_mine"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_team_prs.py#test_a_review_request_keeps_the_day_it_was_first_seen"
        status: pass
    human_judgment: false
  - id: D5
    description: "MCP team_status / my_work PR rows equal REST with title, head_ref and author.login wrapped"
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_mcp_returns_the_same_pr_rows_with_github_text_wrapped"
        status: pass
    human_judgment: false
  - id: D6
    description: "UserResponse carries github_login and github_linked, never github_user_id"
    verification:
      - kind: integration
        ref: "api/src/tests/test_team_prs.py#test_auth_me_and_users_carry_the_handle_never_the_id"
        status: pass
    human_judgment: false

duration: 11min
completed: 2026-11-08
---

# Phase 4 Plan 09: Team PR Rows Summary

**The team read model now has PR rows from stored `ticket_git_links`: each person's open and draft PRs, the ready PRs waiting for review (oldest first, counted in Moscow team days), and on My work the reviews asked of the caller. REST and MCP return the same rows, and MCP wraps the GitHub text. `/auth/me` and `/users` now carry `github_login` and `github_linked`. No person gains a PR count.**

## Performance

- **Duration:** about 11 min
- **Started:** 2026-11-08T03:57:04Z
- **Completed:** 2026-11-08T04:08Z
- **Tasks:** 2 of 2
- **Files modified:** 12 (1 created)

## Accomplishments
- `TeamPr` replaces the untyped `list[dict]` PR slots on `TeamPerson`, `TeamStatusResponse` and `MyWorkResponse`. The generated client has the `TeamPr` type.
- New `github_service` functions: `open_prs_by_user`, `prs_waiting_review` and `review_requests_for`. Each makes one `ticket_git_links` query plus one users query for author mapping. A PR appears once per list, with all its ticket keys and driving tickets first.
- `UserResponse` gets `github_login` and the derived `github_linked`. The UI can now explain an empty "Reviews requested" to a member who has no handle set.
- MCP `team_status` and `my_work` run every PR row through `untrusted_pr_rows`, which wraps `title`, `head_ref` and `author.login`. A test checks that everything else is identical to REST.
- Final suites: backend **1600 passed**; ruff 0.17.2 check and format clean; UI **636 tests / 70 files passed**; `npm run build` and `npm run lint` clean. Export and codegen were re-run and match the committed files.

## Task Commits

1. **Task 1 (RED): the team view must list open PRs and PRs waiting for review**: `03d386a` (test)
2. **Task 1 (GREEN): the team view shows each person's open PRs and the ready PRs waiting for a review**: `29a4ccc` (feat)
3. **Task 2 (RED): reviews asked of me, MCP wrapping, handle on /auth/me**: `2c2e8f2` (test)
4. **Task 2 (GREEN): My work shows the reviews asked of me, MCP agrees with REST, /auth/me carries the handle**: `47e1dc4` (feat)

Task 1 is a tracer task. Its gate ran in auto mode: the full `<verify>` (listed tests, full suite, ruff, export, codegen and build) passed again before Task 2 began.

## Files Created/Modified
- `api/src/tests/test_team_prs.py`: 9 tests covering REST, MCP and the pure helper for both tasks.
- `api/src/schemas/github.py`: `TeamPr`.
- `api/src/schemas/team.py`: typed slots, the `team_pr` converter, and a docstring for the Phase 4 PR slots (still no counts).
- `api/src/schemas/auth.py`: `github_login`, `github_linked`, and a before-validator that drops the numeric id.
- `api/src/schemas/__init__.py`: exports `TeamPr`.
- `api/src/services/github_service.py`: `TeamPrRow`, `_open_prs`, `open_prs_by_user`, `prs_waiting_review`, `review_requests_for`, `reviewer_entries`. `apply_pr_snapshot` now stores `requested_at`.
- `api/src/services/team_query_service.py`: `team_status` and `my_work` call the new functions once per request.
- `api/src/mcp_server/serializers.py`: `untrusted_pr_rows`.
- `api/src/mcp_server/tools/team.py`, `api/src/mcp_server/tools/tickets.py`: wrap the PR rows; tool docstrings describe the new fields.
- `api/openapi.json`, `ui/src/shared/api/generated/trackerApi.ts`: regenerated.

## Decisions Made
See `key-decisions` in the frontmatter. The most important: review requests match the caller by bound id or by handle, never by username. They include drafts and are listed oldest request first. Waiting-for-review means open, ready and `review_required`, which also covers a ready PR with no requested reviewer (the plan's flagged assumption, already encoded in `review_state_for`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] `requested_reviewers_json` had no `requested_at`**
- **Found during:** Task 2
- **Issue:** The plan's interface said 04-07 stored `[{login, id, requested_at}]`, but `apply_pr_snapshot` stored only `{login, id}`. Without a request time, `requested_on` could not be derived.
- **Fix:** Added the pure `reviewer_entries(reviewers, previous, *, at)`. It keeps the first-seen `requested_at` per reviewer, matched by id or else by login. A new reviewer gets the snapshot's `updated_at`. `apply_pr_snapshot` now reads the stored list from the previous or sibling row. Entries stored before this change fall back to the snapshot day.
- **Files modified:** `api/src/services/github_service.py`
- **Verification:** `test_a_review_request_keeps_the_day_it_was_first_seen`; the full suite (including the GitHub scenario and recompute tests) is green.
- **Committed in:** `47e1dc4`

**2. [Plan file list] The wrapping helper went into `mcp_server/serializers.py`**
- **Found during:** Task 2
- **Issue:** The plan asked for one small helper used by both tool modules. The only shared home for it is `serializers.py`, which already holds `untrusted()`, but that file was not in the plan's file list.
- **Fix:** Added `untrusted_pr_rows` to `serializers.py`. `tools/team.py` and `tools/tickets.py` both import it.
- **Committed in:** `47e1dc4`

**3. [Plan file list] `schemas/__init__.py` re-exports `TeamPr`**: this follows the package's existing re-export convention. Committed in `29a4ccc`.

**Total deviations:** 3 (1 Rule 2, 2 small file-list additions). **Impact:** each was needed to deliver the planned behaviour, with no scope creep. No migration was needed because the JSON column shape is additive.

## Issues Encountered
- A local `pytest -p no:logging` run disabled the `caplog` fixture and produced 8 errors that had nothing to do with this plan. The plain run is green.

## User Setup Required
None.

## Next Phase Readiness
- 04-17 can render Open PRs on person cards, the Waiting for review card and Reviews requested from these typed fields. `me.github_login` drives the copy for an empty review list.
- 04-10 (draft hint text, T-04-51) can reuse `untrusted_pr_rows` or `untrusted()` for any GitHub text it adds to MCP.

## Threat Flags
None. No new endpoints were added. The only new response fields are `github_login` and the `github_linked` boolean (T-04-19 mitigated).

---
*Phase: 04-github-automation-and-background-worker*
*Completed: 2026-11-08*

## Self-Check: PASSED
