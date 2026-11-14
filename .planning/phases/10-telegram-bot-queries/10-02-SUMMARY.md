---
phase: 10-telegram-bot-queries
plan: 02
subsystem: telegram
tags: [telegram, bot, worker, private-chat, access-gate, privacy]
status: complete

requires:
  - phase: 10-telegram-bot-queries
    provides: "10-01: QueryIntent, ApplyResult, bot_commands.parse, telegram_cards.help_text, still_allowed, worker/telegram_queries.compute"
provides:
  - "telegram_service: the private-chat query intake for linked, active, non-system owners (QueryIntent scope private)"
  - "telegram_service._linked_private_user: the one linked-user lookup (A18: sender id == chat id, not a bot)"
  - "telegram_service._private_help: the D-20 command list for linked chats, ranked RANK_HELP"
  - "telegram_helpers.group_text(from_bot=, sender_chat=) and ANONYMOUS_ADMIN"
  - "test_telegram_query_poll: the private tracer, D-20, the 13-case silence matrix, the stale-gate re-checks, the bound-chat privacy twin, the supergroup migration"
affects: [10-03, 10-04, 10-05, 10-06, 10-07]

actuals:
  tokens: 5400
  tasks: 3
  commits: 4
plan_head_before: 12026ce15c1a93a2eee5f3f802bcc760a34f5fc0
plan_head_after: 2411664afd8760a204c7b3008497970e5b67fd49

tech-stack:
  added: []
  patterns:
    - "Private intake: _PRIVATE_COMMANDS (/start, /stop) first, then the linked-user lookup; unlinked chats get HELP_TEXT for every text (no oracle)"
    - "A linked chat's non-query text answers the command list at RANK_HELP, so a bind confirmation or /stop in the same batch stays the chat's one reply"

key-files:
  created: []
  modified:
    - api/src/services/telegram_service.py
    - api/src/tests/telegram_helpers.py
    - api/src/tests/test_telegram_query_poll.py
    - api/src/tests/test_telegram_team.py

key-decisions:
  - "Private intents carry user_id = the linked account and asker = the sender id, so still_allowed re-checks both the chat link and the account in the answers' session"
  - "The private intent's thread uses the bind's topic rule (message_thread_id only when is_topic_message)"
  - "A linked chat's /help is a query intent (answered as a reply to the message); unknown text, another bot's command, a stray /bindchat and a bare /start get the same list as a plain RANK_HELP reply"
  - "The linked-user lookup uses .limit(1), so a duplicated chat id could never raise and skip the update"

patterns-established:
  - "Silence tests: one tick, no sendMessage (groups) or exactly HELP_TEXT (private), and no log record naming the key, the chat id, the sender id or 'query'"

requirements-completed: [BOTQ-02]

duration: 8min
completed: 2026-11-14
---

# Phase 10 Plan 02: Private-chat queries and the silence matrix Summary

**A teammate whose Telegram is linked to an active, non-system account can send `/t UL-12` (or any query command) in their private chat with the bot and gets the same card as a reply in the same tick; linked chats get the private command list for `/help`, unknown text and a bare `/start` (D-20), while every unlinked, deactivated, system or foreign-sender chat keeps the exact old help text, and 13 tick-level cases prove the bot is silent everywhere else.**

## Performance

- **Duration:** about 8 min
- **Started:** 2026-11-14T06:44Z
- **Completed:** 2026-11-14T06:52Z
- **Tasks:** 3 (Task 2 as RED + GREEN commits)
- **Files modified:** 4

## Accomplishments

