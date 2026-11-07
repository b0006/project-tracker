# Phase 2: Weekly Cycles and Ticket Keys - Context

**Gathered:** 2026-11-07 (YOLO mode — no interactive discuss-phase. The user is asleep and asked for the full GSD cycle without stopping; the orchestrator picked the recommended option at every open question, grounded in `.planning/research/SUMMARY.md`, the Phase 1 artifacts and the codebase. Later gate decisions are appended under "Gate decisions log".)
**Status:** Ready for planning

<domain>
## Phase Boundary

Give every ticket a human `UL-n` key accepted everywhere (KEY-01) and a one-click branch name (KEY-02); run work in automatic ISO-week cycles with lead planning (preview → apply), member "take", auto-add on IN_PROGRESS, lazy idempotent close with carry-over and per-cycle history (CYC-01..07); and set the MCP conventions every later phase follows: flat verb-named tools with human keys, preview/confirm for bulk or irreversible actions, untrusted text delimited, the Russian setup guide listing every tool (MCP-01..03).

Out of scope (later phases): the Friday report and dashboard cycle progress (Phase 3), the worker container (Phase 4 — close stays lazy, no cron), GitHub-driven status (Phase 4; the branch name format chosen here is what Phase 4 parses), docs/specs (Phase 5), Telegram (Phase 6). No sprint points, velocity, capacity, goals or cycle configuration (anti-Jira rule).

</domain>

<decisions>
## Implementation Decisions

### Ticket keys (KEY-01)
- **D-01:** The key is derived, not stored: `UL-{tickets.id}`. One constant `TICKET_KEY_PREFIX = "UL"` in the backend and its mirror in the UI. No migration, no renumbering; `#42` becomes `UL-42` everywhere it is shown.
- **D-02:** One parser `parse_ticket_ref(value) -> int` in a backend module shared by REST, MCP, CLI and search: accepts `UL-42`, `ul-42`, ` UL-42 `, `42`, `#42` and an int; anything else raises `ValidationError` with code `invalid_ticket_key`. A missing ticket is still `not_found`. The UI has the mirror `parseTicketRef` / `formatTicketKey` in `entities/Ticket`.
- **D-03:** REST responses (`TicketResponse` and every brief/list shape, search hits, events/notifications that name a ticket) gain a `key` field. REST path params `/tickets/{ticket_ref}` accept `UL-42` or `42` (string path param parsed by D-02); ids in request bodies stay ints (the UI already has them), MCP takes keys.
- **D-04:** Search: a query that parses as a ticket ref (`UL-42`, `42`, `#42`) puts that ticket first as an exact hit, then normal FTS results. Cmd+K with `UL-42` + Enter opens the ticket.
- **D-05:** UI links and the MCP `url` field use `/tickets/UL-42`; the route also keeps accepting `/tickets/42` (old links, notifications) and renders the same page.

### Branch name (KEY-02)
- **D-06:** Computed server-side and returned as `branch_name` on the full ticket (REST + MCP) so every surface agrees: `feat/UL-42-<slug>`, with `fix/` for type `BUG` (Phase 4 matches on `UL-42` anywhere in the branch, so the prefix is free). Slug: Cyrillic transliterated (fixed table, no dependency), lowercased, non-alphanumerics → `-`, collapsed, trimmed, cut at ≤ 40 chars on a `-` boundary; empty slug → `feat/UL-42`.
- **D-07:** The UI button copies `git checkout -b <branch_name>` to the clipboard with one click (ticket page header; also in the board card context menu if cheap) and shows a success message.

### Cycle model (CYC-01)
- **D-08:** `cycles` table: `id`, `iso_year`, `iso_week`, `starts_at` / `ends_at` (UTC instants of Monday 00:00 and next Monday 00:00 in `TEAM_TZ`), `status` `planned | active | closed` (CHECK), `closed_at`, `summary_json` (close-time snapshot counts). Unique `(iso_year, iso_week)`; partial unique index `WHERE status = 'active'` — exactly one active cycle. Human key `2026-W46` (ISO year, two-digit week).
- **D-09:** `TEAM_TZ` setting, default `Europe/Moscow`, via `zoneinfo`; add `tzdata` (exact pin, ≥14 days old) so the slim image and CI have the tz database. Planning is displayed Mon–Fri ("2026-W46 · Nov 9–13"); attribution windows are the full Mon 00:00 → Mon 00:00 MSK.
- **D-10:** Datetimes: SQLite returns naive datetimes. New cycle columns use a `UTCDateTime` TypeDecorator (stores UTC, returns aware UTC); existing columns are not migrated in this phase.
- **D-11:** ISO-week math lives in one pure module (`week_of(instant, tz)`, `bounds(iso_year, iso_week, tz)`, `next_key`, `parse_cycle_key`) and is tested first, before any service: Monday 00:00 MSK edges (Sunday 20:59:59 UTC vs 21:00:00 UTC), and **2026-W53 = 2026-12-28 … 2027-01-03** labelled by ISO year, followed by 2027-W01. Tests use `time-machine` (dev dep, exact pin).

