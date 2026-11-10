# Phase 7 — Code review R2 disposition (orchestrator, 2026-11-10)

R2 totals: api 0C/3W (WR-02 High)/7I · ui 0C/6W (WR-04 High)/7I. Every Warning is fixed; Info as marked. One fixer, api first, then ui (the ui uses the new `series_cancelled` field).

## api (07-REVIEW-R2-api.md)
- WR-01 FIX: `_HEADING_RE` linear (greedy line capture, strip closing `#`s in Python); the linear-time test gains heading, list and emphasis worst cases (each < 0.05 s at 10,000 chars).
- WR-02 FIX (High): at claim, series notices (`meeting_created`, series-scope `meeting_changed`) are stale only when the series is cancelled or the reader is no longer invited; occurrence-scope notices and reminders keep the occurrence check. Probe cases become tests.
- WR-03 FIX: if every meeting in a run failed, re-raise so the `scheduled_runs` attempt fails (at most 3 attempts per period, as today); log the first failure per run with its traceback (DB-only code, no Telegram call, no user text in the message), and a stuck meeting's warning at most once an hour (in-process); document in deploy/README "Meetings" how to see and clear a stuck cursor (a SQL read and the cursor row), never by editing `meeting_changes`.
- IN-01 ACCEPT: one 24 h reminder per occurrence (product rule; the change notice covers a move).
- IN-02 FIX: titles also refuse bidi controls (U+202A..U+202E, U+2066..U+2069) and other format characters (category Cf) — `invalid_meeting_title`.
- IN-03 FIX: a series time change reads "Meeting time changed" in the DM (and the bell, via `payload.change == "retimed"`).
- IN-04 FIX: CLAUDE.md wording — a member gets 403 for any well-formed JSON body; a missing or non-JSON body is the framework's 422 for everyone.
- IN-05 ACCEPT: `/mcp` paths carry tokens (`/mcp/t/<token>`); keeping `crit` is the safer side (documented in ARCHITECTURE known gaps).
- IN-06 FIX: `_next_occurrence` expands forward until the first start > now (bounded by the series end and a 400-day horizon), not a fixed 4-occurrence lookahead; the feed and list cap keep the occurrences nearest to now first (future before older past), then sort by start.
- IN-07 ACCEPT (harmless legacy handling).
- NEW for ui WR-05: `MeetingOccurrence` and `MeetingOccurrenceDetail` gain `series_cancelled: bool`. OpenAPI export + codegen.

## ui (07-REVIEW-R2-ui.md)
- WR-01 FIX: bell Join only when `meeting.occurrence` is present and active; a null occurrence means no Join (drop the series-length fallback and its test).
- WR-02 FIX: when the browser does not know `occ.tz`, the Move modal shows the zone warning and skips the client past check (the server's `extra.reason: past` decides).
- WR-03 FIX: an in-progress call that started on an earlier day, listed under today, shows its start with that day ("Sun 23:30 – 00:30"), never "+1 day" under today.
- WR-04 FIX (High): a lead can Skip a moved occurrence (future or not yet started); update the UI-SPEC Manage row.
- WR-05 FIX: answer controls hidden when `series_cancelled` (rows, card and Drawer).
- WR-06 FIX: bell reminders word the time from `meeting.occurrence.start`; a reminder whose occurrence is skipped/cancelled reads with the time struck or a "no longer on" line per UI-SPEC tone, no Join.
- IN-01 FIX: the previous-week view shows Sunday's still-running call.
- IN-02 FIX: per-switch latest-request-wins (ignore stale answers).
- IN-03 FIX: the length cut is grapheme-safe (`Intl.Segmenter` when available; code points otherwise).
- IN-04 FIX: copy says the exact bound.
- IN-05 FIX: preview with Ends before the first date shows the form error, not "(ended)".
- IN-06 FIX: the Drawer of a held occurrence on a cancelled series says so (one line).
- IN-07 FIX: remove the two impossible guards.

Gates after the fixes: OpenAPI + codegen committed; full api suite, load test, ruff, alembic round trip; full ui suite (not concurrent), lint, build.
