---
phase: 07-meeting-calendar-and-time-zones
lane: api-notify
reviewed: 2026-11-10T05:38:17Z
depth: standard
diff_base: 6443ee7d
files_reviewed: 13
files_reviewed_list:
  - api/src/api/v1/calendar_feed.py
  - api/src/api/v1/notifications.py
  - api/src/integrations/telegram_format.py
  - api/src/main.py
  - api/src/schemas/event.py
  - api/src/services/calendar_feed_service.py
  - api/src/services/github_service.py
  - api/src/services/meeting_notify_service.py
  - api/src/services/notification_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/worker/jobs.py
  - api/src/worker/scheduler.py
  - ui/nginx.conf
findings:
  critical: 1
  warning: 6
  info: 4
  total: 11
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report (lane: api-notify)

**Reviewed:** 2026-11-10T05:38:17Z
**Depth:** standard (cross-file where an invariant spans files: `meeting_service` change payloads, `recurrence.next_occurrences`, the Telegram claim/send path, the bell UI's use of `NotificationMeeting`)
**Files Reviewed:** 13
**Status:** issues_found

## Summary

I reviewed the Phase 7 diff (`6443ee7d..HEAD`) of the meeting notify job, the bell and Telegram meeting paths, the public ICS route and its log hygiene, and the scheduler and prune wiring. The targeted suites pass: `test_layering`, `test_telegram_fanout`, `test_meeting_notify`, `test_meeting_reminders` and `test_calendar_feed`, 704 tests. I also ran three probe tests from the scratchpad against the real services: `-p src.tests.conftest`, reusing the helpers in `test_meeting_notify`.

**What holds up:**
- **No double sends.**
  - The ledger insert (`ON CONFLICT DO NOTHING RETURNING`), the notice and the cursor advance all commit in the scheduler's one claim transaction.
  - Two claims of the same minute collide on `UNIQUE(job, period_key)`.
  - A crash before the commit leaves nothing behind.
  - Telegram dedupes on `n:<notification id>`.
- **Catch-up after downtime** is correct for reminders: they are always computed from the current state, and only the nearest due lead goes out. Change notices are cursor-driven.
- **The 15-minute quiet bypass** keeps Phase 6 behaviour for every row without the bypass flag. I traced the claim's two branches: non-bypass rows are deferred exactly as before, team parts are untouched, and the loop always terminates.
- **HTML escaping in DMs** is complete: title, time, detail, the `attr()` href and the https-only Join.
- **The ICS route:**
  - The token is compared by its sha256.
  - Every failure gets the same empty 404.
  - The rate-limit scopes are fixed, so slowapi's "exceeded at endpoint" line shows the scope, never the path.
  - The per-token key is a sha256 prefix.
  - The 200 answer carries `Cache-Control: private, no-store`.
  - HEAD is handled.
  - The feed carries no people data.
- **The selected → team audience switch** does not re-announce existing attendees (probe verified).

**What is wrong:**
1. **CR-01 (verified by probe):** restoring an occurrence on a cancelled series sends `meeting_changed` ("Meeting moved … Join") to every attendee.
2. **WR-01 (verified by probe):** series-scoped notices (series cancel, create, removal) are anchored on an occurrence that is still in progress. Their Telegram DM is then never queued: a weekly series cancelled during its call reaches nobody's Telegram.
3. **WR-02:** a queued meeting DM is frozen at fan-out. A cancel, skip, move, removal or "can't" while it is held overnight does not stop it. It goes out at 09:00 with the old time and a Join link, including to someone who was taken off the meeting.
4. **WR-03:** one bad meeting stops all meeting notices and reminders. A traceback is logged every minute, and the heartbeat stays green.
5. **WR-04:** the nginx `error_log` still records the feed token on upstream failures, for example a 502 during a deploy.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: Restoring an occurrence on a cancelled series sends "Meeting moved" with a Join link to every attendee

**Severity:** Critical
**File:** `api/src/services/meeting_notify_service.py:362-422` (`_plan_burst`), `:318-334` (`_occurrence_notice`); trigger in `api/src/services/meeting_service.py` `clear_exception` (allowed on a cancelled series, D-35)
**Issue:**
- `clear_exception` is deliberately allowed on a cancelled series, and it writes a `restore` change row.
- In a later burst that has no `cancel` row, `_plan_burst` never checks `meeting.cancelled_at`.
- `_occurrence_notice` uses `rule_of(meeting)`, which knows nothing about the cancellation. It finds the occurrence `scheduled`, sees `before_skipped=True`, and returns `MEETING_CHANGED`.
- Result: every attendee gets a bell notice saying the meeting is happening again, for a series that is cancelled. On Telegram, `meeting_changed` is in `_JOIN_REASONS`, so the DM reads "Meeting moved · Thursday sync · Thu 19 Nov 20:00 · Join".
- Reminders correctly stay off, because `reminders()` filters `cancelled_at`. So the two channels contradict each other.

Probe output (skip, then cancel, then restore, then notify):
```
AFTER-CANCEL-RESTORE [(2, 'meeting_changed', {'scope': 'occurrence', 'occurrence_date': '2026-11-19',
  'start': '2026-11-19T17:00:00Z', 'old_start': None, 'title': 'Thursday sync', ...})]
```
The same path fires for restoring a *move* on a cancelled series, and `rsvp_alerts` already guards `cancelled_at` while `_plan_burst` does not.

**Fix:** Drop occurrence-level and series-level change notices for a cancelled series, except the burst that carries the cancel itself:
```python
cancels = [r for r in rows if r.kind == "cancel"]
if meeting.cancelled_at is not None and not cancels:
    return []  # a cancelled series announces nothing but its cancellation
```
Add a test: skip → cancel → restore → no `meeting_changed`.

## Warnings

### WR-01: Series-scoped notices are anchored on an in-progress occurrence, so their Telegram DM is silently dropped

**Severity:** High
**File:** `api/src/services/meeting_notify_service.py:219-223` (`_next_occurrence`), `:352` (`nxt`), `:369-388` (cancel/create payloads), `:433-452` (removed: `lost[0]`); `api/src/services/telegram_outbox_service.py` `_fan_out_one` (`expires_at <= now → return 0`)
**Issue:**
- `recurrence.next_occurrences(after=now)` returns occurrences that **end** after `now` (see `recurrence.py:264`, "end after `after`"). So `nxt` is the occurrence that is currently in progress.
- A series cancel, a series create, a series time edit, or a removal (`lost[0]` comes from `expand(start=now)`, which also includes overlapping occurrences) gets `payload.start` = the in-progress start.
- The fan-out treats `payload.start` as `expires_at` and refuses to queue any notice whose start has passed.

Probe: a weekly sync is cancelled at 17:10Z, during its 17:00–18:00Z call, and the job runs at 17:11Z. The result is `{'scope': 'series', 'occurrence_date': '2026-11-12', 'start': '2026-11-12T17:00:00Z'}`, and the DM is dropped. Every future weekly occurrence is cancelled, yet no attendee gets the Telegram DM.

This is a plausible flow: the lead cancels or retimes the series during the call itself. The bell link also opens the in-progress occurrence instead of the next real one.

**Fix:** Anchor series-scoped notices on the first occurrence that has not started yet, and treat the DM expiry of a *series* notice differently from an occurrence notice:
```python
def _next_occurrence(rule, exceptions, now):
    for occ in recurrence.next_occurrences(rule, exceptions, after=now, count=2):
        if occ.start > now:
            return occ
    return None
```
Use the same filter for `lost` (`occ.start > now`). Consider giving `scope == "series"` / `"removed"` DMs no `expires_at` (or the series' last instant) rather than the next start.

### WR-02: A queued meeting DM is frozen at fan-out, so cancel, skip, move, removal or "can't" never stop it

**Severity:** High
**File:** `api/src/services/telegram_outbox_service.py:439-470` (`_fan_out_one` renders `body_html` once), `:544-618` (`claim_next_dm` sends the stored bodies; only `may_get_dms`, interval, quiet hours and `expires_at` are checked), `:524-541` (`_expire_dms`)
**Issue:**
- `_meeting_dm_input` resolves visibility, the title, the time and the Join link when the notice is fanned out. The result is stored in `body_html`.
- The row can then sit `pending` for up to 11 hours through the quiet window, held to 09:00. During that time the claim never re-checks the meeting.

Example: a 24h reminder for a 22:30 meeting is fanned out at 22:30 the day before and held to 09:00. Overnight the lead does one of these:
- (a) cancels the series or skips that occurrence;
- (b) moves it to 08:00;
- (c) removes Bob from a `selected` meeting.

Or Bob answers "can't". At 09:00 the DM still goes out, because `expires_at` (the old start) is still in the future. It says "Reminder · … · Thu 22:30 · Join", with the old time and the Join link for a call that is cancelled, moved, or one Bob may no longer see.

This contradicts the CLAUDE.md promise ("shows Join only for an https link of a meeting the reader sees") and D-25 ("a skipped or cancelled occurrence gets no reminder; … never reminders after" a removal). The bell side is filtered at read time (`notifications.py` `visible_clause`), so the DM is the only leaking channel. Turning `meeting_15m_quiet_bypass` off after queueing also does not clear `quiet_bypass` on queued rows.

**Fix:** Re-validate meeting rows at claim. For each pending meeting-reason row, join its `Notification`. Then, in the same transaction as the claim:
- Fail it `expired` or `skipped` (body nulled) when the meeting is cancelled, the occurrence is skipped, its current start differs from the payload `start`, or the recipient is no longer an attendee (`visible_clause`, or `current_attendees`).
- Also skip a `meeting_reminder` whose recipient now has a `cant` answer.

The least invasive option: store `notification_id` and `meeting_id` on the row (or parse `dedupe_key` `n:<id>`), and add a `_stale_meeting_dms(db, now)` pass next to `_expire_dms`. A cheaper partial fix is to re-render `body_html` at claim through `dm_input`, which at least drops Join for a removed or invisible reader.

### WR-03: One bad meeting stops all meeting notices and reminders, with a traceback every minute and the heartbeat still green

**Severity:** High
**File:** `api/src/services/meeting_notify_service.py:551-601` (`change_notices` loop), `:620-695` (`reminders` loop); `api/src/worker/scheduler.py:392-417` (`_run_db_job` → `log.exception`)
**Issue:**
- The job processes every meeting in one transaction, with no per-meeting isolation. Any exception rolls back the whole minute, and the cursor never moves. Possible causes:
  - `ZoneInfo(rule.tz)` after a tzdata change drops a name;
  - `recurrence.parse_local` on an odd `start_local`/`before` value;
  - a `KeyError` on a payload key such as `from_start`/`user_id` in a hand-repaired or older change row;
  - `_invalid_range` from `expand`.
- So the same poison burst fails again in every following minute.
- Meanwhile `reminders()` raises on the same meeting, so **no meeting gets any reminder**.
- Each minute is a fresh period, so `log.exception` writes a full traceback 1,440 times a day.
- `run_due` turns a job failure into a `failed` outcome, not a tick error, so `last_tick_ok`/the heartbeat stay healthy and nothing alerts.

The Telegram fan-out solved exactly this with a per-notice savepoint (outbox WR-03). The notify job did not adopt that pattern.

**Fix:** Wrap each burst and each meeting's reminder expansion in `async with db.begin_nested():` inside a `try/except Exception`. On failure, log `meeting_notify: meeting <id> skipped: <Class>` (no payload text) and continue. Decide explicitly whether a failed burst should advance its cursor: probably not, but then rate-limit its log line. Optionally surface a failing meeting in `GET /system/jobs`.

### WR-04: The feed token still reaches the nginx error log on upstream failures

**Severity:** Medium
**File:** `ui/nginx.conf:81-88`
**Issue:**
- `access_log off` covers only the access log.
- nginx writes `request: "GET /api/v1/calendar/ulcal_<token>.ics HTTP/1.1"` into `error_log` (inherited from the main context, level `error`) for every proxy error: `connect() failed`/502 while the api container restarts during each deploy, `upstream timed out`, `upstream prematurely closed`.
- Calendar clients poll unattended, so every deploy window can write live feed tokens into the UI container's stderr and the Docker log driver. A12 treats exactly this as the hygiene boundary for the in-repo parts.
- The existing `/mcp` location has the same gap for `/mcp/t/<token>/`.

**Fix:** `error_log` is valid in `location` context:
```nginx
location ^~ /api/v1/calendar/ {
    access_log         off;
    error_log          /dev/stderr crit;   # proxy errors (error level) would print the request line with the token
    ...
}
```
Apply the same to the `/mcp` location, and add a config test that greps both locations for the `error_log` override.

### WR-05: Moving a skipped occurrence is announced as "moved" from a slot people were told was cancelled

**Severity:** Medium
**File:** `api/src/services/meeting_notify_service.py:318-334`; `api/src/integrations/telegram_format.py:81`
**Issue:**
- `set_exception(action="move")` is allowed on a skipped occurrence. Its `move` row has no `was`.
- In that case `_occurrence_notice` sets `before_skipped=False` and reports `MEETING_CHANGED` with `old_start` = the skipped slot.
- Probe output: `('meeting_changed', {'start': '2026-11-20T17:00:00Z', 'old_start': '2026-11-19T17:00:00Z'})`.
- Attendees who received "Meeting cancelled" for 19 Nov now read "moved from Thu 19 Nov to Fri 20 Nov", which implies that 19 Nov was ever on.
- Separately, the DM word for every `meeting_changed` is "Meeting moved". That is also used for "back on after a skip" (`old_start: None`) and for a pure recurrence change, so a restore reads as a move.

**Fix:** In `meeting_service.set_exception`, record `"was": row.action if row else None` on `move` rows too. In `_occurrence_notice`, compute `before_skipped = first.get("was") == "skip"` for any first-row kind. In `_meeting_line`, word `meeting_changed` with `old_start is None` as e.g. "Meeting is back on". `DmInput` would then need to carry `old_start` or a flag.

### WR-06: The bell's `meeting` object has no cancelled or occurrence state, so the bell offers Join for a cancelled or moved call

**Severity:** Medium
**File:** `api/src/schemas/event.py:37-46` (`NotificationMeeting`), `api/src/api/v1/notifications.py:71-128`
**Issue:**
- `NotificationMeeting` carries the live `call_url` but no `cancelled_at` and no current state of the notice's occurrence.
- The bell UI (`NotificationsPanel.tsx:127-130`, `BELL_JOIN_WINDOW_MS`) shows Join on a 15-minute reminder until an hour after the payload start. It cannot know that the series was cancelled, that the occurrence was skipped, or that it moved after the reminder was written.
- So a reader is offered Join for a call that is not happening.

**Fix:** Add `cancelled: bool` to `NotificationMeeting`, plus, for occurrence-scoped notices, the occurrence's current `status`/`start` (one `exception_rules` load for the listed meeting ids). Regenerate the OpenAPI client and have the bell hide Join unless the occurrence is still `scheduled`/`moved` at the payload start.

## Info

### IN-01: Start-keyed reminder variants re-send a "24h" reminder right after any move or series retime inside 24 h

**File:** `api/src/services/meeting_notify_service.py:678`
**Issue:**
- D-20 specified the ledger variant as `24h`/`15m`. The implementation keys it on the start (`24h@<start>Z`).
- So after a move or series time edit within 24 h of the occurrence, a fresh "24h" reminder goes out on the next minute, on top of the `meeting_changed` notice: two notices, three when the old 24h reminder was already sent.
- This is documented in CLAUDE.md, so it is a deliberate choice, but it works against D-25 ("no spam").

**Fix:** Either key only `15m` on the start and keep `24h` start-free, or skip a 24h reminder for an occurrence whose ledger already holds any `24h@…` row for that user.

### IN-02: The 30-day ledger prune can re-open the "once per person per occurrence" RSVP alert

**File:** `api/src/worker/jobs.py:140`, `api/src/services/meeting_notify_service.py:541`
**Issue:** The `cant:<uid>` row is pruned 30 days after the alert. The occurrence can lie up to 180+ days ahead. A cant → going → cant change after the prune alerts the organizer again.
**Fix:** Prune ledger rows by `occurrence_date < today - 30d` instead of `created_at`, or accept it and document it.

### IN-03: The feed's 404 and 429 answers carry no `Cache-Control`

**File:** `api/src/api/v1/calendar_feed.py:106-107`; `api/src/main.py:122-128`
**Issue:**
- Only the 200 sets `private, no-store`.
- The empty 404 and the JSON 429 inherit nothing. Cloudflare does not cache `.ics` by default, so this is not exploitable today.
- But a later "cache everything" rule would cache a revoked-token 404 or a rate-limit 429 per URL.

**Fix:** `Response(status_code=404, headers={"Cache-Control": "private, no-store"})`, and the same on the 429 for this route.

### IN-04: Impossible-state guard: the stale-minute check in `_run_meeting_notify`

**File:** `api/src/worker/scheduler.py:204-210`
**Category:** necessity
**Issue:**
- `run_due` computes the keys with `job.periods(db, now)`, which is `[minute_key(now)]`, and passes the same `now` to `_run_db_job` → `job.run(period_key=key, now=now)`. So `period_key != minute_key(now)` cannot be true when the job runs through the scheduler.
- A failed minute is never retried either, because the next call's `periods()` yields only the new minute.
- It mirrors `_run_daily_reminder`'s guard and is exercised only by a direct call in `test_a_stale_minute_does_nothing`.
- It is Info, not Warning, because the pattern is a deliberate house convention.

**Fix:** Keep it as a documented convention, or drop it and note that a failed minute is simply superseded by the next one.

---

_Reviewed: 2026-11-10T05:38:17Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
