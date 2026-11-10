---
phase: 07-meeting-calendar-and-time-zones
plan: 11
subsystem: api
tags: [worker, scheduled_runs, notifications, bell, meetings, alembic, sqlite]

requires:
  - phase: 07-10
    provides: "notify_user(meeting_id=, payload=), MEETING_CREATED / MEETING_CHANGED / MEETING_CANCELLED, notifications.meeting_id and payload_json, the 0020 section ordering"
  - phase: 07-07
    provides: "the meeting_changes kinds and payloads: edit {fields}, cancel, skip, move, restore"
  - phase: 07-08
    provides: "rsvp change rows {user_id, from, to}; the selected organizer is not an attendee unless listed"
  - phase: 07-09
    provides: "notes change rows {doc_path, created} (not alert-worthy)"
provides:
  - "0020 tables meeting_notify_cursors (per-meeting cursor) and meeting_notices (uq_meeting_notices_key, ix_meeting_notices_created_at); helpers _notify_tables_up / _notify_tables_down"
  - "models MeetingNotifyCursor, MeetingNotice"
  - "meeting_notify_service: CHANGE_DEBOUNCE, REMOVED_HORIZON, NotifyResult, run, change_notices, _notice, link_for"
  - "meeting_service.current_attendees, roster_ids, exception_rules (public reads for the job)"
  - "worker: jobs.meeting_notify, NOTIFY_RUN_RETENTION, NOTICE_RETENTION; scheduler minute_key, _minute_keys, _run_meeting_notify, _meeting_notify_on, Job.quiet, needs meeting_notify_enabled, the meeting_notify JOBS entry"
  - "setting MEETING_NOTIFY_ENABLED (default true)"
affects: [07-12, 07-13, 07-17, 07-20]

actuals:
  tokens: 14550
  tasks: 3
  commits: 5

plan_head_before: d536dbb0d556766b7d7688acce4026351dd04528
plan_head_after: 4193b292
commits: 5

tech-stack:
  added: []
  patterns:
    - "Ledger-first notice: sqlite_insert(MeetingNotice).on_conflict_do_nothing(index_elements=[5 cols]).returning(id); notify_user only when a row came back, in the job's one transaction"
    - "Per-meeting cursor + burst: a meeting's rows above its cursor are processed only once the newest is CHANGE_DEBOUNCE old; the cursor moves to the burst's last id in the same transaction; meeting_changes is never updated"
    - "Occurrence notices compare the occurrence's state before the burst (first row's from_start / was) with its state now (occurrence_on), so a move-and-back or skip-and-restore within one burst says nothing"
    - "Job.quiet: a minute job logs its done line at DEBUG through _log_done"

key-files:
  created:
    - api/src/services/meeting_notify_service.py
    - api/src/tests/test_meeting_notify.py
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/meeting.py
    - api/src/models/__init__.py
    - api/src/services/meeting_service.py
    - api/src/services/github_service.py
    - api/src/worker/jobs.py
    - api/src/worker/scheduler.py
    - api/src/core/config.py
    - api/src/tests/conftest.py
    - api/src/tests/test_migrations.py
    - api/src/tests/test_github_status.py

key-decisions:
  - "Per-meeting cursors (meeting_notify_cursors) instead of RESEARCH's one-row watermark, as the plan flagged; the cursor only advances past a fully processed burst"
  - "A burst holding a create and a cancel announces nothing (the meeting was never announced)"
  - "A cancel wins its burst: meeting_cancelled scope series, keyed by the next occurrence the series would have had; nothing else from that burst"
  - "A series time edit (start_local, tz, recurrence) notifies only when the series' time really differs from before the burst; old_start is the next occurrence under the pre-burst rule"
  - "Occurrence notices: skipped now -> meeting_cancelled (start = the cancelled start, old_start null); happening again after a skip -> meeting_changed with old_start null; moved -> meeting_changed with start and old_start"
  - "Someone invited in a burst gets only meeting_created from it, never a meeting_changed of the same burst"
  - "Removed: one meeting_cancelled scope removed per person, occurrence_date = the first lost date, payload lost_dates = the non-skipped occurrences ending after now and starting within 14 days"
  - "The actors excluded from a notice are the actors of the rows that decided it (a second lead's change reaches the first lead)"
  - "Dedupe inside a burst: one notice per (recipient, kind, occurrence_date); the series notice is planned before occurrence ones and wins a tie"
  - "prune keeps the 180-day delete for every job and adds the shorter meeting_notify delete (the plan allowed either)"

patterns-established:
  - "A new meeting notice kind goes through meeting_notify_service._notice (ledger + notify_user), never notify_user directly"

requirements-completed: [CAL-05]

