---
phase: 06-telegram-notifications
plan: 14
subsystem: api+ui
status: complete
tags: [telegram, github-status, users-page, counts-only, contract, antd, tdd]

requires:
  - phase: 06-11
    provides: "OutboundTelegram rows (status pending/sending/sent/failed/skipped, sent_at, created_at) and telegram_state.team_last_error as the broken marker"
  - phase: 06-08
    provides: "telegram_state team chat binding (team_chat_id, team_last_error), telegram_service.telegram_enabled, BOT_REMOVED"
provides:
  - "telegram_service.status_counts(db, *, now) -> TelegramCounts(enabled, team_chat_bound, pending, sent_24h, failed_24h, linked_users); read-only, no lead check (the route calls it after github_service.status ran require_lead)"
  - "schemas TelegramOutboxStatus; GithubStatusResponse.telegram (required)"
  - "UserResponse.telegram_linked: bool (default False), derived from users.telegram_chat_id on the ORM and dict paths; the chat id is never serialized"
  - "widgets/GitHubStatus StatusCard TelegramLine (after EmailLine, outside the live region)"
  - "pages/UsersPage Telegram column: neutral `linked` Tag + SendOutlined + tooltip, 190 px, table scroll x 1340"
affects: [06-15]

actuals:
  tokens: 12700
  tasks: 2
  commits: 3
plan_head_before: 6464b3008eb8136a9356bf44889d74e1050ea542
plan_head_after: 047dc0cb0f99d836b53e93af2d8c4dea61cc164d

tech-stack:
  added: []
  patterns:
    - "Status-card counts for an outbox: a service `*_counts(db, *, now)` with a local `_count(*where)` helper, called by the route only after the service that runs require_lead"
    - "UserResponse raw-id → flag map (`_LINKED_FROM`): every raw id is dropped and turned into its `*_linked` boolean on both the ORM and the dict path"

key-files:
  created: []
  modified:
    - api/src/services/telegram_service.py
    - api/src/schemas/github.py
    - api/src/schemas/__init__.py
    - api/src/schemas/auth.py
    - api/src/api/v1/github.py
    - api/src/tests/test_github_status.py
    - api/src/tests/test_user_contacts.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts
    - ui/src/widgets/GitHubStatus/StatusCard.tsx
    - ui/src/pages/GitHubPage/GitHubPage.test.tsx
    - ui/src/app/providers/router/AppRouter.test.tsx
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/pages/UsersPage/UsersPage.test.tsx

key-decisions:
  - "status_counts reads the telegram_state row with db.get and treats a missing row as not bound, so GET /github/status never creates the row (state() would insert it)"
  - "pending counts both `pending` and `sending` rows; `skipped` rows count nowhere; failed_24h is by created_at (OutboundTelegram has no failure timestamp), sent_24h by sent_at"
  - "linked_users counts every active, non-system user with a bound chat, leads included (the plan says 'active non-system users')"
  - "telegram_linked is visible to everyone (owner, leads, team), per the gate amendment: it is a boolean, never the chat id"
  - "Unlinked Telegram cells render exactly as before (no Space wrapper); only a linked row with a handle gets the wrapping Space (gap token.marginXXS = 4) whose items are capped at 100% so the handle ellipsizes and the tag (flexShrink 0) wraps; the column keeps its `ellipsis: { showTitle: true }`"

patterns-established:
  - "Counts-only status blocks: a test walks the whole JSON for keys containing 'chat' and asserts only `team_chat_bound`, plus no token, chat id, username or body value in the response text"

requirements-completed: [TG-04, TG-01]

