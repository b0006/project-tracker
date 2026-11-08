---
phase: 04-github-automation-and-background-worker
plan: 16
subsystem: api
tags: [github, users, invite, d-19, d-20, gh-02, rest]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: User.github_login / github_user_id / is_system; 04-02: github_system_user, _refuse_system; 04-08: GitHubClient + maybe + _raise_for; 04-09: UserResponse.github_login / github_linked; 04-11/04-12: worker/runners shape (network with no session open); 04-14: github_keys"
provides:
  - "github_keys.GITHUB_LOGIN_RE, normalize_github_login(raw) -> str | None (ValueError on GitHub's rule)"
  - "user_service.set_github_login(db, *, actor, target, raw): lead only, system user refused, 422 github_login_invalid, 409 github_login_taken, bound id cleared on a different handle, matching undismissed unmapped row bound + deleted"
  - "user_service.update_profile: github_login / send_invite lead-only even on self; create_user(github_login=, send_invite=)"
  - "github_client.get_user, is_member, invite; GitHubUnprocessable (422, subclass of GitHubUnavailable)"
  - "runners.invite_to_org(client, *, org, login) -> InviteOutcome(status, reason); runners.NO_TOKEN"
  - "REST: POST /users and PATCH /users/{id} accept github_login + send_invite; InviteResult, UserPatchResponse (PATCH response_model), TemporaryPasswordResponse.invite"
  - "api/v1/users.github_client() seam (tests patch it with a MockTransport client)"
affects: [04-22, 04-18, architecture-doc, claude-md]

actuals:
  tokens: 17000
  tasks: 2
  commits: 4
plan_head_before: e354e69386620e173042fda19eec683ace5fb710
plan_head_after: 6a8dbacc637442af4722d1d8d9e0d9c95f0c162c

tech-stack:
  added: []
  patterns:
    - "Side effect after the save: the handler commits, refreshes, commits again (the refresh opened a BEGIN IMMEDIATE transaction), and only then awaits GitHub"
    - "Optional outcome on a response via a subclass (UserPatchResponse(UserResponse)) and an additive nullable field, so existing clients keep working"

key-files:
  created:
    - api/src/tests/test_github_handle.py
    - api/src/tests/test_github_invite.py
  modified:
    - api/src/core/github_keys.py
    - api/src/schemas/user.py
    - api/src/schemas/__init__.py
    - api/src/services/user_service.py
    - api/src/api/v1/users.py
    - api/src/integrations/github_client.py
    - api/src/worker/runners.py
    - api/src/tests/test_github_client.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "A case-only handle change (alice-gh -> Alice-Gh) keeps the bound github_user_id: GitHub logins are case-insensitive, so it is the same account. Any other change clears it."
  - "A 401 (token rejected) during an invite reports reason forbidden, like a 403: in both cases the remedy is the server token, and the UI copy for forbidden says the token is not allowed to send invites."
  - "A 302 from GET /orgs/{org}/members/{login} (the token owner cannot see the members) counts as not a member, so the invite is tried and its own answer decides."
  - "send_invite counts as a GitHub-identity key: if it is in the request at all (even false), the caller must be a lead, like github_login."
  - "normalize_github_login strips all surrounding whitespace (a pasted trailing newline is accepted); whitespace inside the handle is refused."

patterns-established:
  - "Org invite runner: three calls, one attempt each, every GitHub error mapped to a reason, never raises"

requirements-completed: []

duration: 13min
completed: 2026-11-08
---

# Phase 4 Plan 16: GitHub handle and org invite over REST Summary

**A lead sets, changes or clears a teammate's GitHub handle on `POST /users` / `PATCH /users/{id}` (cleaned, GitHub's username rule, unique in any case, lead-only even on self). A handle that matches an unmapped account binds its numeric id at once. An optional `send_invite` runs GET user, then GET membership, then POST invitations after the commit with no transaction open, and the outcome comes back in the response.**

## Performance

- **Duration:** about 13 min
- **Started:** 2026-11-08T05:40:08Z
- **Completed:** 2026-11-08T05:53Z
- **Tasks:** 2 (each TDD: RED commit, then GREEN commit)
- **Files modified:** 12 (2 created)

## Accomplishments

