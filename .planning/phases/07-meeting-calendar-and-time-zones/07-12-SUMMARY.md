---
phase: 07-meeting-calendar-and-time-zones
plan: 12
subsystem: api
tags: [worker, notifications, bell, meetings, reminders, rsvp]

requires:
  - phase: 07-11
    provides: "meeting_notify_service.run / _notice (ledger first) / link_for / the per-meeting burst loop; NotifyResult(change_notices, reminders, rsvp_alerts)"
  - phase: 07-08
    provides: "users.meeting_remind_24h / meeting_remind_15m; meeting_rsvps; rsvp change rows {user_id, from, to}"
  - phase: 07-10
    provides: "MEETING_REMINDER, MEETING_RSVP reasons; notify_user(subject_user_id=, meeting_id=, payload=)"
provides:
  - "meeting_notify_service.REMINDER_LEADS (15m, 24h; nearest first), REMINDER_SCAN (24 h + 1 min), due_lead, reminders(db, now=)"
  - "meeting_notify_service.rsvp_alerts(db, meeting, rows, ...) run inside change_notices' burst loop; change_notices now returns (change notices, rsvp alerts)"
  - "run fills all three NotifyResult counts"
  - "ledger variants: reminders '<lead>@<YYYY-MM-DDTHH:MM>Z', RSVP alerts 'cant:<responder id>'"
  - "test_meeting_reminders.py (22 tests); the bell case of the D-09 sweep in test_meetings_visibility.py"
affects: [07-13, 07-17, 07-20]

actuals:
  tokens: 8450
  tasks: 3
  commits: 4

plan_head_before: 0670d4b8fe3840c26f79fbf99db01608ec15aafe
plan_head_after: fb726059
commits: 4

tech-stack:
  added: []
  patterns:
    - "Reminder = (occurrence start, nearest due lead): expand over [now, now + 24h1m), due_lead picks 15m before 24h, nothing from the start on; the start minute is in the variant, so a move re-arms both leads"
    - "RSVP alerts ride the change bursts: planned per (responder, date) from the first row's `from` and the last row's `to`, before _advance moves the cursor"

key-files:
  created:
    - api/src/tests/test_meeting_reminders.py
  modified:
    - api/src/services/meeting_notify_service.py
    - api/src/tests/test_meetings_visibility.py

key-decisions:
  - "RSVP alert variant is cant:<responder id>, not the plain 'cant' of A4: the ledger key's user_id is the organizer, so a bare 'cant' would swallow a second attendee's can't for the same occurrence (D-18 dedupes per user, occurrence and response)"
  - "RSVP alerts wait for the meeting's 60 s debounce like every burst (the plan's T + 61 s), so a quick can't-then-going says nothing"
  - "The organizer gets an alert only while they can still see the meeting (a lead, a team meeting, or listed): a demoted organizer of a selected meeting does not read the attendee's reason (T-07-40)"
  - "No RSVP alert from a burst whose meeting is cancelled"
  - "Reminders go to the organizer too when they are an attendee (a team meeting): only change notices exclude the actor"
  - "change_notices returns (changes, alerts) instead of an int: the burst loop is the one reader of the change rows (07-11 hand-off)"

patterns-established:
  - "A new meeting notice kind goes through meeting_notify_service._notice; a notice that reads meeting_changes is planned inside the burst loop, never by a second reader"

requirements-completed: [CAL-05, CAL-04]

