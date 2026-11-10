# Phase 7 — Code review R1 disposition (orchestrator, 2026-11-10)

R1 totals: api-core 0C/2W/5I · api-meetings 0C/7W/7I · api-notify 1C/6W/4I · ui-core 0C/5W/6I · ui-features 0C/5W/8I → **1 Critical, 25 Warning, 30 Info**.
Rule: every Critical and Warning is fixed; Info items are fixed unless marked ACCEPT. Fix order: API fixer first (A), then UI fixer (B), because B consumes A's contract changes.

## Fixer A — api (07-REVIEW-api-core.md, 07-REVIEW-api-meetings.md, 07-REVIEW-api-notify.md)

**api-notify**
- CR-01 FIX: a restore (or any non-cancel burst) on a cancelled series announces nothing (`_plan_burst` returns nothing when `meeting.cancelled_at` is set and the burst holds no cancel row).
- WR-01 FIX: series notices (create, retime, cancel, removal) anchor on the first occurrence with `start > now`, never on one in progress.
- WR-02 FIX: at claim, a meeting DM re-checks the live state (series cancelled, occurrence skipped or moved since the notice, recipient no longer an attendee or answered `cant` for a reminder) and fails the row with `last_error` `meeting_changed` instead of sending stale text.
- WR-03 FIX: per-meeting (burst and reminder) savepoints in `meeting_notify_service.run`; a failing meeting is logged (meeting id + exception class only) and skipped, the rest of the minute commits; its cursor does not move.
- WR-04 FIX: `error_log /dev/stderr crit;` in the nginx `/api/v1/calendar/` and `/mcp` locations (+ the nginx test).
- WR-05 FIX: moving a skipped occurrence is announced as created-again wording (not "moved from" a cancelled slot); a restore after a skip is "back on", not "moved" (payload `scope`/`kind` field the UI and DM can word; keep `old_start: null` semantics documented).
- WR-06 FIX: `NotificationMeeting` gains `duration_min`, `cancelled` (bool) and, when the notice has an `occurrence_date`, `occurrence: {status, start, end} | null` (computed, visibility-filtered, batched; no N+1) so the bell can hide Join on cancelled/skipped/moved calls and use the real end.
- IN-01 FIX: a 24 h reminder is sent at most once per (user, meeting, occurrence_date) regardless of start; the 15 min one stays keyed on the start.
- IN-02 FIX: prune ledger rows only when their occurrence date is more than 30 days in the past.
- IN-03 FIX: `Cache-Control: private, no-store` on the feed's 404 and 429.
- IN-04 ACCEPT (mirrors the daily-reminder guard).

**api-core**
- WR-01 FIX: `plain_text` regexes bounded/possessive (no quadratic backtracking; a test with `"[a](" * 2500` renders in < 0.2 s) and the description computed once per meeting in the feed.
- WR-02 FIX: `MAX_DATE = 2100-01-01` for meeting dates/moves; `recurrence` raises `invalid_range` for windows too close to `datetime.max`.
- IN-01 FIX: `escape_text` drops C1 controls and U+2028/U+2029.
- IN-02 FIX: `ENV PYTHONTZPATH=""` in `api/Dockerfile` so `zoneinfo` reads only the pinned `tzdata` wheel; fix the `meta.py` comment.
- IN-03 FIX: the `TEAM_TZ` validator also requires the name to be in `timezones.ACCEPTED` (stack refuses to start otherwise).
- IN-04 FIX: a total cap across meetings in `list_occurrences` and `render_feed` (e.g. 2,000 occurrences; beyond it the list is cut, oldest kept, with a log line).
- IN-05 FIX: the 0020 downgrade also deletes pending `outbound_telegram` rows that came from meeting notices.