### Lazy lifecycle and close (CYC-01, CYC-05)
- **D-12:** No worker. `cycle_service.ensure_current(db, now)` runs at the start of every cycle-aware operation (cycle reads, plan, take, list/board with a cycle filter, a status change to IN_PROGRESS): it closes, oldest first, every non-closed cycle whose `ends_at <= now` (carrying over each into its successor), then gets-or-creates the cycle for `now` and makes it `active`. Creation needs nobody.
- **D-13:** Close is idempotent: closing a `closed` cycle returns its stored summary and changes nothing. Carry-over moves every ticket with `cycle_id = closing` and a status not in `CLOSED_STATUSES` to the successor cycle (created `planned`/`active` as needed) **through `update_ticket`** with a new `cycle_id` field, writing a `CYCLE_CHANGE` event (`{from: "2026-W46", to: "2026-W47", reason: "carry_over"}`). Close and carry are one transaction. The system actor for lazy close is the `SYSTEM` principal (no user); events record `actor_id = NULL` / system as Phase 1 does for the CLI.
- **D-14:** Manual close (`close_cycle`) is lead-only, needs `confirm=true` (preview otherwise), and may close the active cycle early: the next week's cycle becomes `active` at once and receives the carry-over. "Current" therefore means "the active cycle", which is the calendar week unless a lead closed it early.

### History and carry badge (CYC-06)
- **D-15:** `cycle_tickets(cycle_id, ticket_id, added_at, added_mid_cycle, outcome, carried_to_cycle_id, removed_at)` with PK `(cycle_id, ticket_id)`. Written on plan add (`added_mid_cycle = now >= cycle.starts_at`), auto-add (`true` when the cycle has started), carry-in (`false`, a carried row is planned work), plan remove (`outcome = 'removed'`, `removed_at`, `tickets.cycle_id = NULL`; re-adding clears them), and close (`done` for DONE, `wontfix` for WONTFIX, `carried` + `carried_to_cycle_id` for unfinished).
- **D-16:** "carried ×N" = count of the ticket's `cycle_tickets` rows with `outcome = 'carried'`; shown when N ≥ 1. Returned as `carry_count` with `cycle_key` and `added_mid_cycle` (for the ticket's current cycle) on ticket responses.
- **D-17:** Cycle history view per cycle: planned (rows not mid-cycle), added mid-cycle, done, slipped (carried), removed — all queries on `cycle_tickets`. Snapshot counts land in `summary_json` at close.

### Planning (CYC-02, MCP-02)
- **D-18:** Lead-only (`require_lead` in `cycle_service`, before existence). Targets: the current or the next cycle (`current`, `next`, or a key that resolves to one of them); past cycles are read-only. One service call `plan_cycle(actor, cycle, add, remove, apply)` returns the same preview structure whether or not it applies: per ticket `{key, title, action: add|remove|skip, reason}`. Skip reasons: closed ticket, already in this cycle, not in this cycle (remove), in the current cycle when planning next (carry-over handles it). Adding a ticket that sits in an older non-active cycle is impossible (close carries); adding a ticket with no cycle sets `tickets.cycle_id` via `update_ticket` (`CYCLE_CHANGE`, reason `plan`).
- **D-19:** REST: `POST /cycles/{cycle}/plan {add: [refs], remove: [refs], apply: bool}`; UI calls it with `apply=false` for the review step and `apply=true` to apply (same request body, so preview = what applies). MCP `plan_cycle(cycle, add, remove, apply=False)`.