coverage:
  - id: D1
    description: "15m and 24h reminders, once per lead and start, link /meetings?occ=<id>:<date>, payload scope/occurrence_date/start/lead/title"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_tracer_attendee_gets_the_15_minute_reminder_once"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_24_hour_reminder_comes_once_a_day_before"
        status: pass
    human_judgment: false
  - id: D2
    description: "Catch-up: the 24h one after downtime while not started; only the 15m one once it is due; nothing after the start"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_after_downtime_the_24_hour_reminder_still_goes_out_before_the_15_minute_one"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_after_downtime_into_the_last_quarter_hour_only_the_15_minute_one_goes_out"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_nothing_goes_out_once_the_occurrence_has_started"
        status: pass
    human_judgment: false
  - id: D3
    description: "Switches, can't, skipped occurrence, cancelled series, system and inactive users, moved occurrence"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_each_switch_turns_its_own_reminder_off"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_cant_gets_no_reminder_maybe_and_going_get_both"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_skipped_occurrence_and_a_cancelled_series_get_no_reminder"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_system_user_and_an_inactive_user_get_no_reminder"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_moved_occurrence_is_reminded_at_its_new_start_and_never_at_the_old_one"
        status: pass
    human_judgment: false
  - id: D4
    description: "Scan budget: 24 h + 1 min window, no ledger row for a meeting 3 days away, query count flat in the meeting count"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_reminder_scan_reads_only_the_next_24_hours_and_a_minute"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_meeting_three_days_away_writes_no_ledger_row"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_reminder_scan_runs_a_bounded_number_of_queries"
        status: pass
    human_judgment: false
  - id: D5
    description: "The organizer's meeting_rsvp on a change into can't before the start, once per person and occurrence; none for repeats, going/maybe, self-answers, started occurrences, cancelled series, inactive or no-longer-seeing organizers"
    requirement: CAL-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_organizer_hears_once_when_someone_cant_make_it"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_only_a_change_into_cant_alerts_and_a_repeat_never_does"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_two_people_who_cant_make_it_are_two_alerts"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_the_organizer_answering_for_themselves_is_no_alert"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_cant_for_an_occurrence_that_has_started_is_no_alert"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_deactivated_organizer_gets_no_alert"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_burst_that_starts_and_ends_at_cant_is_no_change"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_a_cant_in_the_burst_that_cancels_the_series_is_no_alert"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_meeting_reminders.py#test_an_organizer_who_can_no_longer_see_the_meeting_gets_no_alert"
        status: pass
    human_judgment: false
  - id: D6
    description: "Bell sweep: a member outside a 1:1 never gets a meeting notice for it (created, moved, reminders); the invited attendee gets all of his"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_meetings_visibility.py#test_an_outsider_never_gets_a_meeting_notice_for_the_1_1"
        status: pass
    human_judgment: false
  - id: D7
    description: "The load test passes with the minute job in the registry"
    requirement: CAL-05
    verification:
      - kind: other
        ref: "cd api && .venv/bin/python -m pytest -m load -q src/tests/load (3 passed in 28 s)"
        status: pass
    human_judgment: false

duration: 30min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 12: Meeting reminders and organizer RSVP alerts Summary

**The minute `meeting_notify` job now reminds each attendee 24 h and 15 min before an occurrence. Each lead goes out once per start, only the nearest due one is sent after downtime, and nothing goes out once the call has started. The job also gives the organizer one `meeting_rsvp` bell notice when an attendee's answer changes to can't. That alert is planned inside the same burst loop that moves the change cursor.**

## Performance

- **Duration:** about 30 min
- **Started:** 2026-11-10T01:27Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 1 created, 2 modified

## What was built

- **Reminders (`reminders(db, now=)`):**
  - One query loads the meetings that are not cancelled, and one loads their exceptions. `expand` runs over `[now, now + REMINDER_SCAN)` (24 h + 1 min). `due_lead` keeps the occurrences with a due lead: `15m` once `now >= start - 15 min`, else `24h` once `now >= start - 24 h`, nothing from the start on. Skipped occurrences are left out.
  - Only when something is due does it read, in batches, the current attendees (`meeting_service.current_attendees`, 2 queries), the recipients' two switches (1 query) and the `cant` answers for the due occurrences (1 query).
  - Each notice goes through `_notice(kind="meeting_reminder", variant="<lead>@<start UTC minute>Z")`. The payload is `{scope: "occurrence", occurrence_date, start, lead, title}` and the link is `/meetings?occ=<id>:<date>`.
  - A moved occurrence keeps its original-date key but gets a new variant, so it is reminded again at its new start. Nothing goes out at the old start, because it is no longer an occurrence there.
