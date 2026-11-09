---
phase: 06-telegram-notifications
plan: 09
subsystem: api
tags: [telegram, worker, outbox, quiet-hours, rate-limit, isolation, logging, layering]
status: complete

requires:
  - phase: 06-02
    provides: "TelegramClient, TgResult, classify, TIMEOUT_SECONDS; worker/telegram.py telegram_step, _sub_step, _clock"
  - phase: 06-05
    provides: "telegram_service.unlink_user"
  - phase: 06-07
    provides: "telegram_outbox_service.fanout / claim_next_dm / record_dm / DmClaim; worker/telegram_outbox.send_step; test helpers seed_state, link, tick, dm_rows"
provides:
  - "telegram_outbox_service.quiet_end(now, spec, tz), dm_not_before(db, *, user_id, now), recover_expired_leases(db, *, now), THROTTLE_WAIT_SECONDS; SendResult.retry_after"
  - "record_dm outcome branches: ok, throttled, hold, forbidden (skipped + unlink 'blocked'), permanent/migrated (failed), retry/ambiguous/conflict (backoff)"
  - "worker/telegram_outbox: _hold_until, _token_warned_at, TOKEN_HOLD (5 min), TOKEN_WARNING_EVERY (1 h), _NEXT_CHAT"
  - "integrations/telegram_client: TokenRedactingFilter, redact()"
  - "worker/loop.configure_logging() (basicConfig, filter on every root handler, httpx/httpcore WARNING); main calls it"
  - "test_layering: telegram_client only under src/worker/, bell writers free of Telegram, telegram_format pure"
  - "telegram_helpers.FakeBotApi: answer_all (a response factory for every method) and raises (a transport error class per method)"
affects: [06-10, 06-13, 06-14, 06-15]

actuals:
  tokens: 20300
  tasks: 3
  commits: 5
plan_head_before: 312d8a48875ace9f1e534101562de6e763ff1ec0
plan_head_after: fe06e1bc74e42d925be6ce3b5523771513fd88f1

tech-stack:
  added: []
  patterns:
    - "Quiet hours as whole-hour edges in ZoneInfo(TEAM_TZ), the end built with datetime.combine in the zone and converted to UTC (DST-correct)"
    - "A row's due time is decided twice: at fan-out (dm_not_before) and again at claim (a due row that must wait gets its not_before moved and the search goes on)"
    - "Provider-wide holds (429, 401/404) live in worker memory (A13); the attempt is returned so a hold never burns MAX_ATTEMPTS"
    - "Isolation proved by one scenario snapshot (bell rows by username/reason/kind/link, REST codes, delivery and mail status, tick ok, heartbeat) asserted equal to one literal under every failure mode"

key-files:
  created:
    - api/src/tests/test_telegram_client.py
    - api/src/tests/test_telegram_isolation.py
    - api/src/tests/test_telegram_secrets.py
  modified:
    - api/src/services/telegram_outbox_service.py
    - api/src/worker/telegram_outbox.py
    - api/src/integrations/telegram_client.py
    - api/src/worker/loop.py
    - api/src/tests/test_telegram_outbox.py
    - api/src/tests/test_telegram_fanout.py
    - api/src/tests/test_layering.py
    - api/src/tests/telegram_helpers.py

key-decisions:
  - "dm_not_before = max(now, last sent DM + interval), then moved to the quiet end if that instant is inside the window, so an interval that ends at 22:00:30 still waits for 09:00"
  - "The interval counts from the user's latest `sent` dm row (MAX(sent_at)); per chat = per user, since a DM chat id is the user's"
  - "A 403 unlinks only if the user's chat id still equals the claimed chat (a user who re-linked meanwhile keeps the new binding); reason 'blocked'"
  - "recover_expired_leases: lease_until <= now; pending with the attempt counted and last_error 'lease_expired', or failed (body nulled) once attempts reached MAX_ATTEMPTS, so a crash loop never resends forever"
  - "A hold (401/404) keeps the rows due (not_before untouched); only the in-memory hold stops sends. A 429 also sets not_before = now + retry_after on the throttled rows"
  - "The per-DM 'not sent' WARNING is not written for throttled and hold: a 429 is one INFO line, a rejected token one WARNING an hour ('telegram: bot token rejected (http_401); DMs wait 5 minutes'), INFO in between"
  - "A 403 is logged as 'telegram: DM to user N refused (http_403): the user is unlinked'; unlink_user adds its own 'unlinked: blocked' line without the code, so exactly one line carries the user id and http_403"
  - "send_step runs recover_expired_leases before the hold check, then returns 0 while _hold_until is in the future"
  - "TokenRedactingFilter also pre-formats exc_info into a redacted exc_text and redacts stack_info; configure_logging adds at most one filter per handler"