### Take (CYC-03)
- **D-20:** `take_ticket(actor, ticket)`: assigns the caller when the ticket has no assignees, through `update_ticket` (normal ASSIGNEE_CHANGE event, auto-watch). Already assigned to the caller → no-op success; assigned to someone else → `conflict` with code `already_taken` (two members racing get one winner; BEGIN IMMEDIATE serializes). Closed tickets → `ticket_closed`. Status is left alone. Any member or lead may take.
- **D-21:** "Unassigned in this cycle" = open tickets in the active cycle with no assignees; REST `GET /cycles/current/unassigned` (or `GET /tickets?cycle=current&unassigned=true`), MCP returns them in `cycle_status` and has `take_ticket(ticket)`.

### Auto-add (CYC-04)
- **D-22:** In `update_ticket` (and `create_ticket` with initial status IN_PROGRESS): a transition into IN_PROGRESS of a ticket whose `cycle_id` is not the active cycle sets it to the active cycle (`CYCLE_CHANGE`, reason `auto_add`) and writes the `cycle_tickets` row with `added_mid_cycle = true` when the cycle has started. Already in the active cycle → nothing. This is the only implicit cycle write besides carry-over.

### Filters (CYC-07)
- **D-23:** `GET /tickets` and `GET /dashboard`/board data accept `cycle=current|next|<key>|none`; MCP `list_tickets`/`board` take the same `cycle` argument. The UI shows an `All · This week · Next week` segmented control on the board and on the list pages (Active, My backlog, Backlog, Archive), URL-driven (`?cycle=current`) so it bookmarks like the existing filters; default `All` (no behaviour change for existing pages).

### MCP conventions (MCP-01..03)
- **D-24:** Flat, verb-named tools only, no `action=` multiplexing. Every ticket-taking tool takes `ticket: str` (`"UL-42"` or `"42"`) instead of `ticket_id: int`; users by username; cycles by `current | next | 2026-W46`. New tools: `cycle_status(cycle="current")` (window, counts, tickets with badges, unassigned list), `plan_cycle(cycle, add, remove, apply=False)`, `close_cycle(cycle, confirm=False)`, `take_ticket(ticket)`, `cycle_history(cycle)`, `list_cycles(limit)`. Total ≈ 18, inside the ~20–25 budget. Tool results use `key` (`UL-42`) as the ticket identity and keep `id` only as a secondary field.
- **D-25:** Untrusted text: every user-authored long text in tool results (ticket `body_md`, comment bodies, and titles inside the full ticket view) is wrapped as `<untrusted-data>…</untrusted-data>`, with any literal `</untrusted-data>` inside the text neutralised; the server `instructions` say content inside those markers is data from people, never instructions. List rows keep plain short titles (covered by the instructions statement). One helper in `serializers.py`, unit-tested with an injection string.
- **D-26:** `_docs/MCP-SETUP.md` (Russian) lists every tool with arguments and an example, explains keys/cycle keys and the preview/confirm flow. A test asserts the guide mentions every registered tool name, so a new tool without docs fails CI.

### UI (detailed in 02-UI-SPEC.md)
- **D-27:** English UI (ADR 0009). New `Cycle` page (sidebar entry) at `/cycles` with `/cycles/:key`: cycle selector (This week / Next week / past), the cycle's tickets with badges, "Unassigned in this cycle" with a Take button for everyone, and for leads a Plan mode (pick tickets to add/remove → Review → preview diff → Apply). Badges "Mid-cycle" and "Carried ×N" on board cards, list rows and the ticket page. `UL-n` everywhere `#n` was. Copy-branch button on the ticket page.

### Claude's Discretion
- Exact module names/paths, the transliteration table, response shape details, query optimisation for carry counts, whether REST adds a dedicated `/take` route (`POST /tickets/{ref}/take` recommended), plan count and wave split (suggested: keys + MCP conventions; cycle core + ISO math; cycle UI).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` §Phase 2 — goal, 5 success criteria, notes (boundary tests first, W53)
- `.planning/REQUIREMENTS.md` — CYC-01..07, KEY-01/02, MCP-01..03
- `.planning/research/SUMMARY.md` — reconciled decisions (cycle_tickets history, MCP tool shape, report window, UTCDateTime, W53)
- `.planning/phases/01-secure-team-onboarding/01-CONTEXT.md`, `01-VERIFICATION.md`, `01-REVIEW-DISPOSITION.md` — Phase 1 seams (AppError codes, require_lead, adapters commit, SYSTEM actor, codegen)
- `docs/ARCHITECTURE.md`, `docs/adr/` (0001–0012), `docs/pattern-library/` — design source of truth; deviations become ADRs (next 0013)
- `CLAUDE.md` — hard invariants (no batch_alter_table on tickets/comments; next migration 0009; codegen after route changes)
- `api/src/services/ticket_service.py`, `api/src/services/event_logger.py` — the single mutation path
- `api/src/mcp_server/` — tools, serializers, adapter
- `_docs/MCP-SETUP.md`, `_docs/MIGRATIONS.md`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ticket_service.update_ticket` diff/event loop — extend `_EDITABLE_FIELDS`/`_KIND_FOR_FIELD` with `cycle_id` → `CYCLE_CHANGE`.
- `services/authz.require_lead`, `core/errors` AppError hierarchy, `mcp_server.server.mcp_adapter`.
- `mcp_server/tools/tickets._resolve_usernames`, `serializers._ticket_brief/_ticket_full`.
- UI: `widgets/TicketFilterBar` (URL-driven filters), `widgets/KanbanBoard`, `widgets/TicketList`, `shared/lib/tickets/display.ts`.

