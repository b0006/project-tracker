---
id: 0025
title: Meeting calendar: occurrences in the organizer's zone, one notify job, tokenized ICS, MCP cap 37
status: accepted
date: 2026-11-09
deciders: Andrew (lead), Claude
---

## Context
- The team is spread across time zones, and its calls (the weekly sync, retros, demos, 1:1s) lived in chat messages with Moscow times that everyone converted by hand. The tracker had no meetings, no per-person zone and no calendar export.
- A weekly call is planned on the organizer's wall clock: "Thursday 20:00 Moscow" must stay 20:00 Moscow across a DST change anywhere, while a teammate's local time for it moves.
- Reminders and change notices must reach people once, even when the worker restarts or a lead edits a series several times in a minute, and must respect who is invited (a 1:1 leaves no trace for anyone outside it).
- People want the calls in the calendar app they already use, without the tracker holding their calendar credentials.
- Most of the team works through AI clients. [ADR 0022](0022-mcp-tool-budget-36.md) set the MCP cap at 36, and [ADR 0024](0024-soft-wip-limits-async-daily.md) filled it.

## Options considered
1. **Store a UTC start** vs **store the organizer's wall time and zone** (chosen): UTC is simple to sort, but a weekly series drifts by an hour for the organizer at every DST change.
2. **One global watermark for the notify job** vs **per-meeting cursors** (chosen): a watermark is one row, but a slow or failing meeting holds back every other meeting's notices.
3. **Export RRULE with VTIMEZONE** vs **export each occurrence as a UTC event** (chosen): RRULE is compact, but calendar apps differ on exceptions and zone data; UTC occurrences are read the same by every app.
4. **A new Telegram path for meetings** vs **DMs from the bell** (chosen): a separate path would duplicate quiet hours, retries and the outbox; the bell is already the guaranteed channel.
5. **No MCP tool (REST only)** vs **one read-only tool** (chosen): REST alone would push a daily question back to the web app.

## Decision
- **Occurrences live in the organizer's zone.** A series stores `start_local`, `tz`, duration and a weekly or biweekly rule; occurrences are expanded with `zoneinfo`, an ambiguous or missing wall time resolved with `fold=0` as RFC 5545 §3.3.5 describes. An occurrence's key is its original local date, so a skip, a move, an RSVP and notes keep their key when the time changes. Readers see the time in their own profile zone (the team zone when unset), with the organizer's time when the wall clocks differ.
- **One minute job notifies.** The worker's `meeting_notify` job runs every minute in the DB-backed scheduler. Every notice it writes is keyed in the `meeting_notices` ledger, so a rerun never sends twice; per-meeting `meeting_notify_cursors` advance only past a fully processed burst, after a short debounce, so a burst of edits gives one notice. Created, changed, cancelled, reminder (24 hours and 15 minutes before) and can't-come notices go to the bell through `notify_user`, only to people the meeting is visible to.
- **Telegram DMs come only from the bell.** A meeting notice becomes a DM through the existing fan-out. A DM expires at the occurrence's start, and the 15-minute reminder may bypass quiet hours when the person allows it.
- **The calendar feed is a tokenized ICS URL.** A user creates one `ulcal_` feed URL in Settings (shown once; only its sha256 is stored), revoked or regenerated at will and deleted by a lead password reset and a deactivation. The feed holds only the meetings its owner attends, as UTC events with stable UIDs and sequence numbers. It is rate-limited per token and per address, the uvicorn access log drops its path, and the app's nginx does not log it.
- **The MCP cap rises from 36 to 37** (raising ADR 0022's cap) for one read-only tool, `upcoming_meetings`: reading your next calls from an AI client is a daily need the REST-only route would push to the UI; one read tool, no writes. Meetings, RSVPs, notes and the feed are written in the web app and over REST only.

## Consequences
**Easier:**
- A teammate in any zone reads every call in their own time, in the app, the bell, Telegram, their calendar app and their AI client, from one service and one visibility rule.
- A worker restart or a burst of edits never duplicates a notice, and one slow meeting does not delay the others.
- Calendar apps subscribe without any account credentials; a lost URL is cut by regenerating it.

**Harder:**
- Occurrences are computed on read; lists, the feed and the job pay for the expansion each time.
- The feed URL is a credential in a path: every log on the way must drop it, including logs this repo does not own.
- The MCP surface is full again (37 of 37): a new tool needs a new ADR.

**Revisit when:** the team needs monthly or custom recurrence, two-way calendar sync, or a write over MCP.

## Follow-ups
- The shared Caddy edge's access log must drop `/api/v1/calendar/` like `/mcp/t/`; that filter is the edge owner's to add (requested, not in this repo).
- RRULE export, monthly recurrence and a per-user quiet window are deferred.
- The architecture overview ([ARCHITECTURE.md](../ARCHITECTURE.md)) and the project notes gain the meetings components and the MCP count.