**api-meetings**
- WR-01 FIX (RSVP reason): in `PUT …/rsvp` a missing `reason` key keeps the stored reason, explicit `null` or `""` clears it (`model_fields_set`); list rows (`MeetingOccurrence`) gain `my_reason` (team-visible already).
- WR-02 FIX: a cancelled series reports occurrences that started before `cancelled_at` as `scheduled` (held), the rest `cancelled` — the same rule as the ICS feed, one shared helper.
- WR-03 FIX: restoring an occurrence whose original start has passed is 409 `occurrence_past`.
- WR-04 FIX: every lead-only meeting write parses its body after `require_lead` (Any body + `model_validate` in the service/adapter, OpenAPI schema kept via `WithJsonSchema`, the Phase 5.4 pattern), so a member always gets 403 first; authz matrix rows with a junk body prove it.
- WR-05 FIX: MCP `upcoming_meetings` gets the raw JSON values (annotate `days`/`limit` so the SDK does not coerce: Any + JSON-schema int), `_strict_int` refuses bools, floats and strings; a test through `mcp.call_tool`.
- WR-06 FIX: `create_notes` on a cancelled series is 409 `meeting_cancelled` (D-35).
- WR-07 FIX: strict ints for `revision` and `duration_min` (a bool is 422).
- IN-01 FIX: length caps return the documented field codes (`invalid_meeting_title`, `meeting_too_long` with `field`).
- IN-02 FIX: `orphaned` counts only future data; docstring corrected.
- IN-03 FIX: a notes path clash retries with the `-<meeting_id>` suffix (or answers 409 `doc_path_taken`), never a 500.
- IN-04 FIX: a bad meeting `tz` reports `field: "tz"`.
- IN-05 FIX: docs — MCP-SETUP (a lead sees every meeting), CLAUDE.md prefs keys (`remind_24h`, `remind_15m`, `quiet_bypass`), CHANGELOG "next 7 days".
- IN-06 FIX: titles refuse newlines and control characters (`invalid_meeting_title`).
- IN-07 ACCEPT (notes visibility fixed at creation; the doc-note check matches exact text — documented).
- `invalid_occurrence_move` gains `extra.reason` (`past` | `collision` | `malformed`) for the UI (ui-features WR-04).

After A: OpenAPI export + codegen committed; full api suite + load test; ruff; alembic round trip.

## Fixer B — ui (07-REVIEW-ui-core.md, 07-REVIEW-ui-features.md), after A

**ui-core**
- WR-01 FIX: `?week` limited to years 2000..2099 (cleaned with `replace`), day keys built without `toISOString`; Next/Previous week disabled at the bounds.
- WR-02 FIX: `zonedMidnight` reuses `wallToUtc(key, '00:00', zone)` (Santiago/Havana tests).
- WR-03 FIX: lists group by the occurrence's start day in the viewer's zone; an occurrence in progress that started before the window shows first (Week: on today; Agenda: under today) with Join now; no heading for a day before the window.
- WR-04 FIX: `focusTriggerAfterClose={false}` on the Drawer and focus return from `afterOpenChange(false)`.
- WR-05 FIX: picker search text includes the other spellings (Kyiv/Kiev, Kolkata/Calcutta, etc. from a small alias map or the server list).
- IN-01 FIX (remove the dead fallback). IN-02 FIX (a "+1 day" marker when a range crosses the viewer's midnight, per UI-SPEC style). IN-03 FIX (subtitle names the zone actually used). IN-04 FIX (`?occ` id digits ≤ 15, else cleaned). IN-05 FIX (Create notes invalidates the docs tree tag). IN-06 FIX (one weekday/month table).

**ui-features**
- WR-01 FIX: rows and the My work card use `my_reason`; Going sends `reason: null`; a row's Can't opens with the saved reason.
- WR-02 FIX: `webcal_url` added to the DevTools `SECRET_KEYS`.
- WR-03 FIX: the Move modal prefills from `occ.start_local` (organizer zone wall time), not `Intl`.
- WR-04 FIX: the Move modal words `invalid_occurrence_move` by `extra.reason` (past / collision / malformed) and checks a past time on the client.
- WR-05 FIX: the bell uses `meeting.duration_min` / `occurrence.end` for Join and hides Join when `cancelled` or the occurrence is skipped/moved (WR-06 above); drop `BELL_JOIN_WINDOW_MS`.
- Info FIX: in-flight ref guard on Subscribe/Regenerate; preview "ended" and no past date in the next-dates list; `occurrence_past` copy for a started call ("This meeting has already started…") if the server distinguishes, else neutral; client length checks count code points; switches keep the saved state after save (no flip-back); necessity duplicate check removed. Info ACCEPT: the 60 s cached series on edit (stale_meeting catches it); screen-reader commit-on-blur (UAT item).

After B: full ui suite (not concurrently with api), lint, build.