patterns-established:
  - "test_telegram_outbox._fresh_process_state also resets worker.telegram_outbox._hold_until and _token_warned_at; every module whose ticks can hit a 429 or 401 on sendMessage must use it (the isolation and secrets suites import it)"
  - "Times in Moscow time for tests: test_telegram_outbox.msk(day, hour, minute, second)"

requirements-completed: [TG-02, TG-04]

duration: 22min
completed: 2026-11-09
---

# Phase 6 Plan 09: DM sender policy, TG-04 isolation and token hygiene Summary

**DMs are now polite and safe. Notices that arrive at night wait for 09:00 Moscow time and go out as one digest, and a chat gets at most one DM a minute. Every Bot API answer has its own outcome: 429 and 401 pause the outbox in memory, 403 unlinks the user, 5xx and timeouts back off and then fail, and a crashed lease comes back. A new suite shows that Telegram failing in any way changes no bell row, REST answer, inbox, mail or heartbeat. A redaction filter on the worker's root handlers backs up the rule that the token never reaches a log.**

## Performance

- **Duration:** about 22 min
- **Started:** 2026-11-09T04:04:43Z
- **Completed:** 2026-11-09T04:26:01Z
- **Tasks:** 3
- **Files:** 3 created, 8 modified (all under `api/`)

## Accomplishments
- **Quiet hours and interval (D-10, D-11).** In the tracer, three notices at 23:10 Moscow time (assigned, mention, CI failure via two signed GitHub deliveries) are held to 09:00. The ticks at 23:10, 03:00 and 08:59 send nothing. The 09:00 tick sends one message, "Ulbi Tracker · 3 updates", with the three lines. A notice at 09:00:20 then waits and goes at 09:01:00. The boundaries 21:59, 22:00, 03:00, 08:59, 09:00 and 12:00 are tested, as are Berlin across both DST changes, quiet hours off, a window that does not wrap midnight, a row held 11 h (older than the 6 h `TELEGRAM_DM_MAX_AGE`) that is still sent, and the claim-time re-check, which holds one chat while the next chat still goes.
- **D-12 outcomes (A7, A8, A13, A25):**
  - 429 returns the attempt and holds the outbox for `retry_after` seconds; the same tick and a tick 6 s later send nothing.
  - 403 skips the rows and unlinks the user (handle kept, no bell notice), and the next chat is still sent in the same tick.
  - 401 holds the outbox 5 minutes with bodies and attempts kept, and logs one WARNING per hour.
  - 503 backs off 30 s, 2 min, 10 min and 30 min, then fails the row with the body NULL.
  - Any other 400, and a `migrated` answer to a DM, fail at once.
  - A ReadTimeout is retried; the duplicate is accepted.
  - An expired lease returns the row to pending and it is sent. A crash loop fails the row after 5 attempts.
  - Stale rows (the user unlinked, turned DMs off or was deactivated) are skipped and never sent.
  - One tick sends at most 10 of 12 chats. The `_clock` deadline stops claiming, a set `stop` ends the step between units, and a hanging call is cut and recorded as `retry` / `timeout`.
- **Client classification (`test_telegram_client.py`, 14 functions / 30 cases):** covers ok; hold on 401 and 404; forbidden; conflict; throttled with 7, or 5 when the value is missing, a string, a float, 0, negative or a bool; migrated; permanent on 400 and 413; retry on 500, 502, 503, a non-JSON 502 and a 302 that is never followed; and the transport matrix: connect-phase errors are `retry`/`connect`, after-send errors are `ambiguous`/`read`, anything else is `retry`/`transport`. It also checks that error strings never carry the description and that the path ends `/bot<FAKE_TOKEN>/sendMessage`.
- **TG-04 isolation (`test_telegram_isolation.py`, 10 tests):** the same scenario snapshot under 8 modes: off, `fail_all`, `raise_all`, 429 everywhere, 403 everywhere, and poll, fan-out or send raising. The scenario covers REST 201/201/200/202, five bell rows (including the GitHub move), the delivery `done`, the mail `sent`, both ticks ok and a healthy heartbeat. The suite also shows that no HTTP request is made without a token, and that a failing sub-step logs only "telegram fanout failed: RuntimeError": no traceback, no exception text, no ConnectError text.
- **D-13 (`test_telegram_secrets.py`, 4 tests):**
  - A DEBUG capture over the link flow (`POST /telegram/link`, `/start` tick) and the DM flow (ok, 500, ReadTimeout) never contains `FAKE_TOKEN` or its secret part, and httpx and httpcore stay at WARNING.
  - `TokenRedactingFilter` rewrites the pattern in messages, tuple and dict arguments and tracebacks, and leaves other records alone.
  - `loop.configure_logging` installs the filter once on every root handler.
