---
phase: 06-telegram-notifications
plan: 01
subsystem: database
tags: [alembic, sqlite, sqlalchemy, pydantic-settings, telegram]

requires:
  - phase: 05.1
    provides: "migration 0015 (notifications CHECK ck_notifications_event_or_reminder, users contact columns), the outbound_emails / auth_links row shapes mirrored here"
provides:
  - "migration 0016_telegram (revision 0016, down_revision 0015): the whole Phase 6 schema"
  - "models TelegramLinkToken, TelegramState, OutboundTelegram; User.telegram_chat_id / telegram_username / telegram_linked_at / telegram_notify; Notification with sqlite_autoincrement"
  - "settings TELEGRAM_BOT_TOKEN, TELEGRAM_API_BASE, TELEGRAM_QUIET_HOURS, TELEGRAM_DM_MIN_INTERVAL_SECONDS, TELEGRAM_DM_MAX_AGE, TELEGRAM_SENDS_PER_TICK, TELEGRAM_STEP_DEADLINE_SECONDS, TELEGRAM_TEXT_BUDGET and Settings.telegram_enabled"
affects: [06-02, 06-04, 06-05, 06-07, 06-09, 06-11, 06-14, 06-15]

actuals:
  tokens: 10300
  tasks: 2
  commits: 2
plan_head_before: 78d7ebf22e8b4dac68f31c6b75e73dec280e017f
plan_head_after: cfa3d20cdc03d0e3d58bf094fcb725fcc027afcf

tech-stack:
  added: []
  patterns:
    - "Batch rebuild with table_kwargs={'sqlite_autoincrement': ...} to switch AUTOINCREMENT on/off while keeping every row and id"
    - "One-row state table guarded by CHECK (id = 1), seeded by the migration"

key-files:
  created:
    - api/alembic/versions/0016_telegram.py
    - api/src/models/telegram.py
  modified:
    - api/src/models/__init__.py
    - api/src/models/user.py
    - api/src/models/notification.py
    - api/src/core/config.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_settings_guard.py

key-decisions:
  - "notifications rebuilt with SQLite AUTOINCREMENT in 0016 (A2), so a deleted top id is never handed out again and the Telegram watermark is exact; outbound_telegram.notification_id has no FK"
  - "TELEGRAM_DM_MAX_AGE takes plain seconds or ISO 8601 from the env (a before-validator turns an ASCII digit string into seconds) and refuses a non-positive duration"
  - "TELEGRAM_QUIET_HOURS validator: empty, or H-H / HH-HH with hours 0..23 and start != end; the value is kept as typed (stripped), parsing into hours is left to the later plans (06-05 quiet_hours_view, 06-09)"

patterns-established:
  - "Telegram constraint/index names fixed for the phase: ck_telegram_link_tokens_purpose, uq_telegram_link_tokens_token_hash, ix_telegram_link_tokens_user_purpose, ck_telegram_state_one_row, ck_outbound_telegram_kind, ck_outbound_telegram_status, uq_outbound_telegram_dedupe_key, ix_outbound_telegram_status_not_before, uq_users_telegram_chat_id"

requirements-completed: [TG-01, TG-02, TG-03]

coverage:
  - id: D1
    description: "Migration 0016 upgrades a seeded 0015 DB keeping every row, trigger, index and FK cascade, adds the four users columns, the three tables with their CHECKs/unique keys, AUTOINCREMENT notifications and one telegram_state row with the watermark at MAX(notifications.id)"
    requirement: TG-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0016_upgrade_from_0015_keeps_rows_and_adds_the_telegram_schema"
        status: pass
    human_judgment: false
  - id: D2
    description: "After 0016 a deleted top notification id is never reused (also for rows copied by the rebuild); an empty DB seeds the watermark at 0"
    requirement: TG-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0016_notification_ids_are_never_reused"
        status: pass
    human_judgment: false
  - id: D3
    description: "Downgrade to 0015 removes the tables, index and columns, keeps every notifications row and id without AUTOINCREMENT and with the 0015 CHECK; re-upgrade re-seeds the watermark"
    requirement: TG-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0016_downgrade_restores_0015"
        status: pass
    human_judgment: false
  - id: D4
    description: "Models match 0016: alembic check clean with exactly one head on an empty temp DB"
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
      - kind: other
        ref: "alembic upgrade head && alembic check && alembic heads (temp DATABASE_URL)"
        status: pass
    human_judgment: false
  - id: D5
    description: "D-26 settings: production starts without a token, telegram_enabled follows a non-blank token, quiet hours accepted/refused with a message naming the setting, TELEGRAM_TEXT_BUDGET 5000 refused, DM max age in seconds or ISO 8601"
    verification:
      - kind: unit
        ref: "api/src/tests/test_settings_guard.py (8 Telegram cases)"
        status: pass
    human_judgment: false