coverage:
  - id: D1
    description: "GET /github/status carries telegram {enabled, team_chat_bound, pending, sent_24h, failed_24h, linked_users}: off by default with zeros; with a token, a bound chat, a linked member and pending/sending/sent/failed/skipped rows (in and out of 24 h) the counts match; a deactivated user and the system account with a chat are not counted; a broken chat is not bound"
    requirement: TG-04
    verification:
      - kind: automated_api
        ref: "api/src/tests/test_github_status.py#test_telegram_counts_match_and_no_chat_id_token_username_or_body_leaves"
        status: pass
      - kind: automated_api
        ref: "api/src/tests/test_github_status.py#test_telegram_is_off_by_default_with_zero_counts"
        status: pass
      - kind: automated_api
        ref: "api/src/tests/test_github_status.py#test_a_broken_team_chat_is_not_bound"
        status: pass
    human_judgment: false
  - id: D2
    description: "No chat key other than team_chat_bound, no token, chat id, Telegram username, chat title or body in the status JSON; a member gets 403 before status_counts runs"
    requirement: TG-04
    verification:
      - kind: automated_api
        ref: "api/src/tests/test_github_status.py#test_a_member_is_refused_before_any_telegram_count"
        status: pass
    human_judgment: false
  - id: D3
    description: "The /github Telegram line in three states with exact copy, plural() counts, SendOutlined colors (secondary/error/success), placed after the Email line, not in the live region"
    requirement: TG-04
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/GitHubPage/GitHubPage.test.tsx#the Telegram line in each state (Phase 6 D-24, D-31, T20)"
        status: pass
    human_judgment: false
  - id: D4
    description: "GET /users, /users/{id}, /auth/me and PATCH /users/{id} carry telegram_linked for lead, owner and another member; no telegram_chat_id key or value in any response or in openapi.json; ORM and dict paths"
    requirement: TG-01
    verification:
      - kind: automated_api
        ref: "api/src/tests/test_user_contacts.py#test_users_and_me_carry_telegram_linked_and_never_the_chat_id"
        status: pass
      - kind: automated_api
        ref: "api/src/tests/test_user_contacts.py#test_the_dict_path_derives_telegram_linked_and_drops_the_chat_id"
        status: pass
      - kind: automated_api
        ref: "api/src/tests/test_user_contacts.py#test_the_contract_has_no_chat_id"
        status: pass
    human_judgment: false
  - id: D5
    description: "Users page: handle then the neutral linked tag with SendOutlined and the tooltip; the tag alone without a handle (no dash); unlinked rows unchanged; 190 px column; scroll 1340"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/UsersPage/UsersPage.test.tsx#Email and Telegram columns (U25, U28)"
        status: pass
      - kind: visual
        ref: "Users page at 1280 px and 375 px with a 16-character handle + linked tag (see Visual checks)"
        status: pending
    human_judgment: true

duration: ~25min
completed: 2026-11-09
---

# Phase 6 Plan 14: Telegram on the /github Status card and the Users page linked tag Summary

**`GET /github/status` gains a counts-only `telegram` block (on/off, working team chat, waiting/sent/failed in 24 h, people linked) shown as a Telegram line after Email, and every user row gains a `telegram_linked` boolean shown as a neutral `linked` tag on the Users page. No chat id is in any response or in the contract.**

## Performance

- **Duration:** about 25 minutes
- **Completed:** 2026-11-09
- **Tasks:** 2 (Task 1 tracer, Task 2 TDD)
- **Files modified:** 14

## Accomplishments

- `telegram_service.status_counts` returns `TelegramCounts`. It counts only and never writes: the state row is read with `db.get`, so a missing row means "not bound". It does not check the actor itself. The route calls it only after `github_service.status` has run `require_lead`, and a test shows a member is refused before it runs.
- `TelegramOutboxStatus` is now in the contract and `GithubStatusResponse.telegram` is required. `openapi.json` was re-exported and codegen was run.
- `TelegramLine` in `StatusCard.tsx` copies the UI-SPEC wording for its three states:
  - off: `SendOutlined` in `colorTextSecondary`;
  - failures in the last 24 h: `colorError`;
  - on: `colorSuccess`.
- The line comes right after the Email line and is not in the live region. The card still polls every 15 s, as before.
- `UserResponse.telegram_linked` is worked out from `users.telegram_chat_id` through the `_LINKED_FROM` map, which also covers `github_user_id`. The ORM path never copies the chat id. The dict path drops the key and keeps the boolean. Owners, leads and other members all see the flag.
- In the Users page Telegram column:
  - a linked user with a handle shows the handle, then a neutral `Tag` with `SendOutlined` that says `linked`, with the tooltip "Gets Telegram messages from the tracker's bot.";
  - a linked user with no handle shows only the tag, with no dash;
  - an unlinked row looks the same as before;
  - the column is 190 px wide and the table scrolls at `x: 1340`.

## Task Commits

1. **Task 1: the /github Telegram line (tracer)**: `0e35b4b` (feat)
2. **Task 2: telegram_linked and the Users page tag (TDD)**
   - RED: `93b5c5e` (test). Five api tests and five UsersPage tests failed for the expected reasons: the field, the tag and the widths were missing.
   - GREEN: `047dc0c` (feat). No refactor commit was needed.