coverage:
  - id: D1
    description: "A created meeting reaches every active non-system attendee except the lead once, a minute later, with the occurrence link and payload; reruns, a second claim of the minute and the next minute add nothing"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_tracer_created_meeting_notifies_each_attendee_once"
        status: pass
    human_judgment: false
  - id: D2
    description: "Debounce per meeting and coalescing: two quick edits make one notice; one meeting never delays another; create plus edits is one meeting_created"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_two_quick_edits_make_one_changed_notice_a_minute_after_the_second"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_one_meetings_edits_never_hold_back_anothers_notice"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_create_and_its_edits_in_one_burst_are_one_created_notice"
        status: pass
    human_judgment: false
  - id: D3
    description: "Mapping: series time edits, moves, restores, skips and cancels; cosmetic edits, notes and rsvp rows silent; undone edits silent"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_series_time_edit_names_the_next_occurrence_under_the_new_rule"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_cosmetic_edits_notes_and_rsvps_notify_nobody"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_move_names_both_starts_and_a_later_move_back_is_a_new_notice"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_skip_cancels_the_occurrence_and_a_restore_changes_it_back"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_cancel_wins_its_burst_and_is_the_only_notice"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_time_edit_undone_within_the_burst_notifies_nobody"
        status: pass
    human_judgment: false
  - id: D4
    description: "Recipients: never the actor, the system user or inactive users; ended occurrences and series with nothing upcoming dropped; invited get created, removed get one cancelled with lost_dates"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_the_actor_is_never_notified_but_another_lead_is"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_change_to_an_occurrence_that_is_over_is_dropped"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_cancel_of_a_series_with_nothing_upcoming_is_dropped"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_newly_invited_person_gets_one_created_notice"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_removed_person_gets_one_cancelled_notice_listing_the_lost_dates"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_person_removed_from_a_meeting_three_weeks_away_hears_nothing"
        status: pass
    human_judgment: false
  - id: D5
    description: "Ledger, cursor and crash: a crash after the ledger insert rolls everything back and the next minute sends once; the cursor moves only past a ready burst; meeting_changes rows unchanged"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_crash_after_the_ledger_rolls_everything_back_and_the_next_minute_sends_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_the_cursor_moves_only_past_a_ready_burst_and_changes_stay_untouched"
        status: pass
    human_judgment: false
  - id: D6
    description: "The job: JOBS order, MEETING_NOTIFY_ENABLED off (turned_off, no run), DEBUG done line, stale minute no-op, idle run writes only its claim, prune 2 days / 30 days / 180 days"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_the_jobs_view_lists_the_job_and_its_switch_turns_it_off"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_done_run_logs_at_debug_and_a_failing_one_at_error"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_a_stale_minute_does_nothing"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_an_idle_run_writes_only_its_claim"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_notify.py#test_prune_drops_old_minute_runs_and_old_ledger_rows_only"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_status.py#test_every_registered_job_is_listed_and_the_github_ones_are_off_without_a_token"
        status: pass
    human_judgment: false
  - id: D7
    description: "The 0020 migration creates and drops both tables (unique key, index, AUTOINCREMENT), alembic check clean, round trip through 0019"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_creates_and_drops_the_meeting_tables"
        status: pass
      - kind: other
        ref: "alembic upgrade head; check; downgrade 0019; upgrade head (fresh file DB)"
        status: pass
    human_judgment: false

duration: 24min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 11: Meeting change notices from the minute worker job Summary

**A minute `meeting_notify` job, claimed in `scheduled_runs`, now turns each meeting's quiet burst of `meeting_changes` into one bell notice per attendee: created, changed or cancelled. Notices go through a `meeting_notices` ledger and `notify_user` in one transaction, and a per-meeting cursor moves only past a burst it fully processed.**

## Performance

- **Duration:** 24min
- **Started:** 2026-11-10T01:00:40Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 2 created, 11 modified

## What was built

- **Migration (0020):** a new section, `_notify_tables_up` / `_notify_tables_down`, runs before `_notifications_up` and is dropped after `_notifications_down`.
  - `meeting_notify_cursors(meeting_id PK FK CASCADE, last_change_id)`.
  - `meeting_notices`: AUTOINCREMENT, both FKs CASCADE, `uq_meeting_notices_key` over the five key columns, and `ix_meeting_notices_created_at`.
  - The models mirror the DDL exactly, and `alembic check` is clean.
- **`meeting_notify_service`:**
  - `_ready_bursts` is one grouped query. It finds each meeting's pending rows above its cursor and keeps a burst only once its newest row is at least 60 s old.
  - `_plan_burst` classifies the burst (rules below). `_notice` writes the ledger row and, only when that row is new, calls `notify_user(reason=, link=/meetings?occ=<id>:<date>, meeting_id=, payload=)`. `_advance` upserts the cursor.
  - It only flushes, makes no network call and imports nothing Telegram.