- **Layering:** only `src/worker/` imports `integrations.telegram_client`, `event_logger` and `notification_service` import nothing Telegram, and `telegram_format` imports only `__future__`, `html`, `re` and `dataclasses`.

## Task Commits

1. **Task 1 (tracer): night notices arrive as one 09:00 digest, one DM a minute:** `8676086` (feat)
2. **Task 2: every Telegram answer has its own outcome:**
   - RED: `b8ef2b0` (test).
   - GREEN: `c266ce6` (feat).
3. **Task 3: isolation, token hygiene, layering:** `fe06e1b` (feat; tests and code in one commit, see TDD note)

`fd83736` (docs(06): production bot …) landed on the branch during this plan. It is not this plan's commit, but it falls inside the measured `plan_head_before..plan_head_after` range, which is why `commits: 5`.

## Test counts
- After Task 1, the full api suite was **2925 passed, 3 deselected** (base 2913, so +12). After Task 2: **2971** (+46). After Task 3: **3117 passed, 3 deselected** (+146; most of these are the `test_only_the_worker_imports_the_telegram_client` cases, one per app file). The 8 warnings are the pre-existing `uq_users_telegram_lower` reflection warnings.
- `test_telegram_outbox.py`: 29 (1 from 06-07, 12 added in Task 1, 16 in Task 2). `test_telegram_client.py`: 30. `test_telegram_isolation.py`: 10. `test_telegram_secrets.py`: 4. Layering `-k telegram`: 145.
- Acceptance greps and filters:
  - Task 1: `-k "tracer or quiet or interval"` 13 passed.
  - Task 2: `-k "429 or 403 or 401 or backoff or lease or stale or deadline"` 10 passed; `test_telegram_client.py` has 14 `def test_`.
  - Task 3: isolation has 3 `def test_` and 10 passed.
  - `class TokenRedactingFilter` and its use in `loop.py` are present, and `telegram_client` appears in `test_layering.py`.
- `ruff check` and `ruff format --check` are clean. `api/openapi.json` is unchanged after a re-export. The load test (`-m load`, no token) gives 3 passed.
- Tracer gate: Task 1's `<verify>` (outbox + fan-out, then the full suite and ruff) passed before Task 2 started.

## TDD Gate Compliance
- **Task 2:**
  - RED `b8ef2b0`. With the fixture's new `_hold_until` reset relaxed to `raising=False`, 6 tests failed on assertions: 429, 403, 401, migrated, expired lease and crash loop. As committed, all 29 errored on the missing `_hold_until`.
  - The client classification tests and the backoff, other-400, read-timeout, stale, cap, deadline, stop and hanging-call tests passed at RED, because 06-02 and 06-07 had already built that behaviour. They are characterization tests.
  - GREEN `c266ce6`.
- **Task 3:** the filter and `configure_logging` were written before the tests. They are committed together in `fe06e1b`, so there is no separate RED commit. To check that the tests bite:
  - With `telegram_client.py` and `loop.py` reverted, the secrets suite fails at import.
  - Mutants (a Telegram import added to `notification_service.py`, an app import added to `telegram_format.py`) failed 4 layering tests.
  - The isolation suite passed on the first run: `telegram_step` needed no hardening.