- `_on_message`'s private branch: `/start` and `/stop` are matched first and unchanged; then `_linked_private_user` (private chat, sender is the chat's owner, not a bot, `telegram_chat_id == chat.id`, active, not system) decides. Unlinked: `HELP_TEXT` for everything, query commands included. Linked: `bot_commands.parse` with the cached bot name; a query becomes `QueryIntent(scope="private", user_id=<account>)`.
- D-20: `_private_help` returns `telegram_cards.help_text("private", bot)` at `RANK_HELP` for free text, unknown commands, another bot's command, a stray `/bindchat`, and a bare `/start` in a linked chat. The bind-confirmation test (`test_telegram_poll.py`, `/start TOKEN` then `thanks!`) passes unchanged.
- `test_telegram_team.py`'s `private_chat` refusal case now expects the private command list, with a D-20 comment (the lead's chat in that test is linked).
- `group_text(from_bot=, sender_chat=)` and the shared `ANONYMOUS_ADMIN` shape.
- Tests: the private tracer, the `@ulbi_test_bot` / `@other_bot` suffixes, D-20 for 5 inputs, `/help` as a reply, unlinked HELP_TEXT for 3 inputs, the 13-case silence matrix, `/t`+`/stop` and `/t`+the bot's removal in one batch, the bound-chat privacy twin (secret in no reply, log line or table; the malformed `/t` gets only the usage line), and the supergroup migration (the card goes to the new id; the old id is silent afterwards).

## Task Commits

1. **Task 1: Tracer, a linked teammate gets the card in private** - `6c773979` (feat)
2. **Task 2: D-20 command list for linked chats** - `19c54af8` (test, RED), `56a32ee1` (feat, GREEN)
3. **Task 3: Silence matrix, stale gate, bound-chat privacy** - `2411664a` (test)

## Files Created/Modified

- `api/src/services/telegram_service.py` - private intake, `_linked_private_user`, `_private_help`, bare `/start` for linked chats, module docstring
- `api/src/tests/telegram_helpers.py` - `group_text(from_bot=, sender_chat=)`, `ANONYMOUS_ADMIN`
- `api/src/tests/test_telegram_query_poll.py` - the private, D-20, silence, stale-gate, privacy and migration tests
- `api/src/tests/test_telegram_team.py` - the `private_chat` case expects the private command list (D-20)

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

None in the code. Notes:

- The plan's executor rules say not to edit STATE.md / ROADMAP.md / REQUIREMENTS.md; the orchestrator's success criteria ask for STATE and ROADMAP updates and the REQUIREMENTS mark for what this plan completes, so the orchestrator's instruction was followed (as in 10-01).
- Task 3's thread behaviour (a reply thread answered without `message_thread_id`, a forum topic with its thread id) was already locked by 10-01's `test_a_reply_thread_is_not_a_topic` and `test_a_forum_topic_question_is_answered_in_its_topic`; no duplicate was added.
- The silence matrix has 13 ids (the plan asked for at least 11): the extra one is `foreign_sender_private` (a sender other than the private chat's owner, A18).
- Task 2 added `/t@other_bot` to the D-20 inputs, which completes Task 1's "assert only that no card is sent" case.

## Verification

- `pytest -q src/tests/test_telegram_query_poll.py src/tests/test_telegram_team.py src/tests/test_telegram_poll.py src/tests/test_telegram_link.py src/tests/test_telegram_isolation.py src/tests/test_telegram_secrets.py src/tests/test_layering.py`: 980 passed.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- The full api suite was not run (per the orchestrator's testing budget; plan 10-06 runs the phase gate).
- Acceptance greps: `scope="private"` found (baseline 0); `is_system.is_(False)` count 3 → 4; `help_text("private"` found; `D-20` in `test_telegram_team.py`; `from_bot` and `sender_chat` in `telegram_helpers.py`.

## Threat Flags

None: no new endpoint, table or log line. The private intake is the T-10-10 mitigation itself.

## Issues Encountered

- `state.advance-plan` refused (`ambiguous_position_phase`: STATE.md's Current Position holds several pre-existing `Phase:` lines). Left as it is; progress, the metric, the decisions, the session, the ROADMAP row and BOTQ-02 were recorded through the other handlers.

## Next Phase Readiness

- 10-03's handlers get private intents with `user_id` set to the asker's account, so `/me` in private needs no extra lookup.
- `help_text("private", …)` is the one private list: new commands in `bot_commands.COMMANDS` show up in both chats.

## Self-Check: PASSED

- All 4 modified files exist; commits 6c773979, 19c54af8, 56a32ee1 and 2411664a are on HEAD; 4 commits measured from plan_head_before.
