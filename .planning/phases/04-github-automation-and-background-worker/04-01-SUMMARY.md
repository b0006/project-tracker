---
phase: 04-github-automation-and-background-worker
plan: 01
subsystem: database
tags: [alembic, sqlite, sqlalchemy, notifications, github, migration-0012]

requires:
  - phase: 03-friday-report-and-team-dashboard
    provides: notifications.reason (0011), the report append-only triggers, the AST writer rule in test_layering.py
provides:
  - migration 0012 with the whole Phase 4 schema (D-31)
  - notifications rebuilt: event_id nullable, link, CHECK ck_notifications_event_or_reminder
  - notification_service.notify_user + REPORT_REMINDER (the second and last Notification writer)
  - bell REST serving event-less rows (event null, link)
  - models ScheduledRun, GithubDelivery, TicketGitLink, GithubUnmappedAccount; User.github_login / github_user_id / is_system
  - the github system user row (production, via the migration)
affects: [04-02, 04-03, 04-15, github-webhook, worker, scheduler, bell-ui]

actuals:
  tokens: 11400
  tasks: 2
  commits: 2
plan_head_before: 4c6ef3d02be699994ccf98f02f49e55c3cf3ce68
plan_head_after: 492ed2597813170759a8ba6a30bcd920863f9fb9

tech-stack:
  added: []
  patterns:
    - "Batch rebuild allowed only on notifications (recreate='always'); reflection keeps the rows, indexes and FK cascades"
    - "Partial unique index per link kind, declared in the model with sqlite_where so alembic check stays clean"
    - "System user found by is_system, never by username; unusable password hash '!system-account-no-login'"

key-files:
  created:
    - api/alembic/versions/0012_github_and_worker.py
    - api/src/services/notification_service.py
    - api/src/models/github.py
    - api/src/models/scheduled_run.py
    - api/src/tests/test_notification_reminder.py
  modified:
    - api/src/models/notification.py
    - api/src/models/user.py
    - api/src/models/__init__.py
    - api/src/schemas/event.py
    - api/src/api/v1/notifications.py
    - api/src/main.py
    - api/src/tests/test_layering.py
    - api/src/tests/test_migrations.py
    - api/src/tests/conftest.py
    - api/openapi.json

key-decisions:
  - "0012 re-adopts a system-user row left by a downgrade (matched by the unusable password hash) instead of creating a second github account on re-upgrade"
  - "The first-run 'no users exist' banner ignores is_system users, so a fresh install still shows it"
  - "Named every CHECK in 0012 (ck_scheduled_runs_status, ck_github_deliveries_status, ck_git_links_kind/state/source/review_state/ci_state) and declared them in the models too, so create_all test DBs enforce them"
  - "Column sizes the plan left open: base_ref/default_branch String(300), author_login String(64), review_state String(24), avatar_url String(500)"

patterns-established:
  - "Event-less bell notice: notify_user(db, user_id, reason, link) refuses any reason but report_reminder; the DB CHECK backs it"
  - "Migration tests seed the previous revision, upgrade, and assert rows, indexes, FK cascades and every trigger survive"

requirements-completed: [REP-05]

coverage:
  - id: D1
    description: "A server-written report reminder with no ticket is listed in the member's bell (event null, link /report), counted unread and marked read; other members do not see it; ticket notifications keep their event"
    requirement: REP-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_notification_reminder.py#test_reminder_lands_in_the_members_bell_and_can_be_marked_read"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_notification_reminder.py#test_ticket_notifications_keep_their_event_beside_a_reminder"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_notification_reminder.py#test_read_all_covers_the_reminder"
        status: pass
    human_judgment: false
  - id: D2
    description: "notify_user refuses any reason other than report_reminder and writes nothing; the CHECK refuses a NULL event for another reason"
    requirement: REP-05
    verification:
      - kind: unit
        ref: "api/src/tests/test_notification_reminder.py#test_notify_user_refuses_other_reasons_and_writes_nothing"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_notification_reminder.py#test_the_check_refuses_an_eventless_row_for_another_reason"
        status: pass
    human_judgment: false
  - id: D3
    description: "Only event_logger.py and notification_service.py construct Notification rows (AST rule), and notification_service does build one"
    verification:
      - kind: unit
        ref: "api/src/tests/test_layering.py#test_only_log_event_writes_events_and_notifications"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_layering.py#test_the_writer_rule_sees_the_notice_writer"
        status: pass
    human_judgment: false
  - id: D4
    description: "Migration 0012 upgrades from 0011 keeping notification rows, ix_notifications_* indexes, FK cascades, FTS and append-only triggers; creates the four Phase 4 tables, users columns, unique and partial indexes and exactly one github system user that cannot log in; downgrades cleanly and re-upgrades without a duplicate system user; alembic check clean, one head"
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0012_upgrade_from_0011_state_keeps_rows_and_triggers"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0012_downgrade_restores_notifications"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_0012_system_user_avoids_a_human_named_github"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_check_and_single_head"
        status: pass
      - kind: other
        ref: "alembic upgrade head && alembic check && alembic heads (one head) on an empty temp DB"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-11-08
