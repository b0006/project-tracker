---
phase: 06-telegram-notifications
plan: 05
subsystem: api
tags: [telegram, rest, linking, long-polling, worker, rate-limit, openapi, codegen]

requires:
  - phase: 06-02
    provides: "telegram_service (state, issue_link_token, record_bot_identity, poll_offset, apply_updates with _PRIVATE_COMMANDS), worker/telegram.py poll sub-step, telegram_helpers fake Bot API"
provides:
  - "REST /api/v1/telegram: GET /me (get_telegram_me), POST /link (create_telegram_link), DELETE /link (delete_telegram_link, 204), PUT /notify (set_telegram_notify); OpenAPI tag telegram"
  - "schemas/telegram.py: QuietHours, TelegramMeResponse, TelegramLinkResponse, TelegramNotifyRequest (no chat id field)"
  - "telegram_service: LINK_TOKENS_PER_HOUR, IDLE_OFFSET_RESET, QuietHoursView, TelegramMeView, quiet_hours_view, me, create_user_link, unlink_user, set_notify, supersede_tokens; STOPPED_TEXT, HELP_TEXT; private /stop, help and my_chat_member kicked handlers"
  - "worker/telegram.py: the getUpdates 409 conflict branch, CONFLICT_WARNING_EVERY, _conflict_warned_at process state"
  - "user_service.deactivate_user supersedes both Telegram token purposes (A21)"
  - "ui codegen: 'telegram' tag; useGetTelegramMeQuery, useCreateTelegramLinkMutation, useDeleteTelegramLinkMutation, useSetTelegramNotifyMutation"
affects: [06-06, 06-07, 06-08, 06-10, 06-11]

actuals:
  tokens: 17300
  tasks: 3
  commits: 5
plan_head_before: af16c5cb7a00dbd0d7c92a53b74bd8cb26fb2b40
plan_head_after: 2e19c7a17807c606efc1fa3dbbf63c1e83e1a68c

tech-stack:
  added: []
  patterns:
    - "REST adapter over telegram_service: get_current_user + get_db, service flushes, route commits; the service module imported whole"
    - "Per-user DB-counted cap (count of user_link rows created in the last hour, exclusive) like auth_link_service.count_links_since"
    - "Hourly WARNING / INFO in between for a recurring worker condition (the outbox _log_budget_spent pattern)"
    - "REST tests sign in inside time_machine travel, so the JWT and the token lifetimes share the pinned clock"

key-files:
  created:
    - api/src/api/v1/telegram.py
    - api/src/schemas/telegram.py
    - api/src/tests/test_telegram_link.py
  modified:
    - api/src/api/v1/__init__.py
    - api/src/services/telegram_service.py
    - api/src/services/user_service.py
    - api/src/worker/telegram.py
    - api/src/tests/test_telegram_poll.py
    - api/openapi.json
    - ui/openapi-config.mjs
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "The hourly link cap counts user_link rows with created_at > now - 1h: a link exactly one hour old no longer counts"
  - "Two 503 telegram_unavailable details: 'Telegram isn't set up on this server yet.' (no token) and 'Telegram isn't ready yet. Try again in a minute.' (no cached bot name); same code"
  - "The quiet-hours label joins the hours with an en dash and names the zone by its last segment with underscores as spaces ('22:00–09:00 Moscow time', 'New York time')"
  - "unlink_user keeps telegram_handle and telegram_notify, logs 'telegram: user ID unlinked: REASON' (reasons settings, stop, blocked; the sender's 403 path will add forbidden)"
  - "/stop from an unbound chat still gets the stop reply; only a private chat's my_chat_member kicked unlinks, and a later member status relinks nothing"
  - "Any private text with no command match, /help included, gets HELP_TEXT; private non-text messages (stickers, photos) still get no reply"
  - "A 409 conflict logs WARNING at most once per CONFLICT_WARNING_EVERY (1 h), INFO in between, keyed on the tick's now"

