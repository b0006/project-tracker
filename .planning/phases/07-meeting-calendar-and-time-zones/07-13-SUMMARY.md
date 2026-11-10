---
phase: 07-meeting-calendar-and-time-zones
plan: 13
subsystem: api
tags: [telegram, outbox, quiet-hours, alembic, meetings, html-escaping]

# Dependency graph
requires:
  - phase: 07-10
    provides: "notify_user meeting notices with meeting_id, payload_json, subject_user_id"
  - phase: 07-11
    provides: "change-notice payloads (scope, occurrence_date, start, old_start, title, lost_dates)"
  - phase: 07-12
    provides: "reminder payload (lead 24h/15m) and RSVP payload (response, reason); switches applied before the notice"
  - phase: 07-05
    provides: "core/meeting_time.describe_for"
provides:
  - "Telegram DMs for the five meeting reasons through the existing bell fan-out (n:<notification id>)"
  - "DmInput meeting fields, five REASON_WORDS, the dm_line meeting branch (Join only for https://)"
  - "outbound_telegram.expires_at and outbound_telegram.quiet_bypass (0020 _telegram_columns_up/_down)"
  - "the start-time expiry at fan-out and claim; the 15-minute quiet-hours bypass in fan-out and claim"
  - "shared meeting test helpers in test_telegram_outbox (RETRO, new_meeting, meeting_notice, set_zone, occ_link, LATE_NIGHT, LATE_START)"
affects: [07-15, 07-17, 07-20]

actuals:
  tokens: 11173
  tasks: 3
  commits: 4
plan_head_before: 6fa780fe56300dd1e906ef0bd508c39d622ffac4
plan_head_after: 583c28fa77ad144e5a017a18c505d8547c89711e

tech-stack:
  added: []
  patterns:
    - "A meeting DM's facts come from the live meeting through meeting_service.visible_clause (as the bell resolves it); a hidden meeting keeps the payload title snapshot and loses the call link"
    - "claim_next_dm computes the interval hold and the quiet hold apart; quiet_bypass rows wait for the interval only"

key-files:
  created: []
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/telegram.py
    - api/src/services/telegram_outbox_service.py
    - api/src/integrations/telegram_format.py
    - api/src/tests/test_telegram_fanout.py
    - api/src/tests/test_telegram_outbox.py
    - api/src/tests/test_telegram_format.py
    - api/src/tests/test_telegram_isolation.py
    - api/src/tests/test_telegram_secrets.py
    - api/src/tests/test_migrations.py

key-decisions:
  - "The meeting reasons are spelled out in telegram_outbox_service.MEETING_REASONS (not imported), and a test locks them equal to notification_service.MEETING_REASONS"
  - "The Join link goes only on created, changed and reminder DMs whose meeting the recipient can still see, never on a cancel, a removal (scope removed) or an RSVP alert"
  - "A meeting the recipient no longer sees keeps the payload's title snapshot (the bell shows the same); a meeting that is gone gives 'A meeting' with no Open link"
  - "expires_at <= now counts as expired, at fan-out and at claim: a DM that would arrive exactly at the start is not sent"
  - "Inside the quiet window, only the user's due quiet_bypass rows are claimed (one digest of those); the interval hold re-holds bypass rows to the interval end and the others to the quiet end"

patterns-established:
  - "Meeting DM line: <b>word</b> · title · [in 15 minutes] · when · [Join] · [Open], with an optional detail on a second line (the RSVP 'Olya: reason', or 'You're no longer invited')"

requirements-completed: [CAL-05]