status: complete
---

# Phase 4 Plan 01: Migration 0012 and the Event-less Report Reminder Summary

**One migration (0012) now holds the whole Phase 4 schema: scheduled_runs, the github_deliveries inbox, ticket_git_links with a partial unique index per kind, github_unmapped_accounts, the users GitHub columns and the github system user. It also rebuilds notifications so `notification_service.notify_user` can put a `report_reminder` with no ticket behind it into a member's bell, which the bell REST lists, counts and marks read.**

## Performance

- **Duration:** about 10 min
- **Started:** 2026-11-08T02:15:47Z
- **Completed:** 2026-11-08T02:26:00Z
- **Tasks:** 2 of 2
- **Files:** 15 (5 created, 10 modified)

## Accomplishments

- `notifications` is rebuilt in batch mode, the one allowed batch table. `event_id` is now nullable, there is a new `link` column, and the CHECK `ck_notifications_event_or_reminder` allows a NULL event only for `report_reminder`. Existing rows, the three `ix_notifications_*` indexes, both `ON DELETE CASCADE` FKs, the FTS triggers and the append-only triggers survive the rebuild.
- `notification_service.notify_user` is the second and last `Notification` writer. It only flushes and refuses any reason other than `report_reminder` with `ValueError`. The AST layering rule allows exactly this file to build Notification rows (never ActivityEvent rows) and asserts that it does.
- `NotificationResponse` now has `event_id: int | None`, `event: EventResponse | None` and `link`. `GET /notifications` serves event-less rows instead of skipping them. Unread count, mark-read and read-all work for them. `openapi.json` was re-exported; the generated UI client is unchanged.
- New tables:
  - `scheduled_runs`, with `UNIQUE(job, period_key)`
  - `github_deliveries`, with a unique `delivery_id`, the raw body as TEXT and an `(status, id)` index
  - `ticket_git_links`, with `uq_git_links_pr` / `uq_git_links_branch` as partial uniques, three lookup indexes, CHECKs on every enum-like column and a ticket FK with CASCADE
  - `github_unmapped_accounts`
- New `users` columns: `github_login` (unique on `lower()`), `github_user_id` (unique) and `is_system`.
- The `github` system user: active member, unusable hash, inserted only when no `is_system` row exists. It becomes `github-system` if a human already owns `github`.
- The models match the migration exactly: `alembic check` is clean and there is one head. `conftest._truncate` now also wipes the four new tables, with `ticket_git_links` before `tickets`.

## Task Commits

1. **Task 1: A reminder without a ticket lands in a member's bell and can be marked read** - `4cc4508` (feat, tracer; the tracer gate re-ran its verify green before Task 2)
2. **Task 2: The whole Phase 4 schema exists behind one clean, single-head migration** - `492ed25` (feat)

## Files Created/Modified

- `api/alembic/versions/0012_github_and_worker.py`: the whole Phase 4 schema, the system user row and the notifications rebuild, with a full downgrade.
- `api/src/services/notification_service.py`: `notify_user`, `REPORT_REMINDER`, `EVENTLESS_REASONS`.
- `api/src/models/github.py`: `GithubDelivery`, `TicketGitLink` (partial uniques via `sqlite_where`), `GithubUnmappedAccount`.
- `api/src/models/scheduled_run.py`: `ScheduledRun`.
- `api/src/models/notification.py`: nullable `event_id`, `link` and the CHECK in `__table_args__`.
- `api/src/models/user.py`: `github_login`, `github_user_id`, `is_system` and two unique indexes.
- `api/src/models/__init__.py`: exports the four new models.
- `api/src/schemas/event.py`, `api/src/api/v1/notifications.py`: event-less rows are served with their link.
- `api/src/main.py`: the first-run banner does not count the system user.
- `api/src/tests/test_notification_reminder.py` (new), `test_layering.py`, `test_migrations.py`, `conftest.py`.
- `api/openapi.json`: re-exported (`NotificationResponse`).

## Decisions Made