- **RSVP alerts (`rsvp_alerts(db, meeting, rows, ...)`):** `change_notices` calls this once per ready burst, after the change notices and before `_advance`.
  - The rows are grouped per (responder, date). An alert is planned when the first row's `from` is not `cant` and the last row's `to` is `cant`.
  - It is dropped for a cancelled series, a self-answer by the organizer, an organizer who is not in the active non-system roster, an organizer who can no longer see the meeting, a skipped or missing occurrence, an occurrence that has started, and a current answer that is not `cant`.
  - The notice is `_notice(kind="meeting_rsvp", variant="cant:<responder>", subject_user_id=responder)` with the payload `{scope, occurrence_date, start, title, response: "cant", reason}`. The reason is read from the current `meeting_rsvps` row.
- **`run`:** calls `change_notices`, which now returns `(changes, alerts)`, then `reminders`, and fills all three `NotifyResult` counts. The idle test (`test_an_idle_run_writes_only_its_claim`) stays green.
- **Sweep:** `test_meetings_visibility.py` gains the bell case. For the hidden 1:1, after its creation, a move and the whole reminder window, alice has no notice for it. bob has `meeting_created`, `meeting_changed` and both `meeting_reminder`s, and alice still gets the team meeting's reminder.

## Task Commits

1. **Task 1 (tracer): the 15-minute reminder, exactly once.** `b6c949a9` (feat). The tracer gate re-ran `<verify>` end to end and it passed.
2. **Task 2 (TDD): downtime, switches, answers, skips, moves, scan budget.** `683f4ffc` (test). It was green on its first run because Task 1 had already built the behaviour; see the mutation table below.
3. **Task 3 (TDD): RSVP alerts and the bell sweep.**
   - RED: `c9b175bf` (test). The 3 positive alert tests failed (no alerts were written yet).
   - GREEN: `fb726059` (feat), which also adds three more guard tests.

## TDD Gate Compliance

- Task 3's RED commit `c9b175bf` came before its GREEN commit `fb726059`. No REFACTOR commit was needed.
- Task 2's tests, Task 3's negative tests and the sweep case passed on their first run because the behaviour already existed. Each was proved to bite with a temporary mutation of `meeting_notify_service.py`. The file was copied to the scratchpad first, copied back afterwards, and the suite re-run green.

  | Test (first run green) | Mutation | Result |
  |---|---|---|
  | tracer | variant keyed by `now` instead of the start | fails |
  | tracer | 15m lead = 16 min | fails |
  | only the 15m after downtime | try the leads farthest first | fails |
  | nothing once started | drop the `now >= start` guard | fails |
  | switches | drop the switch check | fails |
  | can't / maybe / going | drop the can't check | fails |
  | skipped / cancelled | keep cancelled series | fails |
  | skipped / cancelled | `include_skipped=True`, no status check | fails |
  | moved occurrence | variant = the lead only | fails |
  | scan window | `REMINDER_SCAN = 4 days` | fails |
  | bounded queries | read the attendees per meeting | fails |
  | organizer self-answer | drop the `!= organizer` filter | fails |
  | burst starts and ends at can't | ignore the first row's `from` | fails |
  | started occurrence | drop `occ.start <= now` | fails |
  | deactivated organizer | drop the roster check | fails |
  | two people | variant `"cant"` (plain A4) | fails |
  | repeat can't | variant per change row | fails |
  | cancel in the same burst | drop the `cancelled_at` guard | fails |
  | organizer demoted | drop the visibility check | fails |
  | alerts at all | skip the `rsvp_alerts` call | fails |
  | bell sweep | reminders to every roster member | fails |

  Two mutations survived alone, and each is caught by the other check (defense in depth):
  - "any row's `to` is `cant`" instead of the last row's.
  - Dropping the "current answer is `cant`" check.

  Applying both at once fails `test_a_burst_that_starts_and_ends_at_cant_is_no_change`. A 4-day lead also survived alone, because the 24 h + 1 min scan never reads that far. The scan width is now pinned by `test_the_reminder_scan_reads_only_the_next_24_hours_and_a_minute`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The RSVP alert variant names the responder: `cant:<user id>`, not plain `cant`**
