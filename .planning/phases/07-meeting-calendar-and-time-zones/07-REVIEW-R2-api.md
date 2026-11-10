---
phase: 07-meeting-calendar-and-time-zones
lane: api (R2, fix verification)
reviewed: 2026-11-10T12:00:00Z
depth: deep
diff_base: b594780d
diff_head: 28637f18
files_reviewed: 42
files_reviewed_list:
  - api/Dockerfile
  - api/alembic/versions/0020_calendar.py
  - api/openapi.json
  - api/src/api/v1/calendar_feed.py
  - api/src/api/v1/meetings.py
  - api/src/api/v1/meta.py
  - api/src/api/v1/notifications.py
  - api/src/core/config.py
  - api/src/core/ics.py
  - api/src/core/recurrence.py
  - api/src/core/timezones.py
  - api/src/core/zone_names.py
  - api/src/integrations/telegram_format.py
  - api/src/main.py
  - api/src/mcp_server/tools/meetings.py
  - api/src/schemas/__init__.py
  - api/src/schemas/event.py
  - api/src/schemas/meeting.py
  - api/src/services/calendar_feed_service.py
  - api/src/services/meeting_notify_service.py
  - api/src/services/meeting_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/worker/jobs.py
  - ui/nginx.conf
  - api/src/tests/conftest.py
  - api/src/tests/test_authz_matrix.py
  - api/src/tests/test_calendar_feed.py
  - api/src/tests/test_cycle_calendar.py
  - api/src/tests/test_ics.py
  - api/src/tests/test_mcp_meetings.py
  - api/src/tests/test_meeting_edits.py
  - api/src/tests/test_meeting_notes.py
  - api/src/tests/test_meeting_notify.py
  - api/src/tests/test_meeting_reminders.py
  - api/src/tests/test_meeting_rsvp.py
  - api/src/tests/test_meetings.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_notification_meeting.py
  - api/src/tests/test_recurrence.py
  - api/src/tests/test_telegram_fanout.py
  - api/src/tests/test_telegram_secrets.py
  - api/src/tests/test_timezones.py
findings:
  critical: 0
  warning: 3
  info: 7
  total: 10
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report, R2 (api fix commits)

**Reviewed:** 2026-11-10
**Depth:** deep. I traced the call chains across the notify job, the Telegram claim, `meeting_service`, the schemas, the feed, the bell and the migration.
**Range:** `b594780d..28637f18` (`api/`, `ui/nginx.conf`, `api/Dockerfile`)
**Status:** issues_found

## Summary

**Scope.** I checked every R1 FIX item against the code. I ran the targeted suites, and they all pass:
- notify, reminders, Telegram fan-out, bell, ICS, recurrence, MCP meetings, time zones and cycle calendar: 744 passed;
- meetings, edits, RSVP, notes, feed and visibility: 280 passed;
- the 0020 migration tests: 8 passed;
- the meeting rows of the authz matrix: 19 passed.

I also ran probes:
- `plain_text` timing on adversarial input;
- `_meeting_dm_stale` on a series notice with transient ORM objects;
- loose-body parsing through a minimal FastAPI app;
- `ACCEPTED` membership and `zoneinfo.TZPATH` with `PYTHONTZPATH=""`.

**Fixes that hold.** All 30 items are in the code. They hold on the points the brief asked me to check.

*Lead bodies:*
- `require_lead` runs first, then `_only_keys`.
- Every field validator is type-safe against any JSON value, so a dict, list, bool or float never gives a 500. `parse_local`, `normalise_zone`, `_kind`, `_recurrence`, `_until`, `_call_url`, `_doc_path`, `_attendees` and `action` all check the type or compare by membership in a tuple.
- `null`, `[1]`, `"x"`, `1`, `true` and a text/plain body all reach the service as `<not an object>`, so a member gets 403 and a lead gets 422.
- Odd extra keys (`__class__`, `model_extra`, `__pydantic_extra__`) are kept as data and refused.
- The OpenAPI bodies are still closed objects of the same types. Only the `maxLength`/`maxItems` caps were dropped.
- A lead's error codes change only as documented. A lax coercion such as `"60"` or `"3"` is now refused, which no generated client sends.

