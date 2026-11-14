---
phase: 10-telegram-bot-queries
plan: 05
subsystem: telegram
tags: [telegram, bot, rate-limit, pacing, setMyCommands, read-only, logging, layering]
status: complete

requires:
  - phase: 10-telegram-bot-queries
    provides: "10-01: compute, MAX_ANSWERS_PER_TICK, _reset and the conftest reset; 10-02: private intents; 10-03/10-04: every HANDLERS entry (15 commands)"
provides:
  - "worker/telegram_queries: admit, take_due, log_drops; TEAM_SPACING_SECONDS 3.0, PRIVATE_SPACING_SECONDS 1.0, TEAM_PER_MINUTE 15, USER_PER_MINUTE 6, PRIVATE_PER_MINUTE 10, WINDOW_SECONDS 60, QUEUE_PER_CHAT 5, QUEUE_TOTAL 20, QUEUE_MAX_AGE_SECONDS 60, DROP_LOG_EVERY_SECONDS 60; _reset clears queue, windows, counter and log stamp"
  - "worker/telegram: _poll serves the queue on every poll (also after a 409 or an empty batch); MENU_SCOPES, _menu, _publish_menu (setMyCommands after an ok getMe)"
  - "Tests: test_telegram_query_limits.py (pacing, limits, bounds, drop log, menu); the read-only sweep and Monday boundary; failure isolation; the query-flow DEBUG log sweep; purity and import locks"
affects: [10-06, 10-07]

actuals:
  tokens: 15300
  tasks: 3
  commits: 5
plan_head_before: efe1b048f396ecad306adaf73c24220bc94e30a3
plan_head_after: 68b01998e86c71509f94f8b912accb18b20ece2c

tech-stack:
  added: []
  patterns:
    - "In-memory sliding windows (deque of monotonic stamps per key) and a bounded per-chat queue in the one worker; a restart clears them (ADR 0016, ADR 0028)"
    - "A count-only drop line at most once a minute, the count reset when written"
    - "Best-effort setMyCommands after an ok getMe, with no session open, logged by code only"

key-files:
  created:
    - api/src/tests/test_telegram_query_limits.py
  modified:
    - api/src/worker/telegram_queries.py
    - api/src/worker/telegram.py
    - api/src/integrations/telegram_client.py
    - api/src/tests/test_telegram_query_poll.py
    - api/src/tests/test_telegram_isolation.py
    - api/src/tests/test_telegram_secrets.py
    - api/src/tests/test_layering.py

key-decisions:
  - "Windows count admissions, not sends. A dropped question takes no place in any window."
  - "take_due serves the chats with the oldest waiting question first. It stamps the chat's last answer when it takes a question, and drops questions older than 60 s (counted toward the drop line)."
  - "The default menu is the 15 query commands plus stop ('Disconnect this chat'). The all_group_chats menu is the 15 query commands. /start stays off both."
  - "If setMyCommands fails for one scope, the next scope is still tried. If the deadline cuts the round, nothing more is sent, and the next getMe refresh publishes the menu again."
  - "take_due runs only when the answers' session has room (MIN_COMPUTE_ROOM_SECONDS), so a tick with no room leaves questions waiting instead of losing them."

patterns-established:
  - "A tick-level test that needs one question answered per tick sets TEAM_SPACING_SECONDS and PRIVATE_SPACING_SECONDS to 0, or moves the fake telegram_queries._clock. With several questions in a minute it also uses a different asker for each one."

requirements-completed: [BOTQ-05]

duration: 21min
completed: 2026-11-14
---

# Phase 10 Plan 05: Pacing, limits, the menu and the read-only/isolation/log locks Summary

**The bot now spaces quick follow-up questions instead of losing them. Each chat has a small in-memory queue: the team chat gets at most one answer per 3 s, a private chat one per 1 s, every chat at most one per tick, and there are at most 5 answers per tick. Floods are dropped silently (team chat 15 a minute, one asker 6, a private chat 10, a queue holds 5 per chat and 20 in all, nothing waits more than 60 s), with one count-only INFO line a minute. The bot publishes its English command menu with `setMyCommands` after every successful `getMe`. Tests show that answering every command writes no tracker row, that the Monday week close is committed exactly once, that a failing query never hurts the bind, the offset or the heartbeat, and that no log record holds the token, a text, an id or a name.**

## Performance

- **Duration:** about 21 min
- **Completed:** 2026-11-14
- **Tasks:** 3 (plus one fix)
- **Files modified:** 8 (1 created)

## Accomplishments

