---
phase: 06-telegram-notifications
plan: 02
subsystem: worker
tags: [telegram, httpx, long-polling, worker, pydantic, sqlalchemy]

requires:
  - phase: 06-01
    provides: "models TelegramLinkToken / TelegramState / OutboundTelegram, User.telegram_* columns, TELEGRAM_* settings and Settings.telegram_enabled, telegram tables in conftest._truncate"
provides:
  - "integrations/telegram_client.py: TelegramClient (call, aclose, maybe), TgResult, Outcome, classify, TIMEOUT_SECONDS, DEFAULT_RETRY_AFTER"
  - "services/telegram_service.py: LINK_TTL, telegram_enabled, state (get or create), IssuedTelegramToken, issue_link_token, record_bot_identity, poll_offset, Reply (payload), apply_updates with the private /start TOKEN handler"
  - "worker/telegram.py: telegram_step with the poll sub-step, POLL_TIMEOUT, BOT_REFRESH, MAX_REPLIES_PER_TICK, ALLOWED_UPDATES, _clock seam, process state _webhook_cleared / _getme_at"
  - "loop.tick(..., telegram=), loop.run_forever(..., telegram=), main opens TelegramClient.maybe and logs telegram: on/off"
  - "tests/telegram_helpers.py: FAKE_TOKEN, FakeBotApi (calls, answers, updates, fail_all, raise_all, me, methods(), bodies(), sent_to()), tg_client, ok, err, private_text, private_kicked, group_text, group_member_status, migrate_service"
affects: [06-05, 06-07, 06-08, 06-09, 06-11]

actuals:
  tokens: 12400
  tasks: 2
  commits: 2
plan_head_before: 34574f294f106ea7d844876a538066678389e324
plan_head_after: 0c975e66744665c2f0f3a86a7c56f071c2953337

tech-stack:
  added: []
  patterns:
    - "Telegram sub-steps run under one asyncio.timeout deadline, each in its own try/except that logs the class name only (never the text, never log.exception)"
    - "Long poll with no session open; the batch's bindings and the new offset in one transaction; replies after the commit"
    - "Lenient pydantic update models (extra=ignore, StrictInt ids); every int update_id moves the offset, also an unparsable or unhandled update"
    - "One handler per private command in a (regex, handler) table, so later commands slot in"

key-files:
  created:
    - api/src/integrations/telegram_client.py
    - api/src/services/telegram_service.py
    - api/src/worker/telegram.py
    - api/src/tests/telegram_helpers.py
    - api/src/tests/test_telegram_poll.py
  modified:
    - api/src/worker/loop.py

key-decisions:
  - "TelegramClient.call passes httpx.USE_CLIENT_DEFAULT when no read_timeout is given (RESEARCH Pattern 1 passed timeout=None, which would disable every timeout)"
  - "api_base defaults to settings.TELEGRAM_API_BASE; maybe() passes it explicitly"
  - "getMe: an ok answer caches the username only when it matches ^[A-Za-z0-9_]{5,32}$ (it later builds t.me URLs); a hold (401/404) clears it and logs one WARNING with the http code; any other outcome retries next tick without touching the row"
  - "apply_updates keeps at most one reply per chat per batch (the last wins), ahead of 06-05, as Pitfall 22's cheap half"
  - "A bare /start (no token) and any other private text get no reply yet; the help reply is 06-05"
  - "The offset-read session commits (state() may create the row) instead of rolling back"

patterns-established:
  - "Tests drive the Telegram step through loop.tick(..., telegram=tg_client(api)) with _travel(now), close the client after the tick, and reset worker.telegram._webhook_cleared / _getme_at in an autouse fixture"
  - "Log-sweep tests set markdown_it and aiosqlite to INFO before caplog.at_level('DEBUG'): the docs_sync job in the tick otherwise logs ~30k DEBUG lines (12 s per test)"

requirements-completed: [TG-01, TG-04]

coverage:
  - id: D1
    description: "A member's /start TOKEN in a private chat binds users.telegram_chat_id, username, linked_at, notify on the next tick; token used; offset 2; bot_username cached; one plain-text connected reply after getUpdates; the second tick polls offset 2 and does nothing else"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_tracer_start_token_binds_the_chat_on_the_next_tick"
        status: pass
    human_judgment: false
  - id: D2
    description: "Used, superseded, expired, unknown tokens and a private chat whose sender differs bind nothing, get the expired reply, and still move the offset; one chat is bound to one account; unknown and unparsable updates move the offset with no reply"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_a_dead_token_or_a_foreign_sender_binds_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_one_chat_is_bound_to_one_account"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_unknown_text_and_unparsable_updates_still_move_the_offset"
        status: pass
    human_judgment: false
  - id: D3
    description: "No client means no HTTP request; a Bot API failing (500), refusing connections, or a sub-step raising never fails the tick or the heartbeat, and the logs carry the class name only, never a traceback or the token; getMe 401 clears bot_username; the client's repr/str never show the token"
    requirement: TG-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_tick_without_a_client_makes_no_request"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_a_failing_bot_api_never_fails_the_tick"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_a_rejected_token_clears_the_bot_username"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_telegram_poll.py#test_client_repr_never_shows_the_token"
        status: pass
    human_judgment: false

