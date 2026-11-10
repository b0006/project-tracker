---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-09T12:00:00Z
depth: standard
files_reviewed: 22
files_reviewed_list:
  - api/alembic/versions/0020_calendar.py
  - api/src/api/v1/__init__.py
  - api/src/api/v1/meta.py
  - api/src/core/config.py
  - api/src/core/errors.py
  - api/src/core/ics.py
  - api/src/core/meeting_time.py
  - api/src/core/recurrence.py
  - api/src/core/timezones.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/models/__init__.py
  - api/src/models/meeting.py
  - api/src/models/notification.py
  - api/src/models/telegram.py
  - api/src/models/user.py
  - api/src/schemas/__init__.py
  - api/src/schemas/auth.py
  - api/src/schemas/meta.py
  - api/src/schemas/signin.py
  - api/src/schemas/user.py
  - api/src/services/registration_service.py
  - api/src/services/user_service.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report (lane: api-core)

**Reviewed:** 2026-11-09T12:00:00Z
**Depth:** standard (cross-file where an invariant spans files)
**Files Reviewed:** 22
**Status:** issues_found

## Summary

I reviewed the Phase 7 diff `6443ee7d..HEAD` for the 22 api-core files: migration 0020, the pure core modules (`timezones`, `recurrence`, `meeting_time`, `ics`), the models, the auth/user/meta/signin schemas, `user_service`, `registration_service`, the meta route and MCP `whoami`. Where a finding depends on code outside the list, I followed it into `calendar_feed_service.py`, `meeting_service.py`, `api/v1/meetings.py`, `api/v1/calendar_feed.py`, `alembic/env.py`, `config.py` and the Dockerfile.

**What checked out:**
- **Migration 0020 is sound.**
  - Only `notifications` is batch-rebuilt. The rebuild keeps AUTOINCREMENT, puts the `sqlite_sequence` mark back to max(saved, current), and restores 0019's `_CHECK_DAILY` text exactly on downgrade.
  - `users` and `outbound_telegram` get plain `add_column`s that are nullable or have a server default.
  - The upgrade and downgrade orders respect the FKs, and env.py runs with `transactional_ddl=True` and FKs off.
  - The 0019 release's named-column reads and writes keep working against the 0020 schema.
  - Targeted runs passed: `test_migrations.py` (incl. the 0020 up/down/up and AUTOINCREMENT tests), `test_migration_guard.py`, `test_layering.py`, `test_ics.py`, `test_recurrence.py`, `test_timezones.py`, `test_user_timezone.py`, `test_timezone_surfaces.py` and `test_meeting_time.py`: 1,296 passed.
- **Authorization order holds.** `update_profile` calls `require_lead` before the lookup, and the lookup and `_refuse_system` run before the zone check. `create_user` calls `require_lead` first. Registration validates the zone before Argon2 and GitHub. Every meeting write in `meeting_service` starts with `require_lead`.
- **Zone validation is right.** It checks ASCII, then the length, then exact membership before any `ZoneInfo` call on user input. The "default stored as NULL" and effective-read rules are applied the same way on every surface.
- **No PII or secret leaks.** The zone audit log line carries ids only, `meeting_prefs` appears only on the caller's own view, and the meta route has no DB access and nothing user-specific.

**Main concerns:**
1. **WR-01:** the ICS agenda-to-plain-text conversion is quadratic. It runs once per occurrence, synchronously on the event loop. Measured: 10 s of blocked API per feed fetch for one weekly meeting.
2. **WR-02:** `MAX_DATE = 9999-01-01` lets the recurrence math go past `datetime.max`, so valid-looking input gets a 500 instead of a 422.

## Warnings

### WR-01: The feed's plain-text conversion is quadratic and runs once per occurrence on the event loop (about 10 s of blocked API per fetch)

**File:** `api/src/core/ics.py:94-100`, `api/src/core/ics.py:109-130`; caller `api/src/services/calendar_feed_service.py:255-258, 289`; route `api/src/api/v1/calendar_feed.py:99-109`

**Issue:** Several of `plain_text`'s regexes backtrack in O(n²) on a single line:
- `_LINK_RE`: the URL group `[^)\s>]+` runs to the end of the line and backtracks looking for `\)`, once for every `[`.
- `_EM_STAR_RE`, `_EM_UNDER_RE`, `_STRONG_RE` and `_STRIKE_RE`: each uses a lazy `(.+?)` with a lookbehind that fails, so each candidate opener scans the rest of the line.

