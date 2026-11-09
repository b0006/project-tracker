---
phase: 06-telegram-notifications
plan: 08
subsystem: api
status: complete
tags: [telegram, team-chat, rest, authz, worker, openapi, codegen]

requires:
  - phase: 06-05
    provides: "telegram_service (state, issue_link_token, LINK_TTL, LINK_TOKENS_PER_HOUR, _tokens_since, _supersede, Reply, apply_updates/_on_message/_on_my_chat_member), /telegram router, schemas/telegram.py"
  - phase: 06-02
    provides: "TgMessage (message_thread_id, is_topic_message, migrate_to_chat_id), TgChat.title, telegram_helpers group_text / group_member_status / migrate_service"
provides:
  - "REST (lead only): GET /api/v1/telegram/team-chat (get_team_chat), POST /api/v1/telegram/team-chat/token (create_team_chat_token), DELETE /api/v1/telegram/team-chat (delete_team_chat, 204)"
  - "schemas: TeamChatResponse {enabled, bound, chat_title, thread, bound_by, bound_at, broken, last_error}, TeamChatTokenResponse {startgroup_url, command, expires_at}; no id fields"
  - "telegram_service: TeamChatView, TeamChatToken, team_chat_status, create_team_chat_token, unbind_team_chat (require_lead first in each), TEAM_BOUND_TEXT, BOT_REMOVED = 'bot_removed'"
  - "apply_updates group handlers: bind (/start@bot, /bindchat@bot, bare /bindchat), migrate_to_chat_id, my_chat_member left/kicked -> broken"
  - "test_authz_matrix: two LEAD_ONLY_REST rows, LEAD_ONLY_REST_UNCONFIGURED and its two tests"
  - "ui codegen: useGetTeamChatQuery, useCreateTeamChatTokenMutation, useDeleteTeamChatMutation"
affects: [06-10, 06-11, 06-12]

tech-stack:
  added: []
  patterns:
    - "Group handlers run before the private path in _on_message; a group message is either a bind command addressed to this bot (or to no bot) or dropped unread"
    - "LEAD_ONLY_REST_UNCONFIGURED: a lead-only route that needs config the test env lacks proves authz-before-config (member 403, lead the config code)"

key-files:
  created:
    - api/src/tests/test_telegram_team.py
  modified:
    - api/src/services/telegram_service.py
    - api/src/api/v1/telegram.py
    - api/src/schemas/telegram.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "The bind check is one SQL query: a live team_chat token joined to an active, non-system lead whose telegram_chat_id equals from.id; any miss returns no reply"
  - "The @bot suffix is compared case-insensitively with the cached bot username; with no cached username an addressed command is ignored"
  - "The team-chat token cap is a separate 10-per-hour count of team_chat tokens per lead (same LINK_TOKENS_PER_HOUR constant as user links)"
  - "Re-adding the bot to the chat does not clear 'broken'; only a new bind does"
  - "Disconnect does not supersede the lead's outstanding team_chat token (not required; the token is the lead's own)"

requirements-completed: [TG-03]

duration: 39min
completed: 2026-11-09

actuals:
  tokens: 12700
  tasks: 2
  commits: 3
plan_head_before: b15186a3174d200307a90cd3a22a140e48b267c2
plan_head_after: e6fa39a858f818b24ed9923300357de870bba9c7
---

# Phase 6 Plan 08: Team chat binding Summary

**The lead gets a 30-minute single-use `team_chat` token as a `startgroup` link and as a `/bindchat@bot` command. The poll binds a group, supergroup or forum topic only when the lead's own linked Telegram sends it, follows a supergroup upgrade, and marks the binding `bot_removed` when the bot is removed. Any failed check is silent in the group.**

## Performance
- **Duration:** about 39 min
- **Started:** 2026-11-09T03:21:48Z
- **Completed:** 2026-11-09T04:00:13Z
- **Tasks:** 2 of 2
- **Files modified:** 7 (1 created)

## Accomplishments
- **REST (lead only, `require_lead` first in the service):**
  - `GET /telegram/team-chat` returns `{enabled, bound, chat_title, thread, bound_by (display name), bound_at, broken, last_error}` and never an id.
  - `POST /telegram/team-chat/token` returns `{startgroup_url, command, expires_at}`. It answers 503 `telegram_unavailable` when Telegram is off or no bot name is cached, and 429 `rate_limited` on the 11th token in an hour.
  - `DELETE /telegram/team-chat` clears all six team columns and is idempotent (204).
- **Bind:** the poll accepts `/start@bot TOKEN`, `/bindchat@bot TOKEN` and a bare `/bindchat TOKEN`, in `group` or `supergroup` only.
  - On a bind it stores the chat id, the title (cut to 255), the binder and the time, and clears `team_last_error`.
  - The thread is stored only when `is_topic_message`. The reply "This chat will receive the team's Friday report." goes into that topic.
  - The token is spent and the lead's other `team_chat` tokens are superseded.
