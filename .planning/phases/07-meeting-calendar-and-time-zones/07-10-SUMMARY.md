---
phase: 07-meeting-calendar-and-time-zones
plan: 10
subsystem: api
tags: [alembic, sqlite, notifications, bell, meetings, fastapi, openapi]

requires:
  - phase: 07-06
    provides: "the meetings table (FK target), meeting_service.create_meeting, visible_clause"
  - phase: 07-08
    provides: "the D-09 sweep file test_meetings_visibility.py and its hidden fixture"
  - phase: 07-01
    provides: "0020_calendar.py with _<part>_up/_down pairs; HEAD/CAL_PREV in test_migrations.py"
provides:
  - "0020 notifications rebuild: _NOTIFICATIONS_CHECK, _CHECK_PREV, _CHECK_CALENDAR, MEETING_REASONS, _notifications_sequence, _rebuild_notifications(check, extra), _notifications_up, _notifications_down"
  - "notifications.meeting_id (fk_notifications_meeting_id_meetings, ON DELETE SET NULL) and notifications.payload_json"
  - "notification_service.MEETING_CREATED / MEETING_CHANGED / MEETING_CANCELLED / MEETING_REMINDER / MEETING_RSVP, MEETING_REASONS, EVENTLESS_REASONS (8), notify_user(meeting_id=, payload=)"
  - "NotificationMeeting {id, title, call_url, tz, recurrence}; NotificationResponse.meeting and .payload on GET /api/v1/notifications"
affects: [07-11, 07-12, 07-13, 07-15, 07-17, 07-20]

actuals:
  tokens: 8000
  tasks: 2
  commits: 2

plan_head_before: a847bd0401ca4f444baf582449340b53752875c7
plan_head_after: 6dfd2de775723037ecf1c02f30f1de62ab8cca04
commits: 2

tech-stack:
  added: []
  patterns:
    - "_rebuild_notifications(check, extra): one batch of notifications only. The extra(b) callback adds or drops columns and FKs in the same rebuild. AUTOINCREMENT is read from the live DDL, and sqlite_sequence is restored to max(saved, current)"
    - "The bell resolves each related kind (event, subject user, meeting) in one IN query. Meetings go through meeting_service.visible_clause(current_user)"

key-files:
  created:
    - api/src/tests/test_notification_meeting.py
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/notification.py
    - api/src/services/notification_service.py
    - api/src/schemas/event.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/notifications.py
    - api/src/tests/test_layering.py
    - api/src/tests/test_member_joined.py
    - api/src/tests/test_meetings_visibility.py
    - api/src/tests/test_migrations.py
    - api/openapi.json

key-decisions:
  - "The bell's meeting summary goes through meeting_service.visible_clause (D-09). A reader taken off a selected meeting gets meeting: null on an old notice; the notice itself and its payload stay, since both were written for that reader"
  - "payload is served exactly as stored (payload_json), with no shaping. 07-11 owns the keys"
  - "meeting_rsvp reuses subject_user_id for the person who answered (flagged assumption), so the existing subject_user lookup names them"
  - "The notifications section is last in upgrade() and first in downgrade(). Later 0020 sections go before or after it"
  - "test_layering's test_the_model_check_is_the_flow_migration_check keeps its name (the plan cites it); its helper is renamed _check_migration_path and globs *_calendar.py. It also asserts the migration's MEETING_REASONS equal the service's"

patterns-established:
  - "A migration that changes notifications again copies _rebuild_notifications with an extra callback, never a second batch"

requirements-completed: [CAL-05]

