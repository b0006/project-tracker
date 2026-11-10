---
phase: 07-meeting-calendar-and-time-zones
fixer: R2 (api, then ui)
fixed_at: 2026-11-10
review_paths:
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R2-api.md
  - .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R2-ui.md
disposition: .planning/phases/07-meeting-calendar-and-time-zones/07-REVIEW-R2-DISPOSITION.md
iteration: 2
findings_in_scope: 24
fixed: 21
accepted: 3
skipped: 0
status: all_fixed
---

# Phase 7: Code Review R2 Fix Report

**Sources:** the two R2 review reports, with `07-REVIEW-R2-DISPOSITION.md` as the binding list.
**Branch:** `lane-7/calendar`, base `e5f22a5e`. Everything ran in the main checkout (`/Users/soadap/worktrees/ulbi-tracker-lane-7`), with no worktree, as the orchestrator asked.

## Summary

- **In scope:** 24 items.
  - api: 3 Warnings and 7 Infos, plus the new `series_cancelled` field.
  - ui: 6 Warnings and 7 Infos.
- **Results:** 21 items fixed, 3 accepted as the disposition says (api IN-01, IN-05 and IN-07), none skipped. IN-05 is documented as a known gap.
- **The test check:**
  - Every behavioural fix has a regression test.
  - Each test was shown to fail against the code before its fix. The fix's source files were swapped back to their `HEAD` versions through the scratchpad (`scratchpad/fixr2/prove.sh`), the test was run, then the files were copied back. No git write command was used for this.
  - Two items have no test of their own: api IN-04 (docs only) and ui IN-07 (a removal, covered by the existing suites, `tsc` and lint).
- **Logic fixes a human should confirm (confirm):** api WR-02 (which queued DMs survive the claim re-check), api WR-03 (when a run counts as failed) and ui WR-04 (Skip next to Restore on a moved occurrence).

