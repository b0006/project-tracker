---
phase: 10-telegram-bot-queries
plan: 01
subsystem: telegram
tags: [telegram, bot, worker, parser, plain-text, sqlite]
status: complete

requires:
  - phase: 06-telegram
    provides: the worker's long poll, apply_updates, Reply, the bound team chat (telegram_state), FakeBotApi
  - phase: 09-ticket-dependencies
    provides: dependency_service.ticket_block (needs, blocks, readiness)
provides:
  - "core/bot_commands: the pure parser of the 15 query commands (QUERY_COMMANDS, COMMANDS, parse, parse_refs)"
  - "integrations/telegram_cards: safe(), size_of(), CardView, render_cards, fit_lines, help_text, GENERIC_ERROR"
  - "telegram_service: TgMessage.message_id, Reply.reply_to (reply_parameters), QueryIntent, ApplyResult, the team-chat query gate"
  - "services/telegram_query_service: Batch, open_batch, still_allowed, answer, HANDLERS (t, help)"
  - "worker/telegram_queries: compute (one committed answers' session per batch), MAX_ANSWERS_PER_TICK, _reset"
  - "worker/telegram _poll: answers sent after confirmations and before help texts"
affects: [10-02, 10-03, 10-04, 10-05, 10-06, 10-07]

actuals:
  tokens: 19300
  tasks: 3
  commits: 4
plan_head_before: 21df5c555bf6c62e9d86206bdd596e9443b7619d
plan_head_after: c673519e50214bd4573223b7fcb01b24762b8e0e

tech-stack:
  added: []
  patterns:
    - "Query intents leave the poll transaction as frozen dataclasses; answers are computed after its commit in one short session (ensure_current first, savepoint per query, commit, close) and sent with no session open"
    - "People-written text in bot answers goes through telegram_cards.safe (full-width at sign and solidus, controls and bidi stripped)"
    - "Pure renderers take plain views, never ORM rows"

key-files:
  created:
    - api/src/core/bot_commands.py
    - api/src/integrations/telegram_cards.py
    - api/src/services/telegram_query_service.py
    - api/src/worker/telegram_queries.py
    - api/src/tests/telegram_query_helpers.py
    - api/src/tests/test_telegram_query_poll.py
    - api/src/tests/test_telegram_queries.py
    - api/src/tests/test_telegram_cards.py
    - api/src/tests/test_bot_commands.py
  modified:
    - api/src/services/telegram_service.py
    - api/src/worker/telegram.py
    - api/src/tests/conftest.py

key-decisions:
  - "apply_updates returns ApplyResult(replies, intents); intents never replace a reply and keep arrival order"
  - "The answers' session uses two savepoints per intent (gate, then handler): a gate failure answers nothing, a handler failure answers the generic line"
  - "The t handler reads the batch's team_status first (it runs ensure_current), then the cycle info, so a not-yet-closed week is carried over before the week key is read"
  - "The /t card's PR count note is appended to the PR line: 'PR: open · review needed · CI passing (+2 more)'"
  - "safe() keeps C0 whitespace (folded) and drops other C0, all C1 and the bidi controls; a slash is replaced only at a word start before [A-Za-z0-9_]"
  - "help_text team variant writes /cmd@bot forms plus a bare-command hint; with no cached bot name it shows bare commands"

patterns-established:
  - "Handler signature (db, intent, batch) -> str | None registered in telegram_query_service.HANDLERS"
  - "Tick-level bot tests: telegram_query_helpers.bind_team_chat / ask / tick with fresh_process_state"

requirements-completed: [BOTQ-01, BOTQ-03]

duration: 15min
completed: 2026-11-14
---

# Phase 10 Plan 01: Telegram bot queries, the `/t` ticket card Summary

**`/t@bot UL-123` in the bound team chat is answered in the same worker tick by a plain-text card (status, area, size, assignees, phase and week with carries, readiness with statuses, open blocks, PR, stuck mark, link) sent as a reply in the asking topic, computed in its own committed session after the poll's transaction; `/help@bot` answers the command list.**

## Performance

- **Duration:** about 15 min
- **Started:** 2026-11-14T06:11Z
- **Completed:** 2026-11-14T06:26Z
- **Tasks:** 3 (plus one comment-only follow-up commit)
- **Files:** 12 (9 created, 3 modified)

## Accomplishments

- Pure parser `core/bot_commands.py`: ASCII-only regex, the 15 query commands with or without `@bot`, another bot's commands and `/start`/`/bindchat` never parsed as queries, `raw` cut to 200, at most 10 args, `parse_refs` through `parse_ticket_ref` only (dedupe, at most 3, `malformed`, `more`).
- Intake in `telegram_service`: `TgMessage.message_id`, `Reply.reply_to` adding `reply_parameters {message_id, allow_sending_without_reply: true}` only when set (existing bodies unchanged), `QueryIntent` (repr names scope and command only), `ApplyResult`; the gate in `_on_group_message` after the bind regex misses: bound `team_chat_id`, `team_last_error` null, human sender, no `sender_chat`; topic thread only for `is_topic_message`; `/me` resolves the linked user.
- `worker/telegram_queries.compute`: one session per batch, `ensure_current` first, `still_allowed` and `answer` each in a savepoint, commit and close before any send; a handler failure is logged `telegram: query <command> failed: <Class>` and answered `Something went wrong. Try again later.`; a session failure logs `telegram: queries failed: <Class>` and returns []; at most 5 answers, none with under 1 s of step left.
- `_poll` sends confirmations, then answers, then help texts under the one 3 s reply budget; `MAX_REPLIES_PER_TICK` stays 5.
- The full D-10 card from `ticket_cycle_info`, `ticket_block`, `pr_summaries`, `phase_index` and the batch-memoised `team_status`; up to 3 tickets, `UL-999: not found`, `Up to 3 tickets at a time.`, the usage line for a malformed or missing ref; never the body or comments.
- `safe()` on every title and display name; `help_text` for the team chat and private chats.