- **Refused silently:** a demoted or deactivated issuer, another sender, an unlinked lead, an expired, used or superseded token, a member's token, a command for another bot and a channel all bind nothing and send nothing. A private chat gets only the fixed help reply.
- **Migration and removal:** a `migrate_to_chat_id` service message for the bound chat moves the binding to the new id. `my_chat_member` `left` or `kicked` for the bound chat keeps the binding and sets `bot_removed`. Other chats change nothing.
- **Privacy (D-18):** other group text is never stored, logged or answered. A caplog test plus a DB dump check prove it.
- **Authz matrix:** the GET and DELETE routes are in `LEAD_ONLY_REST`. The token route is in the new `LEAD_ONLY_REST_UNCONFIGURED`: a member gets 403 `forbidden`, a lead gets 503 `telegram_unavailable`.
- **Contract:** `api/openapi.json` and the generated client are re-exported, and the UI build is green.

## Task Commits
1. **Task 1 (tracer): startgroup bind, REST routes, authz rows, contract.** `020f1f3` (feat)
2. **Task 2 (TDD):**
   - RED tests: `7a11363` (test). 3 of 26 failed, all migrate or bot_removed.
   - GREEN: `e6fa39a` (feat).

## TDD Gate Compliance
- RED `7a11363`: `test_a_supergroup_upgrade_moves_the_binding` and both `test_removing_the_bot_marks_the_binding_broken[left|kicked]` failed. The refusal and topic behaviors already passed, because Task 1 (the tracer, per the plan) implemented the bind handler.
- GREEN `e6fa39a`: all 26 tests in `test_telegram_team.py` pass.
- REFACTOR: none needed.

## Test counts
- `test_telegram_team.py`: 13 functions, 26 cases.
- `test_authz_matrix.py`: +4 cases (2 rows times 2 REST tests, plus the 2 UNCONFIGURED tests).
- `test_forced_change.py` covers the 3 new routes automatically.
- Full api suite: 2875 before, 2888 after Task 1, **2913 passed, 3 deselected** after Task 2.
- ruff check and format: clean.
- `alembic`: not touched (no migration).
- UI: build green. Vitest was not run (no UI source changed, only the generated client).

## Decisions Made
See `key-decisions` in the frontmatter.

## Deviations from Plan

**1. [Rule 2 - Robustness] The unconfigured authz tests pin Telegram off**
- The two `LEAD_ONLY_REST_UNCONFIGURED` tests set `settings.TELEGRAM_BOT_TOKEN = ""` with monkeypatch.
- Without that, a developer env with a bot token would make the lead case pass for the wrong reason or fail.
- **Commit:** `020f1f3`

**2. [Scope, small] More tests than the plan listed**
- The extra cases are a member's own `team_chat` token, a case-insensitive `@Bot` suffix, and an addressed command for another bot that leaves the token live.
- The privacy test also dumps the Telegram tables and `users`.

**Total deviations:** 1 small hardening plus extra tests. **Impact:** none on scope or the contract.

## Threat Flags
None beyond the plan's threat model. T-06-20..T-06-23 are mitigated as planned, and each has tests.

## Hand-offs for later plans
- **06-10 (posting the report):**
  - Read `team_chat_id` and `team_thread_id` from `telegram_service.state(db)` at claim time.
  - Treat `team_last_error is not None` as broken.
  - On the sender's 400 `migrate_to_chat_id`, set `row.team_chat_id` the same way `_migrate_team_chat` does. The function is private; promote it or mirror it.
  - On a 403 (bot removed), set `team_last_error = telegram_service.BOT_REMOVED`.
- **06-11 (UI):**
  - Use `useGetTeamChatQuery`, `useCreateTeamChatTokenMutation` and `useDeleteTeamChatMutation`.
  - `POST /team-chat/token` answers 200, not 201.
  - `bound_by` is a display name, or null when the binding lead's account is gone.
  - After a successful bind `bound_at` is the bind time, so the Change modal's "newer than when it opened" check works.
  - The tags and invalidation come from the `telegram` tag in codegen. Check `ui/openapi-config.mjs` if the UI-SPEC's separate `TeamChat` tag is wanted.
- **Runbook:** a lead posting as an anonymous admin fails silently, by design (Pitfall 16). Tell the lead to send the command as themselves, after linking their own Telegram.

## Issues Encountered
None blocking.

## User Setup Required
None. Every test runs on the fake Bot API.

## Known Stubs
None.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- Files: api/src/tests/test_telegram_team.py and this SUMMARY exist; the service, routes, schemas, authz matrix, openapi.json and generated client are modified.
- Commits 020f1f3, 7a11363, e6fa39a are ancestors of HEAD.
- The generated hooks carry the `telegram` tag (providesTags/invalidatesTags).
