# Phase 3: Friday Report and Team Dashboard - Research

**Researched:** 2026-11-07
**Domain:** FastAPI + SQLAlchemy 2 async + SQLite (JSON1, triggers) + Alembic + MCP 2.x backend read model and report workflow; React 19 + AntD 6 + RTK Query codegen UI
**Confidence:** HIGH for the codebase seams (every claim below was read or probed this session), MEDIUM for a few product edge cases flagged in the Assumptions Log

## Summary

Phase 3 needs **no new dependencies**. Everything runs on the installed stack: SQLite JSON1 (`json_each`, `json_extract`) for spec labels and event payloads, SQLite `BEFORE UPDATE/DELETE` triggers for the immutable snapshot, stdlib `zoneinfo` + a hand-written Russian genitive-month table for the report header, AntD 6.3.6 `Mentions` for the `@` autocomplete, and the existing `log_event` fan-out for mention notifications. The codebase already has the patterns the phase extends: `ensure_current` + adapter commit, `require_lead` in services, `mcp_adapter` error translation, `untrusted()` wrapping, preview/confirm tools, `{detail, code}` errors, the forced-change and role matrices, and RTK codegen with `enhanceEndpoints` cache tags.

The research surfaced six things the planner must act on that CONTEXT.md does not already say: (1) **`my_work` already exists as an MCP tool** (`api/src/mcp_server/tools/tickets.py:129-155`), so D-23's "six new tools → 24" is really **five new tools + one extended tool → 23**; (2) `activity_events.created_at` and `notifications.created_at` are plain `DateTime(timezone=True)` on SQLite: they **read back naive**, and **an aware non-UTC bind is silently compared by its local wall-clock digits** (probed: a Moscow-aware bound missed a matching row), so every window bound must be `.astimezone(UTC)` and every read must `.replace(tzinfo=UTC)`; (3) the test `_truncate` fixture runs `DELETE FROM` on every table, which the append-only triggers will abort, so conftest must drop and re-create the triggers around the wipe (ADR 0005's follow-up says triggers go into conftest and `test_migrations.py` in the same change); (4) `cycle_service.resolve_cycle` does not know `previous` and `cycle_calendar` has no `prev_week`, so both need adding; (5) `AppError` has no payload field, so `unknown_ticket_keys` needs a small additive `extra` dict to return the key list; (6) `json_each` on a non-array JSON value (a legacy string or `null` label) yields rows, so the spec query needs the same `json_type(labels) = 'array' AND je.type = 'text'` guard `labels.py` already uses.

**Primary recommendation:** Build it as three backend plans (foundation: migration 0011 + `log_event` reasons + error extra; report service + REST + MCP; read model + mentions + `my_work`) followed by UI plans, with all window math in UTC through one `report_window` / `team_tz_date` helper, all user text through `untrusted()` on MCP, and the channel text rendered once by a pure `core/report_format.py`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Report window and roster
- **D-01:** A report belongs to one cycle (ISO week, `cycles` row). Attribution window = the cycle's `starts_at` → `ends_at` (Mon 00:00 → next Mon 00:00 `TEAM_TZ`, stored UTC, ADR/D-09 of Phase 2). "Done" is attributed by the timestamp of the `STATUS_CHANGE` event into DONE, never `updated_at`.
- **D-02:** A member may draft and submit for the **current** cycle or the **previous** one (late Monday submissions). Older cycles are read-only (`cycle_read_only`, 409). `cycle` argument accepts `current | previous | 2026-W45`.
- **D-03:** The reporting roster (the denominator of "6/8 submitted") = active users with role `member`. A lead may also draft and submit; a lead's submission appears in the team report text but leads are not counted in X/Y and never listed as missing. Deactivated users drop out of the roster.

#### Draft (REP-01)
- **D-04:** Deterministic, server-side, no LLM. `report_service.build_draft(db, user, cycle)` returns three plain-text sections, one line per ticket, `- UL-12 Title` (Russian status hint appended where useful, e.g. ` (на ревью)`):
  - **Что сделано:** tickets the user is assigned to (at build time) whose DONE event falls in the window; plus tickets the user moved into IN_REVIEW in the window and that are still IN_REVIEW, suffixed ` (на ревью)`.
  - **Что планируем:** the user's assigned open tickets (not DONE/WONTFIX/IDEA) that are in the current cycle or the next cycle, ordered IN_PROGRESS → IN_REVIEW → BLOCKED → TODO → BACKLOG, then priority; deduplicated against «Сделано».
  - **Сложности:** the text starts **empty**. The draft carries a separate `problems_hint` (Russian prompt: «Опишите своими словами, что мешало или может помешать. Если сложностей нет — напишите «Нет».») and lists the user's BLOCKED tickets as hints, never as pre-filled text. This is how «Сложности» always asks for the member's own words.
  - Empty sections stay empty (no filler text). Tickets titles are trimmed to 120 chars.
- **D-05:** Drafts are generated **on demand**: opening my report (UI page, `GET /reports/me`, MCP `draft_weekly_report`) creates the draft row if none exists. "Regenerate from activity" rebuilds the sections and overwrites the draft (UI asks to confirm; MCP `regenerate=true`). The lead has a "Generate drafts" action that creates missing drafts for every roster member (never overwrites an existing draft). Phase 4 calls the same service from the Fri 15:00 MSK schedule.