- **Burst rules:**
  - A cancel wins the burst. A create plus a cancel in one burst says nothing.
  - A create (with any edits after it) is one `meeting_created`, scope `series`, describing the final state.
  - A series edit of `start_local`, `tz` or `recurrence` is one `meeting_changed`, scope `series`. It carries `start` and the `old_start` the next occurrence had under the old rule.
  - Each date's moves, skips and restores are judged by comparing the state before the burst with the state now: skipped becomes `meeting_cancelled`, moved or restored becomes `meeting_changed`.
  - Attendee edits: people invited get `meeting_created`. People removed get one `meeting_cancelled`, scope `removed`, with `lost_dates` covering the next 14 days.
  - Title, agenda, call link, duration, end date and doc page edits notify nobody, and neither do `notes` and `rsvp` rows.
  - Payload keys: `scope`, `occurrence_date`, `start`, `old_start`, `title`, `recurrence`, plus `lost_dates` for `removed`. The payload never carries `call_url`.
- **Worker:**
  - `jobs.meeting_notify` delegates to the service.
  - The scheduler gains `minute_key` (`2026-11-12T16:45Z`) and `_run_meeting_notify`, which does nothing for a stale minute.
  - The `meeting_notify` JOBS entry sits right after `daily_reminder`, with `enabled=_meeting_notify_on`, `needs="meeting_notify_enabled"` and `quiet=True`.
  - `Job.quiet` routes both done lines through `_log_done` at DEBUG. Failures still log at ERROR.
- **Jobs view:** `github_service._off_reason` answers `turned_off` for `meeting_notify_enabled` when `MEETING_NOTIFY_ENABLED` is false.
- **Prune:** `meeting_notify` runs older than 2 days and `meeting_notices` rows older than 30 days are deleted. The 180-day rule stays for every other job.

## Task Commits

1. **Task 1 (tracer): a created meeting reaches every attendee's bell once.** `1ce94e90` (feat)
2. **Task 2 (TDD): moves, skips, cancels and attendee edits.**
   - RED: `3c496446` (test). 9 tests failed for the expected reasons.
   - GREEN: `20462569` (feat).
3. **Task 3 (TDD): the job is quiet, switchable, idle-safe and pruned.**
   - RED: `c83f4013` (test). 3 tests failed: off_reason was `(True, None)`, the done line was INFO, and a 3-day-old run was not pruned.
   - GREEN: `4193b292` (feat).

## TDD Gate Compliance

- Task 2 RED commit `3c496446` came before GREEN `20462569`. Task 3 RED commit `c83f4013` came before GREEN `4193b292`. No REFACTOR commits were needed.
- Some tests passed on their first run because earlier work already built the behaviour. Each was proved to bite with a temporary mutation; every mutated file was copied back from the scratchpad and the suite re-run green:

  | Test (first run green) | Mutation | Result |
  |---|---|---|
  | tracer (Task 1) | `CHANGE_DEBOUNCE = 0` | fails |
  | tracer (Task 1) | the actor is not excluded | fails |
  | ended occurrence dropped | drop the `occ.end <= now` check | fails |
  | cancel with nothing upcoming | look for the next occurrence from `now - 3h` | fails |
  | removed from a meeting 3 weeks away | `REMOVED_HORIZON = 30 days` | 2 fail |
  | cosmetic edits / undone edit | guard `if True:` instead of `old_rule != rule` | the undone-edit test fails |
  | invited during a time move | `told = attendees` (the invited also get changed) | fails |
  | create + cancel in one burst | drop the `creates` check | fails |
  | restore after a skip | `before_skipped = False` | fails |
  | constant variant | variant `"c"` for every row | 2 fail |
  | stale minute | drop the stale-period guard | fails |
  | idle run | half-hour period key at 09:07 | fails |
  | cursor moves only past a ready burst | upsert a cursor for every meeting on every run | fails |

  Two mutations survived alone: `timed = edits` and dropping the `old_rule != rule` guard. Each is caught by the other check (defense in depth). The guard is now pinned by `test_a_time_edit_undone_within_the_burst_notifies_nobody`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The jobs-view order test was updated in Task 1, not Task 3**
- **Found during:** Task 1 (the targeted run).
- **Issue:** Adding the JOBS entry in Task 1 broke `test_github_status.py`'s pinned `list(jobs)`. That would have left the suite red between tasks, which the plan forbids.
- **Fix:** The expected list gained `meeting_notify` in the Task 1 commit. Task 3 added only the switch, quiet and prune behaviour.
- **Files modified:** `api/src/tests/test_github_status.py`.
- **Commit:** `1ce94e90`.

