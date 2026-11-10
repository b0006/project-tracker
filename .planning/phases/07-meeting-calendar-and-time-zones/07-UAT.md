---
status: complete
phase: 07-meeting-calendar-and-time-zones
source: [07-01..07-20-SUMMARY.md, 07-REVIEW-FIX-api.md, 07-REVIEW-FIX-ui.md, 07-REVIEW-FIX-R2.md, 07-REVIEW-FIX-R3.md]
release: 20261110-114314-6c1afadd
started: 2026-11-10T17:45:00Z
updated: 2026-11-10T19:40:00Z
---

## Current Test

[testing complete — the five lead-hands items skipped by the lead, 2026-11-10]

## How this UAT was run

- **Production** (release 20261110-114314-6c1afadd, main 6c1afadd): public routes with curl and the public `/group12` page in the in-app browser. No account was created on production and no production password was entered; the box shell is refused to this session ("Production Reads"), so box-side items go to the lead.
- **Signed-in flows** (the lead asked for a fake lead so the walk-through needs no one's hands): run against a **local copy of the same commit** (api + the one worker + Vite UI on localhost, fresh SQLite migrated to 0020, `python -m src.cli seed` demo users, `admin` promoted to lead with `set-role`), in the in-app browser, desktop and 320 px. Nothing touched production; the local servers and the DB were thrown away afterwards.

## Tests

### 0. Deploy and cold start (main session)
expected: migrate 0019 → 0020 exits 0; api, worker, ui healthy; key pages 200.
result: pass
source: main session — migrate 0020 exit 0; docs-sync 1 created / 2 updated; api, worker, ui healthy; `email backend: resend`, `telegram: on`; /meetings, /roadmap, /tz, /docs 200; beacon 0. Note: alembic prints SAWarnings about skipped reflection of the expression-based `uq_users_*_lower` indexes (harmless, same as 0019).

### 1. Public routes (production, curl)
result: pass
evidence: `/api/v1/health` 200; `/api/v1/meta/timezones` 200 `Cache-Control: public, max-age=86400`, team `Europe/Moscow`, 519 zones incl. Europe/Moscow, Europe/Kyiv, Europe/Kiev; a random `ulcal_` feed → 404 with 0 bytes, HEAD 404 `private, no-store`; `/api/v1/meetings` unauthenticated → 401.

### 2. /group12 time zone field at 320 px (production)
result: pass
evidence: prefilled "America/Chicago (UTC-6) — Meeting times and reminders use this zone. Team deadlines stay on Moscow time."; no side-scroll (scrollWidth 320); typing `kyiv` offers "Europe/Kiev (UTC+2)".

### 3. Lead creates a weekly meeting (local)
result: pass
evidence: `/meetings` empty state with New meeting; subtitle "Times in your zone: Moscow (UTC+3)" and the device-zone hint (device America/Chicago); choosing Type Sync fills 1 h + Weekly; zone defaults to Europe/Moscow; preview line "Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov"; Create meeting → the Week list shows Thu 12 Nov 20:00–21:00 Weekly sync, Sync tag, Join, Going / Maybe / Can't.

### 4. RSVP and the reason (local)
result: pass
evidence: Can't opens "Can't make Weekly sync on Thu 12 Nov?" with "Keep my answer" / "Send answer"; Send → "1 can't · 2 no answer"; Going by mouse → "1 going · 2 no answer"; Can't "Dentist" → Maybe → Can't again reopens with "Dentist" (R1 WR-01 keep-reason, end to end); Going clears it. Observation: the very first click on Can't right after the form Drawer closed only focused the button (Space then committed); not reproducible afterwards.

### 5. Occurrence Drawer, Create notes (local)
result: pass
evidence: `?occ=1:2026-11-12` Drawer shows kind, date, time, repeat line "Every Thu at 20:00 MSK · 1 h", organizer, Join, Copy link, your answer + reason, Agenda, Notes, Who's coming (Maybe · 1 Admin "Dentist"; No answer · 2), Manage (Edit series, Move, Skip, Cancel). Create notes → toast "Notes page meetings/2026-11-12-sync is ready.", the page exists under Созвоны with the backlink "Weekly sync on 2026-11-12 in the tracker" and the template headings.

### 6. Display in another zone (local)
result: pass
evidence: Settings → Profile → "Use it" (America/Chicago) → "Profile updated"; `/meetings` subtitle "Times in your zone: Chicago (UTC-6)", row "11:00–12:00 (your time) · 20:00 MSK" (the brief's rule), device hint gone.

### 7. Notices from the minute job (local)
result: pass
evidence: `meeting_notify` runs every minute (scheduled_runs `done` per UTC minute); create → exactly one `meeting_created` to each of the two teammates, none to the acting lead, after the 60 s debounce (RSVP/notes rows from the same meeting push the debounce); skip + restore within the minute → no notice (coalesced); series cancel → exactly one `meeting_cancelled` each; ledger variants `c6` / `c9`. Bell payload carries `meeting {title, call_url, tz, recurrence, duration_min, cancelled, occurrence {status,start,end}}` and no call link inside `payload`. Notes on a cancelled series → 409.

### 8. Skip / Restore (local)
result: pass
evidence: confirm "Skip Weekly sync on Thu 19 Nov? … you can restore it before it starts." with Keep it / Skip occurrence → "Occurrence skipped. Attendees get a notice in a minute.", Drawer "Skipped … This occurrence is skipped."; Restore → "Occurrence restored.".

### 9. Settings → Meetings and the calendar feed (local)
result: pass
evidence: card with "Remind me a day before", "Remind me 15 minutes before", "Send the 15-minute reminder during quiet hours" (quiet hours 22-09 named); Subscribe → "Your calendar link" with Copy link (focused), Add to Google Calendar, Open in Apple Calendar, Outlook steps, "I've copied the link"; the link is gone from the DOM after close. The feed: 200 `text/calendar; charset=utf-8`, `private, no-store`, HEAD 200, CRLF, longest line 59 bytes, `X-WR-CALNAME:ulbi group 12`, `REFRESH-INTERVAL PT1H`, one VEVENT per occurrence (`UID:meeting-1-2026-11-12@ulbi.soadap.com`, `DTSTART:20261112T170000Z`, `SUMMARY`, `LOCATION` = call link, `STATUS:CONFIRMED`, `SEQUENCE:0`); no ATTENDEE / ORGANIZER / names / emails / reasons.

### 10. /github Scheduled jobs (local)
result: pass
evidence: "Meeting notices — every minute: changes, reminders and can't alerts — Done 2026-11-10T18:37Z".

### 11. 320 px (local)
result: pass (Phase 7 surfaces)
evidence: no side-scroll on `/meetings` Week and Agenda, the Drawer (full width 320), My work (Upcoming meetings card shown); Settings → Profile (zone) and Meetings cards fit (right edge 295). The Settings page as a whole scrolls to 432 px because of the older **Avatar color** ("Reset to auto") and **API tokens** cards — pre-existing, not Phase 7 (follow-up). The calendar reveal modal is 304 px wide.

### 12. «Созвоны» note (production box)
expected: `$DC exec api python -m src.cli meetings-doc-note --as soadap` adds the note to Docs `meetings` and creates `meetings/template`; a second run changes nothing (verified locally by `seed`/tests).
result: skipped — by the lead (2026-11-10); the lead (box shell refused to this session)

### 13. Real calendar clients
result: skipped — by the lead (2026-11-10); the lead (Google / Apple / Outlook subscription; Google refreshes in hours)

### 14. Telegram meeting DM and the 15-minute bypass
result: skipped — by the lead (2026-11-10); the lead (only the lead's own Telegram; reminders need a meeting in the next 24 h)

### 15. AI client `upcoming_meetings` / `whoami.timezone`
result: skipped — by the lead (2026-11-10); the lead (covered by tests through `mcp.call_tool`)

### 16. Edge log redaction for `/api/v1/calendar/`
result: skipped — by the lead (2026-11-10); the lead as edge owner (accepted risk AR-07 until then)

## Summary

total: 17
passed: 12
issues: 0
pending: 0
skipped: 5

## Gaps

none in Phase 7. Follow-up outside the phase: the Settings page side-scrolls at 320 px because of the Avatar color and API tokens cards (pre-existing).