## TDD Gate Compliance

- RED `test(06-14)` 93b5c5e comes before GREEN `feat(06-14)` 047dc0c.
- RED evidence: in `test_user_contacts.py`, 5 failed and 36 passed. In `UsersPage.test.tsx`, 5 failed and 35 passed.
- After GREEN, all of those tests pass.

## Test counts

- **api:** 3169 passed, 3 deselected. The baseline was 3160. Task 1 added 4 tests and Task 2 added 5.
- **ruff 0.17.2:** check and format both clean.
- **ui:** 1727 passed in 108 files. The baseline was 1714. GitHubPage gained 8 tests and UsersPage gained 5. The scroll-width test now checks 1340 instead of 1300.
- **lint and build:** pass.
- **Contract:** re-running export and codegen gives a clean `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated`. `grep -c telegram_chat_id api/openapi.json` prints 0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Updated the AppRouter test fixture for the required `telegram` field**
- **Found during:** Task 1
- **Issue:** `GithubStatusResponse.telegram` is now required. The `githubStatus` fixture in `AppRouter.test.tsx` has no `telegram` block, so the Status card would crash on `status.telegram` when it renders on `/github`.
- **Fix:** Added an off `telegram` block to the fixture.
- **Files modified:** ui/src/app/providers/router/AppRouter.test.tsx (not in the plan's file list)
- **Commit:** 0e35b4b

**2. [Rule 3 - Blocking] Exported `TelegramOutboxStatus` from `api/src/schemas/__init__.py`**
- **Found during:** Task 1
- **Issue:** The route imports its schemas from the `schemas` package, so the new model has to be exported there. This file was not in the plan's list.
- **Commit:** 0e35b4b

No other deviations. No packages were installed.

## Threat model check

- **T-06-39:** the status block is lead-only and holds counts and booleans only. A test walks the whole JSON for keys that contain "chat" and finds only `team_chat_bound`. It also checks that no token, chat id, Telegram username, chat title or body value is in the response.
- **T-06-40:** the flag is a derived boolean. The chat id is never copied on the ORM path and is dropped on the dict path. No user response has a `telegram_chat_id` key or value, and neither does `openapi.json`.
- **T-06-SC:** nothing was installed.

## Known Stubs

None.

## Hand-offs for later plans

- **06-15 (docs, runbook, ADR):**
  - Document the `/github` Telegram line and what it counts:
    - `pending` includes `sending` rows;
    - `failed_24h` is counted by `created_at`;
    - `linked_users` counts active people with Telegram connected, leads included and the system account never;
    - "team chat connected" means bound and not broken.
  - Document `telegram_linked` on user rows. Everyone sees the boolean. The chat id is never returned.
  - CLAUDE.md's Contacts paragraph names what each viewer sees. It could add "`telegram_linked` (boolean, everyone)".
  - The UsersPage row in CLAUDE.md's file map could mention the `linked` tag.
- **Visual checks for verify-work and UI review** (jsdom has no layout):
  - On `/users` at 1280 px:
    - a 16-character handle plus the `linked` tag fits on one line in the 190 px column;
    - a longer handle ellipsizes and the tag wraps to the next line, never clipped;
    - the table scrolls inside itself at 1340 and the page never scrolls sideways.
  - On `/users` at 375 px: the same, inside the table's own scroll.
  - On `/github` at 320 px: the Telegram line wraps under its icon like the Email line, in both the failure and the on wording.
  - Dark theme: the neutral `linked` tag and the secondary, error and success icons on the Telegram line stay readable.

## Issues Encountered

None blocking. The first wait loop on the background api run stopped early, because ruff's "All checks passed!" matched the pattern. The suite was then waited on until its real summary line.

## User Setup Required

None. The tests set `TELEGRAM_BOT_TOKEN` with monkeypatch to a throwaway value, and no network call is made.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- FOUND: api/src/services/telegram_service.py, api/src/schemas/auth.py, ui/src/widgets/GitHubStatus/StatusCard.tsx, ui/src/pages/UsersPage/UsersPage.tsx
- FOUND commits: 0e35b4b, 93b5c5e, 047dc0c (ancestors of HEAD; 3 commits measured from 6464b30)
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule)