*Claim re-check:*
- It touches only `dm` rows whose notice has a meeting reason. Non-meeting DMs, team-report parts, quiet hours and quiet bypass are unchanged.
- It makes five batched reads per claim and returns right away when no meeting DM is due.
- It makes no network call and only flushes.

*Per-meeting savepoints:*
- A burst that raises after its ledger insert leaves no `meeting_notices` row and no notification (`test_a_crash_after_the_ledger…`).
- The cursor stays where it was.
- Plain values are taken before the savepoints.

*Other fixes:*
- **24 h variant:** the `startswith("24h")` suppression also covers the older `24h@…` rows.
- **Held occurrences of a cancelled series:** one helper, `cancelled_by_series`, drives REST, MCP, the bell and ICS.
- **RSVP:** a missing key keeps the reason; `null` or `""` clears it.
- **Dates:** `MAX_DATE` is 2100. `_CEILING` stops `next_occurrences` before any overflow, and `expand` refuses windows past `_FLOOR`/`_CEILING`.
- **Occurrence cap:** sorted, then cut, in both the list and the feed.
- **Zone rules:** `PYTHONTZPATH=""` empties `TZPATH`, and `Europe/Moscow` is in `ACCEPTED` (519 names, tzdata 2026.5). So **the TEAM_TZ check cannot refuse the production default.**
- **nginx:** `error_log … crit` applies in both locations.
- **0020 downgrade:** it deletes only the `pending`/`sending` meeting DMs.

**Regressions and fixes that fall short.** Three findings:
1. **WR-01: api-core WR-01 is only partly fixed.** `_HEADING_RE` still backtracks quadratically. One 10,000-character agenda heading takes about 0.48 s per meeting per feed fetch, on the event loop.
2. **WR-02: the claim re-check over-reaches.** A *series* invite or retime DM is failed as `meeting_changed` when only its anchor occurrence was skipped or moved, though the series change it announces still holds. A newcomer can then get "Meeting cancelled" on Telegram and never "New meeting". Confirmed by probe.
3. **WR-03: the savepoints make a systemic notify failure invisible.** The minute is always `done`, and the log keeps only an exception class name. A poison burst also silences its meeting for good, with a WARNING every minute.

**Did each test fail without its fix?** I read the key regression tests: WR-03, the crash rollback, the authz junk bodies, the stale-DM cases and the linear-time cases. Each one fails by construction against the code before its fix, as Fixer A reported. The one gap: the linear-time test has no heading case, so it does not guard the remaining quadratic pattern (WR-01).

**Necessity.** I read `necessity-review.md`. Migration 0020 is on neither `main` nor `origin/main`, so Phase 7 has never shipped. The compatibility shims for "notices written before the fix" therefore guard data that cannot exist yet (IN-07).

## Warnings

### WR-01: `plain_text` is still quadratic on a heading line with a long run of spaces (R1 api-core WR-01 only partly fixed)

**Severity:** Medium
**File:** `api/src/core/ics.py:100` (`_HEADING_RE`); caller `api/src/services/calendar_feed_service.py:276`; route `api/src/api/v1/calendar_feed.py:108-113` (synchronous `render_feed` in an async handler)

**Issue:**
- The fix made the link, autolink, code, strong, emphasis and strike patterns linear. It left `_HEADING_RE` alone: `^[ \t]{0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$`.
- On a heading line with a run of k spaces or tabs, the lazy `(.*?)` stops at each position in the run. At each stop, `[ \t]+#+` and then `[ \t]*$` scan the rest of the run before they fail, which is O(k²).

Measured on this branch:
```
"# a" + " " * 9990 + "b"     plain_text: 0.479 s
"# a" + " \t" * 4990 + "b"   plain_text: 0.507 s
```
- That is one 10,000-character agenda, the `meeting_too_long` cap.
- The fix now converts each agenda once per meeting, so the cost is about 0.5 s per such meeting per feed fetch. It blocks the single uvicorn worker, and every subscriber's calendar app polls it.
- Making the trailing group possessive (`(?:[ \t]++#++)?[ \t]*+$`) still takes 84 ms, because the run is still scanned once per position.
- `test_plain_text_is_linear_on_unclosed_markup` has no heading input, so the suite does not catch this. The fix report's claim, "every adversarial input in the review now takes under 1 ms", only holds for the inputs that test lists.