coverage:
  - id: D1
    description: "A linked teammate gets each of the five meeting notices as a Telegram DM, with the time in their own zone plus the organizer's hint, a Join link and the occurrence link"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_fanout.py#test_tracer_meeting_reminder_becomes_a_dm_in_the_recipient_zone"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_fanout.py#test_all_five_meeting_reasons_fan_out_and_only_to_people_who_may_get_dms"
        status: pass
    human_judgment: false
  - id: D2
    description: "Meeting DMs are safe to render: escaped text, Join only for https://, sane lines with every field missing"
    requirement: CAL-05
    verification:
      - kind: unit
        ref: "api/src/tests/test_telegram_format.py#test_only_an_https_call_link_becomes_join"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_telegram_format.py#test_fuzzed_digests_stay_within_the_budget_with_balanced_tags"
        status: pass
    human_judgment: false
  - id: D3
    description: "The 15-minute reminder crosses quiet hours for users with the bypass on, the rest waits for 09:00, and no meeting DM is sent at or after the start"
    requirement: CAL-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_telegram_outbox.py#test_the_15_minute_reminder_crosses_quiet_hours_and_the_rest_waits_for_morning"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_outbox.py#test_with_the_bypass_off_the_reminder_waits_for_morning_then_expires"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_telegram_outbox.py#test_a_pending_meeting_row_expires_at_its_start_and_other_rows_stay"
        status: pass
    human_judgment: false
  - id: D4
    description: "outbound_telegram.expires_at / quiet_bypass by plain add_column, dropped on downgrade; alembic check clean"
    verification:
      - kind: integration
        ref: "api/src/tests/test_migrations.py#test_calendar_migration_adds_and_drops_the_outbound_telegram_columns"
        status: pass
    human_judgment: false

duration: 50min
completed: 2026-11-10
status: complete
---

# Phase 7 Plan 13: Meeting DMs over Telegram Summary

**All five meeting notices now reach linked teammates as Telegram DMs, built from the bell by the existing fan-out. Each DM gives the time in the reader's zone with the organizer's time beside it, and has an https-only Join link and an Open link. Each row expires at the occurrence's start, and the 15-minute reminder can come through quiet hours for users who turned that on.**

## Performance

- **Duration:** about 50 min
- **Started:** 2026-11-10T01:48:20Z
- **Completed:** 2026-11-10
- **Tasks:** 3
- **Files modified:** 10

## Accomplishments

- `TELEGRAM_REASONS` gains `meeting_created`, `meeting_changed`, `meeting_cancelled`, `meeting_reminder` and `meeting_rsvp`. `dm_input` sends them to `_meeting_dm_input`, which:
  - words the time with `describe_for` in the recipient's effective zone;
  - takes the title and `call_url` from the live meeting through `meeting_service.visible_clause`;
  - adds the occurrence link;
  - for `meeting_rsvp`, adds "<name>: <reason>" (the name comes from `subject_user_id`);
  - for scope `removed`, adds "You're no longer invited".
- `telegram_format`:
  - `DmInput` gains `meeting_title`, `when`, `call_url`, `detail` and `lead`, and there are five new `REASON_WORDS` entries.
  - The `dm_line` meeting branch escapes every text. Join appears only for `^https://\S+$` (through `attr`), and Open only for a path that passes `_PATH_RE`. The detail goes on a second line, cut by `cut_words`.
  - The module still imports only `__future__`, `html`, `re` and `dataclasses`.
- 0020 `_telegram_columns_up/_down` adds `outbound_telegram.expires_at` (`DateTime(timezone=True)`, NULL) and `quiet_bypass` (`BOOLEAN NOT NULL DEFAULT false`) by plain `add_column`. Upgrade runs it before `_notifications_up()`, and downgrade runs its drop after `_notifications_down()`. The only `batch_alter_table` is still the notifications rebuild.
- Fan-out:
  - A meeting row carries `expires_at` = the payload `start`. A notice whose start is at or before now gets no row.
  - A `15m` `meeting_reminder` for a user with `meeting_15m_quiet_bypass` on is queued with `quiet_bypass=True` and `not_before = dm_interval_due` (no quiet end).
- Claim:
  - `dm_interval_due` and the quiet end are computed apart. An interval hold re-holds bypass rows to the interval's end and every other row to the quiet end.
  - Inside the quiet window, only the user's due bypass rows are claimed, and the others are re-held to the window's end.
  - `_expire_dms` also fails every pending row whose `expires_at <= now` as `expired`, with the body nulled.
- Nothing changed in the digest, the 1-per-minute interval, `TELEGRAM_DM_MAX_AGE`, the poll or the send path. There is no new Telegram call path and no new import of `telegram_client`.

## Task Commits

