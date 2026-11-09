# Phase 7: Meeting Calendar and Time Zones - Research

**Researched:** 2026-11-09
**Domain:** per-user IANA zones (stdlib `zoneinfo`), recurrence across DST, a scheduled-runs notify job feeding the bell and the Phase 6 Telegram outbox, a tokenized public ICS feed, one MCP read tool, Docs notes pages
**Confidence:** HIGH for the codebase seams and the stdlib/Intl behaviour (probed this session); MEDIUM for calendar-client behaviour (Google/Apple/Outlook: secondary sources plus a human UAT item)

<user_constraints>
## User Constraints (from CONTEXT.md)

Copied verbatim from `07-CONTEXT.md` (Phase Boundary, Implementation Decisions D-01..D-40, Claude's Discretion, Deferred Ideas). Where this research finds a decision wrong or unsafe it does **not** edit it here; it raises a numbered assumption A1..A22 in `## Assumptions Log` with evidence and the proposed correction.

### Phase Boundary (incl. Out of scope)

Two slices that ship together:

1. **Per-user time zones (PROF-TZ-01, PROF-TZ-02).** Every user has an IANA zone, used only for display and personal reminders. Team rhythm (cycles, the Friday job, the daily deadline, the daily reminder, quiet hours) stays on `TEAM_TZ`.
2. **A lead-run meeting calendar (CAL-01..CAL-07).** Meetings with recurrence and exceptions, RSVP, a Calendar page and a My work card, notices and reminders over the bell and Telegram from one worker job, a tokenized ICS subscription, one MCP read tool, and Docs notes pages per occurrence.

**Out of scope:** members creating or editing meetings; RRULE in the ICS feed (occurrences only, D-27); two-way calendar sync, CalDAV, or reading anyone's external calendar; free/busy or "find a time" suggestions; video-call creation (the link is pasted); per-user quiet hours or quiet hours in the user's own zone (D-24: Phase 6's team window is reused unchanged); recurrence beyond once / weekly / biweekly (no monthly, no "every 3–4 weeks": a 1:1 on that rhythm is created as a one-off each time); attendance statistics, streaks or "missed N calls" badges (no per-person scores, the same rule as the team views); MCP write tools for meetings or RSVP; email delivery of meeting notices; changing `TEAM_TZ`-based team logic to the user's zone.

### Locked Decisions (Implementation Decisions)

#### User time zone (PROF-TZ-01, PROF-TZ-02)

- **D-01: Column.** `users.timezone` TEXT NULL (plain `op.add_column`, nullable, no batch). NULL means "the team default" (`settings.TEAM_TZ`, Europe/Moscow), so existing rows need no backfill and a `TEAM_TZ` change moves every default user with it. Every read surface returns the **effective** zone as a non-null string plus `timezone_is_default: bool`, so the UI never hard-codes MSK.
- **D-02: Validation, one place.** A pure `core/timezones.py`: `normalise_zone(value) -> str` accepts only a name in `zoneinfo.available_timezones()` (exact, case-sensitive, at most 64 characters, ASCII only checked first), refusing `localtime`, `Factory`, empty strings, POSIX-style specs and offsets like `UTC+3` (all 422 `invalid_timezone`, extra `field: "timezone"`). Setting the zone equal to `TEAM_TZ` stores NULL (back to default). A `null` in a write body resets to the default. The researcher confirms that the api image has the zone database (`tzdata` wheel or the OS package) and that `Europe/Kyiv` and the other names `Intl.supportedValuesOf('timeZone')` returns in current Chrome/Safari/Firefox are accepted; any browser name the server lacks is refused with the same 422, and the UI's picker only offers names the server will take (D-05).
- **D-03: Where it is set.**
  - `/group12` registration: `POST /auth/register` gains optional `timezone` (absent or null = default). The form shows a searchable Select prefilled with `Intl.DateTimeFormat().resolvedOptions().timeZone` (if the server list has it, else empty = team default).
  - Settings → Profile: the same picker, saved through the existing profile update (`user_service.update_profile`, no password proof needed: it is not a contact).
  - Users page: the lead sets it in a row action (extend the existing contact modal or a small "Time zone" modal, UI-SPEC decides) through `PATCH /users/{id}` (`require_lead` first, as today).
  - Every change goes through `user_service` and is attributed (`updated_by` style the service already uses; no ticket event, no notification).
- **D-04: Exposure.** `/auth/me` gains `timezone` and `timezone_is_default`. MCP `whoami` gains `me.timezone` (and the team default as `team_timezone`). Team-visible user rows (roster, pickers) may carry `timezone` (it is not sensitive and helps "what time is it for Olya"); email stays owner+lead only as today. The CLI `create-user` takes an optional `--timezone`.
- **D-05: Picker data.** The UI builds the option list from `Intl.supportedValuesOf('timeZone')` intersected with a server list (`GET /meta/timezones`, any signed-in user and the public registration page: a static, cacheable list of names and current UTC offsets; the planner may instead ship the list in `GET /auth/options` for the public page). Options show "Europe/Moscow (UTC+3)", searchable by city and by offset. The browser zone goes first.
- **D-06: Team logic stays on `TEAM_TZ`.** `cycle_calendar`, `friday_drafts`, `daily_reminder`, the daily `day`/`on_time`, stuck days, the Telegram quiet hours and `last active` keep `TEAM_TZ`. Only meeting display, the Calendar page, the My work card, MCP `upcoming_meetings`, meeting notice wording and the reminders' wording use the viewer's or recipient's zone. A test asserts the daily deadline and the cycle key do not change for a user whose zone is `America/New_York`.
- **D-07: Display rule.** A meeting time renders in the viewer's zone; when the organizer's zone differs it adds the organizer's wall time as a hint: `Thu 20:00 (your time) · 20:00 MSK`. When the zones match, only `Thu 20:00`. The zone label is the `Intl` short name when it is an abbreviation (`MSK`, `CET`), else the city part of the IANA name (`Yekaterinburg`). Dates in a different day than the organizer's are shown with the weekday on both sides (`Fri 02:00 (your time) · Thu 20:00 MSK`). The UI formats with `Intl` from UTC ISO strings the API returns; the API also returns the organizer's local start string so MCP and the UI agree.

#### Meetings (CAL-01)

- **D-08: Who.** Only a lead creates, edits, cancels, skips or moves an occurrence, and creates notes (`require_lead(actor)` first in `meeting_service`, before the meeting is looked up or the body validated). Members (and leads) read and RSVP. The authz matrix gets a member row for every lead route (403 `forbidden`), and the forced-change matrix a row for every new route.
- **D-09: Visibility.** A member sees the meetings they are an attendee of (audience `team` = every active non-system user; `selected` = the listed people). A lead sees every meeting. A meeting the caller may not see answers 404 `not_found` (never 403), like lead-only Docs pages. 1:1s are therefore visible only to the two people and the leads.
- **D-10: Fields** (`meetings` table): `id`; `title` (1–120 chars after trim, 422 `invalid_meeting_title`); `kind` enum `intro | sync | retro | demo | rehearsal | one_on_one | other` (422 `invalid_meeting_kind`); `tz` (the organizer's IANA zone at creation, editable in the form, default the lead's own zone; validated by D-02); `start_local` (naive local date-time of the first occurrence in `tz`, minute precision); `duration_min` (5–480, 422 `invalid_meeting_duration`); `recurrence` `once | weekly | biweekly`; `until_date` (local date, optional, not before the first occurrence's date, 422 `invalid_recurrence`); `audience` `team | selected`; attendees in `meeting_attendees(meeting_id, user_id)` for `selected` (1–50 active non-system users, 422 `invalid_attendees` with extra `ids`); `call_url` (optional, `https://` only (or `http://` refused), ≤ 500 chars, 422 `invalid_call_url`; never fetched); `agenda_md` (≤ 10,000 chars, 422 `meeting_too_long` with `field`); `doc_path` (optional standing Docs page, must resolve to a page the organizer can see, 422 `unknown_doc`); `organizer_id` (the creating lead); `revision` (edits need the loaded `revision`: 409 `stale_meeting` with `revision`, 422 `revision_required`); `cancelled_at`/`cancelled_by` (cancel = soft, the series is kept for history and the ICS feed's cancellation); `created_at`, `updated_at`, `updated_by`.
- **D-11: Writes are attributed.** Every meeting write goes through `meeting_service` and records `updated_by`; an append-only `meeting_changes` row (`meeting_id`, `actor_id`, `kind` `create | edit | cancel | skip | move | restore | notes`, `occurrence_date` nullable, `payload_json` with the changed fields' before/after, `created_at`) is written in the same transaction. That row is also the notices' source (D-20). DB triggers make it append-only, mirrored in `tests/conftest.py`. Not `activity_events` (those are ticket events), no `log_event`.
- **D-12: Edits apply to the series.** A PATCH changes every occurrence (past ones only change how history reads). "This occurrence only" is a move or skip exception (D-14). Changing the start weekday, time or recurrence re-keys occurrences: exceptions, RSVPs and notes stored for dates that no longer occur are kept but inactive (not shown, not exported); the edit preview (UI) warns "N answers and M exceptions no longer match" — the API returns `orphaned: {rsvps, exceptions}` counts in the PATCH answer.

#### Recurrence and DST (CAL-02)

- **D-13: Stored in the organizer's zone, expanded in UTC.** A pure `core/recurrence.py` expands a meeting into occurrences within a UTC window: for each local date (`start_local.date()` + k·7 or k·14 days, up to `until_date`), the local wall time `start_local.time()` is attached in `ZoneInfo(tz)` and converted to UTC. So a 20:00 Europe/Berlin weekly stays 20:00 Berlin across the October/March changes (and moves in UTC). Nonexistent local times (spring-forward gap) use `fold=0` normalised forward (20:30 in a gap becomes the first valid instant after it; the researcher confirms the stdlib behaviour and the test pins it); ambiguous times (fall-back) use `fold=0` (the first). The **occurrence key** is the occurrence's original local date (`YYYY-MM-DD`), stable across a move.
- **D-14: Exceptions.** `meeting_exceptions(meeting_id, occurrence_date, action skip|move, start_local (for move), duration_min (optional for move), created_by, created_at)`, PK `(meeting_id, occurrence_date)`. A skip removes the occurrence (shown struck-through as "Skipped" in the lead's view, hidden for members, `STATUS:CANCELLED` in ICS); a move gives it a new local start (in the meeting's `tz`) that may fall on another date, and may not collide with another occurrence's start (422 `invalid_occurrence_move`). Restoring (delete the exception) is allowed. An exception for a date that is not an occurrence is 422 `unknown_occurrence`. Exceptions for past occurrences are refused (409 `occurrence_past`).
- **D-15: Tests.** Table tests across DST for `Europe/Berlin`, `America/New_York`, `Australia/Sydney` (southern hemisphere) and `Asia/Kolkata` (no DST, half-hour offset) plus `Europe/Moscow`; weekly and biweekly; `until_date` inclusive; a move across a DST boundary; a skip; a window that starts mid-series; an occurrence exactly at the window edge; expansion capped (at most 500 occurrences per call, a window at most 366 days, 422 `invalid_range`).

#### Views (CAL-03)

- **D-16: Reads.** `GET /meetings?from=&to=` (UTC ISO or local dates; default today − 1 day .. + 14 days, at most 92 days, 422 `invalid_range`) returns the occurrences the caller may see, sorted by start, each with `meeting_id`, `occurrence_date`, `start` / `end` (UTC ISO), `start_local` and `tz` (the organizer's), `title`, `kind`, `call_url`, `status` (`scheduled | moved | skipped` (skipped only for leads) | `cancelled` (series cancelled, shown for 7 days after)), `my_rsvp`, `rsvp_counts {going, maybe, cant, none}`, `notes_path`, `doc_path`. `GET /meetings/{id}` returns the series (fields, attendees, the next 10 occurrences, revision). `GET /meetings/{id}/occurrences/{date}` returns one occurrence with the attendee list and each RSVP (for everyone who can see the meeting: who is coming is team-visible, reasons too, since the organizer asked people to warn in advance — D-18).
- **D-17: UI.**
  - `/meetings` (sidebar item "Meetings", `CalendarOutlined`, after "Daily", lazy page): two tabs, **Week** (Mon–Sun of the viewer's week in the viewer's zone, a list per day, ← → week navigator, "This week") and **Agenda** (the next 30 days as a flat list grouped by date). Each row: time (D-07 rule), title, kind tag, the call link button ("Join"), my RSVP control, counts. A row opens a Drawer with the occurrence: agenda (sanitised Markdown), attendees with RSVPs and reasons, notes link or the lead's **Create notes**, the lead's **Edit series**, **Move this occurrence**, **Skip this occurrence**, **Cancel meeting**. No grid calendar (it would not survive 320 px); no page side-scroll at 320 px.
  - The lead's form (Drawer or Modal, `New meeting` button on the page for leads only): title, kind, date + time + zone (zone defaults to the lead's), duration (preset 15/30/45/60/90 + custom), recurrence (Once / Weekly / Every 2 weeks) with optional end date, attendees (Whole team / Selected people with a multi-select), call link, agenda (the existing `MarkdownEditor`, `attachments={false}`), linked Docs page (optional path picker). A live preview line: "Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov".
  - My work: an **Upcoming meetings** card (the next 3 in 7 days: time in my zone, title, Join, my RSVP), with "All meetings" linking to `/meetings`; hidden when there are none.
  - Bell: a meeting notice opens `/meetings?occ=<meeting_id>:<date>` (the Drawer).
  - Settings: a **Meetings** card (reminder switches D-23 and the calendar subscription D-26) next to the Telegram card.
- **D-18: RSVP (CAL-04).** `PUT /meetings/{id}/occurrences/{date}/rsvp {response: going|maybe|cant, reason?}` by any attendee (not an attendee → 404 per D-09 if they cannot see it, 409 `not_an_attendee` for a lead who sees it but is not invited), for a future or in-progress occurrence only (409 `occurrence_past`). `reason` ≤ 300 chars, optional for every response (the UI asks for it on "Can't": "Let the organizer know why (optional)"). Stored in `meeting_rsvps(meeting_id, occurrence_date, user_id, response, reason, updated_at)`, PK of the three. Clearing = `DELETE` the same path. An RSVP of "can't" or a change from going to can't within 24 h of the start puts one `meeting_rsvp` bell notice in front of the organizer (through the D-20 job, deduped per user and occurrence and response). The lead sees who is coming in the Drawer (Going / Maybe / Can't with reasons / No answer). Counts only on the row, no per-person attendance history.
- **D-19: Notes (Docs).** `POST /meetings/{id}/occurrences/{date}/notes` (lead): creates the team Docs page `meetings/<occurrence local date>-<kind>` (e.g. `meetings/2026-11-12-sync`; a 1:1 adds the attendee usernames: `meetings/2026-11-12-one_on_one-olya`, the planner settles the slug rule with `invalid_doc_path`) from the body of `meetings/template` through `docs_service` (attributed to the lead, a normal first version, visibility `team`, or `lead` for a `one_on_one`), with a first line linking back to the occurrence (`/meetings?occ=…`) and the meeting title and date filled into the template's heading. It stores `notes_path` on a `meeting_occurrence_notes(meeting_id, occurrence_date, doc_path)` row. Idempotent: an existing page at that path is linked, not overwritten (answer says `created: false`). A missing template is 409 `notes_template_missing`. No network call. The Docs page shows the backlink through the first line only (no Docs schema change).

#### Notifications (CAL-05)

- **D-20: One worker job, claimed in `scheduled_runs`.** A new DB job `meeting_notify` in `JOBS` (after `daily_reminder`, before `prune`; `docs_sync` stays last), period = the UTC minute (`2026-11-12T16:45Z`), so it runs once a minute and a restart or a second claim never runs a minute twice. Each run, in one transaction:
  1. **Change notices:** reads `meeting_changes` rows not yet processed (a watermark in a one-row `meeting_notify_state`, like Phase 6's `notify_watermark`, or a `processed_at` column; the planner picks) that are older than a 60-second debounce, coalescing several edits of the same meeting into one notice per recipient; writes `meeting_created` / `meeting_changed` (moved: the time or date changed, series or one occurrence) / `meeting_cancelled` (series cancelled or one occurrence skipped) bell notices to every attendee except the actor. Title, agenda or link edits notify nobody (no spam); a pure time-of-day or date change is a `meeting_changed`. Notices for an occurrence already over are dropped.
  2. **Reminders:** for every occurrence starting within the next 24 h + 1 minute, for each attendee whose switch is on (D-23) and whose RSVP is not "can't": a `meeting_reminder` notice (payload `lead: "24h" | "15m"`) once `now >= start - 24h` (respectively `- 15m`) and `now < start`. Catch-up: after downtime, a due reminder is still sent while the occurrence has not started; the 24 h one is skipped when the 15 min one is already due (only the nearer one goes out); nothing for an occurrence that has started.
  3. **RSVP alerts** for the organizer (D-18).
  All writes go through `notification_service.notify_user` (D-21). **Dedupe:** a ledger `meeting_notices(user_id, meeting_id, occurrence_date, kind, variant, created_at)` with `UNIQUE(user_id, meeting_id, occurrence_date, kind, variant)` (variant `24h` / `15m` / the new start for a move / the response for an RSVP alert) written in the same transaction with `INSERT … ON CONFLICT DO NOTHING`: a notice is written only when its ledger row is new, so a re-run, a catch-up or a crash between minutes never doubles. Idle-safe: with no traffic and no meetings the job writes only its `scheduled_runs` row; prune removes old `scheduled_runs` minute rows and ledger rows older than 30 days (extend `prune`). Pure scan budget: at most the occurrences of the next 25 h.
- **D-21: Bell notices.** `EVENTLESS_REASONS` gains `meeting_created`, `meeting_changed`, `meeting_cancelled`, `meeting_reminder`, `meeting_rsvp` (each ≤ 20 chars to fit `reason String(20)`). The `notifications` CHECK `ck_notifications_event_or_reminder` is widened in the 0020 migration by the same batch rebuild 0019 used (notifications only, keeping AUTOINCREMENT and restoring `sqlite_sequence`, the guard test 0019 added must still pass), and `notifications` gains nullable `meeting_id` (FK meetings ON DELETE SET NULL) and `payload_json` (JSON NULL: occurrence date, old/new UTC start, lead, response) inside that rebuild. `notify_user` gains optional `meeting_id` / `payload` keyword arguments. `test_layering.py`'s CHECK mirror moves to the new migration. The invariant text in CLAUDE.md ("`notify_user` is the only other writer, only for event-less reasons") gains the five reasons. The bell renders each reason ("Weekly sync moved to Thu 13 Nov 20:00 (your time)", "Retro in 15 minutes · Join", "Olya can't make Thursday's sync: …") in the recipient's zone.
- **D-22: Telegram DMs through the Phase 6 channel.** `TELEGRAM_REASONS` gains the five meeting reasons; the fan-out queues `dm` rows from the bell exactly as for other reasons (DMs come from the bell, never directly), for linked users with DMs on (`may_get_dms`), and `telegram_format` renders a meeting line (title wrapped/escaped, time in the recipient's zone, the Join link when `call_url` is set). The digest, the 1-per-minute interval and `TELEGRAM_DM_MAX_AGE` apply unchanged, plus: a meeting DM whose occurrence has started is failed `expired` at claim (a reminder after the start is noise). No new Telegram call path, no change to the poll.
- **D-23: Per-user switches.** `users.meeting_remind_24h` BOOL NOT NULL DEFAULT true, `users.meeting_remind_15m` BOOL NOT NULL DEFAULT true, `users.meeting_15m_quiet_bypass` BOOL NOT NULL DEFAULT true (plain `add_column` with `server_default`). The two reminder switches turn the reminder off on every channel (bell and Telegram). Change notices (created/moved/cancelled) are not switchable (they are the point). `GET`/`PUT /meetings/prefs` (own, any signed-in user) or the profile update (planner's call; prefer a dedicated small route so the Settings card saves on toggle). Exposed in `/auth/me` under `meeting_prefs`.
- **D-24: Quiet hours.** The meeting DMs respect Phase 6's quiet hours as they are today (`TELEGRAM_QUIET_HOURS` in `TEAM_TZ`, the team window; Phase 6 has no per-user window and this phase does not add one), with one exception: a `meeting_reminder` with `lead: "15m"` for a user with `meeting_15m_quiet_bypass` on is queued due now, not at the end of the quiet window, and is not re-held at claim. The bell is never held. A per-user quiet window in the user's own zone is a deferred idea.
- **D-25: No spam.** One notice per recipient per occurrence per kind/variant (D-20 ledger); edits within the debounce coalesce; the actor is never notified of their own change; a skipped or cancelled occurrence gets no reminder; an attendee who answered "can't" gets no reminder; a user removed from the attendees gets one `meeting_cancelled` for the occurrences they lose (within 14 days), never reminders after.

#### Calendar subscription (CAL-06)

- **D-26: Token.** `calendar_feeds(user_id PK FK users, token_sha256 UNIQUE, created_at, last_fetched_at NULL)`. `POST /calendar/feed` (own, signed-in) creates or regenerates the token (256-bit, URL-safe, prefix `ulcal_`), stores only its sha256, revokes the old one atomically, and returns the URL **once** (`https://<host>/api/v1/calendar/<token>.ics` plus a `webcal://` variant); `DELETE /calendar/feed` revokes; `GET /calendar/feed` says `{active, created_at, last_fetched_at}` (never the token). A lead password reset and a deactivation revoke the feed too (same places that revoke API tokens). Settings → Meetings shows "Subscribe" (Generate → a reveal modal with Copy and "Add to Google Calendar" / "Apple Calendar" instructions, destroyed on close), then "Active since … · last fetched …" with Regenerate and Revoke.
- **D-27: Feed.** `GET /api/v1/calendar/{token}.ics` is **public** (added to the CLAUDE.md public-route list; hidden from OpenAPI or included as a `text/calendar` route, planner's call), rate-limited per IP (`CALENDAR_FEED_RATE_LIMIT`, e.g. 60/hour) and per token; an unknown, revoked or deactivated-owner token is 404 with no body detail (no oracle), compared by hash lookup. It answers `text/calendar; charset=utf-8`, `Cache-Control: private, no-store`, with a VCALENDAR (`PRODID:-//ulbi-project-group-12//tracker//EN`, `VERSION:2.0`, `CALSCALE:GREGORIAN`, `METHOD:PUBLISH`, `X-WR-CALNAME:ulbi group 12`, `REFRESH-INTERVAL;VALUE=DURATION:PT1H`, `X-PUBLISHED-TTL:PT1H`) holding one VEVENT per occurrence the owner attends (window: 30 days back to 180 days ahead): `UID:meeting-<id>-<occurrence_date>@ulbi.soadap.com` (stable across moves), `DTSTAMP`, `DTSTART`/`DTEND` in UTC (`…Z`) — the brief's "UTC with TZID" is settled as UTC `Z` form, which every client imports; no VTIMEZONE needed — `SUMMARY`, `DESCRIPTION` (agenda as plain text, cut to 2,000 characters, plus the tracker link), `URL` and `LOCATION` (the call link), `STATUS:CONFIRMED`, or `STATUS:CANCELLED` for skipped or cancelled occurrences still in the window, `SEQUENCE` (bumped per change of that occurrence, derived from `meeting_changes`). Text escaped per RFC 5545 (`\\`, `\;`, `\,`, newline), lines folded at 75 octets (UTF-8 safe), CRLF endings. No attendee list, no emails, no usernames, no RSVPs, no other account data. Written by a pure `core/ics.py`; a fixture test parses the output with the `icalendar` package if it is already a dependency, else a strict hand parser in tests (supply-chain rule: no new runtime dependency for ICS). `last_fetched_at` is updated at most once an hour (no write per fetch).
- **D-28: Works with Google, Apple, Outlook.** The verify step subscribes from a real client is a human UAT item (live, after deploy). Automated: a golden-file test of the output and a line-length/CRLF/escaping property test.

#### MCP (CAL-07)

- **D-29: One tool.** `upcoming_meetings(days=7, limit=10)` (read-only; `days` 1–31, `limit` 1–50, strict ints): the token owner's next occurrences (D-09 visibility), each with `start` in the owner's zone (`Thu 12 Nov 20:00 Europe/Moscow`), the organizer's wall time when the zones differ, UTC ISO, title and agenda wrapped in `untrusted()`, kind, call link (wrapped), my RSVP, counts, notes path. `_actor(db)` first. No MCP write for meetings or RSVP. `whoami` gains `timezone` (D-04).
- **D-30: Cap.** MCP goes 36 → 37: a new ADR (nominal 0025, "Meeting calendar: occurrences in the organizer's zone, one notify job, tokenized ICS, MCP cap 37") raises ADR 0022's cap from 36 to 37 with the reason "reading your next calls from an AI client is a daily need the REST-only route would push to the UI; one read tool, no writes". `test_mcp.py` locks the 37 names and `len(names) <= 37`; `_docs/MCP-SETUP.md` documents it in Russian under a new «Созвоны» section and adds it to the auto-approve list (read-only); `test_mcp_setup_doc.py` passes; CLAUDE.md MCP bullet and ARCHITECTURE MCP row updated.

#### Docs seed

- **D-31: «Созвоны» note.** The production Docs page `meetings` (lead-written, hand-kept schedule) is kept as is; it gains a short note at the top: «Расписание созвонов теперь в трекере: [/meetings](/meetings) — время показывается в вашем часовом поясе.» Delivered by an idempotent CLI command `python -m src.cli meetings-doc-note --as <lead>` (through `docs_service`, a new version attributed to the lead, a no-op when the note is already present, refused when the page is missing with a plain message), run on the box after the deploy (the deploy runbook gains the command, like the ТЗ import). Dev seed: `seed` creates `meetings` and `meetings/template` pages when missing so Create notes works locally.

#### Authorization and invariants

- **D-32:** Lead-only: create, edit, cancel, skip, move, restore, create notes. Any active user: read (D-09 visibility), RSVP (attendee), own prefs, own feed. Public: the ICS feed (token only). `get_current_user` everywhere (forced-change gate). Member rows in `test_authz_matrix.py` for every lead route; `test_forced_change.py` rows for every new route; a D-09 visibility sweep (like `test_docs_visibility.py`) over every meeting read path (REST, MCP, ICS).
- **D-33: Must not change.** Every write goes through services and is attributed (D-11); a member cannot create meetings (D-08, matrix); no network call inside a transaction (nothing here calls the network; the Telegram send stays in the Phase 6 sender with no session open); exactly one worker (the job is a `JOBS` entry; nothing in the FastAPI lifespan); adapters commit, services flush; the system user is excluded by `is_system` from attendees, `team` audiences, reminders and pickers; no batch on `tickets` or `comments` (0020 touches `users` with plain `add_column` and rebuilds only `notifications`).
- **D-34:** `meeting_changes` and the notice ledger are not ticket events: no `log_event`, no `activity_events` rows. Meeting text is people-written: MCP wraps it, the UI renders Markdown sanitised, the ICS escapes it, the DM escapes HTML.

#### Error codes (contract)

- **D-35:** 422 `invalid_timezone`, `invalid_meeting_title`, `invalid_meeting_kind`, `invalid_meeting_duration`, `invalid_recurrence`, `invalid_attendees` (`ids`), `invalid_call_url`, `meeting_too_long` (`field`), `unknown_doc`, `invalid_range`, `unknown_occurrence`, `invalid_occurrence_move`, `invalid_rsvp`, `revision_required`; 409 `stale_meeting` (`revision`), `meeting_cancelled` (writes on a cancelled series other than restore), `occurrence_past`, `not_an_attendee`, `notes_template_missing`; 404 `not_found`. Each gets UI copy in `getErrorCode.ts`.

#### Docs, tests, hygiene

- **D-36:** Migration `0020_calendar.py` (nominal; down `0019_daily`): `users` columns (D-01, D-23), `meetings`, `meeting_attendees`, `meeting_exceptions`, `meeting_rsvps`, `meeting_occurrence_notes`, `meeting_changes` (+ append-only triggers), `meeting_notices`, `calendar_feeds`, the `notifications` rebuild (D-21). Upgrade and downgrade on a DB with tickets (FTS still works), the AUTOINCREMENT guard, one head, `alembic check` clean, deploy-safe with the 0019 release's code (new tables and nullable/defaulted columns; the widened CHECK accepts everything old code writes).
- **D-37:** Docs: ARCHITECTURE (the meeting component, data model, a request flow "lead creates a meeting → notice → reminder → DM", the ICS route in the public list, the job order), CLAUDE.md (a Meetings bullet, a Time zones line, public routes, invariants for the five reasons, MCP 37, next migration `0021`, key file paths), `_docs/MIGRATIONS.md`, `_docs/MCP-SETUP.md`, `.env.example` (`CALENDAR_FEED_RATE_LIMIT`, `MEETING_NOTIFY_ENABLED` default true), `deploy/README.md` (the `meetings-doc-note` command; no new secret), CHANGELOG, the ADR and its index row, `docAnchor.cases.json` case for the new ADR page. OpenAPI export + codegen, both committed.
- **D-38: Backend tests.** `core/timezones` (accepts every Intl name the picker offers in a fixture list; refuses offsets, `localtime`, junk, too long, non-ASCII); `core/recurrence` (D-15); `core/ics` golden + escaping/folding; meeting service CRUD, revision, cancel, exceptions, re-keying `orphaned` counts; visibility sweep; RSVP rules; notes idempotency and template missing; the notify job (each kind; debounce/coalesce; dedupe on re-run, on two claims, after a crash between ledger and commit; catch-up after downtime; 24 h skipped when 15 m due; nothing after start; can't → no reminder; switches; removed attendee gets one cancel; system user never); Telegram fan-out picks the five reasons, quiet-hour hold and the 15 m bypass, `expired` after the start; ICS route (public, 404 for unknown/revoked/deactivated, rate limit, only the owner's meetings, no account data, cancelled occurrences); `/auth/me`, `whoami`, registration and profile and lead PATCH with `timezone`; team logic unchanged for a non-MSK user (D-06); authz and forced-change matrices; MCP name lock and untrusted wrapping; migration up/down.
- **D-39: UI tests** (vitest, existing conventions): the time display rule (D-07: same zone, different zone, different day), the zone picker (prefill from `Intl`, search, unknown browser zone), the week/agenda lists, the RSVP control and reason prompt, the lead form validation and preview line, the Drawer's lead actions hidden for members, the My work card, the Settings Meetings card (switches, feed reveal once), the bell copy for the five reasons, the error copy map. Layout at 320 px is a verifier/UAT item.

#### Merge-time

- **D-40:** The numbers `0020` and `0025` and the count `37` appear only where the plans list them (migration file name and `down_revision`, the test that pins the head, ADR file and README row, `docAnchor` case, `test_mcp.py`, CLAUDE/ARCHITECTURE/CHANGELOG lines). The last plan writes a "rebase and renumber" checklist. STATE.md is left to the merge (like the other lanes).

### Claude's Discretion

- Exact table and column names beyond those fixed above, the watermark vs `processed_at` choice (D-20), whether prefs live under `/meetings/prefs` or the profile update (D-23), whether the zone list ships in `/auth/options` or `/meta/timezones` (D-05), the slug rule for 1:1 notes paths (D-19), Drawer vs Modal for the form, and the split into plans and waves.

### Deferred Ideas (OUT OF SCOPE)

- A per-user quiet window in the user's own zone (D-24).
- RRULE export with VTIMEZONE; two-way sync; CalDAV.
- "Every 3/4 weeks" and monthly recurrence; RSVP "for all upcoming".
- Email reminders; members proposing meetings; meeting templates per kind.
- An MCP RSVP tool.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PROF-TZ-01 | Every user has an IANA zone (`users.timezone`, validated against `zoneinfo`), default `TEAM_TZ`; set at `/group12`, Settings → Profile, Users page | Q1 (zone data in the image, accepted set), Q9 (registration, `update_profile`, `PATCH /users/{id}`, `/auth/me`), Pattern 1 |
| PROF-TZ-02 | Zone in `/auth/me` and MCP `whoami`; meeting times in the viewer's zone with the organizer's as a hint; team logic stays on `TEAM_TZ` | Q9, A8 (Intl short names never give `MSK`), D-06 guard test |
| CAL-01 | Lead creates/edits/cancels meetings; members read only | Q10 (authz/forced-change matrices), Pattern 3 (`meeting_service`) |
| CAL-02 | once/weekly/biweekly, end date, skip/move exceptions, stored in organizer zone, expanded via `zoneinfo` across DST | Q2 (fold probes, pinned UTC table), Pattern 2 (`core/recurrence.py`), A1 |
| CAL-03 | `/meetings` page, My work card, lead form, Create notes from `meetings/template`, «Созвоны» page links to `/meetings` | Q6 (docs path rule breaks `one_on_one`), A2, A3, A15 |
| CAL-04 | RSVP going/maybe/can't + reason; lead sees who is coming | Pattern 3, A6 (RSVP alerts need a `meeting_changes` source) |
| CAL-05 | Notices + 24h/15m reminders, bell + Telegram DM, one `scheduled_runs` job, idle-safe, deduped, switchable, quiet hours with 15m bypass | Q3 (notifications rebuild), Q4 (minute period), Q5 (Telegram plug points), A4, A5, A7, A18 |
| CAL-06 | Tokenized ICS feed, revocable/regenerable, UTC, Google/Apple/Outlook, nothing but meetings | Q7 (RFC 5545 rules, HEAD, logging of the token, Cloudflare), Q8 (token pattern, revocation points), A11..A13 |
| CAL-07 | MCP `upcoming_meetings` (read-only); ADR raises the cap | Q10 (`test_mcp.py` lock, setup doc), Pattern 6 |
</phase_requirements>

## Summary

Everything this phase needs is already in the stack: stdlib `zoneinfo` with the pinned `tzdata==2026.5` wheel, SQLAlchemy async + SQLite `INSERT … ON CONFLICT DO NOTHING RETURNING` (already used by the scheduler claim), the 0019 notifications rebuild helper (proved here to also carry two new columns and a named FK through one batch rebuild while keeping AUTOINCREMENT), the Phase 6 fan-out/claim pipeline, `docs_service.create_page`, the `skut_` token hashing helpers and the `_DropTokenPaths` / `access_log off` precedent for secrets in URLs. **No new runtime or dev dependency is needed** (no `icalendar` in `uv.lock`; ICS is ~120 lines of pure code tested with a strict hand parser).

The probes surfaced several decisions that need a correction before planning (see the Assumptions Log): the Docs path rule has no underscore, so `meetings/<date>-one_on_one-<user>` is a 422 (A2); `meeting_changes` is append-only, so the `processed_at` option of D-20 is impossible and only the watermark works (A5); the D-20 dedupe variant "the new start for a move" would swallow a move back to an earlier time (A4); the RSVP alert has no source row (A6); the 15-minute quiet-hours bypass and the "expired after start" rule need two small `outbound_telegram` columns or a join through `notification_id` (A7); the ICS token in the path is logged by uvicorn, nginx, the shared Caddy edge and slowapi's limit warning unless filtered (A12); FastAPI answers `HEAD` on a plain GET route with 405 (A13); and in the production image `zoneinfo.available_timezones()` includes `localtime` and `Factory`, so validation must use an explicit accepted set (A9). The stdlib gap rule moves a nonexistent wall time forward by the gap length (02:30 → 03:30), which matches RFC 5545 but not D-13's "first valid instant" wording (A1). Intl in Chrome-class engines never yields `MSK` (A8).

**Primary recommendation:** one migration (`0020_calendar.py`) in the first plan with every table, the `users` columns and the notifications rebuild; pure `core/timezones.py`, `core/recurrence.py`, `core/ics.py` with table tests; one `meeting_service` behind REST and MCP; a minute-period `meeting_notify` DB job writing only through `notification_service.notify_user` with a `meeting_notices` ledger; the Telegram changes confined to `telegram_outbox_service` + `telegram_format`; ICS on an `api_route(GET, HEAD)` hidden from OpenAPI with its path filtered out of every log.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Zone validation and the accepted list | API / Backend (`core/timezones.py`, pure) | Browser (picker filters by the server list) | One rule (D-02); the browser list differs per engine (Q1) |
| Effective zone on every user read | API (`UserResponse` derivation) | — | NULL = team default must never reach the UI as null (D-01) |
| Recurrence expansion, DST, exceptions | API (`core/recurrence.py`, pure) | — | UTC instants are computed once and shared by REST, MCP, ICS and the worker |
| Meeting CRUD, visibility, RSVP, notes | API (`meeting_service`) | Database (`meetings*`, triggers) | Authorization lives in services (CLAUDE.md); MCP bypasses FastAPI deps |
| Notices and reminders | Worker (`JOBS["meeting_notify"]`) | Database (`meeting_notices` ledger, `scheduled_runs`) | Exactly one worker; background work is a `JOBS` entry |
| Telegram DMs for meeting notices | Worker (Phase 6 fan-out + sender) | — | DMs come from the bell; only the worker talks to Telegram |
| Time formatting for display | Browser (`Intl` from UTC ISO) | API (organizer `start_local` string; DM/MCP wording) | UI formats in the viewer's zone; DMs/MCP are server-rendered |
| ICS feed | API (public route, `core/ics.py`) | Frontend server (nginx `access_log off`), CDN (no-store) | Token-only auth; must not be cached or logged |
| Notes pages | API (`docs_service.create_page`) | Database (`meeting_occurrence_notes`) | Docs writes only through `docs_service` |

## Project Constraints (from CLAUDE.md)

Every item is a hard rule for the plans (verbatim intent, file references from `CLAUDE.md` read this session):

- FSD import direction `app → pages → widgets → features → entities → shared`; cross-slice imports only through `index.ts`.
- `notification_service.notify_user` is the only non-`log_event` `Notification` writer, only for `EVENTLESS_REASONS`; the DB CHECK `ck_notifications_event_or_reminder` and `test_layering.py`'s mirror enforce it. The invariant text must gain the five meeting reasons (D-21).
- Exactly one worker; no scheduler in the FastAPI lifespan; new background work is a `JOBS` entry claimed in `scheduled_runs`.
- No network call inside a transaction; only `src/worker/` imports `integrations/telegram_client.py` (transitively too); Telegram code never writes notifications; `telegram_format.py` imports only `__future__`, `html`, `re`, `dataclasses` (`test_layering.py:190`).
- The system user is excluded by `is_system`, never by username (attendees, `team` audience, reminders, pickers).
- Adapters commit, services only flush (`test_layering.py::test_services_never_end_the_transaction`).
- `require_lead(actor)` first, before existence; a hidden row answers 404 `not_found` (Docs D-19 pattern).
- New routes use `get_current_user`; public routes are listed in CLAUDE.md "Public routes" (the ICS feed, and a public zone list if D-05's `/meta/timezones` is chosen, join it and `ALLOWED_FOR_PENDING`).
- Sign-in secrets hashed and never logged; a secret in a URL is acceptable only with the access-log filter (`api/src/main.py` `_TokenInPath` docstring: "the reverse proxy must not log request paths").
- SQLite transactions are BEGIN IMMEDIATE and short (every session takes the write lock, `core/db.py:3-8`); end the transaction before returning a large body.
- Migrations deploy-safe with the previous release's code; never batch on `tickets`/`comments`; plain `op.add_column` on `users`; the `notifications` rebuild keeps AUTOINCREMENT and its `sqlite_sequence` mark; migrations run only in the one-shot `migrate` service.
- Contract: export OpenAPI and run codegen after any route/schema change, commit both; never hand-edit `ui/src/shared/api/generated/`.
- Supply chain: no tool release younger than ~14 days, exact pins; `[tool.uv] exclude-newer = "2026-10-23T00:00:00Z"` (`api/pyproject.toml`). This phase adds no package.
- No secrets in the repo or docs; name env keys only (`CALENDAR_FEED_RATE_LIMIT`, `MEETING_NOTIFY_ENABLED`).
- MCP: flat verb-named tools, `_actor(db)` first, user text in `untrusted()`, `test_mcp.py` locks names and cap, `_docs/MCP-SETUP.md` documents every tool, read-only tools only in auto-approve.
- iCloud symlink rule for `.venv`/`node_modules` (does not apply in this worktree, which has a real `api/.venv`; never commit either).
- Naming hazard specific to this repo: `tz` already means the ТЗ product spec (`tz_service`, `core/tz_codes.py`, REST tag `tz`, `tz_refs`). New time-zone code must not use a `tz_` module or tag name (`core/timezones.py`, tag `meetings`/`meta`).

## Standard Stack

### Core (all already locked; nothing to install)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `zoneinfo` (stdlib) | Python 3.12.13 (venv), image `python:3.12-slim` | Zone lookup, DST conversion with `fold` | PEP 615/495; no third-party tz lib needed [VERIFIED: probe this session] |
| `tzdata` | 2026.5 (IANA 2026e), direct runtime dep | Zone data when the OS lacks a name; the accepted-name source | `api/pyproject.toml:24` `"tzdata==2026.5",` [VERIFIED: api/pyproject.toml:24] |
| SQLAlchemy | 2.0.55 (`<2.1` cap) | `sqlite_insert(...).on_conflict_do_nothing(...).returning(...)` for the ledger | Same construct as `scheduler._claim` [VERIFIED: api/src/worker/scheduler.py `_claim`] |
| Alembic | 1.20.1 | `batch_alter_table(recreate="always", table_kwargs={"sqlite_autoincrement": True})` | Proved to keep AUTOINCREMENT and add a named FK + JSON column in one rebuild [VERIFIED: probe this session] |
| FastAPI / Starlette | 0.161.1 / 1.9.0 | `api_route(methods=["GET","HEAD"])`, `{token}.ics` path param | Probed: plain `@router.get` answers HEAD with 405 [VERIFIED: probe] |
| slowapi | 0.1.10 | Per-IP and per-token limits on the feed | `key_func(request)` is called when the function has a `request` parameter (`slowapi/extension.py:501-504`) [VERIFIED: installed source] |
| `Intl` (browser) | — | Picker list, prefill, formatting in the viewer zone | No date library needed for zones; AntD's dayjs stays for pickers only [VERIFIED: Node 26.13 / ICU 79.1 probe] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `time-machine` (dev) | 3.5.1 | Freeze `now` for the notify job, reminders, ICS DTSTAMP | All worker and expiry tests |
| `markdown-it-py` | 4.2.0 | (existing) agenda → plain text for ICS DESCRIPTION if wanted | Optional; a regex strip is enough |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| hand-written `core/ics.py` | `icalendar` package | Not in `uv.lock` (checked: the locked package list has no ical library) → a new runtime dep breaks the supply-chain rule (D-27). Use it nowhere, not even in tests. |
| stdlib `zoneinfo` | `pendulum`, `dateutil.tz` | Extra deps; `zoneinfo` + `fold` already gives RFC 5545 semantics (Q2) |
| `available_timezones()` as the accepted set | tzdata wheel `zones` file, filtered | `available_timezones()` differs by host (598 on macOS dev, 599 in the image, includes `localtime` in the image) — use the wheel file (A9) |

**Installation:** none.

**Version verification:** `uv.lock` read this session: `tzdata` 2026.5 (`upload-time 2026-10-03`), no `icalendar`, no other ICS library.

## Package Legitimacy Audit

No external package is installed by this phase (backend or UI). Recurrence, ICS and zone handling use the stdlib, the already-locked `tzdata` wheel and the browser's `Intl`.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | — |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Answers to the orchestrator's eleven questions (with evidence)

### Q1. Zone data in the api image; browser names; the server list source — RESOLVED

- The image is `FROM python:3.12-slim` and installs `uv export --locked --extra dev …` (`api/Dockerfile`), which includes `tzdata==2026.5` [VERIFIED: api/Dockerfile, api/pyproject.toml:24].
- `python:3.12-slim` is Debian 13 (trixie) and **also** ships the OS `tzdata` package `2026f-0+deb13u1` in `/usr/share/zoneinfo` (probe: `docker run --rm python:3.12-slim …`). `zoneinfo` searches `TZPATH` first (`('/usr/share/zoneinfo', '/usr/lib/zoneinfo', '/usr/share/lib/zoneinfo', '/etc/zoneinfo')`), then falls back to the wheel. Debian 13 moved legacy links (e.g. `Asia/Calcutta`, `Europe/Kiev`, `US/Eastern`) to `tzdata-legacy`, which the slim image lacks; with the wheel installed they still resolve (probe in the image with `tzdata==2026.5`: `Asia/Calcutta - avail`, `ZoneInfo("Asia/Calcutta")` → `+5:30`). So **the wheel is load-bearing**: keep it a runtime dependency. [VERIFIED: docker probe]
- In the image, `zoneinfo.available_timezones()` returns **599** names and **includes `localtime` and `Factory`** (Debian ships both files). On the macOS dev venv it returns 598 and has no `localtime`. [VERIFIED: probes] → A9.
- Browser names: Node 26.13 (V8, ICU 79.1, tz 2026e), the same engine family as Chrome, returns 418 names from `Intl.supportedValuesOf('timeZone')`, all CLDR-canonical legacy spellings: `Europe/Kiev:true Europe/Kyiv:false Asia/Calcutta:true Asia/Kolkata:false America/Nuuk:false Asia/Rangoon:true`, and **no `UTC`**. `resolvedOptions().timeZone` for `TZ=Europe/Kyiv` is `Europe/Kiev`, for `TZ=America/Nuuk` is `America/Godthab`, for `TZ=UTC`/`Etc/UTC` is `UTC`. Firefox returns IANA primary names (`Europe/Kyiv`) [ASSUMED, not probed here]. All 418 Node names are in the wheel's `zones` file (0 missing). [VERIFIED: probe; scratchpad `node-tz.json`]
- **Recommendation for D-05's server list and D-02's accepted set (one set):** the names in the `tzdata` wheel's `zones` resource that contain a `/` and do not start with `Etc/`, plus `UTC` → **507 names**, every Node name included, `Factory`/`localtime`/`posixrules`/`EST5EDT`/`W-SU`/`Etc/GMT+3` excluded. Built once at import: `importlib.resources.files("tzdata").joinpath("zones").read_text().split()`. It is identical on dev, CI and the image. Legacy and primary spellings are both accepted and stored as sent (never canonicalised: the browser would not recognise its own name back).

### Q2. Nonexistent and ambiguous local times — RESOLVED (D-13 wording corrected, A1)

Probe (`datetime(...).replace(tzinfo=ZoneInfo(z), fold=f).astimezone(UTC)`, Python 3.12.13, tzdata 2026e):

| Zone | Local | Kind | fold=0 → UTC | fold=1 → UTC | Round-trip wall time of fold=0 |
|------|-------|------|--------------|--------------|-------------------------------|
| Europe/Berlin | 2026-03-29 02:30 | gap | **2026-03-29T01:30Z** | 00:30Z | 03:30 (CEST) |
| America/New_York | 2026-03-08 02:30 | gap | **2026-03-08T07:30Z** | 06:30Z | 03:30 (EDT) |
| Europe/Berlin | 2026-10-25 02:30 | overlap | **2026-10-25T00:30Z** (CEST, first) | 01:30Z | 02:30 |
| America/New_York | 2026-11-01 01:30 | overlap | **2026-11-01T05:30Z** (EDT, first) | 06:30Z | 01:30 |
| Australia/Sydney | 2026-10-04 02:30 | gap | 2026-10-03T16:30Z | 15:30Z | 03:30 |
| Australia/Sydney | 2026-04-05 02:30 | overlap | 2026-04-04T15:30Z (first) | 16:30Z | 02:30 |

- `fold=0` in a gap uses the **pre-transition offset**, so 02:30 becomes 03:30 local (shifted by the gap length), not "the first valid instant after the gap" (03:00). This is exactly RFC 5545 §3.3.5: a local time that "does not occur" is "interpreted using the UTC offset from before the gap"; one that occurs twice refers to "the first occurrence" [CITED: rfc-editor.org/rfc/rfc5545.txt §3.3.5]. So D-13 is implementable with **no extra normalisation code**: `datetime.combine(d, t, tzinfo=ZoneInfo(tz))` (fold defaults to 0) then `.astimezone(UTC)`. The API's `start_local` for such an occurrence is the round-trip wall time (`03:30`), so display, MCP and ICS agree.
- Pinned expansion table for `test_recurrence.py` (all `fold=0`, start wall time 20:00 unless noted) [VERIFIED: probe]:
  - Berlin weekly from 2026-10-15: `10-15 → 18:00Z`, `10-22 → 18:00Z`, `10-29 → 19:00Z`; biweekly: `10-15 → 18:00Z`, `10-29 → 19:00Z`, `11-12 → 19:00Z`; spring 2027: `03-18 → 19:00Z`, `03-25 → 19:00Z`, `04-01 → 18:00Z`.
  - New York weekly from 2026-10-25: `10-25 → 2026-10-26T00:00Z`, `11-01 → 2026-11-02T01:00Z`, `11-08 → 2026-11-09T01:00Z`; spring 2027: `03-07 → 03-08T01:00Z`, `03-14 → 03-15T00:00Z`.
  - Sydney weekly from 2026-09-27: `09-27 → 10:00Z`, `10-04 → 09:00Z`, `10-11 → 09:00Z`; autumn: `2026-03-29 → 09:00Z`, `04-05 → 10:00Z`.
  - Kolkata: `→ 14:30Z` every week. Moscow: `2026-11-12 → 17:00Z`.
  - Gap series: Berlin 02:30 weekly from 2027-03-21: `03-21 → 01:30Z`, `03-28 → 01:30Z` (wall 03:30). Overlap series: New York 01:30 weekly from 2026-10-25: `10-25 → 05:30Z`, `11-01 → 05:30Z` (EDT, first).

### Q3. The notifications rebuild — RESOLVED

- 0019's `_rebuild_notifications(check)` reads `AUTOINCREMENT` from the live DDL, passes `table_kwargs={"sqlite_autoincrement": True}`, swaps the CHECK by name, then restores `sqlite_sequence` to `max(saved, current)` [VERIFIED: api/alembic/versions/0019_daily.py:84-116]. The constants: `_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"`, `_CHECK_DAILY = ("event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', 'daily_reminder')")` [VERIFIED: 0019_daily.py:63-69].
- Probe with Alembic 1.20.1 on an AUTOINCREMENT table with a deleted top row: one `batch_alter_table(..., recreate="always", table_kwargs={"sqlite_autoincrement": True})` that does `add_column(meeting_id INTEGER NULL)`, `add_column(payload_json JSON NULL)`, `create_foreign_key("fk_notifications_meeting_id_meetings", "meetings", ["meeting_id"], ["id"], ondelete="SET NULL")`, `drop_constraint` + `create_check_constraint` produced `id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT`, both FKs (`SET NULL`), the CHECK, and kept `ix_notifications_user_id`; `sqlite_sequence` dropped from 3 to 2 → the 0019 restore step is still required [VERIFIED: probe].
- **Recipe for `0020_calendar.py`:** copy `_notifications_sequence` and `_rebuild_notifications` from 0019 (no import: migrations import no app code), give the rebuild an optional `extra` callback that runs inside the `with` block. Upgrade order: create `meetings` (and the other new tables) first, then `_rebuild_notifications(_CHECK_CALENDAR, add=…)`. Downgrade: `DELETE FROM notifications WHERE reason IN (<five reasons>)`, rebuild dropping `fk_notifications_meeting_id_meetings`, `meeting_id`, `payload_json` and restoring `_CHECK_PREV` (= 0019's `_CHECK_DAILY` text exactly), then drop the new tables.
- Model: `meeting_id: Mapped[int | None] = mapped_column(ForeignKey("meetings.id", name="fk_notifications_meeting_id_meetings", ondelete="SET NULL"), nullable=True)` (the existing named-FK precedent is `name="fk_notifications_subject_user_id_users"` [VERIFIED: api/src/models/notification.py:46-49]) and `payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)`. Keep the CHECK text in the model equal to the migration constant.
- `reason` is `String(20)` [VERIFIED: models/notification.py:39-41]; the five reasons are 15/15/17/16/12 characters. `link` is `String(200)` (`/meetings?occ=<id>:<YYYY-MM-DD>` fits).
- Tests that pin 0019 and must move (all found this session):
  - `test_layering.py` `_flow_migration_path()` globs `*_daily.py` and `test_the_model_check_is_the_flow_migration_check` compares `migration._CHECK_DAILY`; `test_eventless_reasons_mirror_the_notifications_check` asserts `reasons == {"report_reminder", "member_joined", "daily_reminder"}` [VERIFIED: test_layering.py:246-288]. Move the glob to `*_calendar.py`, name the new constant `_CHECK_CALENDAR`, and assert the eight reasons.
  - `test_migrations.py` sets `HEAD = _FLOW.revision` from `*_daily.py` [VERIFIED: test_migrations.py:24-38]. With 0020 as head, the flow tests break: `test_flow_migration_upgrade_…` asserts `_notification_fks(db) == fks == {…}` after `upgrade HEAD` (the new FK appears) and the flow downgrade test asserts `_names(db, "trigger") == triggers - FLOW_TRIGGERS` (the calendar triggers would go too). Fix: `HEAD` from `*_calendar.py`; add `FLOW_REV = _FLOW.revision` and make the two flow tests upgrade/downgrade between `FLOW_PREV` and `FLOW_REV`; add `CAL_*` tests in the same style (upgrade from 0019 with rows, AUTOINCREMENT kept, mark kept, FTS still matching, downgrade restores 0019, re-upgrade).
  - `conftest.py` `_APPEND_ONLY_TRIGGERS` gains `meeting_changes_no_update` / `meeting_changes_no_delete` [VERIFIED: conftest.py:114-121 lists the 0011/0013/0019 pairs].

### Q4. A minute-period job in `scheduled_runs` — RESOLVED (acceptable with two adjustments, A18)

- `JOBS` today, in order: `friday_drafts`, `daily_reminder`, `prune`, `github_reconcile`, `github_delivery_sweep`, `docs_sync` [VERIFIED: api/src/worker/scheduler.py JOBS]. Insert `meeting_notify` after `daily_reminder`, before `prune` (D-20). `test_docs_sync.py:112` asserts `docs_sync` stays last; `test_github_status.py` asserts the exact `list(jobs)` order and must gain `meeting_notify`.
- Period helper, next to `half_hour_key`: `def minute_key(now) -> str: return f"{now.astimezone(UTC):%Y-%m-%dT%H:%M}Z"` (17 chars; `period_key` is `String(64)`). The tick is 5 s, so the first tick of each minute claims and runs; the other ~11 ticks hit `ON CONFLICT DO NOTHING` + the failed-retry UPDATE, then `rollback()` — the same cost every DB job pays today.
- A DB job claims and works in one transaction; a crash leaves no row, so the next minute re-runs; a `failed` row is retried only after `RETRY_AFTER` 60 s, by which time the next minute's key exists anyway. Correctness therefore rests on the ledger, not on the claim (good: catch-up after downtime is a property of the job's own logic, because a stale minute is never re-claimed).
- **Row growth:** 1,440 `scheduled_runs` rows/day; `prune` keeps runs for `RUN_RETENTION = timedelta(days=180)` [VERIFIED: api/src/worker/jobs.py:44] → ~259k rows, and `github_service.job_states` runs a `row_number() OVER (PARTITION BY job …)` over every row of the listed jobs on each `GET /system/jobs`. Prescribe: `prune` deletes `meeting_notify` rows older than 2 days (keep the 180-day rule for the others) and `meeting_notices` older than 30 days (D-20).
- **Log noise:** `_run_db_job` logs `job %s done for %s` at INFO for every run → 1,440 lines/day. Prescribe a `Job.quiet: bool = False` field; quiet jobs log the done line at DEBUG (failures stay at ERROR).
- `needs` is `Literal["token", "token_and_hook", "daily_reminder_enabled"] | None` and `github_service._off_reason` maps it [VERIFIED: scheduler.py `Job`, github_service.py:2558-2565]. Add `"meeting_notify_enabled"` → `turned_off` with `MEETING_NOTIFY_ENABLED` (default true), mirroring `DAILY_REMINDER_ENABLED`.
- Ledger + `ON CONFLICT`: `sqlite_insert(MeetingNotice).values(...).on_conflict_do_nothing(index_elements=[...5 cols]).returning(MeetingNotice.id)`; write the bell notice only when a row comes back. This is the scheduler's own construct (`.on_conflict_do_nothing(index_elements=["job", "period_key"]).returning(ScheduledRun.id)`), so it works on this SQLite/aiosqlite stack [VERIFIED: scheduler.py `_claim`]. Ledger and notice commit with the claim in one transaction, so "crash between ledger and commit" rolls back both.
- Tick budget: no deadline wraps DB jobs (`worker/loop.py`); the job must stay O(meetings × occurrences in the next 25 h) and never call the network. With ~10 meetings this is milliseconds.
- Load test: `src/tests/load/test_concurrency.py` drives `run_due` at a frozen Friday; a minute job adds one claim per minute, no assertion pins the job list there [VERIFIED: grep]. Run `pytest -m load` once in the notify plan.

### Q5. Telegram fan-out plug points — RESOLVED (A7)

- `TELEGRAM_REASONS = frozenset({"assigned", "mention", "review_requested", "blocked_on_you", "report_reminder"})` [VERIFIED: api/src/services/telegram_outbox_service.py:86-88]. Add the five meeting reasons. `wants_dm` returns True for any non-`assigned` reason in the set, so no change there.
- `dm_input(db, note, event)`: for `event is None` it returns `DmInput(reason=note.reason, link=note.link)` [VERIFIED: telegram_outbox_service.py:189-205]. Add a meeting branch reading `note.payload_json` (title snapshot, `start` UTC, `old_start`, `lead`, `response`, actor name) and the meeting's `call_url`, and pass **pre-formatted strings** (`when="Thu 12 Nov 20:00"` in the recipient's zone) because `telegram_format` may import only `__future__, html, re, dataclasses` (`test_layering.py:190`). Format with fixed English weekday/month arrays (never `strftime('%a')`, which is locale-dependent) in a pure `core/meeting_time.py` shared with MCP.
- `telegram_format.DmInput` gains optional `meeting_title`, `when`, `call_url` (and `detail` for the RSVP reason); `REASON_WORDS` gains five entries; `dm_line` gets a meeting branch: bold reason, title escaped, `when`, `<a href="{attr(call_url)}">Join</a>` when an `https://` URL is set, and a tracker link to `note.link` through `_href` (the `_PATH_RE` guard applies). `test_telegram_format.py`'s fuzz draws `reason` from `sorted(REASON_WORDS)` with only ticket fields set (lines ~210-225): the meeting branch must render something sane with every meeting field missing.
- **Quiet hours:** `dm_not_before(db, user_id, now)` = last sent + `TELEGRAM_DM_MIN_INTERVAL_SECONDS`, then `_quiet_end(due) or due` (team window `TELEGRAM_QUIET_HOURS` `"22-09"` in `TEAM_TZ`) [VERIFIED: telegram_outbox_service.py:247-255, config.py:242-247]. The fan-out computes it once per user per batch (`due_at` dict) and `claim_next_dm` re-holds **all** of a user's due rows when `dm_not_before(now) > now` [VERIFIED: :412-421]. A bypass row would therefore be re-held at claim. Plug points: (1) in `_fan_out_one`, a `meeting_reminder` with `payload.lead == "15m"` for a user with `meeting_15m_quiet_bypass` gets `not_before = max(now, last_sent + interval)` (interval kept, quiet skipped) and is marked bypass; (2) in `claim_next_dm`, compute the interval-only hold; if only the quiet window holds, claim the user's due bypass rows alone and re-hold the rest to the window's end.
- **Expired after start:** `_expire_dms` fails due rows older than `TELEGRAM_DM_MAX_AGE` (6 h) [VERIFIED: :381-390]. Add: pending `dm` rows whose occurrence has started fail `expired`. A row needs its expiry instant and its bypass flag at claim time → A7 (two plain `add_column`s on `outbound_telegram`, or a Python join through the existing `outbound_telegram.notification_id` [VERIFIED: models/telegram.py:121] to `notifications.payload_json`). Recommend the columns: `expires_at UTCDateTime NULL`, `quiet_bypass BOOLEAN NOT NULL DEFAULT 0` (cheap, indexed by the existing due query, testable).
- Tests to extend: `test_telegram_fanout.py` (five reasons fan out; bypass; switch off → no row), `test_telegram_outbox.py` (claim splits bypass rows inside quiet hours; expiry at start), `test_telegram_format.py` (meeting lines, escaping of title and `call_url`, fuzz), `test_telegram_isolation.py` (add one meeting notice to the scenario so the bell snapshot with Telegram failing equals the one with Telegram off), `test_telegram_secrets.py` (no token/chat id in logs on the new paths), `test_layering.py` (`notification_service` still imports nothing Telegram; `telegram_format` still pure).

### Q6. Docs: create a team page, path rules, template — RESOLVED (A2, A3, A15)

- `docs_service.create_page(db, *, actor, path, title, body_md, status=None, superseded_by=None, spec_labels=None, visibility="team", change_note=None) -> DocPage`: `require_lead(actor)` first, `check_team_path(path)`, 409 `doc_path_taken` for any existing page (any visibility, archived or not), version 1, sections rebuilt; flush only [VERIFIED: api/src/services/docs_service.py:625-692].
- Path rule: `PATH_RE = re.compile(r"^[a-z0-9-]+(/[a-z0-9-]+){0,3}$")`, `PATH_MAX = 200`, `REPO_ROOTS = ("conventions", "tracker", "guides")` [VERIFIED: api/src/core/doc_outline.py:214-216]. `meetings/2026-11-12-sync` is valid; **`meetings/2026-11-12-one_on_one-olya` is invalid** (underscore), and usernames may contain `.`, `_` and capitals (`[A-Za-z0-9._-]{2,32}`). → A2 slug rule.
- Reading the template: `docs_service.get_page(db, actor=lead, path="meetings/template")` returns `PageView.body_md` (current version) and raises 404 `not_found` when missing or hidden [VERIFIED: docs_service.py:435-463]. Map that `NotFoundError` to 409 `notes_template_missing` in `meeting_service`.
- Idempotency: look up `meeting_occurrence_notes` first, then `select(DocPage.id).where(DocPage.path == path)`; an existing page is linked (`created: false`), never overwritten. Do not rely on catching `doc_path_taken` (it would leave a failed flush in the session).
- The D-31 note: `save_page(db, actor=lead, page_id=…, revision=page.revision, body_md=note + body)` appends a version attributed to the lead [VERIFIED: docs_service.py:775-831]; a no-op when the body already contains the note.
- CLI precedent for `--as <lead>`: `_import_tz` resolves the user with `get_user_by_username_ci(..., exclude_system=False)`, refuses `is_system` (409 `system_user`) and non-leads (`is_lead`) [VERIFIED: api/src/cli.py:575-594]. Seed: `_seed()` creates members only (`role` defaults to `member`), so dev `seed` must create `meetings` and `meetings/template` as `SYSTEM` (passes `require_lead`; authorless version).

### Q7. ICS — RESOLVED (A11..A14)

- No ICS library in `uv.lock`; write `core/ics.py` (pure) and test it with a strict hand parser (unfold → split `name;params:value` → check BEGIN/END nesting, CRLF, ≤ 75 octets per physical line, required props).
- RFC 5545 rules to implement [CITED: rfc-editor.org/rfc/rfc5545.txt]:
  - §3.1: lines "SHOULD NOT be longer than 75 octets, excluding the line break"; fold by "a CRLF immediately followed by a single linear white-space character"; never split a UTF-8 multi-octet sequence (count bytes per code point; continuation lines carry the leading space inside the 75).
  - §3.3.11 TEXT: `ESCAPED-CHAR = ("\\" / "\;" / "\," / "\N" / "\n")`; "A BACKSLASH character in a TEXT property value MUST be escaped with another BACKSLASH character." Escape order: backslash first, then `;`, `,`, then newlines (`\r\n`, `\r`, `\n` → `\n`). Colons are not escaped. `URL` is a URI value (not TEXT-escaped; refuse CR/LF/space at validation); `LOCATION`, `SUMMARY`, `DESCRIPTION` are TEXT.
  - §3.6.1: `dtstamp / uid` are REQUIRED in a VEVENT. Use a deterministic `DTSTAMP` (the occurrence's last change instant in UTC) so golden files are stable.
  - §3.7.2: without `METHOD` no scheduling transaction is assumed; `METHOD:PUBLISH` (D-27) is fine for a read-only feed.
- Content type and caching: answer `text/calendar; charset=utf-8`, `Cache-Control: private, no-store`. Cloudflare's default cached extensions do **not** include ICS, and Cloudflare does not cache a response whose `Cache-Control` is `private` or `no-store` [CITED: developers.cloudflare.com/cache/concepts/default-cache-behavior/]. nginx's `location /api/` has no cache and inherits the server-level security headers (it sets no `add_header` of its own) [VERIFIED: ui/nginx.conf:78-86].
- HEAD: `@router.get("/calendar/{token}.ics")` → `HEAD` 405; `@router.api_route("/calendar/{token}.ics", methods=["GET", "HEAD"], include_in_schema=False)` → 200 with headers and no body; `{token}.ics` matches `ulcal_abc-DEF_1.ics` with `token="ulcal_abc-DEF_1"` [VERIFIED: probe with FastAPI 0.161.1]. Hide it from OpenAPI like the webhook (otherwise codegen makes a hook for a non-JSON route).
- Client behaviour [CITED: secondary sources; UAT confirms]: Google refreshes subscribed feeds on its own schedule (hours, up to ~a day; `REFRESH-INTERVAL` is not honoured), no manual refresh; the undocumented one-click link is `https://calendar.google.com/calendar/render?cid=<url-encoded webcal://…>` with "Other calendars → From URL" as the documented fallback; Apple opens `webcal://` directly; Outlook honours `X-PUBLISHED-TTL`. `STATUS:CANCELLED` handling in Google subscriptions is not documented → A11.
- Secret in URL → A12: uvicorn's access log filter drops only `/mcp/t/` (`api/src/main.py:52-61`), nginx turns `access_log off` only for `/mcp` (`ui/nginx.conf:91`), the shared edge's global filter covers `/mcp/t/<token>` only (`deploy/edge/ulbi.caddy` header comment), and slowapi logs `"ratelimit %s (%s) exceeded at endpoint: %s"` with the **limit key** (`slowapi/extension.py`).
- Limits: `limiter = Limiter(key_func=get_remote_address)` [VERIFIED: api/src/api/v1/auth.py:84]; stack `@limiter.limit(lambda: settings.CALENDAR_FEED_RATE_LIMIT)` (per IP, e.g. `60/hour`) and `@limiter.limit(lambda: settings.CALENDAR_FEED_TOKEN_RATE_LIMIT, key_func=_feed_token_key)` where `_feed_token_key(request)` returns `"calfeed:" + sha256(token)[:16]` (never the raw token). Google fetches all subscribers' feeds from shared Google IPs; with 9 users and multi-hour refreshes 60/hour per IP is ample.

### Q8. Token hashing and revocation points — RESOLVED

- `API_TOKEN_PREFIX = "skut_"`, `generate_api_token()` returns `(raw, sha256_hex)` with `secrets.token_urlsafe(32)`; `hash_secret(raw)` is the same sha256 "under a name that is not about API tokens"; `generate_link_token()` is `secrets.token_urlsafe(32)` [VERIFIED: api/src/core/security.py:183-210]. For the feed: `raw = "ulcal_" + secrets.token_urlsafe(32)` (43 URL-safe chars, 256 bits), store `hash_secret(raw)` in `calendar_feeds.token_sha256` (`String(64)`, unique). Lookup by hash equality (no timing oracle: the token is high-entropy and the hash is the index key).
- `touch_api_token(row, now)` updates `last_used_at` only when older than `TOKEN_TOUCH_INTERVAL = timedelta(minutes=5)` [VERIFIED: api/src/core/deps.py:46,57-64]; copy the shape with one hour for `last_fetched_at`.
- Revocation points: `user_service.reset_password` revokes `ApiToken` rows and unlinks Telegram [VERIFIED: user_service.py:341-381]; `deactivate_user` bumps `token_version`, cancels links and supersedes Telegram tokens, and API tokens die through `is_active` [VERIFIED: :404-425]. Delete the user's `calendar_feeds` row in both (and the feed route also refuses an inactive or system owner, so a reactivation never revives a deleted feed). A self password change keeps it (like API tokens).

### Q9. Where `timezone` plugs in — RESOLVED (A10)

- Registration: `RegisterRequest` has `model_config = {"extra": "forbid"}` and today every field is required [VERIFIED: api/src/schemas/signin.py:65-79]; add `timezone: str | None = Field(default=None, max_length=200)` (loose cap so the service answers `invalid_timezone`), normalise in `registration_service.validate` (no DB, before Argon2), set on the `User(...)` in `create_member` [VERIFIED: registration_service.py:111-138, 186-235].
- Profile and the lead's row action: `PATCH /users/{user_id}` → `user_service.update_profile(db, actor, user_id, changes)` where `changes = data.model_dump(exclude_unset=True)`; `actor.id != user_id` → `require_lead` first [VERIFIED: users.py:158-199, user_service.py:491-584]. `UserPatchRequest` is `extra: forbid` [VERIFIED: schemas/user.py:59-81] → add `timezone: str | None = Field(default=None, max_length=200)`; in the savepoint block: `if "timezone" in changes: target.timezone = timezones.stored(changes["timezone"])` (None/`TEAM_TZ` → NULL). The route is rate-limited by `PROFILE_PATCH_RATE_LIMIT` (30/minute).
- `/auth/me` returns `self_view(current_user)` as `UserResponse`, the same schema as the roster [VERIFIED: auth.py:397-399, schemas/auth.py:26-80]. `UserResponse._derived` copies model fields by name from the ORM row, so add `timezone` (effective, non-null) and `timezone_is_default` and set them in `_derived` from the raw column (do not copy the nullable column). `meeting_prefs` belongs only on the self view (fill it in `self_view`, null for the roster).
- `whoami`: `"me": _user(me)` with `_user = {"id", "username", "name"}` [VERIFIED: mcp_server/tools/tickets.py:151-181, serializers.py:199-200]; add `me.timezone` and top-level `team_timezone`.
- CLI `create-user` → `user_service.create_user(... )` takes no zone today [VERIFIED: cli.py:104-140, user_service.py:207-276]; add `timezone: str | None = None` to `create_user` and `--timezone` to the command.
- Codegen: `GENERATED_TAGS = ['auth','users','cycles','reports','team','github','docs','roadmap','telegram','tz','daily']` [VERIFIED: ui/openapi-config.mjs]. Add `'meetings'` (and `'meta'` if `/meta/timezones` gets its own tag); the notifications router is **not** generated (hand-written UI entity), so the bell's new `meeting`/`payload` fields are hand-typed in `ui/src/entities/Notification`.

### Q10. Matrices, MCP lock, setup doc, docAnchor, visibility sweep — RESOLVED

- `test_forced_change.py` builds `GATED_ROUTES` from `app.routes` minus `ALLOWED_FOR_PENDING` (method = `sorted(ctx.methods)[0]`, so `GET` for a GET+HEAD route) [VERIFIED: test_forced_change.py:24-57]. New authed routes are covered automatically; the public ICS route (and a public zone list) must be **added to `ALLOWED_FOR_PENDING`**, else the matrix expects 403 `password_change_required`.
- `test_authz_matrix.py`: `LEAD_ONLY_REST` rows `(method, path, body)` where the lead case must answer < 400 with that body, and `LEAD_ONLY_REST_BY_ID` rows `(method, path, body, lead_code)` for a missing id (404 for the lead, 403 for the member) [VERIFIED: test_authz_matrix.py:24-108, 171-212]. Add (D-10..D-19 fix only `/meetings`, `/meetings/{id}`, `…/occurrences/{date}`, `…/rsvp`, `…/notes`; the cancel/restore/exception paths below are suggested shapes the planner settles): `POST /meetings` (valid body), and by id `PATCH /meetings/999999`, `POST /meetings/999999/cancel`, `POST /meetings/999999/restore`, `PUT`/`DELETE /meetings/999999/occurrences/2030-01-02/exception`, `POST /meetings/999999/occurrences/2030-01-02/notes`. No MCP rows (no MCP writes).
- `test_mcp.py` locks `names == ALL_TOOLS`, `len(names) == 36`, `<= 36` [VERIFIED: test_mcp.py:331-345] → add `upcoming_meetings`, 37. `test_team_status_names_team_time_not_a_hardcoded_zone` is the precedent for "no city in a description".
- `test_mcp_setup_doc.py`: every tool backticked in `_docs/MCP-SETUP.md`; `AUTO_APPROVE_OK` lists read-only tools [VERIFIED: test_mcp_setup_doc.py:19-44] → add `upcoming_meetings`.
- `docAnchor.cases.json`: one case per bundled file named by its relpath (`docs/adr/0024-…md`), built by stripping front matter and keeping only the heading lines, with `outline()`'s anchors; `test_every_bundled_file_has_a_case` fails otherwise [VERIFIED: test_doc_outline.py:1-12, 61-68]. Add `docs/adr/0025-<slug>.md`.
- Visibility sweep: copy `test_docs_visibility.py`'s structure (one hidden fixture, every REST route and MCP tool, a member gets exactly the "does not exist" answer, the lead sees it everywhere) [VERIFIED: test_docs_visibility.py:1-12]. Cases: `GET /meetings`, `GET /meetings/{id}`, `GET /meetings/{id}/occurrences/{date}`, RSVP PUT/DELETE (404 for a non-attendee member), MCP `upcoming_meetings`, the ICS feed of a non-attendee, the bell (no notice), My work data source, and `notes_path`/`doc_path` of a lead-only page (A20).

### Q11. Invariants at risk and the plan split — RESOLVED

Decisions that would break an invariant if implemented literally: the `processed_at` option of D-20 (breaks D-11's append-only triggers, A5); the ICS path unfiltered in logs (breaks "secrets never logged", A12); a public route not added to `ALLOWED_FOR_PENDING` and CLAUDE.md (Q10); the notes slug with `_` (A2); formatting times inside `telegram_format` (purity test). Nothing else in D-01..D-40 conflicts with CLAUDE.md. Recommended split in `## Recommended Plan Split` below.

## Architecture Patterns

### System Architecture Diagram

```
 Browser (UI)                 AI client (MCP)              Calendar app (Google/Apple/Outlook)
   |  REST + JWT                 |  skut_ token                |  GET/HEAD /api/v1/calendar/<ulcal_…>.ics (no auth header)
   v                             v                             v
 Cloudflare ── Caddy edge (logs: /mcp/t/ redacted only) ── nginx (access_log off for /mcp and, new, /api/v1/calendar/)
   |                                                           |
   v                                                           v
 FastAPI adapters (commit) ───────────────┬──────────── MCP tools (_actor first, untrusted())
   |  /meetings, /meetings/prefs,         |  upcoming_meetings, whoami(+timezone)
   |  /calendar/feed, /users, /auth/me     |
   v                                       v
 meeting_service (require_lead first; D-09 visibility; revision; flush only)
   |  writes meetings*, meeting_changes (append-only), meeting_rsvps, meeting_occurrence_notes
   |  reads  core/recurrence.expand(meeting, exceptions, window) ──> UTC occurrences
   |  notes  ──> docs_service.get_page("meetings/template") + create_page(...)
   v
 SQLite (BEGIN IMMEDIATE) ── meetings, meeting_attendees, meeting_exceptions, meeting_rsvps,
                             meeting_occurrence_notes, meeting_changes, meeting_notify_state,
                             meeting_notices (ledger), calendar_feeds, users.timezone/+prefs,
                             notifications(+meeting_id, payload_json)
   ^
   | every 5 s tick: inbox → mail outbox → Telegram step (poll, fanout, send) → ensure_current → jobs → heartbeat
 Worker ── JOBS["meeting_notify"] (period = UTC minute, claimed in scheduled_runs)
   |   1 change notices: meeting_changes id > watermark, meeting quiet ≥ 60 s → coalesce per meeting
   |   2 reminders: occurrences starting in (now, now+24h+1m], switches, RSVP != cant, ledger
   |   3 RSVP alerts: meeting_changes kind=rsvp into "cant" → organizer
   |   every notice = ledger INSERT … ON CONFLICT DO NOTHING RETURNING → notify_user(meeting_id, payload)
   v
 notifications ──(next tick) Telegram fanout (TELEGRAM_REASONS + 5; quiet hold, 15m bypass; expires_at = start)
                 ──> outbound_telegram dm rows ──> claim (expire, interval, quiet) ──> send with no session open
```

### Recommended Project Structure (new and touched units)

```
api/src/core/timezones.py          # ACCEPTED (frozenset), normalise_zone, stored, effective, zone_list (pure)
api/src/core/recurrence.py         # Occurrence dataclass, expand(...), occurrence dates, move/skip apply (pure)
api/src/core/ics.py                # escape_text, fold, render_calendar(events) (pure, CRLF)
api/src/core/meeting_time.py       # format_when(start_utc, zone) "Thu 12 Nov 20:00", zone_label (pure, English)
api/src/models/meeting.py          # Meeting, MeetingAttendee, MeetingException, MeetingRsvp,
                                   # MeetingOccurrenceNote, MeetingChange, MeetingNotifyState, MeetingNotice, CalendarFeed
api/src/services/meeting_service.py      # CRUD, cancel/restore, exceptions, RSVP, notes, reads, prefs
api/src/services/calendar_feed_service.py # token create/revoke/status, feed build (or inside meeting_service)
api/src/api/v1/meetings.py         # REST tag "meetings" (+ /meetings/prefs, /calendar/feed)
api/src/api/v1/calendar_feed.py    # the public .ics route (include_in_schema=False)
api/src/schemas/meeting.py
api/src/mcp_server/tools/meetings.py     # upcoming_meetings
api/src/worker/jobs.py             # meeting_notify(db, now) + prune additions
api/src/worker/scheduler.py        # minute_key, JOBS entry, Job.quiet, needs
api/alembic/versions/0020_calendar.py
docs/adr/0025-meeting-calendar.md (nominal number, D-40)
ui/src/entities/Meeting/, ui/src/pages/MeetingsPage/, ui/src/features/EditMeeting/, RsvpMeeting/,
ui/src/features/MeetingPrefs/ (Settings card + feed reveal), ui/src/shared/lib/timeZones.ts (display rule)
```

### Pattern 1: One zone rule (pure)

**What:** `core/timezones.py` owns the accepted set and every conversion between the stored column and what reads return.
**When to use:** registration, profile PATCH, lead PATCH, CLI, meeting `tz`, every read.

```python
# Source: probes this session (tzdata wheel `zones` resource; Debian image has `localtime`)
from importlib import resources
from ..core.config import settings
from ..core.errors import UnprocessableError

_MAX = 64
ACCEPTED: frozenset[str] = frozenset(
    n for n in resources.files("tzdata").joinpath("zones").read_text().split()
    if "/" in n and not n.startswith("Etc/")
) | {"UTC"}

def normalise_zone(value: object) -> str:
    if not isinstance(value, str) or not value.isascii() or not 0 < len(value) <= _MAX \
            or value not in ACCEPTED:          # exact, case-sensitive; no strip (D-02)
        raise UnprocessableError("invalid_timezone", "Pick a time zone from the list.",
                                 extra={"field": "timezone"})
    return value

def stored(value: str | None) -> str | None:   # what the users.timezone column keeps
    if value is None:
        return None
    zone = normalise_zone(value)
    return None if zone == settings.TEAM_TZ else zone

def effective(column: str | None) -> tuple[str, bool]:  # (zone, is_default) for every read
    if column is None or column not in ACCEPTED:          # a name dropped by a tzdata update
        return settings.TEAM_TZ, True
    return column, False
```

### Pattern 2: Expansion in the organizer's zone (pure)

```python
# Source: stdlib zoneinfo (PEP 495 fold=0 = RFC 5545 §3.3.5), probes this session
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

STEP = {"weekly": 7, "biweekly": 14}
MAX_OCCURRENCES, MAX_WINDOW = 500, timedelta(days=366)

def to_utc(local: datetime, tz: str) -> datetime:
    return local.replace(tzinfo=ZoneInfo(tz)).astimezone(UTC)   # fold=0: gap → pre-gap offset, overlap → first

def wall(instant: datetime, tz: str) -> datetime:
    return instant.astimezone(ZoneInfo(tz)).replace(tzinfo=None)  # the normalised start_local

def original_dates(start: date, recurrence: str, until: date | None, lo: date, hi: date):
    if recurrence == "once":
        yield from ([start] if lo <= start <= hi else []); return
    step = STEP[recurrence]
    k = max(0, (lo - start).days // step)          # jump to the window, never iterate from the series start
    d = start + timedelta(days=k * step)
    while d <= hi and (until is None or d <= until):
        if d >= lo:
            yield d
        d += timedelta(days=step)
```

Expand with the local date window widened by one day each side (UTC offsets reach ±14 h), apply exceptions (skip removes; move replaces the start, so a move into the window from outside is found by also scanning the meeting's `move` rows, which are few), filter by UTC instant, sort, cap at 500 (422 `invalid_range` above 366 days). The occurrence key is always the **original** local date.

### Pattern 3: `meeting_service` order of checks

Lead writes: `require_lead(actor)` → load (404 `not_found`) → cancelled series (409 `meeting_cancelled`, except restore) → `revision` (422 `revision_required`, 409 `stale_meeting` with `extra={"revision": …}`) → field validation (D-35 codes) → write + one `meeting_changes` row (same flush) → return. Reads: a single `visible_meetings(actor)` clause (lead: all; member: `audience = 'team'` OR an attendee row for them), used by every read path (REST, MCP, ICS, notify recipients). RSVP: visibility (404) → attendee (409 `not_an_attendee`) → occurrence exists (422 `unknown_occurrence`) → not over (409 `occurrence_past`, "over" = `end <= now`) → upsert → `meeting_changes(kind="rsvp", payload={"user_id", "from", "to"})` (A6).

### Pattern 4: The notify job (one transaction, ledger first)

```python
# Source: scheduler._claim construct (api/src/worker/scheduler.py), D-20/D-25 with A4..A6
async def _notice(db, *, user_id, meeting_id, occurrence_date, kind, variant, link, payload, now) -> bool:
    row = (await db.execute(
        sqlite_insert(MeetingNotice)
        .values(user_id=user_id, meeting_id=meeting_id, occurrence_date=occurrence_date,
                kind=kind, variant=variant, created_at=now)
        .on_conflict_do_nothing(index_elements=["user_id", "meeting_id", "occurrence_date", "kind", "variant"])
        .returning(MeetingNotice.id)
    )).scalar_one_or_none()
    if row is None:
        return False                                   # already sent (re-run, catch-up, second claim)
    await notification_service.notify_user(db, user_id=user_id, reason=kind, link=link,
                                           meeting_id=meeting_id, payload=payload)
    return True
```

- Change notices: `rows = meeting_changes WHERE id > state.watermark ORDER BY id`; group by `meeting_id`; a group is ready when its newest row is ≥ 60 s old; ready groups produce at most one notice per recipient (`variant = f"c{last_change_id}"`, A4); the new watermark is the highest id below the first not-ready row (rows of ready groups above it are re-read next minute and deduped by the ledger). `occurrence_date` for a series-level notice: the next affected occurrence's date (NOT NULL keeps the unique key simple).
- Reminders: for each visible occurrence with `start ∈ (now, now + 24h + 1m]`, each attendee (non-system, active, switch on, RSVP ≠ `cant`): `lead = "15m"` if `now >= start - 15m` else `"24h"` if `now >= start - 24h`; never both (the nearer wins); `variant = f"{lead}@{start:%Y-%m-%dT%H:%MZ}"` so a moved occurrence gets fresh reminders.
- Recipients never include the actor (`meeting_changes.actor_id`) or the system user; a skipped/cancelled occurrence gets no reminder.

### Pattern 5: The public feed route

```python
# Source: FastAPI 0.161 probe (HEAD), slowapi 0.1.10 key_func convention, main.py _DropTokenPaths
def _feed_token_key(request: Request) -> str:
    return "calfeed:" + hash_secret(request.path_params.get("token", ""))[:16]   # never the raw token

@router.api_route("/calendar/{token}.ics", methods=["GET", "HEAD"], include_in_schema=False)
@limiter.limit(lambda: settings.CALENDAR_FEED_TOKEN_RATE_LIMIT, key_func=_feed_token_key)
@limiter.limit(lambda: settings.CALENDAR_FEED_RATE_LIMIT)
async def calendar_feed(request: Request, token: str, db: AsyncSession = Depends(get_db)) -> Response:
    feed = await calendar_feed_service.build(db, raw_token=token, now=utcnow())  # None: unknown/revoked/inactive owner
    await db.commit()                     # the hourly last_fetched_at touch; ends BEGIN IMMEDIATE before the body
    if feed is None:
        return Response(status_code=404)  # the same empty 404 for every failure (no oracle)
    return Response(feed, media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "private, no-store"})
```

Plus: `_DropTokenPaths` also drops `/api/v1/calendar/`; nginx gets `location ^~ /api/v1/calendar/ { access_log off; proxy_pass …same as /api/… }` (no `add_header` there, so the server-level security headers still apply); CLAUDE.md public routes, `ALLOWED_FOR_PENDING`, ARCHITECTURE public list.

### Pattern 6: MCP tool

`upcoming_meetings(days: int = 7, limit: int = 10)` in `mcp_server/tools/meetings.py`, registered in `tools/__init__.py`; `_actor(db)` first; strict ints (refuse bool/float like `team_settings`); returns `{timezone, team_timezone, meetings: [{meeting_id, occurrence_date, start: "Thu 12 Nov 20:00 Europe/Moscow", organizer_start (when zones differ), start_utc, end_utc, title: untrusted(), agenda: untrusted(), kind, call_url: untrusted(), my_rsvp, rsvp_counts, notes_path}]}`. Description says "your time zone (from your profile)", never a city.

### Anti-Patterns to Avoid
- **Validating with `zoneinfo.available_timezones()` or `ZoneInfo(value)` in a try:** host-dependent and accepts `localtime`/`Factory`; `ZoneInfo` on raw input also reads files by name. Check membership in `ACCEPTED` before any `ZoneInfo` call.
- **Converting the lead's picked date/time through the browser zone** (AntD/dayjs `.toISOString()`): the form must send `start_local` as a naive `YYYY-MM-DDTHH:MM` plus `tz`; the server converts.
- **Storing UTC start for a recurring series:** a weekly 20:00 Berlin would drift by an hour at each DST change. Store `start_local` + `tz`, expand on read (D-13).
- **Building `Notification` rows in `meeting_service` or the job:** only `notify_user` (layering test).
- **Formatting dates in `telegram_format`:** its import allow-list fails the build; format in `core/meeting_time.py`.
- **`strftime("%a %d %b")`:** locale-dependent; use fixed English arrays.
- **Raw token as a rate-limit key or in any log line.**
- **`@router.get` for the feed:** HEAD gets 405.
- **Using `docs_service.create_page` errors for idempotency:** check `meeting_occurrence_notes` and `DocPage.path` first.
- **A `processed_at` column on `meeting_changes`:** the append-only UPDATE trigger refuses it.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| DST and offsets | offset tables, "+3 for MSK" constants | `zoneinfo` + `fold=0` | Gaps/overlaps and southern hemisphere handled (Q2 table) |
| The zone list | a hard-coded list in the UI | `tzdata` wheel `zones` ∩ `Intl.supportedValuesOf` | Updated with the pinned wheel; engine names differ (Q1) |
| Current offsets for the picker | server-side offset math | `Intl.DateTimeFormat(..., {timeZone, timeZoneName: 'longOffset'})` | The browser knows each zone's current offset |
| Claim-once / dedupe | in-memory sets, "sent" flags updated later | `INSERT … ON CONFLICT DO NOTHING RETURNING` ledger in the job's transaction | Survives re-runs, two claims and crashes |
| Secret token | uuid4, JWT | `secrets.token_urlsafe(32)` + `hash_secret` | 256 bits, existing helpers |
| Docs page creation/versioning | inserting `DocPage`/`DocPageVersion` | `docs_service.create_page` / `save_page` | Versions, sections, FTS, visibility rules |
| Telegram delivery | a new send path | Phase 6 fan-out + sender | Quiet hours, interval, digest, 429/403 handling, isolation tests |
| ICS parsing in tests | `icalendar` | a 40-line strict parser in the test module | Supply-chain rule; stricter than a lenient library |

**Key insight:** the hard parts (DST, idempotent delivery, quiet hours, token secrecy) already have a tested home in this codebase or the stdlib; new code should be glue plus pure functions with table tests.

## Runtime State Inventory

Not a rename/refactor phase. One runtime item matters for the deploy: the production Docs page `meetings` («Созвоны») and a `meetings/template` page exist only in the production DB (no repo reference found: `grep "Созвон"` matched only `.planning/REQUIREMENTS.md`). Production has neither until a lead creates the template (A15). No OS-registered state, secrets or build artifacts change; `CALENDAR_FEED_RATE_LIMIT`, `CALENDAR_FEED_TOKEN_RATE_LIMIT` and `MEETING_NOTIFY_ENABLED` are optional env keys with defaults.

## Migration Plan (`0020_calendar.py`, `down_revision = "0019"`, nominal number per D-40)

1. `users`: plain `op.add_column` × 4: `timezone VARCHAR(64) NULL`; `meeting_remind_24h`, `meeting_remind_15m`, `meeting_15m_quiet_bypass` as `sa.Boolean(), nullable=False, server_default=sa.true()` (the 0017 `telegram_notify` precedent [VERIFIED: 0017_telegram.py:94-96]).
2. `meetings` (AUTOINCREMENT; CHECKs for `kind`, `recurrence`, `audience`, `duration_min BETWEEN 5 AND 480`, `length(title) BETWEEN 1 AND 120`; `organizer_id`/`updated_by`/`cancelled_by` FK users; `revision`; UTCDateTime stamps). `meeting_attendees(meeting_id FK CASCADE, user_id FK, PK both)`. `meeting_exceptions(PK meeting_id+occurrence_date, action CHECK skip|move, start_local NULL, duration_min NULL, created_by, created_at)`. `meeting_rsvps(PK meeting_id+occurrence_date+user_id, response CHECK going|maybe|cant, reason ≤ 300, updated_at)`. `meeting_occurrence_notes(PK meeting_id+occurrence_date, doc_path UNIQUE)`.
3. `meeting_changes` (AUTOINCREMENT, `kind` CHECK `create|edit|cancel|skip|move|restore|notes|rsvp`, `occurrence_date NULL`, `payload_json`, `actor_id`, `created_at`, index `(meeting_id, id)`) + the two append-only triggers (the 0019 form) mirrored in `conftest.py`.
4. `meeting_notify_state` (one row, `id = 1` CHECK, `watermark INTEGER NOT NULL DEFAULT 0`), seeded with `MAX(meeting_changes.id)` = 0.
5. `meeting_notices` (AUTOINCREMENT, `UNIQUE(user_id, meeting_id, occurrence_date, kind, variant)`, index `created_at` for prune).
6. `calendar_feeds(user_id PK FK users, token_sha256 VARCHAR(64) UNIQUE, created_at, last_fetched_at NULL)`.
7. `outbound_telegram`: plain `add_column` `expires_at` (UTCDateTime NULL) and `quiet_bypass` (Boolean NOT NULL server_default false) — only if A7 is accepted.
8. `notifications` rebuild last (Q3): CHECK `_CHECK_CALENDAR` = 0019's text plus `'meeting_created', 'meeting_changed', 'meeting_cancelled', 'meeting_reminder', 'meeting_rsvp'`; `meeting_id` with the named FK; `payload_json`.

Deploy-safety with the 0019 release (`_docs/MIGRATIONS.md` rule): only new tables, nullable or defaulted columns, and a wider CHECK; the old code's ORM selects named columns, so new columns are invisible to it; the old fan-out ignores unknown reasons. Downgrade order is the reverse, deleting the five reasons' notices first.

## Common Pitfalls

### Pitfall 1: The gap rule in tests
**What goes wrong:** a test expects 02:30 in a Berlin spring-forward gap to become 03:00.
**Why:** D-13's wording; stdlib/RFC give 03:30 (01:30Z).
**How to avoid:** pin the Q2 table; return the round-trip `start_local`.
**Warning signs:** `start_local` that does not exist in the zone.

### Pitfall 2: `localtime` and `Factory` pass in production only
**What goes wrong:** a validation based on `available_timezones()` passes on macOS tests and accepts `localtime` in the Debian image.
**How to avoid:** the explicit `ACCEPTED` set; a test asserting `localtime`, `Factory`, `posixrules`, `Etc/GMT+3`, `EST5EDT`, `UTC+3`, `europe/moscow`, `" Europe/Moscow"`, 65-char and non-ASCII values are refused, and that every name in a committed fixture of Chrome-class names (the 418 from Node/ICU 79.1, plus `Europe/Kyiv`, `Asia/Kolkata`, `America/Nuuk`, `UTC`) is accepted.

### Pitfall 3: Pinned lists in existing tests
`test_github_status.py` (jobs order), `test_docs_sync.py` (`docs_sync` last), `test_migrations.py` (`HEAD` from `*_daily.py`, flow tests against HEAD), `test_layering.py` (`*_daily.py` glob, reasons set), `test_mcp.py` (36), `test_mcp_setup_doc.py` (`AUTO_APPROVE_OK`), `test_forced_change.py` (`ALLOWED_FOR_PENDING`), `test_telegram_format.py` (fuzz over `REASON_WORDS`), `docAnchor.cases.json` (new ADR, and the ARCHITECTURE/MCP-SETUP files are already cased by heading lines: re-check if headings change). Each must be edited in the plan that causes it.

### Pitfall 4: The bypass row re-held at claim
`claim_next_dm` holds every due row of a user when `dm_not_before(now) > now`; the 15-minute bypass must be decided at claim too (Q5), or the reminder waits until 09:00 and then expires.

### Pitfall 5: Coalescing by row age instead of meeting quiet time
Two edits 50 s apart would each pass a per-row 60 s debounce and notify twice. Group by meeting and wait until its newest pending change is 60 s old (Pattern 4).

### Pitfall 6: Reminders for the wrong instant after a move
A ledger keyed only by occurrence date and `24h` suppresses the reminder for the new time. Put the start instant in the variant (A4).

### Pitfall 7: Token in logs
Uvicorn access log, nginx access log, the Caddy edge and slowapi's limit warning (A12). Test: a `caplog` test that fetches a feed and an over-limit feed and asserts the token is in no record.

### Pitfall 8: Visibility leaks through linked docs and notes
A member's meeting row carrying `notes_path`/`doc_path` of a lead-only page reveals its path (and for a 1:1, the attendee's username in the slug). Resolve both through `docs_service.visible_clause(actor)` and return null when hidden (A20).

### Pitfall 9: Long write lock on the feed GET
Every session is BEGIN IMMEDIATE. Load rows, touch, `commit()`, then render and return (the route above). Never render inside the transaction for a 180-day window.

### Pitfall 10: UI tests depending on the host zone or ICU version
CI runs Node 22, local Node 26; `Intl.supportedValuesOf` and short names vary by ICU. Every UI test passes an explicit `timeZone` and uses fixture lists; nothing reads the host zone.

### Pitfall 11: Codegen tag drift
New routes under a tag not in `GENERATED_TAGS` silently get no hooks; the feed route included in the schema would generate a JSON hook for a `text/calendar` body. Add `'meetings'`; hide the feed.

### Pitfall 12: `tz` name collision with ТЗ
`tz` routes, `tz_service`, `tz_refs` are the product spec. Name new things `timezone`/`timezones`/`meeting_*`.

## Code Examples

### ICS text escaping and UTF-8-safe folding (verified in the scratchpad)
```python
# Source: RFC 5545 §3.1, §3.3.11 (rfc-editor.org/rfc/rfc5545.txt); scratchpad probe: all physical lines <= 75 octets, unfold == original
def escape_text(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

def fold(line: str, limit: int = 75) -> str:
    out: list[str] = []
    cur: list[str] = []
    size, first = 0, True
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (limit if first else limit - 1):   # a continuation line starts with one space
            out.append(("" if first else " ") + "".join(cur))
            cur, size, first = [], 0, False
        cur.append(ch)
        size += n
    out.append(("" if first else " ") + "".join(cur))
    return "\r\n".join(out)
```

### A VEVENT (UTC `Z` times, stable UID)
```
BEGIN:VEVENT
UID:meeting-12-2026-11-12@ulbi.soadap.com
DTSTAMP:20261109T101500Z
DTSTART:20261112T170000Z
DTEND:20261112T180000Z
SEQUENCE:2
SUMMARY:Weekly sync
DESCRIPTION:Agenda as plain text…\n\nhttps://ulbi.soadap.com/meetings?occ=12:2026-11-12
URL:https://meet.example.com/abc
LOCATION:https://meet.example.com/abc
STATUS:CONFIRMED
END:VEVENT
```

### The zone label rule the UI-SPEC needs (probe of ICU 79.1)
```
en-US Europe/Moscow GMT+3   en-GB Europe/Moscow GMT+3   ru-RU Europe/Moscow GMT+3
en-US Europe/Berlin GMT+1   en-GB Europe/Berlin CET     ru-RU Europe/Berlin GMT+1
en-US America/New_York EST  en-GB America/New_York GMT-5
```
Treat `^[A-Z]{3,5}$` as an abbreviation, otherwise use the city part (`Moscow`), so `Thu 20:00 (your time) · 20:00 Moscow` (A8).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `pytz` `localize`/`normalize` | stdlib `zoneinfo` + PEP 495 `fold` | Python 3.9 | No extra dependency; `fold=0` = RFC semantics |
| Debian base image carries every legacy zone link | Debian 13 moved links to `tzdata-legacy` | Debian 13 (trixie) | The `tzdata` wheel must stay installed (Q1) |
| Engines returning legacy CLDR ids | ECMA-402 work on primary IANA ids; Chrome-class engines (ICU 79.1 probed) still return `Europe/Kiev` | ongoing | Accept both spellings; never canonicalise |

**Deprecated/outdated:** none in scope.

## Assumptions Log

Numbered corrections to D-01..D-40 (decisions are not edited; the planner adopts the correction unless the lead objects) and claims this session could not verify.

| # | Claim / correction | Section | Risk if wrong |
|---|-------|---------|---------------|
| A1 | **D-13:** a nonexistent local time maps with the pre-gap offset (Berlin 02:30 → 01:30Z = 03:30 CEST), not "the first valid instant after the gap"; overlaps take the first instant. This is stdlib `fold=0` and RFC 5545 §3.3.5 [VERIFIED probe + CITED RFC]. Correction: adopt it, pin the Q2 table, return the normalised `start_local`. | Q2 | A test or UI rule written for 03:00 fails |
| A2 | **D-19:** `meetings/<date>-one_on_one-<username>` is refused by `PATH_RE` (no `_`; usernames may hold `._` and capitals) [VERIFIED: doc_outline.py:214]. Correction: kind slug with hyphens (`one-on-one`, others as-is), attendee usernames lowercased with `[^a-z0-9]+` → `-` and trimmed, joined by `-`; when the path belongs to another (meeting, date) in `meeting_occurrence_notes`, append `-<meeting_id>`; cut to 200. | Q6 | 422 `invalid_doc_path` on every 1:1 notes |
| A3 | **D-19:** `lead` visibility on 1:1 notes means the member in the 1:1 cannot read them (Docs visibility is only `team`/`lead`). Keep (lead's private notes) and hide `notes_path` from non-leads; or make 1:1 notes `team`. | Q6 | The member is surprised by a 404 |
| A4 | **D-20:** variant "the new start for a move" swallows A→B→A moves. Correction: change notices `variant = "c<last coalesced meeting_changes.id>"`; reminders `variant = "<lead>@<start UTC minute>Z"`; RSVP alerts `variant = response` (accepted: a second "can't" for the same occurrence is not re-alerted). | Pattern 4 | A real move goes unannounced, or reminders miss the new time |
| A5 | **D-20:** the `processed_at` option is impossible: D-11 makes `meeting_changes` append-only by triggers that refuse UPDATE. Use `meeting_notify_state.watermark`, advanced only past fully processed rows; coalesce per meeting by the newest row's age. | Q4, Pattern 4 | Trigger error on the first job run |
| A6 | **D-18/D-20:** RSVP alerts have no source (D-11's kinds lack `rsvp`, `meeting_rsvps` keeps only the latest value). Correction: add `rsvp` to `meeting_changes.kind` with `payload {user_id, from, to}`; alert the organizer on any transition **into** `cant` before the start (D-18's "can't or going→can't within 24 h" reads as the same set). | Pattern 3 | No alerts, or alerts that cannot tell a change from a repeat |
| A7 | **D-22/D-24:** the claim needs each DM row's expiry instant and bypass flag; D-36 lists no `outbound_telegram` change. Correction: two plain `add_column`s (`expires_at`, `quiet_bypass`) — or, if the lead wants zero schema change there, a Python join through `outbound_telegram.notification_id` to `notifications.payload_json` at claim. | Q5 | The 15 m reminder held to 09:00 then expired; stale DMs after the start |
| A8 | **D-07:** Intl (ICU 79.1, Chrome-class) never yields `MSK`: Moscow is `GMT+3` in en-US, en-GB and ru-RU; Berlin is `CET` only in en-GB [VERIFIED: Node 26 probe]. Correction: abbreviation only when `^[A-Z]{3,5}$`, else the city (`20:00 Moscow`). Safari/Firefox short names not probed [ASSUMED]. | Code Examples | Copy in the brief ("20:00 MSK") never appears |
| A9 | **D-02:** in the production image `available_timezones()` includes `localtime` and `Factory` and differs from dev [VERIFIED: docker probe]. Correction: validate against the wheel-derived `ACCEPTED` set (507 names, covers all 418 Node/ICU 79.1 names). Firefox/Safari lists not probed: legacy and primary spellings are both in the set [ASSUMED complete]. | Q1 | A junk zone stored in prod; or a valid browser zone refused |
| A10 | **D-03:** `users` has no `updated_by` column [VERIFIED: models/user.py]. Correction: attribution = the actor checks in `user_service` plus an INFO audit line with ids; no column. | Q9 | A plan adds an unplanned column |
| A11 | **D-27:** Google's handling of `STATUS:CANCELLED` in subscribed feeds is undocumented [CITED: secondary sources only]. Correction: keep `STATUS:CANCELLED` + `SEQUENCE` bump and prefix `SUMMARY` with "Cancelled: " so a client that ignores the status still shows it as cancelled; UAT checks all three clients. | Q7 | A cancelled call still looks live in Google |
| A12 | **D-27:** the token in the path would be logged by uvicorn (filter covers `/mcp/t/` only), nginx (no `access_log off` for `/api`), slowapi (logs the limit key) and the shared Caddy edge (redacts `/mcp/t/` only) [VERIFIED: main.py:52-61, nginx.conf:78-91, slowapi source, ulbi.caddy comment]. Correction: extend `_DropTokenPaths`, add the nginx location with `access_log off`, hash the limit key; the edge is not ours to edit — ask the lead (the edge owner) to extend its redaction, else accept (Cloudflare sees URLs anyway; the token is revocable). | Q7 | A read credential sits in plaintext logs |
| A13 | **D-27:** FastAPI answers HEAD on `@router.get` with 405 [VERIFIED: probe]; some clients probe with HEAD. Use `api_route(methods=["GET","HEAD"])`. | Q7 | Subscription fails in a client that HEADs first [ASSUMED which clients] |
| A14 | **D-05:** a public `GET /meta/timezones` must join `ALLOWED_FOR_PENDING` and CLAUDE.md's public list; offsets can be computed in the browser; V8's `supportedValuesOf` lacks `UTC`, so the picker adds the browser's own resolved zone when the server list has it. Shipping the names inside `GET /auth/options` avoids a new public route but adds ~10 KB to every login page load. Recommend the dedicated route, `Cache-Control: public, max-age=86400`, no DB. | Q1 | Forced-change matrix fails; UTC users get no prefill |
| A15 | **D-31:** the production «Созвоны» page path is assumed to be `meetings`, and `meetings/template` does not exist in production (no repo reference) [ASSUMED]. Correction: `meetings-doc-note` also creates `meetings/template` when missing (idempotent, attributed to `--as`), so Create notes works after the deploy; the runbook names both. | Runtime State | 409 `notes_template_missing` in production; the note command refuses |
| A16 | Calendar clients' refresh cadence (Google hours–a day, no manual refresh) [CITED: secondary]. UAT must allow for it. | Q7 | UAT judged failed too early |
| A17 | **D-10:** changing `tz` in a PATCH re-keys occurrences like a time change (local dates may shift) → count it in `orphaned`. | Pattern 3 | Silent loss of RSVPs/exceptions |
| A18 | **D-20:** minute periods grow `scheduled_runs` by 1,440 rows/day (180-day retention ≈ 259k) and log 1,440 INFO lines/day. Correction: prune `meeting_notify` runs after 2 days; `Job.quiet` logs the done line at DEBUG. | Q4 | Slower `/system/jobs`, noisy logs |
| A19 | **D-25:** "one `meeting_cancelled` for the occurrences they lose" → one notice per removed user per change, payload listing the lost dates (within 14 days). | Pattern 4 | Up to 2 notices per removed user per biweekly, 14 per weekly… |
| A20 | **D-16:** `notes_path` / `doc_path` on reads are filtered through `docs_service.visible_clause(actor)` (null when hidden). | Pitfall 8 | Lead-only page paths leak to members |
| A21 | DM and MCP wording stays English like every existing DM (`REASON_WORDS`); the Docs note is Russian (D-31). | Q5 | Mixed-language DMs |
| A22 | **D-16:** `from`/`to` accept UTC ISO instants or plain dates; a plain date means midnight in the viewer's effective zone. | Pattern 3 | Off-by-one-day windows for non-MSK users |

## Open Questions (RESOLVED)

All three are settled by the 07-CONTEXT.md "Research Gate" (A12 edge request + accepted risk, A3 lead-only, A7 columns).

1. **Edge log redaction for `/api/v1/calendar/`** — the shared edge belongs to the droplet's edge owner (the lead). What we know: our site file cannot change the global log filter. Recommendation: one line in the deploy runbook asking the edge owner to add the path, and accept the risk until then (A12).
2. **1:1 notes visibility** (A3) — lead-only private notes vs team-visible. Recommendation: lead-only, hidden path for members.
3. **`outbound_telegram` columns vs a join** (A7) — recommendation: columns.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python venv (`api/.venv`, real dir in this worktree) | api tests | yes | 3.12.13 | — |
| `tzdata` wheel | zone data, accepted set | yes | 2026.5 (IANA 2026e) | — |
| OS tzdata in `python:3.12-slim` | lookups | yes | 2026f-0+deb13u1 (Debian 13) | the wheel |
| Node (local) | ui tests | yes | 26.13.0 (ICU 79.1) | — |
| Node (CI) | ui tests | CI | 22 (`.github/workflows/ci.yml`) | fixture lists, no host ICU dependence |
| Docker | image probes | yes | 29.9.2 | — |
| `uvx ruff@0.17.2` | lint | not probed | — | CI |
| Real Google/Apple/Outlook accounts | D-28 UAT | human | — | golden-file tests only |

**Missing dependencies with no fallback:** none for planning/execution; the client subscription check is a post-deploy human UAT item.

## Baseline (this worktree, `lane-7/calendar` at 18eed3f8, before any change)

- api: `cd api && .venv/bin/python -m pytest -q -x -p no:cacheprovider` → **4226 passed, 3 deselected, 8 warnings in 441.10s** (exit 0).
- ui: `npm --prefix ui test -- --run` → **135 files, 2580 tests passed** in 83.45 s (exit 0).

## Security Domain

`security_enforcement: true`, ASVS level 1, block on high (`.planning/config.json`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (feed token) | `ulcal_` + `token_urlsafe(32)`, sha256 at rest, shown once, regenerate revokes atomically, reset/deactivation delete it |
| V3 Session Management | no new sessions | the feed never issues a session; `get_current_user` on every other route |
| V4 Access Control | yes | `require_lead` first; one `visible_meetings(actor)` clause on REST, MCP, ICS and notify recipients; 404 for hidden; sweep test |
| V5 Input Validation | yes | `normalise_zone` set membership; title/duration/agenda/reason caps; `call_url` `https://` only, no whitespace/control chars, ≤ 500; strict ints on MCP; `extra: forbid` bodies |
| V6 Cryptography | yes | stdlib `secrets` + `hashlib.sha256` (existing helpers); never hand-roll |
| V7 Logging | yes | token paths dropped from uvicorn and nginx logs, hashed limiter key, ids-only audit lines |
| V8 Data Protection | yes | ICS carries no attendee, email, username or RSVP; `Cache-Control: private, no-store`; no chat ids anywhere |
| V13 API | yes | per-IP + per-token limits, 429 `rate_limited`, HEAD supported, hidden from OpenAPI |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Feed token leaked through logs or a shared screenshot | Information disclosure | log filters (A12), revoke/regenerate, no account data in the feed |
| Token guessing / enumeration | Spoofing | 256-bit token, hash lookup, identical empty 404, rate limits |
| Member reading a 1:1 they are not in (IDOR) | Information disclosure | visibility clause on every read path, sweep test |
| Prompt injection via meeting title/agenda in MCP | Tampering | `untrusted()` wrapping, test like the docs tools |
| HTML/ICS injection via title, agenda, link | Tampering | Telegram `esc`/`attr`, RFC 5545 TEXT escaping and folding, sanitised Markdown in the UI, `https://` links with `rel="noopener noreferrer"` |
| Notification spam / duplicate DMs | Denial of service | ledger UNIQUE + ON CONFLICT, debounce, interval, digest |
| Member creating/editing meetings | Elevation of privilege | `require_lead` in the service, authz matrix rows |
| `javascript:` or `data:` call link | Tampering | validation refuses any scheme but `https` |

## Recommended Plan Split (coarse, serial waves in this worktree, MVP/tracer order)

1. **Schema** — `0020_calendar.py` (all of the Migration Plan), models, `conftest.py` triggers, `notification_service` reasons + `notify_user(meeting_id=, payload=)`, `test_layering.py` mirror move, `test_migrations.py` HEAD/FLOW repin + calendar tests.
2. **Time zones backend** — `core/timezones.py`, registration, `update_profile`, `create_user`/CLI `--timezone`, `UserResponse` effective fields, `/auth/me` `meeting_prefs`, `whoami`, `GET /meta/timezones` (public), the D-06 guard test; export + codegen.
3. **Recurrence core** — `core/recurrence.py`, `core/meeting_time.py` + the Q2 table tests.
4. **Meetings API** — `meeting_service` (CRUD, revision, cancel/restore, exceptions, re-keying `orphaned`, RSVP with `rsvp` changes, prefs), REST tag `meetings`, authz + forced-change rows, the visibility sweep; export + codegen.
5. **Notes** — Create notes (A2 slug, idempotent, template), `seed` pages, CLI `meetings-doc-note` (+ template, A15).
6. **Notify job** — `meeting_notify` (changes, reminders, RSVP alerts, ledger), `minute_key`, `Job.quiet`, `needs`, prune, `MEETING_NOTIFY_ENABLED`, bell response `meeting`/`payload`; jobs-view tests; load test once.
7. **Telegram** — reasons, `dm_input`/`telegram_format` meeting lines, bypass and expiry (A7), fan-out/outbox/format/isolation/secrets tests.
8. **ICS** — `core/ics.py` golden + property tests, feed token routes, the public route (limits, HEAD, 404), log filters, nginx location, revocation in reset/deactivate; `ALLOWED_FOR_PENDING`; export + codegen.
9. **MCP** — `upcoming_meetings`, ADR 0025 + README row + docAnchor case, `test_mcp.py` 37, `_docs/MCP-SETUP.md` «Созвоны» + auto-approve.
10. **UI: zones** — `shared/lib/timeZones.ts` (display rule D-07/A8, picker data), registration, Settings → Profile, Users page row action, error copy.
11. **UI: meetings** — `/meetings` (Week/Agenda, Drawer, RSVP, lead actions), the lead form with preview line, bell copy for the five reasons.
12. **UI: My work + Settings** — Upcoming meetings card, Settings → Meetings (switches, feed reveal once).
13. **Docs and merge kit** — ARCHITECTURE (component, data model, flow, public list, job order), CLAUDE.md, `_docs/MIGRATIONS.md`, `.env.example`, `deploy/README.md` (`meetings-doc-note`, edge note), CHANGELOG, the "rebase and renumber" checklist (D-40).

Plans 2–9 are backend and strictly serial (shared files: `models`, `schemas`, `openapi.json`, `trackerApi.ts`); 10–12 depend on the generated client from 2, 4 and 8.

## Sources

### Primary (HIGH confidence)
- Codebase files read this session: `CLAUDE.md`; `api/Dockerfile`; `api/pyproject.toml`; `api/uv.lock`; `api/alembic/versions/0019_daily.py`, `0017_telegram.py`; `api/src/models/{notification,user,scheduled_run,telegram}.py`; `api/src/services/{notification_service,telegram_outbox_service,docs_service,user_service,registration_service,report_service,github_service}.py`; `api/src/integrations/telegram_format.py`; `api/src/worker/{scheduler,jobs}.py`; `api/src/core/{security,deps,db,doc_outline,config}.py`; `api/src/api/v1/{auth,users,notifications}.py`; `api/src/schemas/{auth,user,signin,event}.py`; `api/src/mcp_server/tools/tickets.py`, `serializers.py`; `api/src/main.py`; `api/src/cli.py`; tests `test_layering, test_migrations, test_forced_change, test_authz_matrix, test_mcp, test_mcp_setup_doc, test_doc_outline, test_docs_visibility, test_telegram_format, test_github_status, test_worker_scheduler`; `ui/openapi-config.mjs`; `ui/nginx.conf`; `deploy/edge/ulbi.caddy`; `deploy/compose.yml`.
- Probes this session: zoneinfo fold table (venv); `python:3.12-slim` zone data with and without the wheel (docker); Node 26.13/ICU 79.1 `Intl` lists, `resolvedOptions`, short names; FastAPI 0.161.1 HEAD and `{token}.ics`; Alembic 1.20.1 batch rebuild with a named FK; ICS fold/escape sketch; slowapi 0.1.10 `key_func` source.
- RFC 5545 — https://www.rfc-editor.org/rfc/rfc5545.txt (§3.1 folding, §3.3.5 gap/overlap, §3.3.11 TEXT, §3.6.1 VEVENT required props, §3.7.2 METHOD).
- Cloudflare default cache behaviour — https://developers.cloudflare.com/cache/concepts/default-cache-behavior/

### Secondary (MEDIUM confidence)
- Google subscription link pattern — https://til.simonwillison.net/ics/google-calendar-ics-subscribe-link
- Google refresh cadence — https://usecarly.com/blog/google-calendar-ics-refresh-rate/ , https://nocal.app/help/ics-and-subscriptions/why-subscribed-calendars-dont-update-instantly
- Cancellation advice for feeds — https://subtracker.io/build/ics-calendar-feed-subscriptions

### Tertiary (LOW confidence)
- Firefox/Safari `Intl` zone spellings (not probed; covered by accepting both spellings).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — nothing new; versions read from the lock and the venv.
- Architecture: HIGH — every seam opened and, where risky, probed (rebuild, HEAD, fold, zone sets).
- Pitfalls: HIGH for codebase-pinned tests and logging; MEDIUM for calendar-client behaviour (UAT).

**Research date:** 2026-11-09
**Valid until:** 2026-12-09 (stable stack; re-check if `tzdata` or FastAPI is bumped)