patterns-established:
  - "Telegram REST tests: monkeypatch settings.TELEGRAM_BOT_TOKEN to FAKE_TOKEN and seed bot_username with record_bot_identity (the telegram_on fixture in test_telegram_link.py)"
  - "Autouse fixtures in both Telegram test files reset tg_worker._webhook_cleared, _getme_at and _conflict_warned_at"

requirements-completed: [TG-01]

coverage:
  - id: D1
    description: "A member POSTs /telegram/link, gets a t.me/ulbi_test_bot?start=<32-char token> URL valid 30 min, only the sha256 is stored; after a worker tick with /start TOKEN, GET /telegram/me says linked with the Telegram username and linked_at, and no key holds chat_id"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_tracer_link_then_start_then_me_shows_linked"
        status: pass
    human_judgment: false
  - id: D2
    description: "DELETE /telegram/link unlinks (204, idempotent, handle kept); PUT /telegram/notify switches DMs and returns me; handle_mismatch rule; quiet_hours object and null when off; deactivation supersedes both token purposes and the old token binds nothing after a reactivation"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_delete_link_unlinks_and_keeps_the_handle"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_notify_switch_turns_dms_off_and_on"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_handle_mismatch_is_a_hint_only"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_quiet_hours_come_from_the_settings"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_deactivation_supersedes_both_kinds_of_token"
        status: pass
    human_judgment: false
  - id: D3
    description: "/stop (and /stop@bot) unlinks and replies; from an unbound chat it only replies; blocking the bot unlinks silently and unblocking relinks nothing; help never echoes the input; one reply per chat per batch, five per tick"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_stop_unlinks_the_chat_and_replies"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_stop_from_an_unbound_chat_only_replies"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_blocking_the_bot_unlinks_without_a_reply"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_help_reply_never_echoes_the_input"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_one_reply_per_chat_per_batch"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_at_most_five_replies_per_tick"
        status: pass
    human_judgment: false
  - id: D4
    description: "No token: enabled false and 503; token without a cached name: 503; 11th link an hour 429 with nothing stored, works again after the hour; 409 binds nothing, keeps the offset, warns hourly, clears the webhook again; 6 idle days drop the offset; unknown update types move it; getMe 401 clears the name until the refresh after BOT_REFRESH"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_without_a_bot_token_telegram_is_off"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_a_token_without_a_cached_bot_name_is_unavailable"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_link.py#test_the_eleventh_link_in_an_hour_is_rate_limited"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_a_conflict_changes_nothing_and_clears_the_webhook_again"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_offset_is_dropped_after_six_idle_days"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_offset_after_a_week_takes_the_new_ids"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_offset_moves_past_an_unknown_update_type"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_poll.py#test_getme_401_clears_the_name_until_a_later_refresh"
        status: pass
    human_judgment: false

duration: 75min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 05: Telegram linking over REST, /stop and a robust poller Summary

**TG-01 now works end to end on the server. A signed-in user gets a one-time `t.me/<bot>?start=<token>` link from `POST /telegram/link`, which is built from the bot name the worker cached, so the API never calls Telegram. They see the link go active in `GET /telegram/me` after the worker binds the `/start`. They can unlink or mute from the tracker, or send `/stop` or block the bot in Telegram. The poller survives a second poller (409), a quiet week (offset reset) and a revoked token.**

## Performance

- **Duration:** about 75 min
- **Started:** 2026-11-09T02:20Z
- **Completed:** 2026-11-09
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 3 created, 8 modified

## Accomplishments
- **REST** (`api/src/api/v1/telegram.py`, tag `telegram`, prefix `/telegram`):
  - `GET /me` returns `{enabled, bot_username, linked, telegram_username, linked_at, notify, handle_mismatch, telegram_handle, quiet_hours}` and never a chat id.
  - `POST /link` returns `{url, expires_at}`.
  - `DELETE /link` answers 204 and is idempotent.
  - `PUT /notify {enabled}` returns the new `me` view.
  - Every route uses `get_current_user`, so `test_forced_change.py` gates the four new routes automatically. The service flushes; the route commits.