1. **Task 1 (tracer): a linked teammate gets the 15-minute retro reminder as a DM in their zone** - `09ce4c73` (feat)
2. **Task 2 (TDD): every meeting DM is safe to render** - `6a9da7dd` (test; the tracer had already built the behaviour, see TDD Gate Compliance)
3. **Task 3 (TDD): quiet-hours bypass and start-time expiry** - `cae6e267` (test, RED), `583c28fa` (feat, GREEN)

## Files Created/Modified

- `api/alembic/versions/0020_calendar.py`: the `_telegram_columns_up/_down` section and its docstring bullet.
- `api/src/models/telegram.py`: the `OutboundTelegram.expires_at` and `quiet_bypass` columns.
- `api/src/services/telegram_outbox_service.py`: `MEETING_REASONS`, `_JOIN_REASONS`, `meeting_start`, `_meeting_dm_input`, `dm_input(now=)`, `dm_interval_due`, `quiet_bypass`, and the bypass and expiry logic in `_fan_out_one`, `claim_next_dm` and `_expire_dms`.
- `api/src/integrations/telegram_format.py`: the `DmInput` meeting fields, the `REASON_WORDS` entries, `MEETING_REASONS` and `_meeting_line`.
- `api/src/tests/test_telegram_outbox.py`:
  - the shared meeting helpers;
  - five new bypass and expiry cases: the bypass row claimed alone at 23:30, the interval still holding a bypass row, bypass off then expired, only `15m` bypassing, and a pending meeting row expiring at its start while a ticket row stays.
- `api/src/tests/test_telegram_fanout.py`:
  - the tracer;
  - the five-reason eligibility and max-age cases;
  - the moved occurrence, the removed scope (hidden meeting: snapshot title, no Join), the RSVP alert and a gone meeting;
  - the past-start case and the ticket row with no expiry and no bypass;
  - the reason-set lock.
- `api/src/tests/test_telegram_format.py`:
  - hostile title and call link, the https-only Join (parametrised over `javascript:`, `http:`, `HTTPS:`, `data:`, a space, a leading space and an empty value), the off-site Open, and the five reasons with every field missing;
  - the 15m lead and the RSVP detail cut;
  - the fuzz now also draws the meeting fields.
- `api/src/tests/test_telegram_isolation.py`: the scenario carries a meeting reminder. `EXPECTED_BELL` gains it, and it must be the same in all 8 modes.
- `api/src/tests/test_telegram_secrets.py`: the meeting fan-out, claim and send flow (a night bypass send, an expiry, a 500 and a read timeout) logs no token and no chat id. It runs both pinned and unpinned.
- `api/src/tests/test_migrations.py`: `test_calendar_migration_adds_and_drops_the_outbound_telegram_columns`.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- The Join link appears only where joining makes sense and the recipient can still see the meeting.
- A hidden meeting keeps the bell's title snapshot.
- `expires_at <= now` counts as expired.
- Bypass rows are claimed alone during quiet hours.

## Deviations from Plan

### Auto-adjusted

**1. [Rule 2 - Correctness] The call link is visibility-filtered, as in the bell**
- **Found during:** Task 1
- **Issue:** The plan's `_meeting_dm_input` loads the meeting and its `call_url`. But the 07-10 hand-off says the live `call_url` is visibility-filtered, and a removed attendee should not get it.
- **Fix:** The meeting is checked through `meeting_service.visible_clause(recipient)`. A hidden meeting gives no Join link and uses the payload title. Join also appears only for created, changed and reminder notices whose scope is not `removed`.
- **Files modified:** `api/src/services/telegram_outbox_service.py`
- **Verification:** `test_someone_taken_off_a_meeting_reads_no_longer_invited_and_gets_no_join`, plus mutation M4.
- **Commit:** `09ce4c73`

**2. [Rule 3 - Blocking] The meeting test helpers live in `test_telegram_outbox.py`**
- **Found during:** Task 3
- **Issue:** `test_telegram_fanout` imports from `test_telegram_outbox`, so the outbox, isolation and secrets tests could not import helpers from the fan-out file without a cycle.
- **Fix:** `RETRO`, `RETRO_START`, `new_meeting`, `set_zone`, `occ_link` and `meeting_notice` moved into `test_telegram_outbox.py`, and the fan-out file imports them.
- **Commit:** `cae6e267`