- `admit` / `take_due` / `log_drops` in `worker/telegram_queries.py`. `_poll` now admits the batch's intents and then takes the due ones on every poll, also after a 409 or an empty batch. A chat that gets a bind or help reply in the tick (`busy`) is answered on a later tick.
- `setMyCommands` runs for `default` (16 entries, ending with `stop`) and `all_group_chats` (15), after an ok `getMe` and once its identity session has closed. A failure is logged as `telegram: setMyCommands failed: <code>`. A refused token publishes nothing.
- Read-only sweep: every `HANDLERS` command in the team chat, plus `/me` in a linked private chat, leaves these unchanged: the row counts of activity_events, notifications, outbound_telegram, outbound_emails, cycles, cycle_tickets, daily_posts, weekly_reports and weekly_report_submissions; the newest `tickets.updated_at`; and telegram_state apart from the offset, the update time and the bot columns.
- Monday boundary: a `/who` at Mon 00:00:30 MSK answers "Week 2026-W47". Its answers' session met 2026-W46 still active and closed it, the close is committed, and the ticket was carried exactly once (one `CYCLE_CHANGE`).
- Isolation, secrets and layering locks, as the plan asked.

## Task Commits

1. **Task 1: tracer, the per-chat queue and spacing:** `3ef988af` (feat)
2. **Task 2: limits, bounds, drop line, menu:** `c13ae9a2` (test, RED), `5d88b34a` (feat, GREEN)
3. **Fix: no room, no take:** `7527e5fe` (fix)
4. **Task 3: read-only, isolation, log and layering locks:** `68b01998` (test)

## TDD Gate Compliance

Task 2 RED `c13ae9a2`: 13 of the new tests failed (no `admit` limits, no `log_drops`, no `setMyCommands`); the refused-token and pacing tests already passed. GREEN `5d88b34a`: all 20 pass. Task 3 is test-only. The code it locks (10-01..10-05) was already in place, so it passed when written. Each test was first run against a deliberately wrong setup (one asker, one warm-up tick, real-time spacing) to see that it can fail.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The 10-01 test `test_at_most_five_answers_per_tick` contradicted D-07/D-18**
- **Found during:** Task 1
- **Issue:** It expected 5 answers in one tick from 7 askers in the team chat. Under the per-chat pacing the team chat gets one answer per tick.
- **Fix:** Renamed it `test_the_team_chat_gets_one_answer_per_tick`. It now asserts one answer (to message 90) with the offset still at 97. The 5-per-tick cap is covered across chats in `test_six_chats_get_five_answers_now_and_the_sixth_next_tick`.
- **Files modified:** api/src/tests/test_telegram_query_poll.py
- **Commit:** 3ef988af

**2. [Plan conflict] "One asker sends 8 questions in one batch → 6 admitted" cannot hold with QUEUE_PER_CHAT = 5**
- **Found during:** Task 2
- **Issue:** In one batch, the chat queue bound (5) cuts in before the asker limit (6).
- **Fix:** The test sends two questions a tick, 3 s apart. The asker's 7th and 8th are dropped, the 6 admitted are answered over the next ticks, and exactly one "dropped by rate limit (2)" line is written. The queue bound has its own test (7 in one batch → 5 queued, 2 dropped).
- **Commit:** c13ae9a2

**3. [Rule 2 - Correctness] A tick with too little room lost the questions it took**
- **Found during:** Task 3 review of `_poll`
- **Issue:** `take_due` removed questions from the queue, then `compute` returned `[]` under `MIN_COMPUTE_ROOM_SECONDS`, so those questions were lost. That breaks D-18's "spaced, not lost".
- **Fix:** `_poll` calls `take_due` only when `deadline - _clock() >= MIN_COMPUTE_ROOM_SECONDS`. New test `test_a_tick_with_no_room_for_answers_leaves_the_question_waiting`.
- **Files modified:** api/src/worker/telegram.py, api/src/tests/test_telegram_query_limits.py
- **Commit:** 7527e5fe

**4. [Test setup] Tick-level sweeps need a different asker per question and two warm-up ticks**
- The read-only sweep asks 15 commands within a minute, so each one comes from another asker (the 6-a-minute asker limit). Two warm-up ticks settle the worker's own catch-up job, which writes a bell notice after the first tick's fan-out. The secrets sweep sets both spacings to 0, because its ticks run milliseconds apart in real time.

### Verification scope

As the orchestrator instructed, the bare full api suite in Task 3's verify was replaced with the targeted runs: `pytest -q src/tests -k telegram` (818 passed), `test_layering.py` with `test_worker_loop.py` and `test_worker_scheduler.py` (865 passed), each task's targeted command (Task 1: 109 passed; Task 2: 156 passed), and ruff check and format (clean). Plan 10-06 runs the full phase gate. `git diff 9b2a0202 -- api/openapi.json api/src/mcp_server api/alembic` is empty: no contract, MCP or migration change.

## Issues Encountered

None beyond the deviations above.

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or schema. `setMyCommands` is one more outbound Bot API method from the worker, under the same client rules (T-10-28).

## Next Phase Readiness

10-06 can write ADR 0028 and the docs from the constants named above (spacing, limits, bounds, the drop line, the menu scopes). Its phase gate runs the full api suite. 10-07's dev-bot check can confirm the menu in a real client.

## Self-Check: PASSED

- FOUND: api/src/worker/telegram_queries.py, api/src/worker/telegram.py, api/src/tests/test_telegram_query_limits.py
- FOUND commits: 3ef988af, c13ae9a2, 5d88b34a, 7527e5fe, 68b01998
