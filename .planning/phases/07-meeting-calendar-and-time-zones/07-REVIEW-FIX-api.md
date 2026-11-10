---
phase: 07-meeting-calendar-and-time-zones
fixer: A (api)
fixed_at: 2026-11-10
review_paths:
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-api-core.md
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-api-meetings.md
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-api-notify.md
disposition: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R1-DISPOSITION.md
iteration: 1
findings_in_scope: 30
fixed: 30
accepted: 2
skipped: 0
status: all_fixed
---

# Phase 7: Code Review R1 Fix Report (api, Fixer A)

**Source:** the three api review reports, with `07-REVIEW-R1-DISPOSITION.md` as the binding list.
**Branch:** `lane-7/calendar`, base `b594780d`. The work ran in the main checkout: the orchestrator asked for no worktree.

**Summary:**

- In scope: 30 items. That is every Critical, Warning and Info item marked FIX, plus the disposition's extra item, `invalid_occurrence_move` `extra.reason`.
- 30 were fixed and 2 were accepted as the disposition said (api-notify IN-04 and api-meetings IN-07). None were skipped.
- Every fix has a regression test. I checked that each test fails against the code as it was before the fix: the fix's files were swapped back to their HEAD versions through the scratchpad, the test was run, then the files were restored. Git was never used for this.
- Four logic fixes need a human to confirm the product rule, not just the code. They are marked **(confirm)** below: api-notify WR-02, api-notify IN-01, api-meetings WR-02 and api-meetings IN-02.

## Fixed: api-notify

| ID | Commit | What changed | Regression test |
|---|---|---|---|
| CR-01 | `b82bb4a8` | `_plan_burst` returns nothing for a burst of a cancelled series that holds no `cancel` row. A restore on a cancelled series announces nothing; the cursor still moves. | `test_meeting_notify.py::test_a_restore_on_a_cancelled_series_announces_nothing` (restores of both a skip and a move) |
| WR-01 | `0944824c` | `_next_occurrence` and the removal's lost dates skip any occurrence that has started. Series cancel, create, retime and removal notices name the first occurrence not yet started, so their Telegram DM is queued. | `test_meeting_notify.py::test_series_notices_during_a_call_name_the_next_occurrence_not_the_one_on` |
| WR-02 **(confirm)** | `80803be7` | `claim_next_dm` runs `_stale_meeting_dms` first: one batched re-read of the meetings behind the due meeting DMs. A row fails `last_error` `meeting_changed`, body nulled, in these cases. **`meeting_created`, `meeting_changed` and `meeting_reminder`:** the series is cancelled, the occurrence is skipped or gone, its start differs from the payload's `start` (moved or retimed), the reader is no longer an attendee, or, for a reminder, the reader answered `cant`. **`meeting_rsvp`:** the series is cancelled or the occurrence is skipped. **`meeting_cancelled`:** never re-checked (it has no Join, and a restore makes its own `meeting_changed`). | `test_telegram_fanout.py::test_a_queued_meeting_dm_that_no_longer_holds_fails_at_claim` (10 cases); control case `test_a_queued_meeting_dm_that_still_holds_is_sent` |
| WR-03 | `152cc0b7` | Each burst, and each meeting's reminder writes, run in their own `begin_nested()` savepoint. Reminder expansion is wrapped too. A failure is logged as `meeting_notify: meeting <id> skipped (<step>): <Class>` (WARNING, no traceback, no payload text) and skipped, with its cursor kept; the rest of the minute commits. The meeting is re-read with `db.get` inside the savepoint, and plain values are taken before any savepoint. | `test_meeting_notify.py::test_one_failing_meeting_is_skipped_and_never_stops_the_others` (a vanished zone plus a hand-repaired change row). `test_a_crash_after_the_ledger…` now expects the run `done` with the burst rolled back. |
| WR-04 | `3992158a` | `error_log /dev/stderr crit;` in the `^~ /api/v1/calendar/` and `/mcp` locations of `ui/nginx.conf`. `nginx -t` passes in the local `nginx:alpine` image (offline, `--pull=never`). | `test_calendar_feed.py::test_nginx_proxy_errors_never_print_a_token_path` |
| WR-05 | `9faf2926` | `move` and `skip` change rows record `was` (the exception before). `_occurrence_notice` takes `before_skipped` from the first row's `was` for any row kind. `meeting_changed` payloads gain `change`: `moved`, `back_on` (`old_start` null) or `retimed`. The DM words `back_on` as "Meeting is back on". An older notice with `old_start: null` on an occurrence is read as `back_on` too. | `test_meeting_notify.py::test_a_move_of_a_skipped_occurrence_is_back_on_not_moved_from_the_cancelled_slot`; the restore assertion in `test_a_skip_cancels…`; `test_telegram_fanout.py::test_a_meeting_back_on_after_a_skip_is_never_worded_moved` (4 cases) |
| WR-06 | `9f5bd4a0` | `NotificationMeeting` gains `duration_min`, `cancelled` and `occurrence: {status, start, end} \| null`. It is computed from one batched `exception_rules` query over the visible meetings, so there is no N+1; the existing query-count test still passes. `status` uses the shared cancelled rule (api-meetings WR-02). | `test_notification_meeting.py::test_the_bell_meeting_says_what_became_of_the_call` |
| IN-01 **(confirm)** | `da227cf8` | The 24 h reminder's variant is plain `24h`. Any earlier `24h…` ledger row for the same person and occurrence suppresses it, including the old `24h@<start>Z` variant, so the change is deploy-safe. The 15 min variant stays `15m@<start>Z`. The reminder scan does one more batched read (the bound in the test is now 8). | `test_meeting_reminders.py::test_a_move_inside_the_last_day_brings_no_second_24_hour_reminder`; `test_a_moved_occurrence_is_reminded_at_its_new_start…` updated |
| IN-02 | `fe4d8b64` | The `prune` job deletes a ledger row only when it is 30 days old **and** its `occurrence_date` is more than 30 days in the past. | `test_meeting_notify.py::test_prune_drops_old_minute_runs_and_old_ledger_rows_only` (adds an "ahead" row that is kept) |
| IN-03 | `f5f44af3` | `Cache-Control: private, no-store` on the feed's empty 404. The 429 handler adds the header when the path starts with `/api/v1/calendar/`; the path is compared, never logged. | `test_calendar_feed.py` `_assert_bare_404` now requires the header; `test_one_token_is_limited_to_30_fetches_an_hour` checks it on the 429 |