duration: 11min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 01: Telegram schema, models and settings Summary

**Migration 0016 lands the whole Phase 6 schema (users Telegram binding, link tokens, one-row worker state seeded at MAX(notifications.id), the Telegram outbox, and an AUTOINCREMENT notifications rebuild), with matching models and the D-26 TELEGRAM_* settings, proven both ways on seeded databases.**

## Performance

- **Duration:** about 11 min
- **Started:** 2026-11-09T01:26:15Z
- **Completed:** 2026-11-09T01:37Z
- **Tasks:** 2
- **Files modified:** 9 (2 created, 7 modified)

## Accomplishments
- `0016_telegram.py`: plain `add_column` on users (`telegram_chat_id` BigInteger, `telegram_username`, `telegram_linked_at`, `telegram_notify` NOT NULL default true) and `uq_users_telegram_chat_id`; tables `telegram_link_tokens`, `telegram_state`, `outbound_telegram` with every CHECK, unique key and index named in the plan; `notifications` rebuilt in batch mode with `sqlite_autoincrement` keeping the 0015 CHECK, the three indexes and the cascades; the state row seeded with `notify_watermark = COALESCE(MAX(id), 0)`. Downgrade reverses all of it and rebuilds notifications without AUTOINCREMENT.
- Models `TelegramLinkToken`, `TelegramState`, `OutboundTelegram` (exported from `src.models`, plus `TELEGRAM_LINK_PURPOSES`, `OUTBOUND_TELEGRAM_KINDS`, `OUTBOUND_TELEGRAM_STATUSES` tuples in `models/telegram.py`); `User` and `Notification` mirror 0016, so `alembic check` is clean and the `create_all` test schema has AUTOINCREMENT notifications too.
- Settings `TELEGRAM_*` per D-26 / A11 / A22 / A28 and `Settings.telegram_enabled`; a missing token is accepted everywhere, a malformed quiet-hours value refuses to start.
- `conftest._truncate` wipes `outbound_telegram`, `telegram_link_tokens`, `telegram_state` before `users`.

## Task Commits

1. **Task 1: A database upgraded to 0016 carries the whole Telegram schema, identical to the models** - `ce4bc59` (feat)
2. **Task 2: 0016 migrates both ways keeping data, ids never reused, bad Telegram settings refuse to start** - `cfa3d20` (test, includes the A28 settings fix)

## Test counts

- Full api suite after Task 1: 2745 passed, 3 deselected (baseline 2743).
- Full api suite after Task 2: **2756 passed, 3 deselected** (+3 migration tests, +8 settings cases).
- `pytest src/tests/test_migrations.py -q -k 0016`: 3 passed.
- ruff 0.17.2 check and format --check clean; `alembic upgrade head` / `check` / one head on an empty temp DB clean; `api/openapi.json` unchanged after re-export.

## Files Created/Modified
- `api/alembic/versions/0016_telegram.py` - the Phase 6 schema, both directions
- `api/src/models/telegram.py` - `TelegramLinkToken`, `TelegramState`, `OutboundTelegram`
- `api/src/models/__init__.py` - exports the three models
- `api/src/models/user.py` - four Telegram columns and `uq_users_telegram_chat_id`
- `api/src/models/notification.py` - `{"sqlite_autoincrement": True}` in `__table_args__`
- `api/src/core/config.py` - `TELEGRAM_*` settings, validators, `telegram_enabled`
- `api/src/tests/conftest.py` - truncate list
- `api/src/tests/test_migrations.py` - `HEAD = "0016"`, `_seed_0015`, the three `test_0016_*` tests
- `api/src/tests/test_settings_guard.py` - Telegram settings cases

