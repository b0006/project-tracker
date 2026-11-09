---
phase: 06-telegram-notifications
plan: 07
subsystem: api
tags: [telegram, worker, outbox, fan-out, notifications, html, digest]
status: complete

requires:
  - phase: 06-02
    provides: "telegram_service.state (get-or-create), worker/telegram.py telegram_step with _sub_step and _clock, TelegramClient.call / TgResult, telegram_helpers FakeBotApi"
  - phase: 06-03
    provides: "review_requested and blocked_on_you bell rows on GIT_LINK events (payload pr)"
  - phase: 06-05
    provides: "telegram_service.unlink_user (for 06-09's 403 branch)"
provides:
  - "integrations/telegram_format.py (pure): esc, attr, u16, visible_text, cut_words, REASON_WORDS, DmInput, dm_line, digest, DIGEST_MAX_LINES, EXCERPT_MAX"
  - "services/telegram_outbox_service.py: TELEGRAM_REASONS, wants_dm (A1), may_get_dms, dm_input, FANOUT_BATCH, fanout, CLAIM_LEASE, BACKOFF, MAX_ATTEMPTS, CLAIM_MAX_ROWS, DmClaim, SendResult (Protocol), claim_next_dm, record_dm"
  - "worker/telegram_outbox.py: fanout_step, send_step, SEND_TIMEOUT_SECONDS"
  - "telegram_step runs poll -> fanout -> send; without a client only the fan-out (watermark only)"
  - "Outbound dedupe key n:<notification id> for DMs"
affects: [06-09, 06-10, 06-11, 06-13, 06-14]

actuals:
  tokens: 15800
  tasks: 3
  commits: 3
plan_head_before: 545050f9ded06f12db42666f0d8897e0c324a19e
plan_head_after: c6752eef790401e200308760413eb9164f400551

tech-stack:
  added: []
  patterns:
    - "Fan-out from the bell by watermark in one short transaction, insert-or-ignore on dedupe_key (RESEARCH Pattern 5)"
    - "Sender mirrors worker/outbox.py: claim + commit, send with no session under asyncio.timeout, record + commit; only ok/permanent continue"
    - "The service takes the send result as a Protocol (outcome, error), so services never import telegram_client"
    - "Telegram fan-out tests seed the telegram_state row first (as 0016 does on a box), else the create_all schema creates it on the first fan-out with the watermark above the test's notices"

key-files:
  created:
    - api/src/integrations/telegram_format.py
    - api/src/services/telegram_outbox_service.py
    - api/src/worker/telegram_outbox.py
    - api/src/tests/test_telegram_outbox.py
    - api/src/tests/test_telegram_fanout.py
    - api/src/tests/test_telegram_format.py
  modified:
    - api/src/worker/telegram.py
    - api/src/worker/loop.py

key-decisions:
  - "Without a client the fan-out jumps the watermark straight to MAX(notifications.id) instead of reading batches: no rows, one query"
  - "The actor of a DM: User.name; the system user reads 'GitHub'; a NULL actor reads 'GitHub' only when the payload says source github, else the em dash part is left out"
  - "The comment excerpt folds whitespace runs to one space and is at most 300 code points including the ellipsis; a single over-long word is cut by code point"
  - "The reminder link must be a tracker path (one leading slash, no //host); anything else falls back to /report"
  - "The '…and N more in the tracker' line links the word 'tracker' to PUBLIC_UI_URL; the header N counts every claimed row"
  - "claim_next_dm orders by row id (oldest due first) and claims up to 200 rows of that user; a user who may no longer get DMs has every pending row skipped (last_error not_eligible) and the search goes on"
  - "record_dm only touches rows still 'sending'; BACKOFF is indexed by attempts (30 s, 2 min, 10 min, 30 min), failed at MAX_ATTEMPTS 5"
  - "send_step reads worker.telegram._clock (late import) so the shared deadline and the tests' clock seam are one clock"

patterns-established:
  - "test_telegram_outbox.py exports seed_state, link, tick, dm_rows, NOW, BASE and the autouse _fresh_process_state for the other Telegram outbox tests (test_telegram_fanout imports them)"
  - "Fan-out tests check DM content on the fake Bot API's sendMessage texts (bodies are nulled once sent)"

requirements-completed: [TG-02, TG-04]

duration: 19min
completed: 2026-11-09
---

# Phase 6 Plan 07: Telegram DM fan-out and sender Summary