**2. [Rule 2 - Correctness] Public read helpers in `meeting_service`**
- **Found during:** Task 1.
- **Issue:** The plan asks for `current_attendees` "if it is not already public". The job also needs the roster and the exception rules.
- **Fix:** Added `meeting_service.current_attendees`, `roster_ids` and `exception_rules` (`meeting_service.py` is not in `files_modified`). These are thin reads over the existing private `_roster` / `_exceptions` and use the same D-33 attendee rule.
- **Commit:** `1ce94e90`.

**3. Full-suite cadence:** the dispatch says to run the full api suite once at the end. Each task ran its targeted files plus the migration round trip, `alembic check` and ruff.

## Verification

- `test_meeting_notify.py`: 25 tests, all pass.
- Targeted runs were green: `test_migrations`, `test_worker_scheduler`, `test_layering`, `test_github_status`, `test_docs_sync`, `test_daily_reminder`, `test_notification_meeting`, `test_meeting_edits` and `test_meetings`.
- Migration: on a fresh file DB, `alembic upgrade head`, `check` (no new operations), `downgrade 0019` and `upgrade head` all pass. There is one head, `0020`.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Full api suite (once, at the end): 5162 passed, 3 deselected, 0 failed in 8:01.
- Acceptance greps:
  - `def minute_key` and `"meeting_notify": Job(` are in the scheduler.
  - There is no `Notification(` and no `telegram` in the service; it does contain `notify_user` and `on_conflict_do_nothing`.
  - `quiet: bool = False` is defined, and `meeting_notify_enabled` appears in the scheduler and `github_service`.
  - `"meeting_notify"` is in `test_github_status.py`, and `NOTIFY_RUN_RETENTION` and `NOTICE_RETENTION` are in `jobs.py`.
  - The test file has 25 `def test_`, against the 14 required.

## Hand-offs for Later Plans

- **07-12 (reminders, RSVP alerts):**
  - Add `reminders(db, now=)` and `rsvp_alerts(db, now=)` to `meeting_notify_service.run`, which already returns `NotifyResult(change_notices, reminders, rsvp_alerts)` with the last two at 0.
  - Write every notice through `_notice(...)` (ledger + `notify_user`). Reminder variant: `"<lead>@<start UTC minute>Z"` (A4). RSVP variant: the response. Pass `subject_user_id=` for `meeting_rsvp`.
  - **RSVP rows are inside the change bursts.** `change_notices` advances the per-meeting cursor past `rsvp` (and `notes`) rows without acting on them. An RSVP alert built from `meeting_changes` must therefore be planned inside the same burst loop (for example, `_plan_burst` returning `meeting_rsvp` entries for `rsvp` rows with `to == "cant"`), not by a second reader of the rows above the cursor. Otherwise the cursor will already have passed them. If the alert should not wait for the 60 s debounce, it can instead read `meeting_rsvps` directly, deduped by the ledger.
  - Removed people already get no reminders from this job's recipient rule, because reminders must use `meeting_service.current_attendees`.
  - The idle test (`test_an_idle_run_writes_only_its_claim`) must stay green: with no meetings, write nothing.
- **07-13 (Telegram):** the payload keys are `scope` (`series` | `occurrence` | `removed`), `occurrence_date`, `start`, `old_start` (null for creates, cancels and restore-after-skip), `title`, `recurrence` and `lost_dates` (`removed` only). Instants are `YYYY-MM-DDTHH:MM:SSZ`. The payload never holds `call_url`.
- **07-17 (UI, bell wording):** the same keys. `scope: "removed"` means "you were taken off <title>", listing `lost_dates`.
- **07-20 (docs):** the CLAUDE.md worker bullet should list `meeting_notify` (UTC-minute period, `MEETING_NOTIFY_ENABLED`, quiet, pruned after 2 days, ledger kept 30 days), and the migrations bullet should list the two tables. The `/github` jobs card has no copy for `meeting_notify`. Like `prune`, it is listed by the API but not shown there (as the plan flagged).
- **Load test:** RESEARCH Q4 asks for `pytest -m load` once in the notify plan. It was run: `pytest -m load -q src/tests/load` passed 3 of 3 in 28 s, with the minute job running in the real worker process.

## Known Stubs

None. `NotifyResult.reminders` and `rsvp_alerts` are 0 by design until 07-12 fills them.

## Threat Flags

None. There is no new endpoint and no network call. The trust boundary (meeting_changes → notices to other people) is covered by T-07-34..37, and recipients come only from `current_attendees`.

## User Setup Required

None. `MEETING_NOTIFY_ENABLED` defaults to true.

## Next Phase Readiness

07-12 can add reminders and RSVP alerts to the same job and ledger. Nothing blocks it.

## Self-Check: PASSED