**Fix:** Capture the whole heading line greedily and strip the closing sequence in Python. Both steps are linear:
```python
_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+([^\n]*)$", re.MULTILINE)
_CLOSING_HASHES_RE = re.compile(r"[ \t]#+$")

def _heading(match: re.Match[str]) -> str:
    text = match.group(1).rstrip(" \t")
    stripped = _CLOSING_HASHES_RE.sub("", text) if text.endswith("#") else text
    return stripped.rstrip(" \t")
...
text = _HEADING_RE.sub(_heading, text)
```
`_CLOSING_HASHES_RE` is anchored at the end and has a single `[ \t]` before the hashes, so it is linear. Add `"heading spaces": "# a" + " " * 9990 + "b"` and a tab variant to `ADVERSARIAL_AGENDAS`.

### WR-02: The claim re-check drops a series invite or retime DM when only its anchor occurrence was skipped or moved

**Severity:** High
**File:** `api/src/services/telegram_outbox_service.py:573-597` (`_meeting_dm_stale`), `:562` (`_RECHECKED_REASONS`)

**Issue:**
- Series-scope notices carry the first occurrence not yet started as their anchor (`occurrence_date`, `start`). These are `meeting_created` for a create or a newcomer, and `meeting_changed` with `change: retimed`.
- `_meeting_dm_stale` treats that anchor as what the notice is about. It marks the row stale when the anchor is now `skipped`, or when its start differs from the payload `start` (the anchor was moved).
- The notice's real claim still holds in both cases: "you are invited to this series" or "the series now runs at a new time".

Probe on this branch: a weekly sync, with a series notice anchored on 2026-11-19:
```
meeting_created series, anchor skipped -> True   (failed `meeting_changed`, body nulled)
meeting_created series, anchor moved   -> True
meeting_changed series, anchor skipped -> True
meeting_changed series, anchor moved   -> True
```
A realistic sequence:
1. A lead creates a weekly series at 23:00 MSK. The invite DM is held for the quiet hours until 09:00.
2. At 08:30 the lead skips the first occurrence.
3. At 09:00 the invite DM fails `meeting_changed`. The skip's own `meeting_cancelled` DM, which is not re-checked, goes out: "Meeting cancelled · Weekly sync · Thu 19 Nov".

On Telegram the newcomer only ever hears that the meeting is cancelled. A series retime followed by a skip or move of the next occurrence loses the "new time" DM the same way. These rows also count in `failed_24h` on the `/github` status card.

This over-reach was not in R1 WR-02. R1 asked for occurrence-level staleness: a reminder or a move whose occurrence changed.

**Fix:** Re-check series-scope notices against the series, not against their anchor occurrence:
```python
scope = payload.get("scope")
if meeting.cancelled_at is not None:
    return True
if note.reason == "meeting_rsvp":
    ...  # as now (occurrence skipped)
if note.user_id not in attendees:
    return True
if scope == "series":
    # The anchor only names "the next call"; the series fact still holds. Stale only when
    # the series has no future occurrence left (re-derive with _next_occurrence-style logic).
    return False
# occurrence scope: the current checks (skipped, start moved, cant for reminders)
```
- Better still, re-render a series DM at claim, with the current next occurrence and `expires_at`, instead of failing it.
- Add the four probe cases above as tests that expect the row to be sent.

### WR-03: Per-meeting savepoints make a systemic `meeting_notify` failure invisible; a poison burst silences its meeting for good

**Severity:** Medium
**File:** `api/src/services/meeting_notify_service.py:587-590` (`_skipped`), `:648-665` (`change_notices` loop), `:761-781` (`reminders` loop); `api/src/worker/scheduler.py` (`_run_db_job` records `done`)