**The bell now feeds Telegram. A worker fan-out turns notices above the watermark into `n:<id>` DM rows, using the A1 filter (an assignee hears only about the event that assigned them). A sender then delivers each chat's due rows as one escaped HTML digest, with no session open during the send.**

## Performance

- **Duration:** about 19 min
- **Started:** 2026-11-09T02:59:07Z
- **Completed:** 2026-11-09T03:18:39Z
- **Tasks:** 3
- **Files:** 6 created, 2 modified

## Accomplishments
- A linked teammate assigned on a new ticket gets one DM on the next tick. It reads "**Assigned to you** · UL-N (linked to `PUBLIC_UI_URL/tickets/UL-N`) title — Lead", and a hostile title appears as literal text. The row ends `sent` with `sent_at` set and `body_html` NULL. The bell rows are byte-for-byte unchanged.
- The fan-out covers the Telegram set and nothing else. That means `assigned` (only CREATE in `assignees`, or ASSIGNEE_CHANGE `to − from`), `mention` (300-character word-boundary excerpt, or the 120-character payload excerpt once the comment is gone), `review_requested` / `blocked_on_you` (with "(PR #N)", actor "GitHub"), and `report_reminder` (linking `PUBLIC_UI_URL` plus the notice link). It writes nothing for unlinked, muted, deactivated or system users, or for notices older than `TELEGRAM_DM_MAX_AGE`. Without a token it writes no rows and the watermark is set to MAX(id).
- The digest puts a header on 2 or more lines, caps at 10 lines, and stops before the visible UTF-16 length goes over `TELEGRAM_TEXT_BUDGET`. It then adds "…and N more in the tracker" (A12). 600 seeded fuzz cases stayed within the budget with balanced tags.

## Task Commits

1. **Task 1 (tracer): an assignment on a new ticket becomes a DM on the next tick** - `fc6904b` (feat)
2. **Task 2: only the notices that need someone become DMs, for eligible people, once** - `38ec838` (test)
3. **Task 3: DM text survives hostile titles and stays inside Telegram's limits** - `c6752ee` (test)

## Test counts
- `test_telegram_outbox.py`: 1 (tracer). `test_telegram_fanout.py`: 17. `test_telegram_format.py`: 9 (7 functions, the fuzz parametrized over 3 seeds × 200 cases).
- Full api suite: **2875 passed, 3 deselected**. This plan adds 27 tests. The first run after Task 1 gave 2849, which puts the base at 545050f at 2848, not the 2843 the dispatch quoted; I did not trace the other 5. The 8 warnings are the pre-existing `uq_users_telegram_lower` reflection warnings.
- `ruff check` and `ruff format --check` are clean. `api/openapi.json` is unchanged. `event_logger.py` and `notification_service.py` are unchanged.
- Tracer gate: `<verify>` was re-run end to end after Task 1 (outbox + poll + layering: 223 passed), and it passed, so the plan went on to the remaining tasks.

## Files Created/Modified
- `api/src/integrations/telegram_format.py`: the pure renderer: escaping, UTF-16 length, the DM line, the digest and the excerpt cut.
- `api/src/services/telegram_outbox_service.py`: `wants_dm`, `fanout`, `claim_next_dm`, `record_dm` (flush only).
- `api/src/worker/telegram_outbox.py`: `fanout_step` and `send_step` (claim / send with no session / record).
- `api/src/worker/telegram.py`: `telegram_step` runs poll, then fanout (always), then send, each in its own `_sub_step` under the shared deadline. The docstring is updated.
- `api/src/worker/loop.py`: a docstring line only (the Telegram step now also fans out and sends).
- `api/src/tests/test_telegram_outbox.py`, `test_telegram_fanout.py`, `test_telegram_format.py`.

## TDD note
Tasks 2 and 3 are `tdd="true"`, but Task 1's action already asked for the full fan-out and renderer, so their behaviour tests passed on the first run. There was no genuine RED phase. To show the tests have teeth, I ran 10 mutants of the shipped code, and every one failed at least one test:
- fan-out: the A1 filter off, `to − from` reduced to `to`, the age check off, the comment body ignored, the eligibility check reduced to "linked";
- format: `quote=True`, the budget check off, `attr` without `&quot;`, the reminder path check off, `u16` as `len`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The fan-out tests seed `telegram_state` before any notice**
- **Found during:** Task 1 (the first tracer run).
- **Issue:** Under the `create_all` test schema, the state row is created on the first fan-out with the watermark at MAX(id). That puts it above the notices the test had just written, so the tracer saw nothing.
- **Fix:** Added a `seed_state()` test helper that calls `telegram_service.state(db)` first, as migration 0016 does on a real box. Production behaviour is unchanged.
- **Files modified:** `api/src/tests/test_telegram_outbox.py`, `api/src/tests/test_telegram_fanout.py` (autouse `_state`).