coverage:
  - id: D1
    description: "A meeting notice written through notify_user reaches the recipient's bell with event null, its link, the meeting summary and the payload"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_notification_meeting.py#test_tracer_meeting_reminder_reaches_the_bell_with_its_meeting"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_notification_meeting.py#test_every_meeting_reason_can_be_written_and_read"
        status: pass
    human_judgment: false
  - id: D2
    description: "EVENTLESS_REASONS, the model CHECK and the migration's _CHECK_CALENDAR list the same eight reasons. notify_user refuses any other reason"
    requirement: CAL-05
    verification:
      - kind: unit
        ref: "api/src/tests/test_layering.py#test_eventless_reasons_mirror_the_notifications_check"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_layering.py#test_the_model_check_is_the_flow_migration_check"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_notification_meeting.py#test_a_ticket_reason_without_an_event_is_refused"
        status: pass
    human_judgment: false
  - id: D3
    description: "The 0020 notifications rebuild keeps every row, AUTOINCREMENT, the sequence mark, indexes and FKs, leaves tickets and comments untouched, and round-trips through 0019"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_rebuilds_notifications_safely"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_downgrade_restores_the_0019_notifications"
        status: pass
      - kind: other
        ref: "alembic upgrade head; check; downgrade 0019; upgrade head; check (fresh file DB)"
        status: pass
    human_judgment: false
  - id: D4
    description: "The bell loads meeting summaries in one IN query (no N+1) and only for meetings the reader may see"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_notification_meeting.py#test_the_bell_loads_meetings_in_one_query"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py#test_the_bell_names_only_a_meeting_the_reader_may_see"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 10: Meeting notices in the bell Summary

**One AUTOINCREMENT-safe rebuild of `notifications` in 0020 adds the five meeting reasons to the CHECK, plus `meeting_id` (SET NULL) and `payload_json`. `notify_user` takes `meeting_id=` and `payload=`. The bell serves a visibility-filtered `meeting` summary and the payload, loaded in one IN query.**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-10T00:42:29Z
- **Completed:** 2026-11-10T00:58:52Z
- **Tasks:** 2
- **Files modified:** 12 (1 created)

## Accomplishments

