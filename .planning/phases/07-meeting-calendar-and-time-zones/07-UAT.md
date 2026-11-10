---
status: testing
phase: 07-meeting-calendar-and-time-zones
source: [07-01..07-20-SUMMARY.md, 07-REVIEW-FIX-api.md, 07-REVIEW-FIX-ui.md, 07-REVIEW-FIX-R2.md, 07-REVIEW-FIX-R3.md]
release: 20261110-114314-6c1afadd
started: 2026-11-10T17:45:00Z
updated: 2026-11-10T17:50:00Z
---

## Current Test

number: 2
name: Signed-in walk-through (lead)
expected: |
  The lead, signed in, sees /meetings (Week and Agenda), the New meeting form, the Drawer, RSVP, Settings → Meetings and the /github Meeting notices row, all usable at 320 px.
awaiting: the lead signs in to the in-app browser

## Tests

### 0. Deploy and cold start (main session)
expected: migrate 0019 → 0020 exits 0; api, worker, ui healthy; key pages 200.
result: pass
source: main session report — release 20261110-114314-6c1afadd built from main 6c1afadd after CI green; migrate 0020 (calendar) exit 0; docs-sync 1 created / 2 updated; api, worker, ui healthy; worker logs `email backend: resend`, `telegram: on`; /meetings, /roadmap, /tz, /docs 200; beacon count 0. Note: `alembic` prints SAWarnings about skipped reflection of the expression-based `uq_users_*_lower` indexes (harmless, same as 0019).

### 1. Public routes (automated, curl, 2026-11-10)
expected: health 200; zone list public and cached; a bad feed token is an empty 404 with no-store (GET and HEAD); meetings need auth.
result: pass
evidence: `/api/v1/health` 200; `/api/v1/meta/timezones` 200, `Cache-Control: public, max-age=86400`, team `Europe/Moscow`, 519 zones incl. Europe/Moscow, Europe/Kyiv and Europe/Kiev; `/api/v1/calendar/ulcal_<random>.ics` → 404 with 0 bytes, HEAD → 404 `cache-control: private, no-store`; `/api/v1/meetings` without auth → 401.

### 1b. /group12 time zone field at 320 px (in-app browser)
expected: the Time zone field is prefilled from the browser's zone, explains team deadlines stay on Moscow time, the page does not scroll sideways, and the picker finds renamed cities.
result: pass
evidence: field reads "America/Chicago (UTC-6) — Meeting times and reminders use this zone. Team deadlines stay on Moscow time."; scrollWidth 320 = clientWidth 320; typing `kyiv` offers "Europe/Kiev (UTC+2)" (R1 ui-core WR-05 fix).

### 2. Signed-in walk-through (lead)
expected: /meetings Week and Agenda in the viewer's zone with the organizer hint; New meeting (a test meeting with only the lead as attendee); the Drawer with RSVP; Create notes; Settings → Meetings switches and the reveal-once calendar link; My work Upcoming meetings card; /github Scheduled jobs shows Meeting notices done; all at 320 px with no side-scroll.
result: [pending — needs the lead signed in to the in-app browser]

### 3. «Созвоны» note (box shell)
expected: `$DC exec api python -m src.cli meetings-doc-note --as soadap` adds the note at the top of Docs `meetings` and creates `meetings/template`; a second run changes nothing.
result: [pending — the box shell is refused to this session (production reads); the lead runs it or approves it]

### 4. Real calendar clients (lead's hands)
expected: Settings → Meetings → Subscribe; Google, Apple and Outlook show the meetings in the right local time; a moved occurrence moves and a cancelled one shows cancelled after the client refreshes (Google can take hours); a revoked link answers 404.
result: [pending — lead]

### 5. Telegram (lead only)
expected: the lead (linked) gets a meeting DM in their own zone; with "15-minute reminder during quiet hours" on, the 15-minute reminder arrives during quiet hours; a DM still waiting at the start never arrives.
result: [pending — lead]

### 6. AI client
expected: MCP `whoami` shows `timezone`; `upcoming_meetings` answers "what calls do I have this week?" and is auto-approved.
result: [pending — lead]

### 7. Edge request (lead, edge owner)
expected: `/api/v1/calendar/` added to the shared Caddy edge's access-log redaction next to `/mcp/t/`; until then accepted risk AR-07.
result: [pending — lead]

## Summary

total: 9
passed: 3
issues: 0
pending: 6
skipped: 0

## Gaps

none so far