duration: 45min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 02: Telegram poll tracer Summary

**A one-time token sent as `/start TOKEN` to the bot binds the member's Telegram chat on the next worker tick. The path runs through the httpx Bot API client, `getUpdates` with no session open, one transaction for the bindings and the offset, and a plain-text reply after the commit. The Telegram step cannot fail the tick and never logs the token.**

## Performance

- **Duration:** about 45 min
- **Started:** 2026-11-09T01:38Z
- **Completed:** 2026-11-09
- **Tasks:** 2
- **Files:** 5 created, 1 modified

## Accomplishments
- `TelegramClient`: the token sits only in the base URL. The `httpx` and `httpcore` loggers are pinned to WARNING, redirects are not followed, the timeout is 10 s, and the repr is `TelegramClient()`. `call()` never raises for an HTTP answer: it maps connect-phase errors to `retry`, after-send errors to `ambiguous` and any other transport error to `retry`. `classify()` covers the full D-12 outcome set.
- `telegram_service`:
  - `state()` gets or creates the row with `INSERT … ON CONFLICT DO NOTHING`, setting the watermark to `COALESCE(MAX(notifications.id), 0)` (Pitfall 21).
  - `issue_link_token` makes a `token_urlsafe(24)` token, stores only its sha256, gives it a 30-minute life and supersedes the user's older tokens first.
  - `record_bot_identity` (warns when privacy mode is off), `poll_offset` and `Reply.payload()`: plain text, link previews off, and `message_thread_id` only when set.
  - `apply_updates`: lenient parsing, offset = max id + 1 plus `last_update_at` in the same flush. The private `/start TOKEN` bind checks A18, a live `user_link` token, and an active, non-system owner. It enforces one chat per account, consumes the token and supersedes the user's other tokens.
- `worker/telegram.py`: `telegram_step` returns at once without a client. Otherwise the poll sub-step runs under the `TELEGRAM_STEP_DEADLINE_SECONDS` deadline: deleteWebhook until it succeeds once per process, getMe at start and then daily, the offset read in its own short session, getUpdates (`timeout` 1, read timeout 11 s), one transaction for apply + offset, then up to 5 replies.
- `loop.py`: a `telegram` step right after `outbox`. `tick` and `run_forever` take `telegram=` (existing callers are unchanged), and `main` opens the client next to GitHub and Resend, pins `httpcore` and logs only `telegram: on` / `telegram: off (no TELEGRAM_BOT_TOKEN)`.
- `telegram_helpers.py` is complete for the later plans: the fake Bot API on `httpx.MockTransport` and every update builder the plan listed.

## Task Commits

1. **Task 1: `/start TOKEN` binds a user's chat on the next tick (tracer)**: `8b02756` (feat)
2. **Task 2: a missing or dead Bot API never hurts the tick; the client never shows its token**: `0c975e6` (test)

## Test counts
- `test_telegram_poll.py`: 14 passed (8 test functions: the tracer, 5 dead-token cases, one-chat-one-account, offset on unparsable updates, no-client, 3 failure modes, rejected token, repr).
- Full api suite: **2775 passed, 3 deselected** (was 2756; +14 here, +5 from the parametrized layering and writer rules picking up the 3 new app modules).
- ruff 0.17.2 check and format are clean. `alembic upgrade head` + `alembic check` on a temp DB are clean. `api/openapi.json` is unchanged (exported and diffed).

## Tracer feedback gate
Interactive mode, `human_verify_mode: end-of-phase`, automated-only `<verify>`. I re-ran it end to end after Task 1: the tracer and poll tests, `test_worker_loop`, `test_layering`, the full suite (2769 at that point) and ruff all passed, so I went on to Task 2 with no checkpoint.