**Issue:**
- Every exception inside a burst or a meeting's reminders is now caught. It is logged at WARNING with the exception class only (no traceback, by design), and the run still ends `done`.
- So a bug that breaks every meeting looks healthy everywhere. Examples: a regression in `notify_user`, a schema drift, or an `AttributeError` in `_plan_burst`.
- `scheduled_runs` shows `done` every minute, `GET /system/jobs` shows no failure, and the heartbeat is green. The log holds `meeting_notify: meeting 7 skipped (changes): AttributeError` with nothing to debug from.
- Before the fix, the same failure gave a `failed` run with a traceback. R1 asked for per-meeting isolation, not for the job to stop reporting failure.
- `test_a_crash_after_the_ledger…` was changed to expect `done` in exactly this all-meetings-fail case (`notify_user` patched to raise).
- **A poison burst never clears.** The cursor never moves, so every later change of that meeting (moves, skips, RSVP `cant` alerts) joins the same failing burst. That meeting is silenced on the bell and on Telegram for good.
- Two WARNING lines (changes and reminders) per failing meeting per minute: about 2,900 lines a day, with no rate limit. R1 WR-03 said "then rate-limit its log line".
- There is no documented way out. `CLAUDE.md` and `deploy/README.md` say nothing on how to move a stuck cursor.