On a 10,000-character agenda (the `meeting_too_long` cap), I measured one `plain_text` call at:
- 0.33 s for `"[a](" * 2500`
- 0.29 s for `"![" * 5000`
- 0.21 s for `"**a " * 2500`
- 0.13 s for `" *a" * 3333`

`calendar_feed_service._description` calls `ics.plain_text(meeting.agenda_md, ...)` for every occurrence, not once per meeting. `render_feed` is synchronous inside the async route. A reproduction with one weekly meeting over the 30-day back / 180-day ahead window (30 occurrences) took **10.08 s** to render, and the whole uvicorn worker is blocked for that time.

The feed allows 60 fetches an hour per IP and 30 an hour per token, and every subscriber's calendar app polls on its own schedule. So one such agenda (lead-written, but it could also be pasted by accident or written from a compromised lead account) repeatedly freezes the API for the whole team. Several meetings multiply the cost.

**Fix:** Both parts are needed: compute the text once per meeting, and make the regexes linear.
```python
# calendar_feed_service.render_feed: once per meeting, not per occurrence
for meeting in data.meetings:
    agenda = ics.plain_text(meeting.agenda_md, ics.DESCRIPTION_MAX)
    for occ in recurrence.expand(...):
        link = f"{data.ui_url}/meetings?occ={meeting.id}:{occ.occurrence_date.isoformat()}"
        description = f"{agenda}\n\n{link}" if agenda else link
        ...

# ics.py (Python 3.12): possessive / bounded quantifiers so a failed match cannot backtrack
_LINK_RE = re.compile(r"!?\[([^\]\n]*+)\]\(\s*+<?([^)\s>]++)>?(?:\s+\"[^\"\n]*+\")?\s*+\)")
_EM_STAR_RE = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]{1,500}?)(?<=\S)\*(?![\w*])")
# ... same bounded-class treatment for _EM_UNDER_RE, _STRONG_RE, _STRIKE_RE
```
Also think about running `render_feed` in `asyncio.to_thread`. Add a timing test that runs `plain_text` on the adversarial strings above and requires it to finish in under about 50 ms.

### WR-02: `MAX_DATE = 9999-01-01` lets the recurrence math overflow `datetime`, so a valid-looking start returns 500 instead of 422

**File:** `api/src/core/recurrence.py:209-211, 277-282`; bound defined in `api/src/services/meeting_service.py:79-80` and applied at `:274, :316, :1146`

**Issue:** `_start_local`, `_until` and the move check accept any date up to `9999-01-01`. The pure expansion then adds `MAX_WINDOW` (366 days) and `_PAD` (1 day) to instants near that date:
- `next_occurrences` computes `window_end = cursor + MAX_WINDOW`.
- `expand` computes `hi = end.astimezone(zone).date() + _PAD`.

Both raise `OverflowError: date value out of range` once the window passes 9999-12-31. Reproduced with `next_occurrences` for the weekly rule starting `9999-01-01T20:00`, Europe/Moscow: it raises `OverflowError`.
- **`POST /meetings` with `start_local: "9999-01-01T20:00"`:** `create_meeting` passes validation, then `series_view` calls `next_occurrences`, which raises. The client gets an unhandled 500 instead of a 422, and the transaction rolls back.
- **`PATCH /meetings/{id}` with the same start:** same result.
- **A move (`PUT .../exception`) into the last days of year 9998 or 9999:** this path commits, because it returns `get_occurrence`, not `series_view`. Afterwards, whether `GET /meetings/{id}` crashes depends on how the 366-day windows from "now" line up with the end of time. So the series can become intermittently unreadable.

The module promises `invalid_range` for windows it cannot handle. No code path catches `OverflowError`.

**Fix:** Lower the bound to something the expansion can always handle, and make the pure module defend itself:
```python
# meeting_service.py
MAX_DATE = date(2100, 1, 1)   # far beyond any real meeting, far below datetime.max

# recurrence.py
_LIMIT = datetime.max.replace(tzinfo=UTC) - MAX_WINDOW - 2 * _PAD
def expand(...):
    ...
    if end > _LIMIT:
        raise _invalid_range("The range is too far in the future.")
# next_occurrences: stop the loop when cursor + MAX_WINDOW would pass _LIMIT
```
Add a test that creates a series at the new `MAX_DATE` (and a move to it), then reads `GET /meetings/{id}`.

## Info

### IN-01: `escape_text` keeps C1 controls and the Unicode line and paragraph separators, although its docstring says every other control character is dropped