## Fixed: api-core

| ID | Commit | What changed | Regression test |
|---|---|---|---|
| WR-01 | `5c2ee194` | The `plain_text` patterns are possessive or delimiter-bounded. A link's text and URL hold no bracket, and the URL holds no parenthesis or `<`. An emphasis span never crosses its own delimiter. Strong is split into star and underscore. Every adversarial input in the review now takes under 1 ms; it took up to 330 ms before. `render_feed` makes the agenda text once per meeting. | `test_ics.py::test_plain_text_is_linear_on_unclosed_markup` (10 inputs, under 50 ms each); `test_the_feed_turns_each_agenda_into_text_once_per_meeting`; all 42 existing semantic tests unchanged |
| WR-02 | `d428c8d9` | `MAX_DATE = 2100-01-01`; the list-window message says "between 2000 and 2100". `recurrence.expand` refuses a window past `_FLOOR` or `_CEILING` with 422 `invalid_range`. `next_occurrences` clamps to `_CEILING` and stops there. | `test_recurrence.py` (2 tests); `test_meetings.py::test_a_meeting_up_to_2100_reads_and_a_later_one_is_refused` |
| IN-01 | `36c242fb` | `_CONTROL_RE` also drops `\x80-\x9f` (NEL included), U+2028 and U+2029. | `test_ics.py::test_escape_text_drops_every_line_breaking_control` (7 characters) |
| IN-02 | `5ae39cea` | `ENV PYTHONTZPATH=""` in `api/Dockerfile`. `conftest.py` runs `zoneinfo.reset_tzpath(to=())` and `clear_cache()` after its imports; no app module keeps a `ZoneInfo` from import time. The comment in `meta.py` is corrected. | `test_timezones.py::test_zone_rules_come_only_from_the_tzdata_wheel` |
| IN-03 | `82d549ab` | A new pure module, `core/zone_names.py`, holds `ACCEPTED`; `timezones` re-exports it, so there is no import cycle with `config`. The `TEAM_TZ` validator requires membership in it. | `test_cycle_calendar.py::test_team_tz_must_be_a_zone_the_picker_accepts` (6 names refused; `UTC` and `Asia/Vladivostok` accepted) |
| IN-04 | `494e8468` | `meeting_service.OCCURRENCES_MAX = 2000`. `cap_occurrences` sorts, keeps the earliest and logs `meetings: <list\|feed> held N occurrences, cut to 2000` (counts only). It is used in `list_occurrences` and `render_feed`. | `test_meetings.py::test_one_list_holds_at_most_the_occurrence_cap` (list and feed) |
| IN-05 | `738bca24` | Before the 0020 downgrade deletes the meeting notices, it deletes their `pending` and `sending` `dm` rows. Sent rows and every other DM stay. | `test_migrations.py::test_calendar_migration_downgrade_drops_the_waiting_meeting_dms` |