#### Edit and submit (REP-02)
- **D-06:** Table `weekly_reports` (mutable draft, one per user per cycle): `id`, `user_id` FK, `cycle_id` FK, `done_text`, `planned_text`, `problems_text`, `revision` int (optimistic concurrency, bumped on every save), `generated_at`, `updated_at`, `submitted_at` (latest submission, NULL until first submit). Unique `(user_id, cycle_id)`.
- **D-07:** Table `weekly_report_submissions` (append-only, immutable snapshot): `id`, `report_id` FK, `user_id`, `cycle_id`, `version` (1, 2, …), `done_text`, `planned_text`, `problems_text`, `ticket_refs_json` (every referenced key with its title at submit time), `rendered_text` (the member's block in channel format), `submitted_at`, `submitted_by`. SQLite triggers `RAISE(ABORT, 'weekly_report_submissions is append-only')` on UPDATE and DELETE make the snapshot unchangeable at the DB level, not only in code.
- **D-08:** Resubmission is allowed while the cycle is current or previous: it appends version N+1 (old snapshots stay). The team report uses the latest version per user. The UI shows "Submitted · edited after submit" when the draft changed since the latest submission.
- **D-09:** Submit validation (one function, all surfaces): every `UL-n` token in all three sections (regex case-insensitive, `UL-\d+`, also inside words boundaries) must name an existing ticket → else 422 `unknown_ticket_keys` with the list of keys; «Сложности» must be non-empty after strip → else 422 `problems_required`; each section ≤ 4000 chars, total ≤ 10000 → 422 `report_too_long`. Stale `revision` → 409 `stale_draft`.
- **D-10:** Submit is preview/confirm everywhere (MCP-02 rule): `confirm=false` validates and returns the rendered block without writing; `confirm=true` saves the draft sections and appends the snapshot in one transaction. The UI shows the preview in a confirm modal ("Submit report") then calls with `confirm=true`.

#### Team report (REP-03, REP-04)
- **D-11:** Computed on read from the latest submission per user for the cycle; no team row, no auto-posting. Lead-only (`require_lead`) over REST and MCP: status `submitted/expected` ("6/8 submitted"), the list of missing roster members, and the assembled text. Members see only their own report status (no "who is missing" list for members — avoids public shaming, matching the no-per-person-metrics decision).
- **D-12:** Channel format (plain text, Telegram-safe, no Markdown markup), Russian:
  ```
  Еженедельный отчёт · 2026-W45 (2–6 ноября)

  Иван Петров (@ivan)
  Что сделано:
  - UL-12 Название
  Что планируем:
  - UL-15 Название
  Сложности:
  Нет

  Мария … (@maria)
  …
  ```
  Members in roster order (name, case-insensitive), leads after members; empty sections render `—`. One click "Copy team report" copies exactly this text. A shared `report_format` module renders both the per-member block (stored in the snapshot) and the team text, so Phase 6 posts the same bytes.

#### Read model (DASH-01..06)
- **D-13:** One `team_query_service` (computed on read, no caching at 9 users) serves the dashboard REST endpoints, MCP `team_status` / `my_work` / `spec_progress`, and the report draft builder's ticket queries where they overlap.
- **D-14 (team view, DASH-01, DASH-05):** for every active user (members and leads, name order): `current` (assigned IN_PROGRESS), `in_review` (assigned IN_REVIEW), `blocked` (assigned BLOCKED), `last_active_on` (calendar date in `TEAM_TZ` of the user's latest activity event as actor or comment; day granularity only, rendered "today / yesterday / Tue, Nov 3"), `free = no IN_PROGRESS and no IN_REVIEW tickets` (shown as "Free", never "idle"), `suggested_next` for free people (an unassigned open ticket in the active cycle, ordered priority → id; free people in roster order get distinct suggestions while enough exist), and an empty `open_prs: []` slot for Phase 4. No counts per person, no ranking, no ordering by activity.
- **D-15 (stuck, DASH-03):** a ticket is stuck when its status is IN_PROGRESS, IN_REVIEW or BLOCKED and its latest `STATUS_CHANGE` event (or its creation when none) is older than `STUCK_AFTER_DAYS` (setting, default 3 calendar days). Flagged on the ticket ("No status change for 5 days"), listed in a team "Stuck" panel ordered oldest first; `prs_waiting_review: []` slot for Phase 4.
- **D-16 (cycle progress, DASH-04):** active cycle `done / total` where total = tickets currently in the cycle except WONTFIX, done = DONE; plus the cycle key and the Mon–Fri label. Shown as one progress bar (team-level, not per person).
- **D-17 (spec progress, DASH-04):** every label starting with `spec:` across all tickets (not cycle-bound), via `json_each(tickets.labels)`; `closed` = DONE or WONTFIX, `total` = all tickets with the label; sorted by open count desc, then label. Fully closed specs are listed after open ones.
- **D-18 (my work, DASH-02):** for the caller: tickets assigned to me in the active cycle (grouped by status), "waiting on you" = unread `mention` notifications from the last 14 days (ticket key, title, who mentioned, excerpt) plus a `reviews: []` slot that Phase 4 fills from GitHub review requests, and my report status for the current cycle (`not_started | draft | submitted | edited_after_submit`) with a link to the editor.
- **D-19 (REST, DASH-06):** `GET /team/status`, `GET /team/stuck` folded into status (one call: people + stuck + cycle progress), `GET /me/work`, `GET /specs/progress`. All `get_current_user`, all run `ensure_current` and commit (Phase 2 rule).

#### @mentions (MENT-01)
- **D-20:** `comment_service` parses `@username` mentions on add and on edit (edit notifies only usernames newly added compared to the previous body). Regex mirrors the username rule `[A-Za-z0-9._-]{2,32}`, preceded by start or a non-word, non-`@` char; mentions inside fenced code blocks and inline code are ignored; resolution is case-insensitive over **active** users; unknown names and self-mentions are ignored. Event payload gains `mentions: [usernames]`.
- **D-21:** `log_event` gains `extra_recipients: dict[int, str] | None` and every notification gets `reason` with precedence **mention > review_requested > assigned > watching** (reporter and watchers = watching). Migration 0011 adds `notifications.reason TEXT NOT NULL DEFAULT 'watching'` with plain `op.add_column` (notifications is not an FTS table). Mentioned people are **not** auto-subscribed as watchers (a mention is a ping, not a subscription). REST `NotificationResponse` and the bell show the reason ("mentioned you").
- **D-22:** UI comment editor gets `@` autocomplete over active users (username + name), inserting `@username `.

#### MCP (REP-07, DASH-06, MCP-01..03)
- **D-23:** Six new flat verb-named tools → 24 total (inside the ≤25 budget): `draft_weekly_report(cycle="current", regenerate=False)` → `draft_id`, `revision`, sections, `problems_hint`, rules; `submit_weekly_report(draft_id, done, planned, problems, revision, confirm=False)` → preview or stored snapshot; `team_report(cycle="current")` (lead-only); `team_status()`; `my_work()`; `spec_progress()`. Tool descriptions say: keep one line per `UL-n`, **never add tickets or work that is not in the draft or the member's own words**, «Сложности» must be written by the member, and submit only after the member confirms. Untrusted text (titles, sections, mention excerpts) wrapped with `untrusted()`. `test_mcp.py` locks the 24 names; `_docs/MCP-SETUP.md` documents each (the doc test enforces it); `submit_weekly_report` is not auto-approved in the guide.

#### UI (detailed in 03-UI-SPEC.md)
- **D-24:** English UI chrome (ADR 0009), Russian report content. New sidebar entries "Team" and "Report". Home (`/`) becomes "My work" (personal view + cycle progress), the team view lives at `/team` (stuck + cycle + spec progress), the member report editor at `/report` (`?cycle=previous` for last week), the lead assembly at `/report/team`. PR columns render nothing until Phase 4 (no empty "PRs" headers).

#### Migration
- **D-25:** One migration `0011_reports_and_mentions.py`: `weekly_reports`, `weekly_report_submissions` (+ the two append-only triggers), `notifications.reason`. No batch mode anywhere; tickets and comments untouched.

### Claude's Discretion
- Exact module and schema names, response field details, query shapes, the plan split (suggested: report backend first because the first team Friday is close; then read model + mentions; then UI), whether the Russian month/day label helper lives in `report_format` or `cycle_calendar`.

### Deferred Ideas (OUT OF SCOPE)
- Scheduled drafts + reminder (Phase 4), GitHub facts and PR columns (Phase 4), Telegram post and mention DMs (Phase 6), per-user report roster opt-out, report templates/config (anti-Jira: rejected), mentions in ticket bodies (only comments in MENT-01).

### Gate decisions log (relevant to planning)
- UI-SPEC approved (U1–U29 accepted). Notably U3 report autosave (1500 ms debounce + blur, `revision`, no Save button; `stale_draft` → Copy my text / Reload draft); U10 `/` is My work and `/dashboard` redirects; U11 sidebar My work · Team · Report (Users icon → IdcardOutlined); U12 Take only on my own Free card; U15 "12 of 30 tickets done", no percentages; U18 This week · Last week (+ read-only past weeks); U24 AntD `Mentions` in comment editors only; U27 phone-width app shell folded into this phase. The team status response must carry `today` (TEAM_TZ local date). Two UI assumptions: spec list < ~30 labels, Waiting on you < ~20 rows.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| REP-01 | Deterministic Friday draft, one line per `UL-n`, «Сложности» asks for own words | Draft queries over `STATUS_CHANGE` payload `to` (verified shape), UTC window binding pitfall, title one-line normalisation, `problems_hint` + BLOCKED hints computed on read (§Architecture Pattern 2, Pitfalls 1, 4, 5) |
| REP-02 | Edit + submit, submit checks every `UL-n` exists, unchangeable snapshot | `weekly_report_submissions` + triggers (probed), `revision` optimistic concurrency under BEGIN IMMEDIATE, key regex + batched existence check, `AppError.extra` for the key list (Pattern 3, Pitfalls 2, 3, 7) |
| REP-03 | Team report assembled from submissions, copyable in channel format | Pure `core/report_format.py`, team text = header + stored `rendered_text` blocks (byte-stable), RUF001 en-dash rule (probed) (Pattern 4, Pitfall 8) |
| REP-04 | Lead sees "6/8 submitted" | Roster query (active `member`s), Python `casefold` name sort, `require_lead` before lookup, authz matrix entries (Pattern 4, Security) |
| REP-07 | Whole report loop over MCP | `draft_weekly_report` / `submit_weekly_report` / `team_report` registration, `mcp_adapter`, `_actor(db)` first, name lock 23, guide doc test, auto-approve set (Pattern 6, Pitfall 9) |
| DASH-01 | Team view per person, last activity by day | `team_query_service.team_status`: grouped assignee queries, `max(activity_events.created_at)` by actor → TEAM_TZ date, `today` in response (Pattern 5) |
| DASH-02 | Personal view: cycle tickets, waiting on me, report status | `GET /me/work` + extended MCP `my_work`; unread `reason='mention'` notifications last 14 days; report status from draft vs latest snapshot text (Pattern 5) |
| DASH-03 | Stuck tickets by status movement | Latest `STATUS_CHANGE` per ticket (grouped `max`), fallback `tickets.created_at`, calendar-day diff in TEAM_TZ, new `STUCK_AFTER_DAYS` setting (Pattern 5, Pitfall 1) |
| DASH-04 | Cycle progress done/total, `spec:*` closed/total | Cycle progress from `tickets.cycle_id == active.id` minus WONTFIX; `json_each` query with array/text guard (probed) (Pattern 5, Pitfall 6) |
| DASH-05 | "Free" + suggested next unassigned cycle ticket | `cycle_unassigned`-style query, priority → id order, distinct suggestions in roster order (Pattern 5) |
| DASH-06 | Team status, my work, spec progress over REST and MCP | `api/v1/team.py` routes (ensure_current + commit), MCP `team_status`, `spec_progress`, extended `my_work`, codegen filter tags (Patterns 5, 6, 8) |
| MENT-01 | `@username` in a comment notifies via the bell even if not watching; shows in "waiting on you" | `log_event(extra_recipients=…)` + `notifications.reason` precedence, mention parser (code-block stripping, trailing punctuation), edit diff, `COMMENT_EDIT` payload gains `excerpt` (Pattern 7, Pitfalls 10, 11) |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Root `CLAUDE.md` and `docs/ARCHITECTURE.md` win over `.claude/CLAUDE.md` (the GSD-generated one is partly stale: it still says "Lockfile: missing", "no ESLint config", `mcp_server.py` single file; ignore those claims).

- **FSD import direction** `app → pages → widgets → features → entities → shared`; cross-slice imports only through `index.ts`.
- **Cycle membership changes only through `cycle_service`.** Every handler/tool that calls `ensure_current` commits, GETs included.
- **Every ticket change goes through `ticket_service` / `log_event`.** Never write `ActivityEvent` or `Notification` rows by hand. (Mention notifications therefore go through `log_event(extra_recipients=…)`, never a direct `Notification(...)` insert.)
- **Adapters commit, services only flush** (`test_layering.py` fails on any `.commit()`/`.rollback()` in `src/services/`).
- **Authorization lives in services** (`require_lead` before existence). MCP bypasses FastAPI deps.
- **New routes use `get_current_user`.**
- **SQLite transactions are BEGIN IMMEDIATE and short.**
- **Migrations deploy-safe and data-preserving; never `batch_alter_table` on `tickets` or `comments`; next revision is `0011_<slug>.py`.**
- **Contract:** after any route/schema change run `python -m src.export_openapi openapi.json` and `npm --prefix ui run codegen`, commit both; never hand-edit `ui/src/shared/api/generated/`.
- **No secrets in repo/docs.** iCloud symlinks (`api/.venv`, `ui/node_modules`) must never be touched.
- **MCP conventions:** flat verb-named tools (no `action=`), `ticket` args typed `TicketRefInput`, key-first results, `_actor(db)` first in every tool, `untrusted()` for user text, preview by default with `apply`/`confirm`. D-24 budget 18–25 tools. No user-creation/password tools.
- **Errors:** services raise `AppError`; REST `{detail, code}`; MCP `ToolError("… (code: …)")`; codes are a contract.
- **Lint:** `uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .` (rules `E, F, W, I, N, UP, B, SIM, RUF`, line length 100).
- **Supply chain:** no tool release younger than ~14 days, exact pins. (This phase adds none.)
- **Docs:** every phase that changes a seam updates `docs/ARCHITECTURE.md`; deviations are ADRs (next `0015`); `CHANGELOG.md`.
- **Deploy only when asked.** GSD workflow enforcement: edits only inside a GSD command.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Draft building (activity → three sections) | API / Backend (`report_service`) | Database (event queries) | Deterministic, shared by REST, MCP and the Phase 4 worker; no LLM |
| Submit validation (keys, lengths, «Сложности») | API / Backend (one service function) | — | "One function, all surfaces" (D-09); the UI never validates keys |
| Immutable snapshot | Database (append-only triggers) | API (insert-only code path) | D-07: unchangeable at the DB level, not only in code |
| Channel text rendering | API / Backend (pure `core/report_format.py`) | — | Byte-identical text for UI copy and Phase 6 posting; the UI never re-assembles |
| Team report + "6/8" | API / Backend (`require_lead` in service) | Browser (`RequireLead` UX only) | MCP bypasses routers, so the check is in the service |
| Team status / stuck / cycle / spec progress | API / Backend (`team_query_service`) | Database (`json_each`, grouped max) | One read model (D-13), computed on read |
| TEAM_TZ day labels | API (local `YYYY-MM-DD` strings + `today`) | Browser (`formatTeamDay` pure formatting) | No browser time-zone math (UI U17) |
| Mention parsing + recipients | API / Backend (`comment_service` → `log_event`) | — | Single fan-out point; server decides who is notified (UI-SPEC §5) |
| `@` autocomplete | Browser (AntD `Mentions`) | API (`GET /users` existing) | Pure input aid; server re-parses |
| Autosave with `revision` | Browser (debounce, single-flight) | API (409 `stale_draft`) | Server is the concurrency authority |
| Clipboard copy | Browser (`navigator.clipboard`) | — | Existing `CopyBranch` pattern |

## Standard Stack

### Core (all already installed; versions read this session)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| SQLAlchemy (asyncio) | 2.0.55 [VERIFIED: `.venv` import] | ORM, `func.json_each(...).table_valued(...)`, `JSON` path `["to"].as_string()` | Project ORM; table-valued functions documented [CITED: github.com/sqlalchemy/sqlalchemy rel_2_0_55 doc/build/tutorial/data_select.rst] |
| SQLite (JSON1, triggers) | 3.54.1 locally [VERIFIED: `sqlite3.sqlite_version`] | `json_each`, `json_extract`, `RAISE(ABORT, …)` triggers | Built in; `json_each` already used by `api/src/api/v1/labels.py:27-28` |
| Alembic | 1.20.1 [VERIFIED: `.venv` import] | Migration 0011 | Project standard |
| FastAPI | 0.161.1 [VERIFIED] | REST routers | Project standard |
| Pydantic | 2.14.1 [VERIFIED] | Request/response schemas | Project standard |
| mcp | 2.3.0 [VERIFIED: importlib.metadata] | `MCPServer` tools | Project standard |
| zoneinfo (stdlib) | Python 3.12 (Docker) / 3.13.18 (local venv) [VERIFIED] | TEAM_TZ dates | Already used by `cycle_service._tz()` |
| antd | 6.3.6 [VERIFIED: node_modules] | `Mentions`, `Progress`, `Segmented`, `Card`, `Flex` | Locked design system |
| @rc-component/mentions | 1.6.0 [VERIFIED: node_modules] | Under AntD `Mentions` | Transitive |
| @rtk-query/codegen-openapi | 2.2.0 [VERIFIED: ui/package.json:32] | Generated client | Project standard (ADR 0007) |
| time-machine | 3.5.1 [VERIFIED: api/pyproject.toml:33] | Clock control in tests (windows, staleness, 14-day mentions) | ADR 0013 |

### Supporting
None new.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-written Russian month table | Babel / `locale.setlocale` | Babel is a new dependency; `setlocale` depends on the container's locales (slim images lack `ru_RU`) and gives nominative months. Twelve genitive strings are trivial and deterministic. |
| SQLite triggers | Code-only immutability | D-07 locks triggers. |
| Text comparison for `edited_after_submit` | Extra `submitted_revision` column | Text compare is exact (an autosave of identical text does not flip the status) and needs no column; it costs one read of the latest snapshot. Recommended. |

**Installation:** none.

## Package Legitimacy Audit

This phase installs **no external packages** (Python or npm). The gate is not applicable.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
                ┌──────────── Browser (React/AntD) ────────────┐
                │ /report editor  /report/team  /team  /       │
                │ autosave(revision) · Mentions · clipboard     │
                └───────────────┬──────────────────────────────┘
                                │ REST /api/v1 (RTK codegen: tags reports, team)
 AI client ── MCP /mcp ──┐      │
 (token owner)           ▼      ▼
            ┌──────────── adapters (commit; ensure_current first) ─────────────┐
            │ mcp_server/tools/reports.py, team.py, tickets.my_work (extended)  │
            │ api/v1/reports.py, team.py, comments.py, notifications.py        │
            └──────┬──────────────────────┬───────────────────────┬────────────┘
                   ▼                      ▼                       ▼
         report_service           team_query_service        comment_service
   (build_draft, save, regen,   (team_status, stuck,       (parse mentions →
    submit preview/confirm,      cycle/spec progress,        resolve active users)
    team_report, create_drafts)  my_work)                          │
        │        │                    │                            ▼
        │        └──── uses ──────────┤                     event_logger.log_event
        ▼                             ▼                   (recipients dict uid→reason,
  core/report_format (pure)   core/cycle_calendar (pure)   precedence, extra_recipients)
  render_member_block,        prev_week, bounds,                   │
  render_team_text, ru dates  team-day helper                       ▼
        │                             │                   activity_events, notifications
        ▼                             ▼                         (reason column)
  weekly_reports ──1:N──► weekly_report_submissions   tickets(labels JSON) · cycles
  (mutable draft)          (INSERT only; triggers ABORT UPDATE/DELETE)
```

### Recommended Project Structure (new and changed files)
```
api/
├── alembic/versions/0011_reports_and_mentions.py   # tables, triggers, notifications.reason
├── src/core/report_format.py        # pure: Russian dates, member block, team text, key regex
├── src/core/cycle_calendar.py       # + prev_week()
├── src/core/config.py               # + STUCK_AFTER_DAYS: int = 3
├── src/core/errors.py               # + AppError.extra, codes docstring
├── src/models/report.py             # WeeklyReport, WeeklyReportSubmission
├── src/models/notification.py       # + reason
├── src/services/report_service.py   # draft/save/regenerate/submit/team_report/create_missing_drafts
├── src/services/team_query_service.py
├── src/services/mentions.py         # pure parser (or inside comment_service)
├── src/services/event_logger.py     # extra_recipients + reason precedence
├── src/services/comment_service.py  # mention hook on add/edit
├── src/services/cycle_service.py    # + resolve_report_cycle (current|previous|key, editable flag)
├── src/schemas/report.py, team.py, event.py (NotificationResponse.reason)
├── src/api/v1/reports.py, team.py   # routers (tags "reports", "team")
├── src/mcp_server/tools/reports.py, team.py; tools/tickets.py (my_work extended)
└── src/tests/test_reports*.py, test_team_status.py, test_mentions.py, test_mcp_reports.py
ui/src/
├── entities/Report, entities/Team   # generated hooks re-exported, cacheTags.ts, StuckTag, CycleProgressCard
├── features/EditReport, CopyTeamReport, GenerateDrafts, MarkdownEditor (mentions prop)
├── widgets/TeamView, MyWork, ReportWeekSelector, AppShell/Sidebar/Header (phone shell)
├── pages/MyWorkPage, TeamPage, ReportPage, TeamReportPage
└── shared/lib/formatTeamDay.ts, shared/ui/ChannelText, shared/api/getErrorCode.ts
```

### Pattern 1: Every window bound in UTC, every naive read made aware
**What:** `activity_events.created_at`, `notifications.created_at`, `tickets.created_at` are `DateTime(timezone=True)`, not `UTCDateTime`.
- `api/src/models/event.py:23-25` [VERIFIED: Read]: `created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True)`
- `api/src/models/notification.py:22-24` [VERIFIED: Read]: same `DateTime(timezone=True)` definition.
- `api/src/models/cycle.py:45-46` [VERIFIED: Read]: `starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)` / `ends_at: … UTCDateTime() …`

Probe this session (scratchpad `probe_events.py`): an event at 12:00 UTC; bound `created_at >= datetime(2026,11,9,13,tzinfo=ZoneInfo("Europe/Moscow"))` (= 10:00 UTC) returned `[]`, while the UTC bound returned the row; ORM reads came back with `tzinfo None` [VERIFIED: probe output `msk-aware bind …: []`, `orm read tz: None`]. So SQLAlchemy formats the bound by its wall-clock digits, it does not convert.

**Rule for every query in this phase:** bind only `cycle.starts_at` / `cycle.ends_at` (already UTC via `UTCDateTime`) or `datetime.now(UTC) - timedelta(...)`. Convert every read with one helper:
```python
# report_service / team_query_service shared helper (sketch)
def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