- `GITHUB_LOGIN_RE` is the same pattern as the UI's (a test pins it). `normalize_github_login` drops surrounding whitespace and one leading `@`, and turns an empty value into None.
- `user_service.set_github_login` does the following. `require_lead` comes first, then `_refuse_system`. It cleans the handle (422 `github_login_invalid`) and runs a case-insensitive uniqueness check against everyone, the system account included (409 `github_login_taken`). A different handle clears `github_user_id`, and clearing the handle sets both fields to null. When nothing is bound, an undismissed `GithubUnmappedAccount` with the same login (any case) is bound and deleted, unless another user already holds that id.
- `update_profile` calls `require_lead` whenever `github_login` or `send_invite` is present, before the self check and before the existence check. A member PATCHing their own handle gets 403 and nothing changes, and members still rename themselves as before. Unique-index races on the handle map to `github_login_taken` (`_conflict_from`).
- `create_user` takes `github_login` and `send_invite`. A bad or taken handle creates no account.
- `GitHubClient` gained `get_user`, `is_member` and `invite`. Logins and the org go through GitHub's username rule before any path is built, and the invitee id must be a positive int. The method list pinned by 04-08 now includes the three new methods (`test_the_client_has_no_write_back_methods`).
- `runners.invite_to_org` maps 404 user to `user_not_found`, 204 member to `already_member`, and 201 to `invited`. 401 or 403 is `forbidden`. 429, or a 403 with no rate limit left, is `rate_limited`. A 422, a 5xx, a transport error or an odd answer is `other`. It makes one attempt, never retries and never raises.
- `api/v1/users.py`: both handlers commit, refresh and build the response, then `_invite` commits again (ending the refresh's BEGIN IMMEDIATE transaction) before it awaits GitHub. With no token the result is `failed/no_token` and no request is made. Without `send_invite`, `invite` is null and no request is made.

## Task Commits

1. **Task 1 (tracer): handle over REST.** RED `5c0545c`, GREEN `06bd2cf`. The tracer gate re-ran the listed suites (146 passed), then expansion continued.
2. **Task 2: org invite with inline outcome.** RED `a87fadd`, GREEN `6a8dbac`.

## Verification

- Backend: `pytest -q` → **1861 passed** (4 warnings, pre-existing). `ruff@0.17.2 check` and `format --check` are clean (178 files).
- Contract: the export and codegen are committed, and a re-run leaves `git diff --exit-code` clean.
- UI: `npm --prefix ui run build` passes. `npm --prefix ui test` gives **743 passed** (75 files). `npm --prefix ui run lint` is clean.
- No real GitHub request: every invite test uses `httpx.MockTransport`, and the token is a throwaway string.
- The slow-GitHub test (fake sleeps 2 s, on a file DB with two engines) shows another session's write committing in under 1 s while the PATCH waits on the invite.

## Decisions Made

See `key-decisions` in the frontmatter: case-only change keeps the bound id; 401 maps to `forbidden`; 302 membership counts as not a member; `send_invite` present means lead-only; surrounding whitespace is stripped.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] The PATCH and create handlers end the refresh's transaction before the invite**
- **Found during:** Task 2
- **Issue:** `db.refresh(u)` after `db.commit()` opens a new BEGIN IMMEDIATE transaction, which holds the SQLite write lock. Awaiting GitHub after it would block every other writer (T-04-42).
- **Fix:** `_invite` calls `await db.commit()` before it opens the GitHub client. The slow-transport test proves the fix.
- **Files modified:** api/src/api/v1/users.py
- **Commit:** 6a8dbac

**2. [Rule 1 - Test] Adjusted one invalid-handle example in my own RED test**
- **Found during:** Task 1
- **Issue:** `"a\n"` was listed as invalid, but the plan says surrounding whitespace is stripped, so it is valid (`a`).
- **Fix:** I replaced it with `"a\nb"`, which has whitespace inside the handle.
- **Commit:** 06bd2cf

**3. [Additive] `GitHubUnprocessable` subclasses `GitHubUnavailable`, and `_raise_for` maps 422 to it**
- Existing callers that catch `GitHubUnavailable` (reconcile, sweep) behave exactly as before, and the 502 code stays `github_unavailable`.

**Total deviations:** 2 auto-fixed, plus 1 additive design note. There was no scope creep.

## Issues Encountered

- One vitest run hit a 5 s timeout in `TicketListView.test.tsx` while the 5-minute backend suite was running in parallel. An immediate re-run passed 743/743. The cause is load, not this plan, which touches no UI source.

## Threat Flags

None. The new surface (the org invite write) is in the plan's threat model (T-04-38, T-04-39, T-04-41, T-04-42), and each item is mitigated and tested.

## Next Phase Readiness

- 04-22 (UI) can use `github_login` + `send_invite` on create and edit, `UserPatchResponse.invite`, `TemporaryPasswordResponse.invite`, and the codes `github_login_invalid` / `github_login_taken` (all in the generated client).
- 04-18 (map an unmapped account) should apply the same rule `_bind_unmapped` uses: refuse an id that is bound elsewhere.

## Self-Check: PASSED

- FOUND: api/src/tests/test_github_handle.py, api/src/tests/test_github_invite.py
- FOUND commits: 5c0545c, 06bd2cf, a87fadd, 6a8dbac (all ancestors of HEAD)
- grep: `github_login_invalid` / `github_login_taken` are in user_service.py; `GITHUB_LOGIN_RE` / `def normalize_github_login` are in github_keys.py; `async def invite_to_org` is in runners.py; `invite_to_org` is in users.py (after `db.commit()`); `"direct_member"` is in github_client.py; `InviteResult` / `UserPatchResponse` are in trackerApi.ts.