## Fixed: api-meetings

| ID | Commit | What changed | Regression test |
|---|---|---|---|
| WR-01 | `c1039f8a` | In `PUT …/rsvp`, a missing `reason` key keeps the stored reason (`model_fields_set`, `meeting_service.KEEP_REASON`); an explicit `null` or `""` clears it. `OccurrenceView`, `MeetingOccurrence` and `MeetingOccurrenceDetail` gain `my_reason` (the caller's own). | `test_meeting_rsvp.py::test_a_reason_left_out_is_kept_and_null_or_blank_clears_it` |
| WR-02 **(confirm)** | `7da7c0df` | The shared rule is `meeting_service.cancelled_by_series(cancelled_at, occ)`, which is `occ.start >= cancelled_at`, together with `occurrence_status`. It drives the read model, the feed and the bell. A call held before the cancel, or under way at it, keeps its own status. | `test_meetings.py::test_a_cancel_keeps_the_occurrences_held_before_it` (list, occurrence read and MCP) |
| WR-03 | `e8e27076` | `clear_exception` answers 409 `occurrence_past` when the original start is not in the future. | `test_meeting_edits.py::test_a_move_whose_original_start_has_passed_cannot_be_restored` |
| WR-04 + WR-07 + IN-01 | `026c405c` | `MeetingCreate`, `MeetingPatch` and `ExceptionPut` are loose `_LeadBody` models. Their fields are `Any` with `WithJsonSchema`, extra keys are allowed, and a non-object body is wrapped; the OpenAPI schema stays a closed object of the same types (the `TeamSettingsPatch` pattern). The service runs `_only_keys` right after `require_lead`, so an unknown key is `invalid_input`, and it checks each type strictly: `revision` must be an `int` (otherwise `invalid_input` with `field: "revision"`); durations refuse bools and floats (`invalid_meeting_duration`); `attendee_ids` must be a list of ints from 1 to 2^63-1 (otherwise `invalid_attendees`); a non-text agenda is `invalid_input` with `field: "agenda_md"`. The schema's length caps are gone, so each field's own code answers; `RsvpPut` loses its caps too. | `test_authz_matrix.py::test_a_member_is_forbidden_whatever_the_meeting_body` (12 junk bodies: member 403, lead 404/422); `test_meetings.py::test_a_lead_body_is_checked_strictly_with_each_fields_code` (21 cases) and `test_a_create_body_that_is_not_an_object_is_invalid_input`; `test_meeting_edits.py::test_a_revision_that_is_not_a_whole_number_is_invalid_input` and `test_an_exception_body_is_checked_strictly`; `test_meeting_rsvp.py::test_an_over_long_reason_is_invalid_rsvp_not_invalid_input` |
| WR-05 | `9cf6fbde` | The `upcoming_meetings` parameters are `DaysInput` and `LimitInput`: `Any` plus an integer JSON schema with min and max (the `TicketRefInput` pattern). | `test_mcp_meetings.py::test_the_counts_are_strict_through_the_real_argument_model` (8 cases through `mcp.call_tool`), `…_published_as_integers_in_range`, `…_work_through_the_real_argument_model` |
| WR-06 | `cf369293` | `create_notes` calls `_not_cancelled`: 409 `meeting_cancelled`. | `test_meeting_notes.py::test_a_cancelled_series_takes_no_notes` (replaces `…still_takes_notes`) |
| IN-02 **(confirm)** | `04960939` | `_orphaned` counts only rows whose occurrence, read under the old rule with its exceptions, has not ended. The PATCH docstring no longer lists "zone"; the `Orphaned` docstring is updated. | `test_meeting_edits.py::test_orphaned_counts_only_occurrences_not_over_yet` |
| IN-03 | `f6d7f18e` | `notes_path_for` tries `-<id>`, then `-<id>-2`, and so on, while the path is taken. | `test_meeting_notes.py::test_a_taken_suffixed_path_tries_the_next_suffix` (pure) and `test_a_1_1_whose_suffix_is_another_persons_path_gets_its_own_page` (REST; a 500 before) |
| IN-04 | `86624a6d` | `_meeting_zone` re-raises `invalid_timezone` with `field: "tz"`. | `test_meeting_edits.py::test_an_edit_with_a_bad_zone_names_the_tz_field`; the two create cases in `test_meetings.py` updated |
| IN-05 | `435fbd5d` | MCP-SETUP says a lead sees every meeting (other people's 1:1s with `my_rsvp: null`). CLAUDE.md names the prefs API keys. The CHANGELOG says "next 7 days" and gains an R1 bullet. CLAUDE.md and ARCHITECTURE also describe every contract change in this report. | Docs tests pass: `test_doc_outline.py`, `test_mcp_setup_doc.py`, `test_docs_bundle.py` |
| IN-06 | `11e809de` | `_title` refuses the categories `Cc`, `Cs`, `Zl` and `Zp` (newlines and tabs included) with `invalid_meeting_title`. Format characters stay, such as an emoji's ZWJ. | 5 new cases in `test_a_lead_body_is_checked_strictly_with_each_fields_code`; `test_a_title_keeps_emoji_and_inner_spaces` |
| extra (`invalid_occurrence_move` reason) | `f185740a` | `extra.reason` is `malformed`, `past` or `collision`. | `test_meeting_edits.py::test_a_refused_move_says_why` (7 cases) |

The api-notify probes in the scratchpad are now real tests. Three of them are the CR-01, WR-01 and WR-05 tests above. The fourth, the selected-to-team switch, verified correct behaviour, so it is kept as `test_meeting_notify.py::test_a_switch_from_selected_to_team_announces_only_the_newcomers` (`b08ad258`).

## Accepted (not changed)

- **api-notify IN-04** (the stale-minute guard in `_run_meeting_notify`): kept as it is, because it mirrors the guard in `daily_reminder`.
- **api-meetings IN-07** (notes visibility is fixed when the notes are created; the CLI doc-note check matches the exact text): accepted per the disposition. No docs change was made.

## Contract changes

All of these are additive or tighten validation; none changes a route. The OpenAPI export and the client were regenerated and committed in `89e629fb`.

- **New fields:**
  - `MeetingOccurrence.my_reason` and `MeetingOccurrenceDetail.my_reason`.
  - `NotificationMeeting.duration_min`, `.cancelled` and `.occurrence`, with the new schema `NotificationOccurrence {status, start, end}`.
- **Payloads:**
  - `meeting_changed` notice payloads carry `change`: `moved`, `back_on` or `retimed`.
  - The `move` and `skip` rows in `meeting_changes` carry `was`.
- **Error extras:**
  - `invalid_occurrence_move` carries `reason`: `malformed`, `past` or `collision`.
  - A meeting's `invalid_timezone` carries `field: "tz"` (it was `timezone`).
- **New 422s:**
  - `invalid_input` with `field: "revision"` for a non-integer revision.
  - `invalid_input` with `field: "agenda_md"` for a non-text agenda.
  - `invalid_input` for an unknown key or a non-object body on create, edit or exception. These keys now come from the service, after the role check.
  - `invalid_meeting_title` for a title with a control character or a newline.
  - `invalid_attendees` for a non-list or non-int `attendee_ids`.
  - The field codes now answer where the schema's length caps used to give `invalid_input`.
- **New 409s:**
  - `occurrence_past` for a restore whose original start has passed.
  - `meeting_cancelled` for notes on a cancelled series.
- **Behaviour:**
  - Meeting dates end at 2100-01-01.
  - A list or feed holds at most 2,000 occurrences.
  - A cancelled series keeps its held occurrences `scheduled` or `moved`.
  - A reason left out of an answer keeps the stored one.
  - A member gets 403 on a lead's meeting write whatever the body.
- **Ops:**
  - A meeting DM can fail at claim with `last_error` `meeting_changed`; it counts in `failed_24h`, like `expired` does.
  - The 24 h ledger variant is now `24h`.
  - The ledger prune also waits for the occurrence date.
  - `TEAM_TZ` must be in `ACCEPTED`; a deploy with `Etc/UTC`, `GMT` or similar now refuses to start.
  - The api image sets `PYTHONTZPATH=""`.
  - nginx `error_log … crit` on the two token locations.

## Hand-offs for Fixer B (UI)

1. **ui-features WR-01:**
   - Rows and the My work card should use `my_reason`.
   - **Going** should send `reason: null` explicitly. Leaving the key out now **keeps** the stored reason.
   - A row's **Can't** should open the modal with `my_reason` filled in.
2. **ui-features WR-05:** `ui/src/entities/Notification/model/types.ts` is hand-typed: notifications are not a generated tag.
   - Add `meeting.duration_min`, `meeting.cancelled` and `meeting.occurrence: {status, start, end} | null`.
   - Hide Join when `cancelled` is true, or when `occurrence.status` is `skipped` or `cancelled`.
   - Use `occurrence.end` (or `duration_min`) for the Join window, and drop `BELL_JOIN_WINDOW_MS`.
   - For a moved occurrence, word the time from `occurrence.start`.
3. **The bell's `meeting_changed` wording:** use `payload.change`.
   - `back_on` (with `old_start` null) means "back on".
   - `moved` means moved from `old_start`.
   - `retimed` means a series time change.
   - Older notices have no `change`: read `old_start: null` on scope `occurrence` as back on, as the DM does.
4. **ui-features WR-04:** word `invalid_occurrence_move` by `extra.reason` (`malformed`, `past` or `collision`).
5. **The meeting form's error mapping:**
   - `invalid_timezone` now carries `field: "tz"` for meetings.
   - `invalid_input` can carry `field: "revision"` or `field: "agenda_md"`.
   - A title with a newline or a control character is `invalid_meeting_title`.
6. **Cancelled series:** do not assume that `cancelled_at` means every occurrence is cancelled. Show each row's own `status`: held and in-progress occurrences stay `scheduled` or `moved`.
7. **New copy:**
   - 409 `occurrence_past` on **Restore**: the original time has passed.
   - 409 `meeting_cancelled` on **Create notes**: hide or disable the action on a cancelled series.
8. **ui-core WR-01:** the server now accepts dates up to 2100-01-01, and a list window from 2100-01-02 is 422 `invalid_range`. The UI's `?week` bound of 2000..2099 is consistent with that.
9. **Generated client:** `trackerApi.ts` gained only the two `my_reason` fields, and `npm --prefix ui run build` passes on it (see Verification).

## Verification

Everything ran in the main checkout (`/Users/soadap/worktrees/ulbi-tracker-lane-7`, no worktree), so all results can be reproduced from that tree.

- **Ruff 0.17.2:** `check .` passes with "All checks passed"; `format --check .` reports 318 files already formatted.
- **Alembic on a fresh scratchpad DB:** `upgrade head`, then `check` ("No new upgrade operations detected"), then `heads` (`0020 (head)`), then `downgrade 0019`, then `upgrade head` (`0020`), then `check` again: all clean. The SAWarnings about expression-index reflection were there before these fixes.
- **Full api suite** (`.venv/bin/python -m pytest -q`): **5418 passed**, 3 deselected (the load tests), 8 pre-existing warnings, in 8 min 02 s.
- **Load test** (`pytest -m load -q src/tests/load`): **3 passed** in 28.6 s.
- **UI build** (`npm --prefix ui run build`, report only): **passes** (`tsc -b` and `vite build`; only the existing chunk-size warning). The regenerated client breaks no UI type-check; the new fields are not used yet (Fixer B).

---

_Fixed: 2026-11-10_
_Fixer: Claude (gsd-code-fixer, Fixer A)_
_Iteration: 1_