## Files Created/Modified
- `api/src/services/telegram_outbox_service.py`: `quiet_end`, `dm_not_before`, the fan-out's `not_before`, the claim re-check, `recover_expired_leases`, the `record_dm` outcome branches, and `SendResult.retry_after`.
- `api/src/worker/telegram_outbox.py`: `_hold_until` / `_token_warned_at`, `TOKEN_HOLD`, the hourly token WARNING, and lease recovery plus the hold check at step start; 403, migrated and permanent move on to the next chat. The docstring is updated.
- `api/src/integrations/telegram_client.py`: `redact`, `TokenRedactingFilter`.
- `api/src/worker/loop.py`: `configure_logging()`, which `main` calls.
- Tests: `test_telegram_client.py`, `test_telegram_isolation.py`, `test_telegram_secrets.py` (new); `test_telegram_outbox.py`, `test_telegram_fanout.py`, `test_layering.py`, `telegram_helpers.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The fan-out test assumed DMs go out back to back**
- **Found during:** Task 1.
- **Issue:** `test_ci_failure_on_the_members_ticket_is_blocked_on_you` (06-07) read the second DM in the same tick as the first. With the D-10 interval, it waits 60 s.
- **Fix:** One extra tick at `NOW + TELEGRAM_DM_MIN_INTERVAL_SECONDS` before reading the text.
- **Files modified:** `api/src/tests/test_telegram_fanout.py`. **Commit:** `8676086`.

**2. [Rule 3 - Blocking] `FakeBotApi` could not answer every method with one error, or raise a ReadTimeout**
- **Found during:** Task 2.
- **Fix:** Added `answer_all` (a response factory) and `raises` (a per-method queue of transport error classes) to `telegram_helpers.py`. That file is not in `files_modified`. The old behaviour is unchanged.
- **Commit:** `b8ef2b0`.

**3. [Rule 2 - Correctness] Two guards the plan did not spell out**
- A 403 unlinks only when the user's chat id still equals the claimed chat, so a re-link in the seconds between claim and record is kept.
- `recover_expired_leases` fails a row that already had `MAX_ATTEMPTS` (`lease_expired`, body nulled), so a worker that dies mid-send every time cannot resend forever. This mirrors the mail outbox's WR-06.
- **Commit:** `c266ce6`.

**4. The worker's logging setup is a function**
- `loop.configure_logging()` holds `basicConfig`, the filter and the logger pins, so a test can check that `main` installs the filter without starting the worker. `main` calls it first.

**5. `worker/telegram.py` was not changed**
- It is listed in `files_modified`, but the plan asked for hardening only if an isolation case failed, and none did.

**Total deviations:** 5 (one test fix, one test-helper extension, two small hardenings, two notes). **Impact:** none on scope.

## Issues Encountered
- During Task 1's background full run I edited the Task 2 source too early. I restored the Task 1 state of the two files by hand before the Task 1 commit (no stash, no reset). Each commit contains only its own task's changes.

## Hand-offs for later plans
- **06-10 (team report sender):**
  - `recover_expired_leases` handles `dm` rows only. A `team_report` row with an expired lease must become `failed` / `unknown_outcome` (A8), not pending.
  - `ambiguous` on a team part must be `failed` / `unknown_outcome` (A7).
  - `record_dm` is DM-only. The team branch needs its own record for `forbidden` (`team_last_error = BOT_REMOVED`) and `migrated` (move `team_chat_id`, then send again at once).
  - `_hold_until` in `worker/telegram_outbox.py` is provider-wide. The team-report sender should check it too and set it on a 429.
  - Quiet hours never apply to the team report (D-11). Do not route it through `dm_not_before`.
  - The send loop's `_NEXT_CHAT` set says which outcomes go on to the next unit.
- **06-13 / 06-14 (docs, runbook):**
  - The log lines are: "telegram: bot token rejected (http_401); DMs wait 5 minutes" (WARNING hourly), "telegram: throttled (http_429); the outbox waits N s", "telegram: DM to user N refused (http_403): the user is unlinked", "telegram: N DM rows back from an expired lease", and the redaction filter's `bot[redacted]`.
  - The quiet-hours default is 22-09 `TEAM_TZ`, and the interval is 60 s.
- **Tests:**
  - Use `msk(...)` and `_queue(...)` from `test_telegram_outbox.py` to build night or multi-chat setups.
  - `FakeBotApi.answer_all` / `raises` cover the "everything fails" and "read timeout" cases.
  - Any new module whose ticks can get a 429 or 401 on `sendMessage` must reset `telegram_outbox._hold_until` (import `_fresh_process_state`).

## User Setup Required
None. Every test runs on the fake Bot API, and no token is needed.

## Next Phase Readiness
The DM side of D-09..D-13 is done, and TG-04 has its proof. 06-10 can build the team-report sender on the same claim / send / record loop and the shared hold.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: test_telegram_client.py, test_telegram_isolation.py, test_telegram_secrets.py and this SUMMARY exist.
- Commits: 8676086, b8ef2b0, c266ce6 and fe06e1b are ancestors of HEAD. The range 312d8a4..fe06e1b has 5 commits, measured; one of them is fd83736, which is not this plan's.
- Re-run before writing this: `-k "tracer or quiet or interval"` 13 passed. Full suite: 3117 passed, 3 deselected. Load test: 3 passed. Ruff is clean and openapi.json is unchanged.
- STATE.md, ROADMAP.md and REQUIREMENTS.md are untouched (lane rule).