## api (07-REVIEW-R2-api.md)

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 | fixed | `7e3c0fc3` | `_HEADING_RE` captures the whole heading line greedily (`([^\n]*)$`). `_heading` strips the closing `#`s in Python with an end-anchored, possessive `[ \t]#++$`. A 10,000-character heading with a run of spaces went from 0.48 s to 0.4 ms. | `test_ics.py::test_plain_text_is_linear_on_unclosed_markup` gains 12 inputs, each under 0.05 s at 10,000 characters: headings with spaces, tabs or closing hashes, many headings, list items, numbered items, back-to-back emphasis and underscore openers, `***a `, a run of stars, and emphasis followed by spaces. 6 heading cases in `test_plain_text` check that the meaning is unchanged (they also pass on the old code). |
| WR-02 **(confirm)** | fixed | `8eced2d4` | In `_meeting_dm_stale`, a series notice (`meeting_created`, or `meeting_changed` with scope `series`) is stale only when the series is cancelled or the reader is no longer invited. Occurrence notices, reminders and RSVP alerts keep the occurrence check. CLAUDE.md and ARCHITECTURE flow 28 say so. | `test_telegram_fanout.py::test_a_queued_series_dm_is_rechecked_against_the_series_not_its_next_call`, 8 cases. The four probe cases (created or changed, anchor skipped or moved) are now sent. Cancel and taken-off still fail the row `meeting_changed`. |
| WR-03 **(confirm)** | fixed | `7273347a` | `run` counts its units: each ready burst, each meeting's reminder group, and each failed expansion (a clean expansion with nothing due is not a unit). When every unit fails, `run` raises `MeetingNotifyError("meeting_notify: all N meeting unit(s) failed, first <Class>") from <first>`, so the `scheduled_runs` attempt is `failed` (at most 3 attempts a minute, as before) and the scheduler logs the traceback. Otherwise the first line logged in a run carries `exc_info`, and each (meeting, step) is logged at most once an hour (`STUCK_LOG_EVERY`, in process). `conftest._truncate` resets that state. The runbook (deploy/README "Meetings") shows how to read a meeting's waiting changes and move `meeting_notify_cursors.last_change_id`, and says never to edit `meeting_changes`. | `test_meeting_notify.py`: the crash test now expects `failed` with the safe error text; the one-failing test checks that only the first line has `exc_info`; the new `test_a_meeting_that_keeps_failing_is_logged_once_an_hour` checks no new line at +1, +2 and +59 minutes, then a new line at +60. |
| IN-01 | accepted | — | One 24 h reminder per occurrence (the product rule). | — |
| IN-02 | fixed | `d63cd34c` | `_title` also refuses category `Cf`, which covers the bidi controls U+202A..U+202E and U+2066..U+2069, U+200B/E/F, U+FEFF, the tag characters and U+00AD. ZWJ and ZWNJ are kept; variation selectors are `Mn` and stay too. The message reads "…with no control or invisible formatting characters." | `test_meetings.py::test_a_lead_body_is_checked_strictly_with_each_fields_code`: 8 new cases. `test_a_title_keeps_emoji_and_inner_spaces` also keeps ❤️ (VS16) and a Devanagari ZWNJ. |
| IN-03 | fixed | `7cff4c5f` | `RETIMED_TEXT = "Meeting time changed"` for `change == "retimed"`. The bell already words `retimed` from `payload.change` as "{title} now starts at …", so it needed no change. | `test_telegram_fanout.py::test_a_meeting_back_on_after_a_skip_is_never_worded_moved`, 2 retimed cases. |
| IN-04 | fixed (docs) | `70748178` | CLAUDE.md, ARCHITECTURE and the `schemas/meeting.py` docstring now say that a member gets 403 for any well-formed JSON body, and that a missing or non-JSON body is the framework's 422 for everyone. | Docs tests |
| IN-05 | accepted, documented | `52d6eacd` | A new ARCHITECTURE known gap: "nginx logs no proxy error on `/mcp`". The same commit drops two gaps R1 had closed (the bell's fixed Join window and the rows without `my_reason`). | Docs tests |
| IN-06 | fixed | `ad9c08d3` | The new `recurrence.first_starting_after` walks forward window by window to the first occurrence that is not skipped and starts after `after`, however many are in progress. It looks at most 400 days ahead of now (or of the series' first start, when that is later), never past the series' end and never past `_CEILING`. `_next_occurrence` uses it, and `_IN_PROGRESS_SLACK` is gone. `cap_occurrences(found, where, *, now, end_of)` keeps every occurrence not over yet first, then the most recent past ones, in start order. `FeedData` gains `now`. | `test_meeting_notify.py::test_a_series_notice_names_the_next_call_however_many_are_in_progress` (5 stacked 8-hour moves); `test_recurrence.py` covers 0, 1, 4, 5 and 8 stacked moves, a series years ahead, an ended series, a skipped last date and the end of time; `test_meetings.py::test_past_the_cap_the_occurrences_nearest_to_now_are_kept` (list and feed). |
| IN-07 | accepted | — | Harmless legacy handling. | — |
| new: `series_cancelled` | done | `28cd903c` | `MeetingOccurrence` and `MeetingOccurrenceDetail` gain `series_cancelled: bool`. It is true on every row of a cancelled series, the held ones included. OpenAPI was exported and the client regenerated in the same commit, and the UI test fixtures gained the field. | `test_meetings.py::test_a_cancel_keeps_the_occurrences_held_before_it` (the list, both details, and false before the cancel) |

## ui (07-REVIEW-R2-ui.md)

| ID | Status | Commit | What changed | Test (fails without the fix) |
|---|---|---|---|---|
| WR-01 | fixed | `f2de8b6b` | `joinOpen(occurrence, start, now)`: Join shows only when the server names the occurrence and it is not off, not moved since the reminder, and before `occurrence.end`. The series-length fallback is gone. | `NotificationsPanel.test.tsx` "with no occurrence (a date the series no longer has), there is no Join, even before the start". The old "Join lasts the series length" test is removed. The 15-minute fixtures now carry an occurrence. |
| WR-02 | fixed | `23f0216e` | When `!canFormatZone(occ.tz)`, `checkMove` skips the client past check, so the server's `reason: past` decides, and a warning Alert says: "This browser doesn't know the time zone {tz}, so the preview may be off. The server checks the time." | `ManageOccurrence.test.tsx` "a zone this browser does not know: a warning, no client past check, and the server decides" (Mars/Olympus, a Yekaterinburg browser, 13:00 today is sent), and "a zone this browser knows shows no zone warning" |
| WR-03 | fixed | `f73c18fd` | `formatMeetingTime` takes `listedOn`, the day the row is listed under. When that is not the start's day, the start keeps its weekday, and an end on that day takes no ` +1 day`. `RowBox` passes the day to `MeetingRow`. Under Today the row reads `Sun 23:30–00:30`. | `MeetingsPage.test.tsx`: the Agenda and Week cross-midnight tests now check `timeLines()`; `formatMeetingTime.test.ts` "a row listed under another day than its start" (4 cases) |
| WR-04 **(confirm)** | fixed | `8e7d85c2` | Manage offers **Skip this occurrence** on any changeable occurrence that is not skipped, a moved one included. Restore comes before it when allowed. A moved occurrence whose original start has passed shows Move and Skip. UI-SPEC Manage row updated. | `ManageOccurrence.test.tsx`: "a skipped occurrence shows Restore instead of Skip; a moved one shows Restore and Skip", and "a moved occurrence whose original start has passed offers Move and Skip but no Restore" (it sends `{action: 'skip'}`) |
| WR-05 | fixed | `9966872b` | `answerView` returns `none` for an occurrence of a `series_cancelled` series that is not over. A past answer still shows the past wording, and a lead sees no "Not invited" there. This covers the rows, the My work card (through `MeetingAnswer`) and the Drawer. | `RsvpMeeting.test.tsx`: "%s sees no answer group on a cancelled series…" (member and lead), and "a past answer still reads on a cancelled series"; `OccurrenceDrawer.test.tsx` "a call under way when its series was cancelled keeps Join but offers no answer, and says so" |
| WR-06 | fixed | `f2de8b6b` | A `meeting_reminder` words the time from `meeting.occurrence.start`. If the occurrence is skipped or cancelled, it reads "**{title}** on {Thu 12 Nov} is off." with no Join. A 15-minute reminder moved since reads like the 24 h one, with the new time ("today at 21:30") and no Join. With `occurrence: null` the reminder keeps the payload's wording and has no Join. UI-SPEC Bell rows updated. | `NotificationsPanel.test.tsx` "meeting_reminder: the time as the occurrence stands now" (4 cases: 24 h moved, 15 min moved, skipped, cancelled) |
| IN-01 | fixed | `f73c18fd` | `groupByDay(…, showsToday)` moves a running call to today only when the list shows today. The Week passes `inWeek.includes(today)`, and the Agenda always passes true. | `MeetingsPage.test.tsx` "the previous week opened just after midnight keeps the running Sunday call on Sunday" |
| IN-02 | fixed | `5a8e75e2` | `confirmed` holds one value per switch, taken from each answer's own key. A per-switch request counter ignores an answer to an older request, along with its toast and its loading reset. | `SettingsPage.test.tsx` "two switches saved quickly: the first one's late answer never undoes the second" |
| IN-03 | fixed | `80be0c18` | `clipCodePoints` cuts at whole graphemes when `Intl.Segmenter` exists, and falls back to code points otherwise. | `codePoints.test.ts` "the cut keeps whole graphemes" (ZWJ family, flag, skin tone, a whole family inside the limit) |
| IN-04 | fixed | `23f0216e` | The `malformed` line now reads "Pick a date up to 1 Jan 2100 and a time like 20:00." | `ManageOccurrence.test.tsx` "a refused move with reason malformed…" |
| IN-05 | fixed | `d123244b` | "(ended)" is shown only when Ends is on or after the first date. An Ends before the first date reads "· until {date}", and the field's error explains the problem. | `EditMeeting.test.tsx` "an end before the first date" |
| IN-06 | fixed | `9966872b` | On a held or in-progress occurrence of a cancelled series, the Drawer adds one secondary line: "This meeting was cancelled on {Thu 12 Nov}; this call was already on." | `OccurrenceDrawer.test.tsx` (the WR-05 test) and "a live series has no cancelled line" |
| IN-07 | fixed (removal) | `f2de8b6b`, `5a8e75e2` | The bell passes the occurrence into `joinOpen`, so the `n.meeting ?` guard is gone. In the prefs, `if (loaded)` becomes `const over = loaded as MeetingPrefs`, with a comment. | None possible for a removal. `tsc`, lint and the existing suites cover it. |

## Contract changes

- **New field:** `MeetingOccurrence.series_cancelled` and `MeetingOccurrenceDetail.series_cancelled` (`bool`, required). OpenAPI and `trackerApi.ts` were regenerated in `28cd903c`.
- **Stricter validation:** `invalid_meeting_title` also refuses Unicode format characters other than ZWJ and ZWNJ. The detail text changed.
- **Behaviour:**
  - A queued series DM (`meeting_created`, or a series `meeting_changed`) fails at claim only for a cancelled series or a reader taken off.
  - A `meeting_notify` run in which every unit failed is `failed`, with `MeetingNotifyError: meeting_notify: all N meeting unit(s) failed, first <Class>`.
  - Series notices name the first occurrence not started, whatever is in progress.
  - Past the occurrence cap, the list and the feed keep the occurrences nearest to now.
- **Telegram copy:** a `retimed` `meeting_changed` reads "Meeting time changed".
- **Ops:** each failing meeting is logged at most once an hour, the first line of a run with its traceback. The runbook shows how to move a stuck cursor.

## New copy (added to 07-UI-SPEC.md in the same commits)

- **Bell:**
  - The 24 h reminder words its time from `meeting.occurrence.start`.
  - A 15-minute reminder moved since reads "{title} today at 21:30", with no Join.
  - A new row: "**{title}** on {Thu 12 Nov} is off." for a reminder whose occurrence is skipped or cancelled since.
  - Join shows only when `meeting.occurrence` is present.
- **Move modal:**
  - The warning "This browser doesn't know the time zone {tz}, so the preview may be off. The server checks the time."
  - `malformed`: "That date or time can't be used. Pick a date up to 1 Jan 2100 and a time like 20:00."
- **Drawer:**
  - "This meeting was cancelled on {Thu 19 Nov}; this call was already on."
  - No answer group on a cancelled series.
  - The Manage row: Skip on a moved occurrence.
- **Time display rule 7:** `Sun 23:30–00:30` under today, plus the previous-week rule.
- **Meeting form preview:** an Ends before the first date shows no "(ended)".
- **Telegram** (api, not in the UI-SPEC): "Meeting time changed".

## Verification

Every gate ran in the main checkout, one at a time, with nothing else heavy running. The results can be reproduced from this tree.

- **Ruff 0.17.2** (`api/`): `check .` reports "All checks passed!"; `format --check .` reports 318 files already formatted.
- **Alembic on a fresh scratchpad DB:**
  - `upgrade head` runs 0019 → 0020; `check` reports "No new upgrade operations detected"; `heads` is `0020 (head)`.
  - `downgrade 0019` brings `current` to `0019`.
  - `upgrade head` again, then `check` is clean and `current` is `0020 (head)`.
  - Every step exited 0. Only the expected warnings about expression-index reflection were printed.
- **Full api suite** (`.venv/bin/python -m pytest -q`): **5458 passed**, 3 deselected (the load tests), 8 warnings that were already there, in 8 min 08 s. R1 ended at 5418.
- **Load test** (`pytest -m load -q src/tests/load`): **3 passed** in 28.0 s.
- **Full ui suite** (`npm --prefix ui test -- --run`): **146 files, 3041 tests passed**. R1 ended at 3019. The known `TzPage.test.tsx` flake did not show up.
- **Lint** (`npm --prefix ui run lint`): clean.
- **Build** (`npm --prefix ui run build`, `tsc -b` + `vite build`): passes, with only the chunk-size warning that was already there.
- **Contract:** re-exporting `api/openapi.json` and rerunning codegen after the last commit leaves no diff.
- **Untouched:** STATE.md, ROADMAP.md, REQUIREMENTS.md, `deploy/edge/` and `ui/src/shared/api/generated/` (written only by codegen). FSD direction holds: no new cross-layer import. `features/RsvpMeeting` reads only the generated `series_cancelled`.

## Follow-ups and UAT backstops

1. **ui WR-03 / IN-01:** at 00:10, a call that started at 23:30 should read `Sun 23:30–00:30` under Today, with Now and Join now. **Previous week** should show it on Sunday as `23:30–00:30 +1 day`.
2. **ui WR-02:** the zone warning appears only in a browser whose `Intl` lacks the meeting's zone. A real one is hard to find, so check it with a stubbed `Intl` or an old engine, or accept the unit test.
3. **ui WR-06 / WR-01:**
   - Move an occurrence after its 24 h reminder: the bell row should read the new time.
   - Skip it: the row should read "… is off." with no Join.
   - Retime the series so the reminded date is gone: no Join.
4. **api WR-02:** create a weekly series in the evening, so the invite DM is held for the quiet hours. Skip the first occurrence before 09:00. At 09:00 both the invite and the "Meeting cancelled" DM should arrive.
5. **api WR-03:** after a deploy, `GET /system/jobs` should show `meeting_notify` done every minute. Rehearse the runbook's cursor read once on a staging copy.
6. **ui IN-03:** paste a family emoji across the 120-character Title limit: it should be dropped whole.
7. **Not in the disposition, noted only:** the ui maps `invalid_meeting_title` to "Give the meeting a title of up to 120 characters.". A pasted bidi control (api IN-02) gets that line, which is misleading. The one-line Input makes this rare. Changing that copy would be a UI-SPEC change.

---

_Fixed: 2026-11-10_
_Fixer: Claude (gsd-code-fixer, R2)_
_Iteration: 2_