- **Found during:** Task 3.
- **Issue:** The ledger key is (recipient, meeting, date, kind, variant), and the recipient of an RSVP alert is always the organizer. With A4's plain `cant`, a second attendee's can't for the same occurrence would collide with the first and never be alerted. D-18 dedupes "per user and occurrence and response".
- **Fix:** The variant is `cant:<responder id>`. A repeat can't by the same person is still not re-alerted, which is what A4 accepted. Two people are two alerts, pinned by `test_two_people_who_cant_make_it_are_two_alerts`.
- **Files modified:** `api/src/services/meeting_notify_service.py`.
- **Commit:** `fb726059`.

**2. [Rule 2 - Correctness / T-07-40] Organizer visibility and cancelled-series guards on RSVP alerts**
- **Found during:** Task 3.
- **Issue:** The plan's guard list (active, non-system, not the responder) would let a demoted organizer of a `selected` meeting that does not list them read an attendee's reason. It would also alert on a can't sitting in the same burst as the series' cancel.
- **Fix:** An alert requires the organizer to still see the meeting (a lead, a `team` meeting, or listed) and the meeting not to be cancelled. Each guard has its own test.
- **Commit:** `fb726059`.

**3. `change_notices` signature**
- It now returns `(change notices, rsvp alerts)`, because the burst loop is the only reader of the change rows (07-11 hand-off). Its only caller is `run`.

## Verification

- `test_meeting_reminders.py` (22 tests), `test_meeting_notify.py` (25) and `test_meetings_visibility.py` (13) all pass.
- The load test passed: `pytest -m load -q src/tests/load`, 3 of 3 in 28 s.
- The full api suite, run once at the end: 5185 passed, 3 deselected, 0 failed in 8:28.
- `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Acceptance greps:
  - The service has `async def reminders`, `REMINDER_SCAN`, `REMINDER_LEADS`, `async def rsvp_alerts`, `meeting_rsvp` and `meeting_remind_15m`.
  - `meeting_reminder` and `meeting_created` appear in `test_meetings_visibility.py`.
  - `test_meeting_reminders.py` has 22 `def test_` (at least 9 were required).
  - There is no `Notification(` and no network call in the service.
- The UI was not touched, so the UI suite was not run.

## Hand-offs for Later Plans

- **07-13 (Telegram):**
  - `meeting_reminder` payload: `{scope: "occurrence", occurrence_date, start, lead: "24h" | "15m", title}`.
  - `meeting_rsvp` payload: `{scope: "occurrence", occurrence_date, start, title, response: "cant", reason}` (`reason` may be null). `subject_user_id` is the attendee.
  - Neither payload carries `call_url`. The 15m quiet-hours bypass (`meeting_15m_quiet_bypass`) keys on `lead == "15m"`.
  - The reminder switches are already applied before the notice is written, so Telegram must not re-check them. A switched-off reminder is not written at all.
- **07-17 (UI, bell wording):**
  - `lead` reads as "tomorrow/today at <time>" for `24h` and "in 15 minutes" for `15m`.
  - A meeting created less than 24 h before its start gets `meeting_created` and then the `24h` reminder on the next minute run (the plan's flagged assumption).
  - `meeting_rsvp` reads as "<subject> can't make <title> on <date>: <reason>".
- **07-20 (docs):** the worker bullet should say that `meeting_notify` also sends the reminders (24 h + 1 min scan) and the organizer's can't alerts. The ledger variants are `c<id>`, `<lead>@<YYYY-MM-DDTHH:MM>Z` and `cant:<user id>`.

## Known Stubs

None.

## Threat Flags

None. There is no new endpoint and no network call. T-07-38 (the nearest lead only, never after the start, a variant per lead and start, the scan budget) and T-07-40 (recipients are the current attendees; alerts go only to an organizer who can see the meeting; the bell sweep case) are mitigated and tested.

## User Setup Required

None.

## Self-Check: PASSED

- Present: `api/src/tests/test_meeting_reminders.py`, `api/src/services/meeting_notify_service.py`, `api/src/tests/test_meetings_visibility.py`.
- Commits on HEAD: `b6c949a9`, `683f4ffc`, `c9b175bf`, `fb726059`.