## TDD note (Task 2)
Task 1 already implemented these behaviours, so the Task 2 tests passed on their first run and no RED commit was possible. To show each test can fail, I ran two mutations and then restored the files byte for byte. Switching the sub-step's `log.warning(... type(exc).__name__)` to `log.exception(..., exc)` makes `test_a_failing_bot_api_never_fails_the_tick[step_raises]` fail. A repr that shows the base URL makes `test_client_repr_never_shows_the_token` fail. Task 2 needed no fix in the client, the service or the worker.

## Decisions Made
See `key-decisions` in the frontmatter. The two that matter most:
- **Rule 1 fix:** RESEARCH Pattern 1's `timeout=None` would have turned off httpx timeouts for every call that has no `read_timeout`. The client passes `httpx.USE_CLIENT_DEFAULT` instead.
- **Bot username validation:** the bot username is cached only when it matches `^[A-Za-z0-9_]{5,32}$`, because 06-05 builds `t.me` URLs from it.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The research client snippet disabled timeouts**
- **Found during:** Task 1
- **Issue:** `self._http.post(..., timeout=None if read_timeout is None else …)` means "no timeout" in httpx, not "client default".
- **Fix:** `httpx.USE_CLIENT_DEFAULT` when `read_timeout` is None.
- **Files modified:** api/src/integrations/telegram_client.py
- **Commit:** 8b02756

**2. [Rule 2 - Missing critical] Strict ids and username validation in update parsing and getMe**
- **Found during:** Task 1
- **Issue:** lax pydantic ints would accept `true` or `"777"` as a chat id, and an unchecked getMe username could later end up in a URL.
- **Fix:** `StrictInt` for update, chat and user ids. The bot username is cached only when it matches the Telegram username shape.
- **Files modified:** api/src/services/telegram_service.py, api/src/worker/telegram.py
- **Commit:** 8b02756

**3. [Scope, small] Extra Task 1 tests beyond the tracer**
- I added the dead-token / foreign-sender parametrized test, one-chat-one-account and offset-on-unparsable-updates, because the must_haves state those truths and the tracer alone would not prove them.

**Total deviations:** 2 auto-fixed (1 bug, 1 hardening) plus extra tests. **Impact:** no change of scope, no route or schema change.

## Hand-offs for later plans
- **06-05:**
  - `apply_updates` dispatches private text through `_PRIVATE_COMMANDS` (a tuple of `(regex, handler)`). Add `/stop` and `/help` there. The handler signature is `(db, *, msg, sender, match, now) -> Reply | None`.
  - A bare `/start` currently returns None; the help reply goes in `_on_private_start`. `my_chat_member` updates go through `_apply_one`, which only handles `message` today.
  - The one-reply-per-chat rule (last wins) is already in `apply_updates`.
  - `poll_offset(db, *, now)` returns the stored offset with no idle reset; add `IDLE_OFFSET_RESET` there. The `now` parameter is already in place.
  - `_poll` has no `conflict` branch yet (a 409 just returns). Add the hourly log and `_webhook_cleared = False` there.
  - The getMe refresh already uses `_clock` and `BOT_REFRESH.total_seconds()`. A `hold` also sets `_getme_at`, so a refused token is retried daily, not every tick.
- **06-07:** `telegram_step` has one `_sub_step("poll", …, deadline=deadline)`. Add `fanout` and `send` the same way. The `client is None` early return must become "fan-out only" (D-26).
- **06-08:** private-chat handling only binds when `chat.type == "private"`. `_on_message` returns None for any non-private chat, so the group handlers belong there. `TgMessage` already parses `message_thread_id`, `is_topic_message` and `migrate_to_chat_id`; `TgChat` parses `title`.
- **06-09:** the client has no `TokenRedactingFilter` yet. The layering rule "only worker imports telegram_client" holds today: the service never imports it.
- **Tests:**
  - Reset `worker.telegram._webhook_cleared` and `_getme_at` per test (the `_fresh_process_state` autouse fixture in `test_telegram_poll.py`).
  - Use distinct `update_id`s across ticks in one test, because the stored offset filters lower ids.
  - In DEBUG caplog sweeps, raise `markdown_it` and `aiosqlite` to INFO.
- The `FakeBotApi` getUpdates default serves every update when no offset is sent, and those `>= offset` when one is.

## Issues Encountered
None blocking.

## User Setup Required
None. No bot token is needed: every test uses the fake Bot API.

## Next Phase Readiness
06-05 (REST link, `/stop`, help, A6 offset reset, 409 conflict) and 06-07 (fan-out and sender) can build on these names as listed. Nothing blocks them.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: telegram_client.py, telegram_service.py, worker/telegram.py, telegram_helpers.py, test_telegram_poll.py and this SUMMARY exist.
- Commits: 8b02756, 0c975e6 are ancestors of HEAD.
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule).