**File:** `api/src/core/ics.py:7-9, 39, 55-59`
**Issue:** `_CONTROL_RE` removes only `\x00-\x08`, `\x0b-\x1f` and `\x7f`. It keeps `\x80-\x9f` (including NEL `\x85`), U+2028 and U+2029, which Python's `str.splitlines()` (and some other ICS parsers) treat as line breaks. A title or agenda holding `"\u2028END:VEVENT\u2028BEGIN:VEVENT..."` could split the line in such a parser. Google, Apple and Outlook split only on CRLF/LF, and only leads write the text, so the impact is low. But the module docstring says "no value can start a property of its own" (T-07-11), and for those parsers that claim is broken.
**Fix:** Widen the class, e.g. `re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")`, and add these characters to the escaping property test.

### IN-02: `ZoneInfo` reads the image's OS zone files first, so the pinned `tzdata` wheel is not the only rule source

**File:** `api/src/core/timezones.py:5-13`, `api/src/api/v1/meta.py:33-35`; `api/Dockerfile:4`
**Issue:** `ACCEPTED` comes from the pinned `tzdata==2026.5` wheel. But `zoneinfo` searches `TZPATH` (`/usr/share/zoneinfo`, ...) before the wheel, and `python:3.12-slim` ships Debian's zone files. So in production the offsets and DST rules (recurrence, `zone_label`, the meta offsets) come from whatever OS tzdata the image was built with. Locally they come from macOS, and in CI from the runner's OS. The meta route's comment "`ZoneInfo` only reads wheel files" is wrong. Tests pin label and rule behaviour against one source while production can use another.
**Fix:** Set `ENV PYTHONTZPATH=""` in `api/Dockerfile` (and in the test environment). The wheel then becomes the single source of truth, which is what `timezones.py` documents. Correct the comment in `meta.py`.

### IN-03: The `TEAM_TZ` validator accepts names the zone rule refuses

**File:** `api/src/core/config.py:413-418` vs `api/src/core/timezones.py:30-34, 55-69`
**Issue:** `_team_tz_is_a_zone` only checks that `ZoneInfo(TEAM_TZ)` loads. So `Etc/UTC`, `GMT`, `EST`, or a host-only file all pass, though none is in `ACCEPTED`. In that case:
- `effective()` returns a zone the picker never lists and `normalise_zone` refuses.
- A user who picks "the team zone" cannot do so explicitly.
- Meetings created with the lead's default zone store a `tz` that a later explicit `PATCH {tz}` could not set.
**Fix:** In the validator, require `TEAM_TZ in timezones.ACCEPTED`. Build the set in a module config can import without a cycle, or check it at app start-up.

### IN-04: Impossible-state guard: the 500-occurrence cap in `expand` is per series, practically unreachable, and does not bound a whole list

**File:** `api/src/core/recurrence.py:43, 224-226`; caller `api/src/services/meeting_service.py:831-842`
**Category:** necessity
**Issue:** `expand` handles one series in a window of at most 366 days. A weekly series holds at most 54 occurrences there, so the 500 cap can only fire with more than 446 move exceptions on one series. I could find no code path that creates that many. D-15 and `errors.py` describe the cap as a per-call limit, but `list_occurrences` and `render_feed` call `expand` once per meeting and never limit the total. So the guard defends against a state that does not occur, while the limit it implies does not exist. (The window is bounded at 92/210 days and the team is small, so this is judgment, not a defect.)
**Fix:** Either drop the per-series check and document the real bounds, or enforce the cap where it means something: count across meetings in `list_occurrences` and `render_feed`.

### IN-05: A downgrade deletes the meeting notices but leaves their queued Telegram DMs, which the 0019 worker would send with no expiry

**File:** `api/alembic/versions/0020_calendar.py:271-273, 444-448`
**Issue:** `_notifications_down` deletes the `meeting_*` notifications and `_telegram_columns_down` drops `expires_at` and `quiet_bypass`. Pending `outbound_telegram` `dm` rows already rendered from those notices (`dedupe_key n:<id>`) stay pending. After a rollback, the 0019 sender would deliver meeting reminders without the "never after the start" expiry, up to `TELEGRAM_DM_MAX_AGE` (6 h) late. Rollbacks are rare and the window is short.
**Fix:** Before the notifications rebuild in the downgrade, fail the pending rows:
`UPDATE outbound_telegram SET status='failed', last_error='expired' WHERE status='pending' AND expires_at IS NOT NULL`. Use whatever status and error vocabulary 0017 defines.

---

_Reviewed: 2026-11-09T12:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