## Decisions Made
- **One-way door (reversibility rated one-way, REVERSIBILITY_GATES off, no checkpoint):** 0016 fixes the on-disk shape of the users Telegram columns, `telegram_link_tokens`, `telegram_state`, `outbound_telegram` and AUTOINCREMENT `notifications`. The downgrade is data-preserving for notifications, but it drops all Telegram bindings, tokens, state and outbox rows. Reshaping after production rows exist needs a data migration. Settled by D-01..D-04 with A2 and A6.
- Two small helpers in the migration (`_user_fk`, `_rebuild_notifications`) keep upgrade and downgrade symmetric. The CHECK is dropped and re-created inside the rebuild, the same way 0015 does it.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] TELEGRAM_DM_MAX_AGE rejected plain seconds from the env**
- **Found during:** Task 2 (RED run of the new settings test)
- **Issue:** pydantic 2.14 parses a `timedelta` from a string only as ISO 8601, so `TELEGRAM_DM_MAX_AGE=3600` failed at import with `time_delta_parsing`, against A28 ("seconds or ISO 8601 in env").
- **Fix:** a `mode="before"` validator turns an ASCII digit string into int seconds. An after-validator also refuses a zero or negative duration, which would otherwise silently turn every DM away at fan-out (Rule 2).
- **Files modified:** api/src/core/config.py, api/src/tests/test_settings_guard.py
- **Verification:** `test_telegram_dm_max_age_takes_seconds_or_iso_8601` ("3600" → 3600 s, "PT2H" → 7200 s), `test_a_non_positive_telegram_dm_max_age_refuses_to_start`
- **Committed in:** cfa3d20

---

**Total deviations:** 1 auto-fixed (Rule 1, with a Rule 2 bound added alongside)
**Impact on plan:** Needed to meet A28. No scope creep.

## Issues Encountered
- Migration tests seed on a DB built from empty, where 0012 creates the `github` system user as id 1. The new tests therefore look users up by username, never by id.

## Hand-offs for later plans
- **06-02 / Pitfall 21:** the `create_all` test schema has no `telegram_state` row, so `telegram_service.state(db)` must get or create it (watermark `COALESCE(MAX(notifications.id), 0)`, `INSERT … ON CONFLICT DO NOTHING`). `_truncate` deletes the row between tests.
- **AUTOINCREMENT in tests:** `DELETE FROM notifications` in `_truncate` does not reset `sqlite_sequence`, so notification ids keep growing across tests in one session. Tests must never assume a notice id of 1. The full suite is green with this.
- **06-04:** `TELEGRAM_API_BASE` has no production guard yet (planned there). `.env.example` and the compose env still need the `TELEGRAM_*` keys.
- **06-05 / 06-09:** `TELEGRAM_QUIET_HOURS` holds the validated raw string (stripped; `''` = off). Parse the hours from it with the same `H-H` shape; `_QUIET_HOURS_RE` lives in `core/config.py`.
- **06-15 renumbering:** if Lane B takes 0016 first, change the file name, `revision` / `down_revision`, the docstring's "Revision ID", `HEAD` in `test_migrations.py` and the three `test_0016_*` names, plus the "0016" in the test section header comment and in the `models/telegram.py` / `user.py` / `notification.py` comments ("migration 0016").
- `test_layering.py` still pins the model CHECK to `0015_signin.py`'s `_CHECK_0015`, which is right because 0016 copies that text unchanged.

## User Setup Required
None. No external service configuration is required for this plan; the bot token stays optional.

## Next Phase Readiness
06-02 can build the Telegram client and the worker poll step on these models and settings. Nothing blocks it.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED

- Files: 0016_telegram.py, models/telegram.py, this SUMMARY exist.
- Commits: ce4bc59, cfa3d20 are ancestors of HEAD.
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule).