## Task Commits

1. **Task 1: Tracer, `/t@bot UL-12` answered as a reply in its topic** - `be942a44` (feat)
2. **Task 2: The full card, up to 3 keys, not found, usage, no pings** - `57691afc` (feat)
3. **Task 3: `/help` in the team chat and the parser's edge cases** - `9bf265d4` (feat)
4. Follow-up: a greppable carry-mark comment beside the `TIMES` constant - `c673519e` (docs)

## Files Created/Modified

- `api/src/core/bot_commands.py` - the pure command parser and the command list
- `api/src/integrations/telegram_cards.py` - pure plain-text renderers (`safe`, `size_of`, cards, `fit_lines`, `help_text`)
- `api/src/services/telegram_query_service.py` - the read side (`Batch`, `still_allowed`, `answer`, handlers `t` and `help`)
- `api/src/worker/telegram_queries.py` - the answers' session per batch
- `api/src/services/telegram_service.py` - intents, `ApplyResult`, `reply_to`, the team-chat gate
- `api/src/worker/telegram.py` - `_poll` wiring and send order
- `api/src/tests/conftest.py` - autouse `telegram_queries._reset()`
- `api/src/tests/telegram_query_helpers.py`, `test_telegram_query_poll.py`, `test_telegram_queries.py`, `test_telegram_cards.py`, `test_bot_commands.py` - tests

## Decisions Made

See `key-decisions` in the frontmatter. The notable one: the `t` handler asks the batch's `team_status` (which runs `ensure_current`) before reading cycle info, so the week key and carry count are right even when a caller skipped `ensure_current`; `compute` runs it first anyway.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Cycle info read before the lazy week close**
- **Found during:** Task 2 (service test with a ticket carried from 2026-W45)
- **Issue:** the card showed `Week 2026-W45` because `ticket_cycle_info` ran before `team_status` (and its `ensure_current`) in the handler.
- **Fix:** the handler reads the memoised `team_status` first; the service test calls `ensure_current` before `answer`, as `compute` does.
- **Files modified:** `api/src/services/telegram_query_service.py`, `api/src/tests/test_telegram_queries.py`
- **Commit:** `57691afc`

**2. [Rule 3 - Blocking] Invisible characters in source**
- **Found during:** Task 1 (ruff RUF001/RUF002)
- **Issue:** the full-width replacement characters and the bidi ranges were written as literal characters.
- **Fix:** named escapes (`\N{FULLWIDTH COMMERCIAL AT}`, `\N{FULLWIDTH SOLIDUS}`) as constants and `\u` escapes in the controls regex; a scan confirmed no literal control or bidi characters remain.
- **Commit:** `be942a44`

### Other notes

- The plan's executor rules say not to edit STATE.md / ROADMAP.md / REQUIREMENTS.md, while the orchestrator's success criteria ask for STATE and ROADMAP updates; the orchestrator's instruction was followed through the gsd-tools state handlers.
- `requirements-completed` lists BOTQ-01 and BOTQ-03 only: this plan delivers the team-chat half of BOTQ-02 (private chats are 10-02) and the failure-isolation part of BOTQ-05 (limits, menu and sweeps are 10-05), so those stay open.
- The service tests seed through `ticket_service` inside a frozen clock (not REST) so the carried week and the stuck age are deterministic; the tick tests seed over REST at real time.
- Extra tick tests beyond the plan's list: another group than the team chat, a broken binding, another bot's command and plain text (no message, no log line), a raising handler (generic line, offset moved, class-only log), a failing answers' session (no answer, offset moved), at most five answers per tick.

## Verification

- `pytest -q src/tests/test_bot_commands.py src/tests/test_telegram_cards.py src/tests/test_telegram_queries.py src/tests/test_telegram_query_poll.py src/tests/test_telegram_poll.py src/tests/test_telegram_team.py src/tests/test_telegram_isolation.py src/tests/test_layering.py`: 1060 passed.
- Full api suite (`pytest -q`): 6254 passed, 3 deselected (the load test), 16 min 59 s.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean.
- `git diff --exit-code 9b2a0202 -- api/openapi.json api/alembic api/src/mcp_server`: no output.

## Issues Encountered

None beyond the deviations above.

## Next Phase Readiness

- Later plans add handlers to `telegram_query_service.HANDLERS` and state to `telegram_queries._reset()` without changing the pipeline.
- 10-02 adds private-chat intents through the same `QueryIntent(scope="private")`; `still_allowed` already re-checks that scope.
- `LIST_CAP` and `fit_lines` are ready for 10-03's list answers.

## Self-Check: PASSED

- All 9 created files exist; commits be942a44, 57691afc, 9bf265d4 and c673519e are on HEAD; 4 commits measured from plan_head_before.