- **System user re-adoption:** downgrading 0012 keeps the system user row but drops `is_system`. Re-upgrading would then have created a second account (`github-system`) and left a stray inactive `github` member behind. 0012 now first re-flags the oldest row carrying the unusable hash `!system-account-no-login`. No Argon2 hash can equal that value, so it never matches a human.
- **CHECK names:** every CHECK the plan asked for has an explicit name and is also declared in the models, so test DBs built with `create_all` enforce it.
- **Column sizes the plan left open:** see `key-decisions`. They are identical in the model and the migration (`alembic check` compares lengths).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The first-run banner would never print on a fresh install**
- **Found during:** Task 2
- **Issue:** `main.py` prints the "no users exist yet" setup hint when `count(users) == 0`. Migration 0012 inserts the github system user, so on a fresh install the count is 1 and the hint disappears.
- **Fix:** the count filters `User.is_system.is_(False)`.
- **Files modified:** `api/src/main.py` (not in the plan's file list)
- **Commit:** `492ed25`

**2. [Rule 1 - Bug] A downgrade followed by an upgrade duplicated the system user**
- **Found during:** Task 2
- **Issue:** after a downgrade, the system user row lost its `is_system` flag, so the upgrade's `WHERE NOT EXISTS (… is_system = 1)` inserted a second account.
- **Fix:** before the insert, 0012 re-adopts the row that carries the unusable hash. `test_0012_downgrade_restores_notifications` asserts there is exactly one system user after the round trip.
- **Commit:** `492ed25`

**3. [Rule 3 - Blocking] Existing migration tests assumed 0011 was head, or that there were no extra user rows**
- **Found during:** Tasks 1 and 2
- **Issue:** two kinds of failure:
  - `test_0011_downgrade_drops_only_the_report_schema` used `downgrade -1` from head and expected 0010.
  - Four tests compared the full `users` contents (`test_upgrade_from_0005_state_with_andrew`, `test_lead_falls_back_to_lowest_active_id`, `test_downgrade_and_reupgrade`, `test_0009_downgrade_drops_only_the_cycle_schema`) and now also see the github row.
- **Fix:** the 0011 test now targets `downgrade 0010`. The four tests list the system user explicitly, which also proves it never becomes the lead and is inactive after a downgrade.
- **Commits:** `4cc4508`, `492ed25`

**Total deviations:** 3 auto-fixed (2 bugs, 1 blocking test update). **Impact:** no scope change. One extra app file (`main.py`, one query).

## Reversibility (REVERSIBILITY_GATES off for this run, recorded here)

- **Task 1, one-way:** once production holds reminder rows, `notifications.event_id` cannot go back to NOT NULL without deleting them. The downgrade does exactly that.
- **Task 2, one-way:** 0012 fixes the on-disk shape of every Phase 4 table and inserts the github system user that later events will reference. After production rows exist, the link identity (partial uniques per kind) cannot change without data loss.

## Verification

- Backend: `pytest -q` gives **1090 passed** (baseline before the plan was 1072). Targeted runs: `test_migrations.py` + `test_notification_reminder.py` 29 passed; with `test_layering.py`, 153 passed after Task 1.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- `alembic upgrade head` on an empty DB, then `alembic check` ("No new upgrade operations detected."), then `alembic heads` showing exactly one head: all pass.
- UI (no UI change): vitest **636 passed** (70 files), `npm run build` OK, `npm run lint` OK. `openapi.json` re-export plus codegen leaves no drift.

## Threat Flags

None. No new network endpoint or auth path. T-04-04 (data loss in the notifications rebuild) is mitigated by `test_0012_upgrade_from_0011_state_keeps_rows_and_triggers` and the CHECK plus the service guard. T-04-SC: no package was added; `uv.lock` and `package-lock.json` are untouched.

## Next Phase Readiness

Ready for 04-02. Test DBs (`create_all`, wiped by `_truncate`) have no system user, as planned; 04-02 adds the lazy `user_service.github_system_user`. The D-18 exclusions of `is_system` across rosters, login and pickers are 04-02's code-path inventory. Only the first-run banner was handled here.

REP-05 is listed in `requirements-completed` because the plan's frontmatter lists it, but only its storage and bell-REST part ships here. The REQUIREMENTS.md checkbox stays open until 04-03 (the Friday job) and 04-15 (the bell UI) land; `requirements.mark-complete` was reverted for that reason.

## Self-Check: PASSED

- All 5 created files exist on disk; commits `4cc4508` and `492ed25` are ancestors of HEAD.
- Every acceptance-criteria grep of both tasks passed. The plan-level verification (full suite, ruff, alembic upgrade/check/one head, OpenAPI export) passed.