**Fix:**
- Count the skipped meetings in `NotifyResult`, for example `skipped: int`.
- When every attempted unit failed, re-raise, so the run is `failed` and `log.exception` keeps the traceback. Alternatively, log the first failure per meeting per process with `exc_info=True` (the payload is never in the traceback's locals as text), then WARNING at most once an hour.
- Surface "meeting_notify skipped N meetings" on `/system/jobs`.
- Document the recovery in the runbook: move `meeting_notify_cursors.last_change_id` past the poison row.

## Info

### IN-01: A 24 h reminder is never sent again after the occurrence moves more than a day out (confirm the product rule)

**File:** `api/src/services/meeting_notify_service.py:741-757, 825-826`
**Issue:**
- The variant `24h` and the `startswith("24h")` suppression are keyed on (user, meeting, original date).
- Take Thursday 20:00. Its 24 h reminder goes out Wednesday 20:00. On Thursday morning the lead moves it to next Tuesday.
- The attendee gets the `meeting_changed` notice and, on Tuesday, only the 15-minute reminder. No "tomorrow" reminder comes for the new date.
- That matches the disposition ("at most once per occurrence regardless of start"). R1 IN-01's alternative, re-arming when the new start is more than 24 h after the earlier reminder, would keep "no spam" without losing the reminder.

**Fix:** Either confirm and document it in CLAUDE.md's Worker paragraph, or suppress only when the earlier `24h` ledger row's `created_at` is within `REMINDER_SCAN` of the new start.

### IN-02: Meeting titles still accept bidi override and other format characters

**File:** `api/src/services/meeting_service.py:272` (`_TITLE_REFUSED = {"Cc", "Cs", "Zl", "Zp"}`)
**Issue:**
- `Cf` is allowed on purpose, so an emoji's ZWJ is kept.
- That also lets through U+202E RIGHT-TO-LEFT OVERRIDE, U+2066..U+2069 (isolates) and U+200B. A lead's title can then render reversed or spoofed in the bell, Telegram DMs, ICS `SUMMARY` and MCP.
- Leads only, so the impact is low.

**Fix:** Refuse the bidi controls explicitly and keep ZWJ/ZWNJ and the variation selectors:
```python
_BIDI = frozenset("\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
if any(ch in _BIDI or unicodedata.category(ch) in _TITLE_REFUSED for ch in title): ...
```

### IN-03: A retime (including a weekly→biweekly change) is still worded "Meeting moved" on Telegram

**File:** `api/src/integrations/telegram_format.py:81, 203-204`
**Issue:**
- R1 WR-05 noted that every `meeting_changed` reads "Meeting moved", "a pure recurrence change" included.
- The fix special-cases only `back_on`. `change: retimed` goes out with the "Meeting moved" header and the next occurrence's time. For a rhythm change, nothing moved.

**Fix:** Add `RETIMED_TEXT = "Meeting time changed"` (or "Schedule changed") for `change == "retimed"`.

### IN-04: The "a member always gets 403" contract has two framework-level exceptions that CLAUDE.md does not name

**File:** `CLAUDE.md:44` ("a member always gets 403"); `api/src/schemas/meeting.py:76-79`; `api/src/api/v1/meetings.py:4-7`
**Issue:**
- Probe: a request with no body gives FastAPI's 422 (`missing`) before the handler, for members too. Malformed JSON does the same.
- The route docstring says so ("only an empty body or malformed JSON is the framework's 422 first"). CLAUDE.md and the authz matrix comment say "always".
- Leaving a body out is not an existence oracle. This is a docs mismatch only.

**Fix:** Change CLAUDE.md to "a member gets 403 for any JSON body (an empty or malformed body is the framework's 422 for everyone)".

### IN-05: `error_log … crit` on `/mcp` also drops every proxy error of the main surface

**File:** `ui/nginx.conf:107`
**Issue:**
- MCP is the team's main surface (CLAUDE.md).
- With `crit`, an api restart, an upstream timeout or a reset during an MCP session leaves no trace in nginx's log.
- The api's own log also has no line for a request that never reached it. So "MCP calls fail" during an incident is invisible at the proxy.
- This is a deliberate trade for token hygiene, and the right one for the calendar feed. For `/mcp` it costs a lot of observability.

**Fix:** Keep `crit`, and add a token-free access log for that location as the signal. For example, `log_format mcp_noquery '$time_iso8601 $status $upstream_status $request_time';` with `access_log /dev/stdout mcp_noquery;`. It has no `$request` or `$uri`, so no token, and it still shows 502s and upstream timing.

### IN-06: Small bounds the fixes introduced

**File:** `api/src/services/meeting_notify_service.py:232` (`_IN_PROGRESS_SLACK = 4`); `api/src/services/calendar_feed_service.py:298` (`cap_occurrences` in the feed)

**Issue:**
- `_next_occurrence` looks at 4 occurrences that end after `now`. Moves can stack overlapping in-progress occurrences: the collision check refuses only an identical start, and durations go up to 480 min. With four or more in progress, it returns None. A series cancel is then announced to nobody (`if creates or nxt is None: return []`). This is contrived, but nothing stops it.
- The feed cap keeps the *earliest* 2,000 events of a window that runs 30 days back and 180 ahead. A calendar app treats an event that drops off the feed as deleted, so a cut feed removes future calls, the ones that matter most. It is unreachable at this team's size.

**Fix:**
- Loop `next_occurrences` until it finds one with `start > now`, or ask for `count = 1 + <in-progress count>`.
- In the feed, drop past events first: keep all with `end > now`, then fill from the most recent past.

### IN-07: Phantom requirement: compatibility shims for meeting data written before the R1 fixes

**File:** `api/src/services/telegram_outbox_service.py:282-290` (the `back_on` inference for "a notice written before R1 WR-05"); `api/src/services/meeting_notify_service.py:741-757` (the `24h@…` half of the suppression, "the variant before the fix")
**Category:** necessity

**Issue:**
- These branches exist so that notices and ledger rows written by the pre-fix Phase 7 code are still read correctly.
- Migration `0020_calendar.py` is on neither `main` nor `origin/main` (`git log main -- api/alembic/versions/0020_calendar.py` is empty), so Phase 7 has never been deployed. No `meeting_changed` payload without `change`, and no `24h@` ledger row, can exist in production.
- This is Info, not Warning: the repo cannot prove that no deploy was made from this branch.
- `startswith("24h")` costs nothing. The `back_on` inference adds a payload-shape branch, plus a test that keeps it alive.

**Fix:** Remove the legacy `back_on` inference and its test before the first Phase 7 deploy (keep `change` as the only source), or keep it with a note that it can go after 0020 ships. The `startswith` can become an equality on `"24h"`.

---

_Reviewed: 2026-11-10_
_Reviewer: Claude (gsd-code-reviewer), R2 api_
_Depth: deep_