**2. [Rule 2 - Correctness] The reminder link only accepts a tracker path**
- **Found during:** Task 1.
- **Fix:** `dm_line` uses the notice's `link` only when it matches `^/(?!/)\S*$`; otherwise it falls back to `/report`. Today's notices always carry `/report…`, so this only guards the trust boundary.

**3. The system user case is checked through the rule, not a real notice**
- REST refuses the system user as an assignee ("Invalid or inactive assignees"), and mentions skip it, so no tracker path can give it a notice. The eligibility test covers unlinked, muted and deactivated users through real notices, and asserts `may_get_dms(linked system user) is False` directly.

**4. `api/src/worker/loop.py` was touched (not in files_modified)**
- A one-line docstring update so the tick description names the fan-out and the sender. No code change.

**Total deviations:** 4 (one blocking test-harness fix, one small hardening, two notes). **Impact:** none on scope.

## Issues Encountered
None blocking.

## Hand-offs for later plans
- **06-09 Task 1 (quiet hours, interval):**
  - The fan-out sets `not_before = now`. Swap in `dm_not_before(...)` at the `sqlite_insert(OutboundTelegram).values(...)` call in `fanout`.
  - `claim_next_dm` picks the oldest due row (`order_by(OutboundTelegram.id)`) and its user. The quiet-hours and interval re-check go right after the `may_get_dms` check: move that user's due rows' `not_before` and `continue`.
- **06-09 Task 2 (D-12 outcomes):**
  - `record_dm` has three branches today: `ok` becomes sent; `permanent` (or the attempts cap) becomes failed; everything else goes back to pending with `BACKOFF[attempts-1]`.
  - Add these branches there: `throttled` (return the attempt), `forbidden` (skipped, plus `telegram_service.unlink_user(..., reason="forbidden"/"blocked")`), `hold` (keep the body, return the attempt) and `migrated` on a DM (permanent).
  - `send_step` already breaks on every outcome except ok/permanent. `forbidden` must become a "continue" there.
  - `recover_expired_leases` is still missing. A `sending` row whose lease passed stays `sending` until then; the prune never deletes `sending` rows (06-04).
  - The outer `_sub_step` `asyncio.timeout` can cancel `send_step` between claim and record when the poll used most of the 15 s budget. That leaves rows `sending`, so recovery is what makes this safe.
  - `send_step` turns a `TimeoutError` into `TgResult("retry", "timeout")` and any other exception into `retry` with the class name.
- **06-09 Task 3 (isolation, secrets):**
  - The fan-out runs without a client and makes no request.
  - Logs carry the user id and the result code only: "telegram: DM to user N sent (k rows)" and "… not sent: code (outcome)". "telegram: N new DMs queued" is logged at INFO.
- **06-10 (docs/ADR):** document the `n:<id>` dedupe key, the A1 rule, the no-token watermark jump and the digest wording ("Ulbi Tracker · N updates", "…and N more in the tracker").
- **06-11 (report splitter):** `telegram_format` is pure and has `u16`, `esc`, `visible_text`. Add `split_report` / `render` there.
- **Tests:**
  - Import `seed_state`, `link`, `tick`, `dm_rows` and the autouse `_fresh_process_state` from `test_telegram_outbox.py`.
  - Seed the state before creating notices.
  - Read DM content from `api.sent_to(chat)`, since bodies are nulled once sent.
  - GitHub deliveries must be drained by a tick that carries the fake Telegram client. A tick without one moves the watermark past their notices.

## User Setup Required
None. Every test runs on the fake Bot API, and no token is needed.

## Next Phase Readiness
06-09 can add quiet hours, the per-chat interval and the D-12 outcomes on top of `claim_next_dm`, `record_dm` and `send_step` as listed above. Nothing blocks it.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: telegram_format.py, telegram_outbox_service.py, worker/telegram_outbox.py, test_telegram_outbox.py, test_telegram_fanout.py, test_telegram_format.py and this SUMMARY exist.
- Commits: fc6904b, 38ec838, c6752ee are ancestors of HEAD (3 commits since 545050f, measured).
- Acceptance greps: the four service functions, `fanout_step` / `send_step` in telegram.py, `"parse_mode": "HTML"`, `ASSIGNEE_CHANGE`, `quote=False`, 0 app imports in telegram_format, 17 and 7 test functions.
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule).