def team_date(dt: datetime) -> date:   # day granularity in TEAM_TZ
    return _aware(dt).astimezone(ZoneInfo(settings.TEAM_TZ)).date()
```

### Pattern 2: Draft from `STATUS_CHANGE` events (D-01, D-04)
`api/src/services/ticket_service.py:188-194` [VERIFIED: Read]: `_KIND_FOR_FIELD = { "status": "STATUS_CHANGE", "area": "AREA_CHANGE", "priority": "PRIORITY_CHANGE", "type": "TYPE_CHANGE", "labels": "LABEL_CHANGE", }`
`api/src/services/ticket_service.py:279-287` [VERIFIED: Read]: `kind = _KIND_FOR_FIELD.get(field, "EDIT")` … `payload={"field": field, "from": _serialize(old), "to": _serialize(new)}`
`api/src/core/enums.py:9` [VERIFIED: Read]: `STATUSES = ["IDEA", "BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "WONTFIX"]`; `:11` `PRIORITIES = ["LOW", "MEDIUM", "HIGH", "URGENT"]`; `:31` `CLOSED_STATUSES = {"DONE", "WONTFIX"}`

`create_ticket` logs only `kind="CREATE"` with `payload={"title": title, "assignees": deduped}` (`ticket_service.py:171-177`) [VERIFIED: Read]: a ticket **created** directly as DONE or IN_REVIEW has **no** `STATUS_CHANGE` row.

The JSON path filter compiles to `JSON_EXTRACT(activity_events.payload_json, ?) = ?` [VERIFIED: probe compile output].

```python
# Sketch: tickets moved into DONE inside the cycle window, still DONE, assigned to `user` now
to = ActivityEvent.payload_json["to"].as_string()
done_ev = (
    select(ActivityEvent.ticket_id, func.max(ActivityEvent.created_at).label("at"))
    .where(
        ActivityEvent.kind == "STATUS_CHANGE",
        to == "DONE",
        ActivityEvent.created_at >= cycle.starts_at,   # UTC (UTCDateTime)
        ActivityEvent.created_at < cycle.ends_at,
    )
    .group_by(ActivityEvent.ticket_id)
    .subquery()
)
mine = select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == user.id)
rows = await db.execute(
    select(Ticket, done_ev.c.at)
    .join(done_ev, done_ev.c.ticket_id == Ticket.id)
    .where(Ticket.id.in_(mine), Ticket.status == "DONE")
    .order_by(done_ev.c.at, Ticket.id)
)
```
- **In review:** same subquery with `to == "IN_REVIEW"`, `Ticket.status == "IN_REVIEW"`, and `(ActivityEvent.actor_id == user.id) OR user is assignee` (see Assumption A2: Phase 4's GitHub user will be the actor of IN_REVIEW moves).
- **Planned:** `Ticket.id.in_(mine)`, `Ticket.status.notin_(["DONE", "WONTFIX", "IDEA"])`, `Ticket.cycle_id.in_({active.id, next_cycle.id if it exists})`, minus the Done-section ids; sort in Python by `STATUS_ORDER = ["IN_PROGRESS", "IN_REVIEW", "BLOCKED", "TODO", "BACKLOG"]`, then priority descending (`URGENT, HIGH, MEDIUM, LOW`), then id. "Current or next" is relative to the **active** cycle at build time, also for a previous-week report (carry-over moved those tickets into the active week anyway).
- **Blocked hints:** `mine` + `status == "BLOCKED"`, computed on read, never stored, never in `problems_text`.
- **Line format:** `- UL-{id} {title_one_line}` where `title_one_line = " ".join(title.split())` then cut to 120 chars (append `…` when cut). Titles are `String(500)` with only `min_length=1, max_length=500` (`schemas/ticket.py:42`) [VERIFIED: grep + Read of model `ticket.py:30`], so a title can contain newlines.

### Pattern 3: Report storage, revision and append-only snapshot (D-06..D-10)
Model sketch (`api/src/models/report.py`), constraint and index names must match the migration exactly so `alembic check` stays clean (the 0009 precedent):
```python
class WeeklyReport(Base):
    __tablename__ = "weekly_reports"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id"), nullable=False)
    done_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    planned_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    problems_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "cycle_id", name="uq_weekly_reports_user_cycle"),)

class WeeklyReportSubmission(Base):
    __tablename__ = "weekly_report_submissions"
    id, report_id (FK weekly_reports.id), user_id (FK users.id), cycle_id (FK cycles.id),
    version int, done_text/planned_text/problems_text Text, ticket_refs_json JSON,
    rendered_text Text, submitted_at UTCDateTime, submitted_by (FK users.id)
    __table_args__ = (
        UniqueConstraint("report_id", "version", name="uq_weekly_report_submissions_version"),
        Index("ix_weekly_report_submissions_cycle_user", "cycle_id", "user_id"),
    )
```
- Use `UTCDateTime` for every new timestamp (rule in `api/src/core/types.py:3-6` [VERIFIED: Read]: "Use it for new and changed timestamp columns").
- Do **not** use `TimestampMixin` here (it is naive `DateTime(timezone=True)`; `models/base.py:19-25`).
- No `ondelete` on these FKs (users and cycles are never deleted; a `CASCADE` from `weekly_reports` would collide with the DELETE trigger anyway, and inline REFERENCES options drift `alembic check`, per 0009's docstring).
- **Save (autosave):** inside the BEGIN IMMEDIATE transaction, `if report.revision != body.revision: raise ConflictError("stale_draft", …)`; then write the three texts, `revision += 1`, `updated_at = now`. Writers are serialised by BEGIN IMMEDIATE (`core/db.py` docstring), so read-check-write is safe.
- **Submit confirm=true:** same revision check → save texts → `version = max(version)+1` for that report (the unique constraint is the backstop) → insert snapshot → `report.submitted_at = now`, `revision += 1` → return the new `revision` so the UI keeps autosaving without a stale conflict.
- **Status:** `not_started` (no row) · `draft` (row, no snapshot) · `submitted` (latest snapshot texts == draft texts) · `edited_after_submit` (texts differ).
- **Triggers** (probed this session with plain `sqlite3`: `UPDATE` and `DELETE` raised `IntegrityError weekly_report_submissions is append-only`; `DELETE FROM` the parent raised `IntegrityError FOREIGN KEY constraint failed`; after `DROP TRIGGER` the delete succeeded) [VERIFIED: probe output]:
```sql
CREATE TRIGGER weekly_report_submissions_no_update BEFORE UPDATE ON weekly_report_submissions
BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;
CREATE TRIGGER weekly_report_submissions_no_delete BEFORE DELETE ON weekly_report_submissions
BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;
```

### Pattern 4: Pure channel formatter (`api/src/core/report_format.py`)
- No DB, no settings, no clock (like `cycle_calendar.py` and `ticket_keys.py`, which are pure by docstring).
- `render_member_block(name, username, done, planned, problems) -> str` — headings exactly `Что сделано:`, `Что планируем:`, `Сложности:`; a section that is empty after strip renders `—`; normalise `\r\n` → `\n`, strip trailing spaces per line and leading/trailing blank lines.
- `render_team_text(cycle_key, first_day, last_day, blocks: list[str]) -> str` = `f"Еженедельный отчёт · {key} ({ru_range})"` + `"\n\n"` + `"\n\n".join(blocks)`. **Blocks are the stored `rendered_text` of each latest snapshot**, so the posted bytes equal what each member previewed and submitted.
- `ru_range(first_day, last_day)`: `2–6 ноября`; across months `30 ноября – 4 декабря`; across years `28 декабря – 1 января`. Genitive months: января, февраля, марта, апреля, мая, июня, июля, августа, сентября, октября, ноября, декабря.
- **RUF001:** ruff 0.17.2 with the project config flags the EN DASH in a string literal (`RUF001 String contains ambiguous '–' (EN DASH)`), but not Cyrillic words, the em dash `—`, `·` or `«»` [VERIFIED: ruff probe output]. Write the en dash as `"–"` (constant `EN_DASH`), or `# noqa: RUF001` like `user_service.py:56`.
- `TICKET_KEY_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])UL-(\d+)(?!\d)", re.IGNORECASE)` for D-09 (see Assumption A3 on "inside word boundaries").
- Order: members by `(name.casefold(), id)` then leads by the same key, in Python (SQLite `ORDER BY name` is binary; `users.py:28-44` lists users with `User.name.asc()`).

### Pattern 5: `team_query_service` (D-13..D-19)
Shape per call (computed on read; each is a handful of queries at 9 users):
- **People:** active users; one query of `(TicketAssignee.user_id, Ticket)` for statuses `IN_PROGRESS, IN_REVIEW, BLOCKED`; one grouped query `select(ActivityEvent.actor_id, func.max(ActivityEvent.created_at)).where(actor_id.in_(ids)).group_by(actor_id)` → `team_date(...)`. Comments already produce `COMMENT_ADD` events with the author as actor (`comment_service.py:23-29`), so events alone cover "actor or comment". System events have `actor_id NULL` and drop out.
- **Free + suggested next:** `free = not current and not in_review`. Candidates: active cycle, no assignee (`~exists()` on `TicketAssignee`, as `cycle_service._unowned`), status in `TODO, BACKLOG` (Assumption A5), ordered priority desc → id; hand out distinct candidates to free people in roster order.
- **Stuck:** tickets with status in `IN_PROGRESS, IN_REVIEW, BLOCKED`; `last = coalesce(max STATUS_CHANGE created_at, tickets.created_at)` via an outer join on a grouped subquery; `days = (today_tz - team_date(last)).days`; stuck when `days >= settings.STUCK_AFTER_DAYS`; order oldest first. Return `stuck_days` on ticket rows so person cards and My work can show the tag from the same data.
- **Cycle progress:** `Ticket.cycle_id == active.id`, `total = count(status != 'WONTFIX')`, `done = count(status == 'DONE')`, plus `key`, `first_day`, `last_day` (`cycle_calendar.first_last_day`).
- **Spec progress (probed, works on SQLAlchemy 2.0.55 + SQLite):**
```python
je = func.json_each(Ticket.labels).table_valued("value", "type").alias("je")
pairs = (
    select(Ticket.id.label("tid"), Ticket.status, je.c.value.label("label"))
    .select_from(Ticket)
    .join(je, je.c.type == "text")
    .where(func.json_type(Ticket.labels) == "array", func.substr(je.c.value, 1, 5) == "spec:")
    .distinct()
    .subquery()
)
closed = func.sum(case((pairs.c.status.in_(["DONE", "WONTFIX"]), 1), else_=0))
stmt = select(pairs.c.label, func.count().label("total"), closed.label("closed")).group_by(pairs.c.label)
```
  Probe result on fixtures `["spec:login","x"]`/DONE, `["spec:login"]`/TODO, `None`, `"spec:bad"`, `["spec:pay"]`/WONTFIX: `[('spec:login', 2, 1), ('spec:pay', 1, 1)]` [VERIFIED: probe output]. Do **not** use `.render_derived(name=…)`: on SQLite it renders `AS je(value, type)` and fails with `near "(": syntax error` [VERIFIED: probe error]. Use `substr(...) = 'spec:'` (case-sensitive) rather than `LIKE 'spec:%'` (ASCII case-insensitive in SQLite), to match the board's exact label filter `func.instr(func.json(Ticket.labels), f'"{label}"') > 0` (`api/v1/tickets.py:125`) [VERIFIED: grep]. Sort in Python: open count desc, then label; fully closed after.
- **My work:** active-cycle tickets assigned to me grouped by status (incl. DONE → "Done this week"); `waiting_on_you`: `Notification` join `ActivityEvent` join `Ticket` (+ actor `User`), `user_id == me`, `reason == 'mention'`, `read_at IS NULL`, `created_at >= now(UTC) - 14 days`, newest first; `reviews: []`; `report` status for the active cycle (read only, never creates a draft).
- **Responses carry** `today` (TEAM_TZ ISO date) and `stuck_after_days` (for the Stuck subtitle copy "{N} days").

### Pattern 6: MCP tools
- Registration pattern (`api/src/mcp_server/tools/cycles.py:45-47`) [VERIFIED: grep]: `@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))` / `@mcp_adapter` / `async def cycle_status(cycle: str = "current") -> dict[str, Any]:`; every body opens `async with SessionLocal() as db:` then `me = await _actor(db)` first, commits after `ensure_current`.
- New module `tools/reports.py`: `draft_weekly_report(cycle="current", regenerate=False)` (writes: creates/overwrites the draft, so **not** read-only, not auto-approved), `submit_weekly_report(draft_id: int, done: str, planned: str, problems: str, revision: int, confirm: bool = False)` (`destructive_hint`-style annotation like `close_cycle`), `team_report(cycle="current")` (read-only, lead-only via the service). New module `tools/team.py`: `team_status()`, `spec_progress()` (read-only).
- **`my_work` exists** (`tools/tickets.py:129-155`) [VERIFIED: Read]: `async def my_work() -> dict[str, Any]: """My open tickets (assigned to me, not DONE/WONTFIX), grouped by status."""` returning `{"me": me.username, "total": len(rows), "by_status": grouped}`. Extend it in place: keep `me`, `total`, `by_status` (backward compatible for the setup guide's check prompt), add `cycle`, `this_week` (active-cycle groups), `waiting_on_you`, `reviews: []`, `report`. It stays read-only and stays in the auto-approve arrays.
- **Tool count:** `test_mcp.py:293-299` [VERIFIED: Read]: `assert names == ALL_TOOLS`, `assert len(names) == 18`, `assert 18 <= len(names) <= 25`. After this phase: **23** (`draft_weekly_report`, `submit_weekly_report`, `team_report`, `team_status`, `spec_progress` added). Update `ALL_TOOLS` (add a `REPORT_TOOLS` / `TEAM_TOOLS` set), the count, and the test name.
- **Guide:** `test_mcp_setup_doc.py:20-31` [VERIFIED: Read] `AUTO_APPROVE_OK = { "whoami", "my_work", "board", "list_tickets", "get_ticket", "search", "ticket_history", "cycle_status", "list_cycles", "cycle_history", }`. Add `team_status`, `spec_progress`, `team_report` to that set and to the guide's two arrays (`_docs/MCP-SETUP.md:29,45`) if desired; never `draft_weekly_report` or `submit_weekly_report`. Every new tool name must appear backticked in the guide (`test_guide_lists_every_tool`).
- **Forced-change matrix** builds args from the schema's `required` list with `_SAMPLE = {"integer": 1, "string": "x", "boolean": True, "array": []}` (`test_forced_change.py`) [VERIFIED: Read], so `_actor(db)` must run before any validation of `draft_id` / `revision` or the test sees the wrong error.
- **Untrusted text:** wrap draft sections, titles in hints, submitted texts, `rendered_text`, `team_text` and mention excerpts with `untrusted()`; update the server `instructions` string, which lists the tools whose titles come without markers.
- **Descriptions** must state D-23's rules verbatim in English (one line per `UL-n`; never add tickets or work not in the draft or the member's own words; «Сложности» written by the member; submit with `confirm=true` only after the member agreed to the preview).

### Pattern 7: Mentions → `log_event(extra_recipients=…)`
Current fan-out (`api/src/services/event_logger.py:20-45, 48-64`) [VERIFIED: Read]: `async def log_event(db, *, ticket, actor_id, kind, payload=None, notify=True)`; recipients = `ticket.assignees` + `ticket.reporter_id` + `Watcher.user_id` rows, minus `actor_id`; one `Notification(user_id=uid, event_id=event.id)` each.

Change to a `dict[int, str]` with precedence:
```python
REASON_RANK = {"mention": 0, "review_requested": 1, "assigned": 2, "watching": 3}

def _put(out: dict[int, str], uid: int, reason: str) -> None:
    if uid not in out or REASON_RANK[reason] < REASON_RANK[out[uid]]:
        out[uid] = reason
# assignees → "assigned"; reporter + watchers → "watching"; extra_recipients merged by rank;
# then out.pop(actor_id, None) when actor_id is not None; Notification(..., reason=reason)
```
`notify=False` keeps writing no rows at all (carry-over, auto-add). Existing callers need no change (`extra_recipients=None`).

Parser (pure, unit-tested):
- Strip fenced blocks (```` ``` ```` / `~~~` to the matching fence, multiline) and inline code spans before matching.
- `MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9._-]{2,32})")` (mirrors `USERNAME_NEW_RE = r"^[A-Za-z0-9._-]{2,32}$"`, `user_service.py:34` [VERIFIED: Read]). The `\w` lookbehind (Unicode in Python) keeps `ivan@example.com` from matching.
- Resolve each token case-insensitively among **active** users with SQLite `lower()` on both sides, as `get_user_by_username_ci` does (`user_service.py:67-76`): one query `func.lower(User.username).in_([t.lower() …])`. If a token does not resolve and ends with `.`, `-` or `_`, retry with those stripped (`thanks @ivan.`).
- Drop the author; no auto-watch.
- **Add:** `extra = {uid: "mention"}`; payload `{"comment_id", "excerpt", "mentions": [usernames]}`.
- **Edit:** parse old and new bodies, notify only `new_ids - old_ids`; today's `COMMENT_EDIT` payload is `{"comment_id": comment.id}` only (`comment_service.py:44`) [VERIFIED: Read], so add `"excerpt": body_md[:120]` and `"mentions": [...]` or "waiting on you" has no excerpt for edit-mentions. Capture the old body before assigning `comment.body_md`.
- `MCP add_comment` goes through `comment_service.add_comment` (`tools/tickets.py:425-446`) [VERIFIED: Read], so MCP comments notify mentions with no extra work. There is no MCP comment-edit tool.

### Pattern 8: REST + contract
- Routers: `api/v1/reports.py` (tag `reports`) and `api/v1/team.py` (tag `team`), registered in `api/v1/__init__.py` like `cycles` (`router.include_router(cycles.router, tags=["cycles"])`, line 31).
- Recommended paths (handler names drive generated hook names; keep them distinct from hand-written ones like `listNotifications`, `getDashboard`):

| Method + path | Handler | Notes |
|---|---|---|
| `GET /reports/me?cycle=current\|previous\|<key>` | `get_my_report` | Editable week: creates the draft if missing (D-05) and commits. Older week: read-only view, never creates |
| `PUT /reports/{report_id}` | `save_report` | `{done, planned, problems, revision}` → 409 `stale_draft`, 409 `cycle_read_only` |
| `POST /reports/{report_id}/regenerate` | `regenerate_report` | Overwrites all three sections, clears «Сложности», `revision += 1` |
| `POST /reports/{report_id}/submit` | `submit_report` | `{done, planned, problems, revision, confirm}` |
| `GET /reports/team?cycle=` | `get_team_report` | Lead-only in the service |
| `POST /reports/team/drafts` | `create_missing_drafts` | Lead-only; body `{cycle}`; never overwrites |
| `GET /team/status` | `team_status` | People + stuck + cycle progress + `today` |
| `GET /me/work` | `get_my_work` | |
| `GET /specs/progress` | `spec_progress` | |

- Path-parameter routes with a static sibling (`/reports/team` vs `/reports/{report_id}`): declare the static routes first and type `report_id: int`.
- Ownership: a `report_id` that is not the caller's is **404 `not_found`** (no enumeration). Team endpoints call `require_lead(actor)` before parsing the cycle (the `plan_cycle` precedent).
- **Codegen filter** (`ui/openapi-config.mjs:19-20`) [VERIFIED: Read]: `(def.operation.tags ?? []).some((t) => ['auth', 'users', 'cycles'].includes(t))`. Add `'reports'`, `'team'`. Add the same tag strings to `rtkApi` `tagTypes` (`ui/src/shared/api/rtkApi.ts:140-152` [VERIFIED: Read] currently `'User', 'Ticket', 'TicketList', 'Comment', 'Notification', 'Attachment', 'Dashboard', 'ApiToken', 'auth', 'users', 'cycles'`), so hand-written `markRead` (`entities/Notification/api/notificationApi.ts:25-31`) and `takeTicket` (`entities/Cycle/api/cacheTags.ts`) can invalidate `'team'`.
- `NotificationResponse` gains `reason: str` (`schemas/event.py:28-36`); notifications stay hand-written in the UI (not in the codegen filter), so also update `ui/src/entities/Notification/model/types.ts`.
- Validation mapping (`main.py:130-137`) [VERIFIED: Read] `_VALIDATION_FIELD_CODES = { "ticket_ref": "invalid_ticket_key", "cycle": "invalid_cycle_key", "add": "invalid_plan", "remove": "invalid_plan", "username": "username_invalid", "new_password": "password_too_short", }`. Give the section fields a loose Pydantic hard cap (e.g. 50 000) and let the service raise `report_too_long`; also map `done`, `planned`, `problems` → `report_too_long` there and `revision` → `invalid_input` is fine.

### Anti-Patterns to Avoid
- **Binding `datetime.now(ZoneInfo("Europe/Moscow"))` or any non-UTC aware value in a WHERE clause:** silently wrong windows (Pattern 1).
- **Comparing a naive ORM datetime with an aware one in Python:** `TypeError` (the reason `UTCDateTime` exists, `core/types.py:3-6`).
- **Inserting `Notification` rows in `comment_service`:** breaks the single fan-out invariant; use `extra_recipients`.
- **Rebuilding the team text from current names/titles on read:** Phase 6 would post different bytes than the members previewed; use stored `rendered_text`.
- **Counting per person or sorting people by activity** in any response (anti-surveillance rule).
- **A GET that creates a past-week draft:** read-only weeks must never write (UI U19).
- **`batch_alter_table` anywhere in 0011.**

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| `@` autocomplete popup | Custom caret-tracking dropdown | AntD `Mentions` (`prefix="@"`, `split=" "`, `options`, `filterOption`, `loading`, `notFoundContent`) [CITED: github.com/ant-design/ant-design 6.5.0 components/mentions/index.en-US.md; VERIFIED: node_modules type defs] | Listbox keyboard handling (Enter picks, does not submit) is built in |
| Textarea handle in `Mentions` | `ref.textarea` | `ref.nativeElement.querySelector('textarea')` | `MentionsRef.textarea` is `@deprecated It may not work as expected` (`@rc-component/mentions/lib/Mentions.d.ts:54-56`) [VERIFIED: Read] |
| Label explode | Python loop over every ticket's labels | `json_each` table-valued join | Already the project pattern (`labels.py`) |
| Immutability | "never call update" convention | SQLite triggers (D-07) | DB-level guarantee |
| Ticket key parsing in the report text | Ad-hoc `int()` | `TICKET_KEY_IN_TEXT` + range check `1..999_999_999` mirroring `parse_ticket_ref` (`ticket_keys.py`: `_MAX_ID = 999_999_999`) | Out-of-range digits would otherwise overflow SQLite (the documented reason for the cap) |
| ISO week arithmetic | `timedelta(weeks=-1)` on keys | `cycle_calendar.prev_week` (new, mirror of `next_week`) | W53/W01 boundaries are already pinned for `next_week` |
| Error copy | Interpolating server `detail` | `errorMessage(getErrorCode(e))` + render the `keys` payload separately | UI rule since Phase 1 |
| Clipboard | New helper | `CopyBranchButton` pattern (`navigator.clipboard.writeText` in try/catch + toasts) | Existing |

**Key insight:** every hard part here (time zones, fan-out, immutability, JSON arrays, keyboard popups) already has an exact precedent or a built-in; the risk is in bypassing those precedents, not in missing libraries.

## Runtime State Inventory

Not a rename/refactor phase. One data-shape note: existing `notifications` rows get `reason = 'watching'` from the server default (including old assignee notifications that would be `assigned` today). Harmless: only `mention` is read by any new code, and no old row can be a mention. No backfill needed.

## Common Pitfalls

### Pitfall 1: Time-zone mismatches in windows, staleness and "last active"
**What goes wrong:** Done tickets on Sunday night or Monday 00:30 MSK land in the wrong week; stuck days off by one; "Active yesterday" wrong after 21:00 UTC.
**Why it happens:** naive storage + digit-wise binding (Pattern 1, probed).
**How to avoid:** bind only UTC; `_aware()` every read; day math only via `team_date()`; tests with `time_machine.travel(..., tick=False)` at 2026-11-08 20:59 / 21:01 UTC (Sunday 23:59 / Monday 00:01 MSK).
**Warning signs:** a test passes only when the machine TZ is UTC.

### Pitfall 2: Test `_truncate` vs append-only triggers
**What goes wrong:** every test after the first submission fails in teardown with `IntegrityError: weekly_report_submissions is append-only`.
**Why it happens:** `conftest.py:95-110` [VERIFIED: Read] runs `DELETE FROM {table}` for each of `"cycle_tickets", "notifications", "activity_events", "watchers", "attachments", "comments", "ticket_assignees", "tickets", "ticket_key_watermark", "cycles", "api_tokens", "revoked_refresh_tokens", "users"`, and a BEFORE DELETE trigger aborts it (probed).
**How to avoid:** follow ADR 0005's follow-up ("When a migration adds a trigger or CHECK, add it to `conftest.py` and to `test_migrations.py` in the same change"): add an `_APPEND_ONLY_DDL` list next to `_FTS_DDL`, create it in `_init_db`, and in `_truncate` `DROP TRIGGER IF EXISTS` both, delete `weekly_report_submissions` then `weekly_reports` (before `cycles` and `users`), then re-create the triggers. Add one test that UPDATE and DELETE on a submission raise. In `test_migrations.py`: bump `HEAD = "0010"` (line 19) to `"0011"`, assert the two triggers exist after upgrade and abort writes, the FTS `ALL_TRIGGERS` set is unchanged, and the downgrade drops only the new objects.
**Warning signs:** green unit test, red suite.

### Pitfall 3: `unknown_ticket_keys` cannot return the key list today
**What goes wrong:** the UI-SPEC needs the keys as `Text code` items; `app_error_handler` renders only `{"detail": exc.detail, "code": exc.code}` (`main.py:115-123`) [VERIFIED: Read].
**How to avoid:** add `extra: dict[str, Any] | None = None` to `AppError.__init__` and merge it into the REST body (`{"detail", "code", **extra}`, never overriding the two keys); put the keys into `detail` too so MCP's `ToolError("<detail> (code: <code>)")` shows them. Document the codes in `errors.py`'s docstring: 422 `unknown_ticket_keys`, `problems_required`, `report_too_long`; 409 `stale_draft`. ADR 0003 calls the envelope additive, so this is an extension; record it in ADR 0015.

### Pitfall 4: A server-built draft that fails its own validation
**What goes wrong:** a ticket title containing `UL-0` or `UL-99999` text is copied into «Что сделано», then submit rejects the member's untouched draft.
**How to avoid:** keep D-09 as locked (every token is checked; a title that names a deleted ticket is legitimately unknown). Add a test that a draft built from real tickets with normal titles submits cleanly, and say in the `submit_weekly_report` description that unknown keys come back as a list for the member to fix. This is rare enough that no special casing is warranted.

### Pitfall 5: Multi-line titles break "one line per ticket"
**What goes wrong:** a title with a newline produces two lines in the draft and the channel text.
**How to avoid:** `" ".join(title.split())` before trimming (titles have no newline guard: `Field(min_length=1, max_length=500)`).

### Pitfall 6: `json_each` on legacy label values
**What goes wrong:** a stored `"spec:bad"` string or `null` yields rows (`json_each('"spec:b"')` → `(None, 'spec:b', 'text')`; `json_each('null')` → `(None, None, 'null')`) [VERIFIED: sqlite3 probe].
**How to avoid:** `json_type(labels) = 'array' AND je.type = 'text'`, as `labels.py:27-28` [VERIFIED: grep] does: `"SELECT DISTINCT je.value FROM tickets t, json_each(t.labels) je"` `" WHERE json_type(t.labels) = 'array' AND je.type = 'text' ORDER BY je.value"`. `Ticket.label_list` (`models/ticket.py:55-63`) is the Python-side twin.

### Pitfall 7: Autosave races and `stale_draft`
**What goes wrong:** two saves in flight with the same revision → the second gets 409 and the editor pauses for no reason.
**How to avoid:** single-flight autosave in the UI (UI-SPEC §2); submit returns the new `revision`; regenerate returns the new `revision`; MCP `submit_weekly_report` requires the revision from `draft_weekly_report`, so a UI autosave in between correctly yields `stale_draft`.

### Pitfall 8: Ruff RUF001 on the en dash
**What goes wrong:** CI `ruff check` fails on `"2–6 ноября"` (probed).
**How to avoid:** `EN_DASH = "–"`; Russian words, `—`, `·`, `«»` pass.

### Pitfall 9: Forgetting the hand-written matrices and locks
**What goes wrong:** CI fails or, worse, a lead-only path ships unguarded.
**How to avoid (checklist):** `test_mcp.py` `ALL_TOOLS` + count 23; `TOOLS_TAKING_A_TICKET` unchanged (no new tool takes `ticket`); `test_mcp_setup_doc.py` `AUTO_APPROVE_OK`; `_docs/MCP-SETUP.md` tool tables (Чтение / Изменения) + the "never auto-approve" sentence; `test_authz_matrix.py` `LEAD_ONLY_REST` (`GET /api/v1/reports/team`, `POST /api/v1/reports/team/drafts`) and `LEAD_ONLY_MCP` (`team_report`); `test_forced_change.py` is automatic (built from `app.routes` and `mcp.list_tools()`), but every new handler must use `get_current_user` and every tool `_actor(db)` first; root `CLAUDE.md` ("18 tools", "Next revision is `0011`", migration list `0001..0010`); `docs/ARCHITECTURE.md`; `CHANGELOG.md`.

### Pitfall 10: Mention parsing false positives/negatives
**What goes wrong:** `@ivan.` at sentence end unresolved; `user@host.com` pings `host.com`; code samples ping people.
**How to avoid:** lookbehind `(?<![\w@])`, trailing-punctuation retry, strip code before matching. Unit-test: start of text, after `(`, after Cyrillic letter (no match), inside ``` fences, inside `` `x` ``, email, `@@ivan`, self-mention, deactivated user, unknown user, duplicate mention (one notification).

### Pitfall 11: Edit mentions re-notify
**What goes wrong:** fixing a typo in a comment that mentions Ivan pings Ivan again.
**How to avoid:** diff resolved ids old vs new; capture the old body before mutating.

### Pitfall 12: "previous" and early close
**What goes wrong:** `resolve_cycle` raises `invalid_cycle_key` for `previous`; after a lead closes the week early on Friday, the active cycle is next week, so "current" points there and "previous" is the week just closed (the week before becomes read-only a few days early).
**How to avoid:** add `cycle_calendar.prev_week()` and `cycle_service.resolve_report_cycle(db, ref)` returning `(cycle, editable)`: `current` → active; `previous` → the existing row for `prev_week(active)`, else 404 `not_found` (past weeks are never created, ADR 0014); a key → active / previous / any existing cycle (read-only) / 404. `editable = cycle.id in {active.id, previous.id}`. `resolve_cycle` itself accepts only `current | next | key` today (`cycle_service.py:314-342`) [VERIFIED: Read]. The UI needs one extra empty state for a missing last week (not in UI-SPEC; see Open Questions).

### Pitfall 13: Route and hook naming collisions
**What goes wrong:** a REST handler named like a hand-written RTK endpoint produces duplicate endpoint names; a handler name shadows an imported service function.
**How to avoid:** import services as modules (`from ...services import report_service`), the `cycles.py` precedent; prefix handlers (`get_my_report`, `get_my_work`).

## Code Examples

### Notification reason column (model + migration)
```python
# models/notification.py (add)
reason: Mapped[str] = mapped_column(
    String(20), nullable=False, default="watching", server_default="watching"
)
# 0011 upgrade (plain add_column; notifications is not an FTS table)
op.add_column(
    "notifications",
    sa.Column("reason", sa.String(length=20), nullable=False, server_default="watching"),
)
# 0011 downgrade: drop triggers, drop weekly_report_submissions, weekly_reports, then
op.drop_column("notifications", "reason")  # SQLite >= 3.35 drops in place (0008 precedent)
```
The 0008 precedent [VERIFIED: Read `0008_refresh_successor_jti.py`]: `# SQLite >= 3.35 drops a plain column in place (no rebuild).` / `op.drop_column("revoked_refresh_tokens", "successor_jti")`.

### Migration header conventions
Follow 0009/0010: module docstring explaining the change and "No app import", `revision: str = "0011"`, `down_revision: str | None = "0010"`, triggers via `op.execute(...)` with the SQL literal (not imported from app code), FKs declared in `op.create_table` (new tables, so `sa.ForeignKeyConstraint` is fine; no raw ALTER needed).

### MCP tool skeleton
```python
@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def team_status() -> dict[str, Any]:
    """Who runs what this week: … (no per-person numbers)."""
    async with SessionLocal() as db:
        me = await _actor(db)
        result = await team_query_service.team_status(db, actor=me)
        await db.commit()  # persist any lazy close (ADR 0014)
        return serialize_team_status(result)  # titles plain in rows, like other list tools
```

### UI: Mentions inside MarkdownEditor (sketch)
```tsx
// features/MarkdownEditor: when `mentions` is true
<Mentions
  ref={mentionsRef}
  value={value}
  onChange={onChange}
  onPaste={handlePaste}
  rows={rows}
  prefix="@"
  split=" "
  loading={usersLoading}
  options={users.filter((u) => u.is_active && u.id !== me?.id).map((u) => ({
    value: u.username, key: String(u.id), label: <MentionOption user={u} />,
  }))}
  filterOption={(input, option) => matchesUser(input, option)}  // username or name, case-insensitive
  notFoundContent={`No teammate matches “${query}”.`}
/>
// insertAtCursor: const ta = mentionsRef.current?.nativeElement.querySelector('textarea')
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| AntD `List` | `Flex` rows | antd 6.3.6 deprecates `List` (UI-SPEC, checked in node_modules) | New panels and the rewritten `NotificationsPanel` row use `Flex` |
| `MentionsRef.textarea` | `MentionsRef.nativeElement` | @rc-component/mentions 1.6.0 marks `textarea` deprecated | `insertAtCursor` must query the DOM |
| `render_derived()` for table-valued functions | plain `.alias()` on SQLite | SQLite does not support column-list derived aliases | Probed failure |

**Deprecated/outdated:** the `/dashboard` page (kept as an API for "Updates on tickets I watch"; the UI route redirects to `/`).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | D-23's "six new tools → 24" should read "five new + extended `my_work` → 23", because `my_work` already exists | Pattern 6 | Low: if the user wants a separate tool, add one more name (24 still ≤ 25) |
| A2 | "Moved into IN_REVIEW" should match when the user is the event actor **or** an assignee, so Phase 4 GitHub-driven moves still land in the author's report | Pattern 2 | Low: a reviewer-actor could see a ticket they don't own only if they are also an assignee or the actor |
| A3 | D-09's key regex is word-bounded: `(?<![A-Za-z0-9])UL-(\d+)(?!\d)`, case-insensitive (so `SOUL-5` is not a key) | Pattern 4 | Low: the wording "also inside words boundaries" is ambiguous; either reading is one regex change |
| A4 | A reopened ticket (DONE in the window, not DONE now) is not "done"; a ticket created directly as DONE (no STATUS_CHANGE) is not in the draft | Pattern 2 | Low: the member can add a line by hand |
| A5 | Suggested next = unassigned **TODO or BACKLOG** tickets in the active cycle (BLOCKED / IN_REVIEW / IN_PROGRESS unassigned ones are not suggested) | Pattern 5 | Low: suggestion quality only |
| A6 | Stuck when `calendar days in TEAM_TZ >= STUCK_AFTER_DAYS` (matches the UI copy "{N} days or more") | Pattern 5 | Low: off-by-one in a threshold |
| A7 | `previous` with no row for last week → 404 `not_found` (past weeks are never created) | Pitfall 12 | Low; needs one UI empty state |
| A8 | Report ownership violation → 404 `not_found` rather than 403 | Pattern 8 | Low; security-wise the safer choice |
| A9 | The roster for a past cycle is today's active members (no historical roster) | Pattern 4 | Low: a member deactivated since then drops out of an old X/Y |
| A10 | Mentions in indented (4-space) code blocks are not stripped; only fenced blocks and inline code | Pattern 7 | Very low |
| A11 | Telegram's per-message limit (4096 characters, training knowledge) is a Phase 6 concern; the team text here can exceed it (9 × up to 10 000 chars) | Open Questions | Phase 6 must split; nothing to do now |

## Open Questions (RESOLVED)

1. **UI empty state for "Last week" when that cycle row does not exist**
   - What we know: past weeks are never created (ADR 0014), so a team that did not touch the tracker last week has no row.
   - What's unclear: UI-SPEC has no copy for it.
   - Recommendation: render `Empty` "There was no cycle last week." on the Last week segment for `not_found`; planner adds it as a small UI task (no UI-SPEC re-approval needed in YOLO mode).
   - **RESOLVED:** adopted (CONTEXT gate log, research entry); 03-02 renders the Last week `not_found` Empty state.
2. **Should the team report text include members' blocks for leads who did not submit?**
   - D-11/D-12: only submissions. Recommendation: only submitted blocks; leads never listed missing.
   - **RESOLVED:** adopted (D-11/D-12); 03-03 renders only latest submissions, leads never missing.
3. **Telegram length (Phase 6)**
   - Recommendation: nothing now; note in ARCHITECTURE known gaps that Phase 6 posting must split at block boundaries.
   - **RESOLVED:** deferred to Phase 6 (A11); 03-07 records it in docs/ARCHITECTURE.md known gaps.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python venv (`api/.venv` → `.venv.nosync`) | Backend, tests, alembic | ✓ | 3.13.18 local (Docker 3.12) | — |
| SQLite JSON1 + triggers | Spec progress, snapshot | ✓ | 3.54.1 local | — (JSON1 built in since 3.38) |
| Node / npm | UI build, vitest, codegen | ✓ | v26.13.0 / 11.20.0 | — |
| `uvx ruff@0.17.2` | Lint (CI-locked version) | ✓ (ran this session) | 0.17.2 | — |
| `ui/node_modules` → `node_modules.nosync` | UI | ✓ | antd 6.3.6 | — |

**Missing dependencies:** none. The Docker image's SQLite version was not probed this session (Debian slim; JSON1 is in every SQLite ≥ 3.38, and `labels.py` already relies on `json_each` in production).

## Security Domain

`security_enforcement: true`, ASVS level 1.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (existing) | `get_current_user` on every new route; MCP `_actor(db)` first (forced-change matrix proves both) |
| V3 Session Management | no change | — |
| V4 Access Control | yes | `require_lead` in `report_service.team_report` / `create_missing_drafts` before any lookup; report ownership → 404; members never see the missing list; authz matrix entries |
| V5 Input Validation | yes | Pydantic loose caps + service limits (4000/10000), key regex + existence check, `cycle` via `parse_cycle_key`, mention regex bounded to `{2,32}` |
| V6 Cryptography | no | — |
| V7 Error handling | yes | `AppError` codes; `extra` never carries user text other than the keys the user sent |
| V12/V13 API | yes | MCP preview/confirm for submit; `untrusted()` on all people-written text |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| IDOR on `report_id` (save/submit someone else's draft) | Tampering / Elevation | Service checks `report.user_id == actor.id` → 404 |
| Member reads team report / missing list | Information disclosure | `require_lead` in service (MCP has no router) |
| Altering a submitted snapshot | Tampering / Repudiation | DB triggers + insert-only code; `submitted_by` recorded |
| Prompt injection via report text, titles, mention excerpts reaching the lead's AI client | Tampering | `untrusted()` wrapper (neutralises marker openers incl. NFKC lookalikes), server instructions name the new tools |
| AI client submits without the member's consent or invents work | Tampering | `confirm=false` default, descriptions forbid adding work, `submit_weekly_report` never auto-approved (doc test) |
| XSS through excerpts / channel text | Tampering | Rendered as React text (`ChannelText` uses `white-space: pre-wrap`, no HTML); UI backstop test with `<img src=x onerror=alert(1)>` |
| Mention spam / ping storms | DoS (nuisance) | Active users only, self ignored, one notification per user per event, edit pings only new names |
| Oversized bodies | DoS | Pydantic hard caps + `report_too_long`; comments already capped at 100 000 (`schemas/comment.py`) |

## Sources

### Primary (HIGH confidence)
- Codebase files read this session: `CLAUDE.md`, `api/src/services/{event_logger,comment_service,ticket_service,cycle_service,authz,user_service}.py`, `api/src/models/{event,notification,cycle,ticket,user,base,comment}.py`, `api/src/core/{types,cycle_calendar,errors,enums,config,ticket_keys}.py`, `api/src/api/v1/{comments,notifications,dashboard,cycles,__init__}.py`, `api/src/schemas/{event,comment,dashboard,cycle}.py`, `api/src/mcp_server/{server,__init__,serializers}.py`, `api/src/mcp_server/tools/tickets.py`, `api/src/tests/{conftest,test_mcp,test_mcp_setup_doc,test_forced_change,test_authz_matrix,test_migrations,test_layering}.py`, `api/alembic/env.py`, `api/alembic/versions/{0008,0009,0010}*.py`, `api/src/core/migration_guard.py`, `docs/adr/0003*.md`, `docs/adr/0005*.md`, `ui/openapi-config.mjs`, `ui/src/shared/api/{getErrorCode,rtkApi}.ts`, `ui/src/features/{MarkdownEditor,CommentForm}/*.tsx`, `ui/src/entities/Notification/*`, `ui/src/entities/User/index.ts`, `ui/src/entities/Cycle/{api/cacheTags,lib/formatCycleRange}.ts`, `ui/src/shared/const/router.ts`, `ui/node_modules/antd/es/mentions/index.d.ts`, `ui/node_modules/@rc-component/mentions/lib/Mentions.d.ts`
- Probes this session: SQLite `json_each`/`json_type` on arrays, scalars and null; SQLAlchemy 2.0.55 table-valued `json_each` join (works with `.alias`, fails with `render_derived`); JSON path compile; aware/naive datetime binding; append-only triggers; ruff 0.17.2 RUF001 on Russian strings and the en dash
- Context7 `/sqlalchemy/sqlalchemy/rel_2_0_55` — `FunctionElement.table_valued`, `json_each` on SQLite
- Context7 `/ant-design/ant-design/6.5.0` — Mentions API (`options`, `filterOption`, `prefix`, `split`, `notFoundContent`, `onSelect`)

### Secondary (MEDIUM confidence)
- `.planning/research/SUMMARY.md` (project research), `03-CONTEXT.md`, `03-UI-SPEC.md`, `REQUIREMENTS.md`, `STATE.md`

### Tertiary (LOW confidence)
- Telegram 4096-character message limit (training knowledge; Phase 6 concern only)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new packages; versions read from the venv and node_modules.
- Architecture: HIGH — every seam read; the risky queries probed against the real models.
- Pitfalls: HIGH for the probed ones (time zones, triggers, json_each, RUF001, render_derived); MEDIUM for product edge cases (A2–A9).

**Research date:** 2026-11-07
**Valid until:** 2026-12-07 (stable stack; re-check if antd or SQLAlchemy is upgraded)

## Suggested plan split (Claude's discretion, for the planner)

Waves keep shared files (`mcp_server/__init__.py`, `test_mcp.py`, `api/v1/__init__.py`, `errors.py`, `openapi.json`, generated client) owned by one plan per wave.

1. **03-01 Foundation (backend):** migration 0011 + models + conftest triggers/truncate + `test_migrations` (HEAD 0011); `notifications.reason` + `log_event(extra_recipients)` with precedence + `NotificationResponse.reason`; `AppError.extra` + new codes; `prev_week` + `resolve_report_cycle`; `STUCK_AFTER_DAYS`; pure `core/report_format.py` with tests.
2. **03-02 Report backend:** `report_service` (draft, save, regenerate, submit preview/confirm, team report, create missing drafts) + `api/v1/reports.py` + MCP `draft_weekly_report`, `submit_weekly_report`, `team_report` + authz matrix + MCP name lock (21) + MCP-SETUP. Ships the Friday loop over REST/MCP first (the deadline).
3. **03-03 Read model + mentions:** `team_query_service` + `api/v1/team.py` + MCP `team_status`, `spec_progress`, extended `my_work` (lock 23) + mention parser in `comment_service` + MCP-SETUP/ARCHITECTURE/CLAUDE.md/ADR 0015/CHANGELOG. Then export OpenAPI + codegen (filter tags `reports`, `team`).
4. **03-04 UI report:** `entities/Report`, `features/EditReport` (autosave, regenerate, submit modal, errors), `CopyTeamReport`, `GenerateDrafts`, `ReportWeekSelector`, `ReportPage`, `TeamReportPage`, `RequireLead` props, error copy.
5. **03-05 UI dashboards + shell:** `entities/Team`, `widgets/TeamView`, `widgets/MyWork`, `MyWorkPage` at `/`, `/dashboard` redirect, sidebar items, phone-width shell, `formatTeamDay`.
6. **03-06 UI mentions + bell:** `MarkdownEditor mentions`, `CommentForm`/`CommentsFeed`, Notification `reason`, `NotificationsPanel` Flex rows, XSS backstop test.