- **Service** (`telegram_service`):
  - `create_user_link` answers 503 `telegram_unavailable` when there is no token or no cached bot name, and 429 `rate_limited` once the caller has `LINK_TOKENS_PER_HOUR` (10) user_link tokens from the last hour (counted in the DB). Otherwise it issues a token, which supersedes the older ones.
  - `me` applies the D-01 mismatch rule (linked, both names set, they differ ignoring case).
  - `quiet_hours_view` builds the A19 object from `TELEGRAM_QUIET_HOURS` and `TEAM_TZ`, or returns null when quiet hours are off.
  - `unlink_user`, `set_notify` and `supersede_tokens` cover both token purposes.
- **Bot commands:**
  - Private `/stop` (with an optional `@bot` suffix) unlinks and replies with the D-15 stop text.
  - A private `my_chat_member` `kicked` unlinks with no reply.
  - `/help`, a bare `/start` and any other private text get one fixed help reply that never echoes the input, in plain text.
  - The existing caps still hold: one reply per chat per batch, five per tick.
- **Poller robustness:**
  - A 409 from `getUpdates` binds nothing and keeps the offset. It resets `_webhook_cleared`, so the next tick calls `deleteWebhook` before polling, and it logs a WARNING at most once an hour (INFO in between).
  - `poll_offset` omits the offset once `last_update_at` is more than `IDLE_OFFSET_RESET` (6 days) old.
  - The getMe 401 → null bot name → 503 chain and the daily refresh are covered by a test.
- **Deactivation:** `user_service.deactivate_user` calls `telegram_service.supersede_tokens` next to `cancel_links` (A21).
- **Contract:** `api/openapi.json` re-exported. 'telegram' joins the `ui/openapi-config.mjs` tag filter, so the generated client has `useGetTelegramMeQuery`, `useCreateTelegramLinkMutation`, `useDeleteTelegramLinkMutation` and `useSetTelegramNotifyMutation`.

## Task Commits

1. **Task 1 (tracer): link from the API, active after /start**: `466fd5c` (feat)
2. **Task 2: unlink/mute in the tracker, /stop/block/help in Telegram**: `5df1eb9` (test, RED), `b27c0c6` (feat, GREEN)
3. **Task 3: capped issuance, conflict, idle offset, revoked token**: `8235bf7` (test, RED), `2e19c7a` (feat, GREEN)

## Test counts
- `test_telegram_link.py`: 9 test functions (13 cases). `test_telegram_poll.py`: 19 test functions (31 cases). The two files together: 44 passed.
- Full api suite: **2843 passed, 3 deselected** (was 2803: +7 after Task 1, of which 6 are new forced-change matrix entries; 2834 after Task 2; 2843 after Task 3).
- `-k "conflict or offset or getme"` in `test_telegram_poll.py`: 7 passed.
- ruff 0.17.2 check and format are clean. The contract re-exports with no drift (`git diff --exit-code` on `api/openapi.json` and the generated client).
- UI: `npm --prefix ui run build` passes, lint is clean, and vitest passes 1622/1622. A first vitest run in parallel with the api suite had 7 timeouts from CPU contention; the rerun alone was green.

## Tracer feedback gate
Interactive mode, `human_verify_mode: end-of-phase`, and the `<verify>` is automated only. After Task 1 I re-ran it end to end: the link, poll and forced-change tests (205 passed), the full suite (2810 passed), ruff, codegen with the hook grep (2) and the UI build all passed, so I went on with no checkpoint.