**3. [Acceptance grep] The meeting reasons are spelled out in the service**
- **Issue:** The plan's acceptance grep counts the reason names in `telegram_outbox_service.py`. The 07-10 hand-off suggested importing them instead.
- **Fix:** A literal frozenset, one name per line, locked equal to `notification_service.MEETING_REASONS` by `test_the_dm_set_holds_exactly_the_five_meeting_reasons`. The grep prints 7.

---

**Total deviations:** 3 (1 correctness, 1 blocking test-structure, 1 acceptance-shape). **Impact:** no scope creep. There is no new endpoint and no new log line.

## TDD Gate Compliance

- **Task 2:** every behaviour case passed on its first run, because the Task 1 tracer had already built the formatter and the service branch. RED was not faked. Instead, five temporary mutations were made, each by copying the file to the scratchpad, changing it and copying it back:
  - **M1:** Join for any `call_url`. 6 format tests failed.
  - **M2:** the title not escaped. 8 tests failed across format and fan-out.
  - **M3:** the detail not cut. 1 failed.
  - **M4:** the visibility check ignored. 1 fan-out test failed.
  - **M5:** no removed detail. 1 fan-out test failed.

  Afterwards the production files matched the committed versions.
- **Task 3:** real RED in `cae6e267`. 10 failures for the intended reasons: `AttributeError` on `expires_at` / `quiet_bypass`, rows queued for passed starts, the missing migration columns, and the secrets flow sending only after the quiet end. GREEN came in `583c28fa`, and no refactor commit was needed.

## Issues Encountered

- `alembic downgrade 0019` prints the existing `SAWarning: Skipped unsupported reflection of expression-based index uq_users_*` lines, which come from the `users` drop_column sections. They were already there before this plan, and the exit code is 0.

## Verification

- Targeted: `test_telegram_outbox`, `test_telegram_fanout`, `test_telegram_isolation`, `test_telegram_secrets`, `test_migrations` and `test_layering` all pass (727).
- Migration round trip on a fresh file DB: `upgrade head`, `alembic check` ("No new upgrade operations detected."), `downgrade 0019`, then `upgrade head`. All succeed.
- ruff check and ruff format --check are clean (312 files).
- Full api suite: 5220 passed, 3 deselected (the load test), in 8 min 13 s.
- No UI files were touched, so the UI suite was not run.

## Known Stubs

None. "A meeting" is the formatter's intended fallback when there is no title, not a placeholder for missing wiring.

## Threat Flags

None. There is no new endpoint, auth path or log line. T-07-41..44 are mitigated and tested: the format injection cases and the fuzz, the bypass limited to a `15m` reminder plus the user's own switch with the interval kept, `expires_at` checked at fan-out and at claim, and the secrets test with no token and no chat id.

## Hand-offs for Later Plans

- **07-17 (UI):** the meeting settings copy for `meeting_15m_quiet_bypass` can say "the 15-minute reminder comes through Telegram quiet hours". Only that reminder bypasses them, and the 1-per-minute interval still applies.
- **07-20 (docs):** the CLAUDE.md Telegram bullet should say:
  - DMs also come for the five meeting reasons;
  - the time is worded in the reader's zone with the organizer's time beside it;
  - the Join link appears only for https links and only where the recipient sees the meeting;
  - `outbound_telegram.expires_at` (the occurrence start; such rows are never queued after it and fail `expired` at claim);
  - `quiet_bypass` (the 15m reminder with the user's switch; the interval still applies).

  The migrations bullet should list the two `outbound_telegram` columns.
- **07-15 (MCP):** nothing needed. MCP never reads `outbound_telegram`.
- **Test helpers:** `RETRO`, `RETRO_START`, `LATE_START`, `LATE_NIGHT`, `new_meeting`, `meeting_notice`, `set_zone` and `occ_link` live in `api/src/tests/test_telegram_outbox.py`.

## User Setup Required

None.

## Next Phase Readiness

CAL-05's Telegram side is complete. Nothing blocks the later plans.

---
*Phase: 07-meeting-calendar-and-time-zones*
*Completed: 2026-11-10*

## Self-Check: PASSED

- All 10 modified files exist; commits 09ce4c73, 6a9da7dd, cae6e267 and 583c28fa are ancestors of HEAD.
