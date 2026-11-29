---
id: 0031
title: Phase dates and one on-track rule computed by the server
status: accepted
date: 2026-11-29
deciders: Andrew (lead), Claude
---

## Context
- A roadmap phase had only a free-text `schedule` ("W5–W6"), so nobody could see whether the team keeps to the plan. The course deadline is fixed and the lead wants every phase closed before it.
- MCP and REST are the main surfaces: a signal computed in the browser would be a second rule for every AI client to guess.
- The anti-Jira rule: no new configuration surface, and no score per person.

## Options considered
1. **Parse the free-text schedule into weeks:** no migration, but the text is people-written ("W10 (W8–W9 — праздники)") and a project "week 1" would need a setting.
2. **Dates on a phase, the signal computed in the UI:** MCP clients and the bot would each need their own copy of the rule.
3. **Dates on a phase, one pure rule on the server, returned on every phase read:** chosen.
4. **A team holiday calendar (a table or an env key) for the expected line:** a configuration surface for one break a year. Rejected; see Decision.

## Decision
- **Columns:** `phases.start_date` and `phases.due_date`, DATE, nullable (migration `0025_phase_dates`, plain `add_column`). Inclusive calendar days. They are set **together or not at all**, the start not after the due date, between 2000 and 2100, at most two years apart. The free-text `schedule` stays as it is.
- **Writes:** `POST /phases` and `PATCH /phases/{num}` take `start_date` and `due_date` as `YYYY-MM-DD` or null, under the same rules as every phase field: `require_lead` first, then the `revision`. The bodies stay loose, so a member gets 403 before any date is parsed; a bad date or window is 422 `invalid_phase` with `field`. A PATCH checks the window on the result (a date left out keeps its stored value): one date alone moves an existing window, a first window and a clear send both. The roadmap importer accepts optional `start_date` / `due_date` on a phase (create-only, like every other field); a file without them never reports the lead's dates as a difference. No MCP write, as for every phase field.
- **One rule:** `core/phase_track.py` (pure) is the only place the signal is computed; `roadmap_service` passes today's `TEAM_TZ` day. Every phase read (REST, MCP) carries `track {state, expected_pct, expected_done, days_left}`:
  - `done`: the phase is DONE, whatever the dates say;
  - `no_dates`: no window;
  - `overdue`: today is after `due_date` and the phase is not DONE;
  - `upcoming`: today is before `start_date`;
  - `behind`: inside the window, the done share of its tickets (DONE of every status but WONTFIX) is below the expected share by more than 10 points (`TOLERANCE`);
  - `on_track`: otherwise. A phase without tickets has nothing to measure and is on track until it is overdue.
- **Expected share:** linear over the window's own working days (Monday to Friday): the working days that ended before today, over all of them. The first day expects nothing, a weekend adds nothing, the due day is still inside.
- **Holidays:** there is no holiday calendar. A break is expressed by **not planning a phase across it**: end one phase before the break and start the next after it. The overall line then does not rise during the break, with no setting to keep.
- **The whole roadmap:** `GET /roadmap` (and MCP `roadmap`) carries `track {state, today, start_date, due_date, done, expected_done, total, phases}` over the numbered phases (the 999.x backlog has no plan): the tickets done in the dated phases against the plan's count for today, `overdue` when any phase is, `behind` when the tickets trail the plan by more than a tenth of them, and the number of phases in each state.
- **UI:** the phase editor gets two native date inputs; the Roadmap page gets a Timeline card (one row per numbered phase on a week scale, a bar from start to due filled by tickets done, a today line, closed phases solid with a check, optional phases dashed, undated phases listed without a bar; rows stack on a phone); the open-phase rows and the phase page show the dates, the state and "plan: n of m done by today". Counts, never a percentage on screen.

## Consequences
- Every client agrees: the state is a server field, the UI only names and draws it.
- The both-or-neither rule is enforced by the service, not by a CHECK (SQLite needs a table rebuild to add one, and `roadmap_service` is the one writer).
- The rule is per phase and per roadmap only; there is no per-person number.
- A phase planned across a break looks behind during it. That is the cost of having no calendar; the fix is to split the dates.
- `track` is computed on read from the team's day, so it changes at midnight `TEAM_TZ` with no job and no stored state.

## Follow-ups
- If the team wants a notice when a phase turns behind or overdue, it is a `log_event`-style bell notice from a worker job, not part of this change.
- A shaded holiday band on the timeline would need the calendar this ADR rejects; revisit only if the split-dates rule proves confusing.