## TDD Gate Compliance
- **Task 2:** RED `5df1eb9` failed 15 tests on the Task 1 code (unlink, notify, deactivation, /stop, kicked, help, reply caps, plus the updated "hello" assertion). The handle-mismatch and quiet-hours tests already passed, because Task 1 built `me` and `quiet_hours_view` as the plan asked. GREEN `b27c0c6`.
- **Task 3:** RED `8235bf7` failed the conflict test, the 7-day idle reset and the post-reset new-ids test on the Task 2 code. The 503, rate-limit, unknown-type and getMe tests passed on the first run: Task 1 (503/429), 06-02 (unknown types, getMe refresh with `_clock`) and this plan's Task 1 had already implemented those behaviours, and Task 3 tests them at their edges as the plan says. GREEN `2e19c7a`.

## Decisions Made
See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test bug] The rate-limit edge in my own RED test**
- **Found during:** Task 3 RED
- **Issue:** I first asserted that links exactly one hour old still count, but the window is `created_at > now - 1h`, so they do not.
- **Fix:** the test now probes 59:59 (still 429) and 1:00:00 (allowed again). The service is unchanged.
- **Files modified:** api/src/tests/test_telegram_link.py
- **Commit:** 8235bf7

**2. [Rule 3 - Blocking] The heartbeat path in the new REST test file**
- **Found during:** Task 1
- **Issue:** a worker tick in `test_telegram_link.py` tried to write the heartbeat to `/data`.
- **Fix:** the autouse fixture points `WORKER_HEARTBEAT_PATH` at `tmp_path`.
- **Commit:** 466fd5c

**3. [Scope, small] Updated an 06-02 assertion**
- `test_unknown_text_and_unparsable_updates_still_move_the_offset` asserted that free text gets no reply. That was 06-02's interim behaviour; it now expects exactly the help reply (D-15).

**4. [Style] En dash in the quiet-hours label**
- ruff RUF001/RUF002 refuse a literal en dash. The service uses `_EN_DASH = "–"` and the tests use `chr(0x2013)`, because `ruff format` rewrote a `–` escape in the test file into a literal.

**Total deviations:** 2 auto-fixed (one test bug, one blocking issue), plus one updated assertion and one style workaround. **Impact:** none on scope or on the contract the plan described.

## Hand-offs for later plans
- **06-06 (Settings UI):**
  - Use `useGetTelegramMeQuery`, `useCreateTelegramLinkMutation`, `useDeleteTelegramLinkMutation` and `useSetTelegramNotifyMutation`. All carry the `telegram` tag, and the mutations invalidate it.
  - `quiet_hours.label` is the display string, and `quiet_hours` is null when quiet hours are off.
  - `POST /telegram/link` answers 200, not 201. Its 503 detail differs between no token and not ready, but the code is the same `telegram_unavailable`; 429 is `rate_limited`.
  - Add `telegram_unavailable` to `getErrorCode.ts` if it needs its own copy.
- **06-07 (sender):** on a 403, call `telegram_service.unlink_user(db, user_id=..., now=..., reason="forbidden")`. It returns False when the user is already unbound.
- **06-08 (team chat):**
  - `_on_my_chat_member` handles only private chats; add the group `left`/`kicked` branch there.
  - `_on_message` still returns None for every non-private chat. Group handlers go before that check.
  - `supersede_tokens` already covers `team_chat` tokens on deactivation.
- **06-10/06-11:** the `/telegram` router is mounted at prefix `/telegram`, so the lead team-chat routes (`/team-chat`, `/team-chat/token`) belong in the same module.
- **Tests:** reset `tg_worker._conflict_warned_at` together with `_webhook_cleared` and `_getme_at`. REST tests sign in inside `_travel(...)`.

## Issues Encountered
None blocking.

## User Setup Required
None. Every test runs on the fake Bot API.

## Next Phase Readiness
06-06 can build the Settings Telegram card on the generated hooks. 06-07 has `unlink_user` for the 403 path.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: telegram.py (REST), schemas/telegram.py, test_telegram_link.py and this SUMMARY exist.
- Commits: 466fd5c, 5df1eb9, b27c0c6, 8235bf7, 2e19c7a are ancestors of HEAD.
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule).