- **`0020_calendar.py` notifications section:**
  - The constants `_NOTIFICATIONS_CHECK`, `_CHECK_PREV` (0019's `_CHECK_DAILY` exactly), `_CHECK_CALENDAR` and `MEETING_REASONS`.
  - `_notifications_sequence` and `_rebuild_notifications(check, extra)` are copied from 0019, with an `extra(b)` callback.
  - `_notifications_up` runs last in `upgrade()`. It widens the CHECK and adds `meeting_id`, `payload_json` and `fk_notifications_meeting_id_meetings` (ON DELETE SET NULL) in the same batch.
  - `_notifications_down` runs first in `downgrade()`. It first runs `DELETE FROM notifications WHERE reason IN (<five>)`, then rebuilds with the 0019 CHECK and drops the FK and both columns.
  - `batch_alter_table` appears once in the file, on `notifications`.
- **The model:**
  - The CHECK text equals `_CHECK_CALENDAR`.
  - `meeting_id` has the named FK, and `payload_json` is JSON. `alembic check` is clean.
- **The service:**
  - New constants `MEETING_CREATED`, `MEETING_CHANGED`, `MEETING_CANCELLED`, `MEETING_REMINDER`, `MEETING_RSVP` and `MEETING_REASONS`.
  - `EVENTLESS_REASONS` now holds eight reasons.
  - `notify_user(..., subject_user_id=None, meeting_id=None, payload=None)`.
- **The bell (`GET /api/v1/notifications`):**
  - It returns `meeting` (`NotificationMeeting {id, title, call_url, tz, recurrence}`) from one `select(Meeting).where(Meeting.id.in_(ids), meeting_service.visible_clause(current_user))`, plus `payload`.
  - `meeting` is null when there is no id, when the meeting is gone, or when the reader can no longer see it.
- **Contract:** OpenAPI is exported and has `NotificationMeeting`. Codegen produces no generated-client diff, as expected: the notifications tag is not generated.
- **Mirror tests:** the `test_layering.py` mirror moved to `*_calendar.py` and `_CHECK_CALENDAR`, and asserts the eight reasons, each at most 20 characters.

## Task Commits

1. **Task 1 (tracer): a meeting reminder written through notify_user shows in the recipient's bell**: `0d63c53b` (feat)
2. **Task 2 (TDD): the rebuild keeps every notice, id and index both ways, and 0019 can still read the table**: `6dfd2de7` (test)

The tracer gate re-ran the contract verify after the commit (`git diff --exit-code` on `api/openapi.json` and the generated client, plus the grep for `NotificationMeeting`) and the tracer test. Both passed, then Task 2 started.

## Files Created/Modified

- `api/alembic/versions/0020_calendar.py`: the notifications section, the docstring bullet, and the `upgrade()`/`downgrade()` order.
- `api/src/models/notification.py`: the eight-reason CHECK, `meeting_id` and `payload_json`.
- `api/src/services/notification_service.py`: the meeting reasons and the `notify_user` keywords; the docstring now says the notices come only from the `meeting_notify` job.
- `api/src/schemas/event.py`, `api/src/schemas/__init__.py`: `NotificationMeeting`, `NotificationResponse.meeting` and `.payload`.
- `api/src/api/v1/notifications.py`: the batched, visibility-filtered meeting lookup and `payload`.
- `api/src/tests/test_notification_meeting.py` (new): the tracer test, all five reasons, the refused ticket reason, meeting null, and the bounded query count over 30 notices.
- `api/src/tests/test_migrations.py`:
  - `test_calendar_check_prev_is_the_flow_check`;
  - `test_calendar_migration_rebuilds_notifications_safely`;
  - `test_calendar_migration_downgrade_restores_the_0019_notifications`.
- `api/src/tests/test_layering.py`: `_check_migration_path`, the eight reasons, and the comparison against `_CHECK_CALENDAR`.
- `api/src/tests/test_member_joined.py`: the DDL assertion now names the eight-reason CHECK.
- `api/src/tests/test_meetings_visibility.py`: the bell case.
- `api/openapi.json`: re-exported.

## TDD Gate Compliance (Task 2)

Task 1 had already built everything Task 2's tests check, so they passed on their first run. RED was not faked. Instead, each test was shown to catch a regression with a temporary mutation. Each file was copied to the scratchpad first and copied back afterwards, and `git diff` was clean after every restore.

| Mutation | Result |
|---|---|
| Sequence restore skipped (`elif False`) | both calendar migration tests fail |
| `table_kwargs = {}` (AUTOINCREMENT dropped) | both fail |
| Downgrade DELETE removed | the downgrade test fails |
| FK `ondelete="CASCADE"` | both fail (FK set and SET NULL assertions) |
| An extra `'bogus'` reason in `_CHECK_CALENDAR` | the CHECK-text test fails |
| The route loads meetings one per row (N+1) | `test_the_bell_loads_meetings_in_one_query` fails |
| `notify_user` drops `payload` | 7 of 9 notification-meeting tests fail |
| `"assigned"` added to `EVENTLESS_REASONS` | the refusal test and the layering mirror fail |
| The route drops `visible_clause` (Task 1 bell case) | `test_the_bell_names_only_a_meeting_the_reader_may_see` fails |

No fix to the migration was needed.

## Decisions Made

See key-decisions above. The main one is the visibility filter on the bell's `meeting` block. The plan's threat T-07-32 says only that the reader reads their own rows. The 07-08 hand-off and D-09 ("put it in the WHERE of every read") call for the shared filter, so a person taken off a `selected` meeting no longer gets its title or call link from an old notice.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `test_member_joined.py` pinned the 0019 CHECK text**
- **Found during:** Task 1, in a plan-listed verify file.
- **Issue:** `test_the_test_db_check_lets_member_joined_through_and_nothing_else` asserted the three-reason `IN (...)` text in the conftest DDL.
- **Fix:** It now asserts the eight-reason text, and the docstring says so. Not in the plan's file list.
- **Committed in:** `0d63c53b`

**2. [Rule 2 - Critical / 07-08 hand-off] The bell's meeting block uses the D-09 visibility filter and has a sweep case**
- **Found during:** Task 1.
- **Issue:** The plan's lookup was `select(Meeting).where(Meeting.id.in_(ids))`. The dispatch and 07-08 require every new meeting read path to have a `test_meetings_visibility.py` case.
- **Fix:** The lookup adds `meeting_service.visible_clause(current_user)`, and `test_the_bell_names_only_a_meeting_the_reader_may_see` covers it. It was proved by a mutation that drops the filter.
- **Files modified:** `api/src/api/v1/notifications.py`, `api/src/tests/test_meetings_visibility.py`
- **Committed in:** `0d63c53b`

**3. [Scope] `api/src/schemas/__init__.py` exports `NotificationMeeting`**
- Not in the plan's file list; it follows the existing re-export pattern.

---

**Total deviations:** 3 (1 blocking test fix, 1 correctness or visibility addition, 1 export). **Impact:** no scope change, no new dependency, and no table other than `notifications` rebuilt.

## Issues Encountered

- `alembic downgrade` prints `SAWarning: Skipped unsupported reflection of expression-based index uq_users_*_lower`. The batch reflects `users` as an FK target. The same warnings appear on the 0019 downgrade, so they predate this plan, and the `users` indexes are intact after the round trip. This is out of scope.

## Verification

- **Full api suite (once, at the end):** 5132 passed, 3 deselected, 0 failed (8 min 22 s).
- **Targeted runs:**
  - `test_notification_meeting.py`, `test_layering.py`, `test_notification_reminder.py`, `test_member_joined.py`: 606 passed;
  - `test_migrations.py` with `test_notification_meeting.py`: 51 passed;
  - `test_meetings_visibility.py`: 12 passed.
- **Ruff 0.17.2:** `check` and `format --check` are clean (309 files).
- **Migration:** on a fresh file DB, `upgrade head`, `alembic check` ("No new upgrade operations detected"), `downgrade 0019`, `upgrade head` and `alembic check` all pass. There is one head (`0020`).
- **Contract:** re-exporting the schema and running codegen at HEAD leaves no diff, and `"NotificationMeeting"` is in `api/openapi.json`.
- **Acceptance greps:**
  - `_CHECK_CALENDAR` and `_CHECK_PREV` are in 0020;
  - `_CHECK_CALENDAR` is in `test_layering.py`, and there is no `"*_daily.py"` there;
  - the FK name is in both the model and the migration;
  - `batch_alter_table(` appears once, on notifications;
  - `def test_calendar_migration_rebuilds_notifications` is present;
  - `DELETE FROM notifications WHERE reason IN` is present.
- UI not touched, so the UI suite was not run.

## Hand-offs for Later Plans

- **07-11 (`meeting_notify` job):**
  - Call `notify_user(db, user_id=, reason=MEETING_*, link=f"/meetings?occ={id}:{date}", meeting_id=id, payload={...})`.
  - For `meeting_rsvp`, also pass `subject_user_id=<who answered>`.
  - `payload` is served to the bell as is. Keep it to the D-21 keys (occurrence date, `start` / `old_start` UTC, `lead` `24h`/`15m`, `response`, a title snapshot if wanted). Do not put `call_url` in it: the live `meeting.call_url` is visibility-filtered and the payload is not.
- **07-13 (Telegram):**
  - `note.meeting_id` and `note.payload_json` are on the row for `dm_input`'s meeting branch.
  - `TELEGRAM_REASONS` can import `MEETING_REASONS` from `notification_service`. `test_layering` still requires `notification_service` to import nothing Telegram.
- **07-17 (UI):**
  - The notifications types are hand-written. Add `meeting: {id, title, call_url, tz, recurrence} | null` and `payload: Record<string, unknown> | null` to the bell item, and wording for the five reasons.
  - `subject_user` names who answered on `meeting_rsvp`.
- **07-15 (MCP):** if an MCP tool ever lists notifications, it must resolve meetings through `meeting_service.visible_clause`, and needs a case in `test_meetings_visibility.py`.
- **07-20 (docs):**
  - `CLAUDE.md` l.67 (the `notify_user` invariant) should name the eight reasons.
  - The migrations bullet should mention the notifications rebuild (CHECK, `meeting_id`, `payload_json`). That plan already lists both.
- **Later 0020 sections:** add each `_up` before `_notifications_up()` in `upgrade()`, and each `_down` after `_notifications_down()` in `downgrade()`.

## User Setup Required

None. No external service configuration is required.

## Next Phase Readiness

07-11 can write meeting notices through `notify_user`, and the bell already shows them. Nothing blocks it.

## Self-Check: PASSED

- The created file `api/src/tests/test_notification_meeting.py` exists.
- Both task commits are ancestors of HEAD: `0d63c53b`, `6dfd2de7`.