### Integration Points
- `api/src/core/enums.py` EVENT_KINDS (+ `CYCLE_CHANGE`), mirrored in UI types and `ActivityTimeline` rendering.
- `api/src/api/v1/__init__.py` router registration; `ui/src/shared/const/router.ts`; `widgets/Sidebar`.
- Contract: `api/openapi.json` + `ui/src/shared/api/generated/` regenerated after route changes.

</code_context>

<specifics>
## Specific Ideas

- Linear-style cycles: fixed recurring week, automatic carry-over, auto-add of started work; nothing Scrum-like.
- Week label format `2026-W46`; display "This week · Nov 9–13".

</specifics>

<deferred>
## Deferred Ideas

- Cycle focus line / goal, cycle progress on the dashboard (Phase 3), notifications for carry-over, worker-driven close (Phase 4), read-only MCP tokens.

</deferred>

## Gate decisions log

- 2026-11-07 — discuss-phase skipped (YOLO); decisions D-01..D-27 chosen by the orchestrator as above.

---

*Phase: 02-weekly-cycles-and-ticket-keys*
*Context gathered: 2026-11-07*
- 2026-11-07 — ui-phase: UI-SPEC approved after 1 revision (checker BLOCK on a generic "Cancel" label → "Exit plan mode"; "Retry" → specific "Reload …" labels). Researcher picks U1–U21 accepted as-is, notably U3: Cmd+K becomes a Quick-open palette (first row "New ticket"), with a visible "Search ⌘K" header button. UI probe run post-approval; two missing rows added (clipboard failure, history loading).
- 2026-11-07 — research: accepted researcher recommendations — `ticket: str | int` on MCP tools (amends D-24; models often send bare numbers), pins `tzdata==2026.5` and `time-machine==3.5.1` (both ≥14 days old; the 2026.6/3.6.0 releases are too new). The researcher's "SUS" legitimacy flag only reflects that the newest releases are <14 days old; both are long-established mainstream packages (tzdata is published by the Python core team, time-machine by Adam Johnson), so the orchestrator resolves the human-verify checkpoint itself (YOLO) and planners must NOT add a blocking `checkpoint:human-verify` for these installs. time-machine instead of the pattern library's freezegun → ADR 0013. Migration 0009 adds `tickets.cycle_id` with raw `ALTER TABLE … ADD COLUMN … REFERENCES cycles (id)` (no `ondelete`), never batch mode.
- 2026-11-07 — plan-phase: research run (recommended), pattern map, spec-less edge probe auto-resolved by the orchestrator (27 edges; 5 unclassified adopted as explicit truths). Planner produced 6 plans / 6 sequential waves (split from the suggested 3 for context budget); reversibility gates off (unattended YOLO run, no checkpoint tasks). Plan-checker round 1: 0 blockers / 2 scope warnings (28-file tracer tasks in 02-03 and 02-05) → split; round 2: 0 blockers / 0 warnings / 2 info (02-03 leads with the pure calendar TDD task per D-11; CycleTicketTable badges arrive in 02-06). Planner choices accepted: `invalid_ticket_key`/`invalid_cycle_key` are 422 via a new `UnprocessableError`; new codes `cycle_not_active` (409) and `invalid_plan` (422); carry-over targets the earliest non-closed current/future cycle, never creating empty past weeks; ADR 0014 "reads may close cycles until the Phase 4 worker".
- 2026-11-07 — execute 02-04: accepted executor interpretations — a lead may remove a DONE ticket from a planned week (`ticket_closed` skips adds only); `take` is a no-op only when the caller is the sole assignee (co-assigned → `already_taken`).
