# Phase 3: Friday Report and Team Dashboard - Context

**Gathered:** 2026-11-07 (YOLO mode — no interactive discuss-phase. The user asked for the full GSD cycle without stopping; the orchestrator picked the recommended option at every open question, grounded in `.planning/research/SUMMARY.md`, the user's Phase 3 decisions relayed by the parent session, the Phase 1–2 artifacts and the codebase. Later gate decisions are appended under "Gate decisions log".)
**Status:** Ready for planning

<domain>
## Phase Boundary

Give every member a deterministic Russian Friday draft «Что сделано / Что планируем / Сложности» built from the week's activity, which they edit and submit (UI, REST and MCP) into an immutable snapshot (REP-01, REP-02, REP-07); let the lead see "6/8 submitted" with who is missing and copy the assembled team report in the «Еженедельные отчёты» channel format (REP-03, REP-04); add one shared read model `team_query_service` behind a team view ("who runs what"), a personal "My work" view, stuck tickets, cycle progress and `spec:*` progress, over REST and MCP (DASH-01..06); and make `@username` in a comment notify that person through the bell even if they don't watch the ticket (MENT-01).

Out of scope (later phases): the scheduled Fri 15:00 MSK draft generation and reminder (REP-05, Phase 4 worker), GitHub facts in drafts (REP-06) and PR columns in the dashboard (DASH-01 "open PRs", DASH-03 "PRs waiting for review" — Phase 4 fills slots this phase leaves), Telegram delivery of mentions and posting the report (Phase 6). No per-person metrics, counts, rankings, burndown or velocity (anti-Jira rule, user decision). No LLM on the server.

</domain>

<decisions>
## Implementation Decisions

### Report window and roster
- **D-01:** A report belongs to one cycle (ISO week, `cycles` row). Attribution window = the cycle's `starts_at` → `ends_at` (Mon 00:00 → next Mon 00:00 `TEAM_TZ`, stored UTC, ADR/D-09 of Phase 2). "Done" is attributed by the timestamp of the `STATUS_CHANGE` event into DONE, never `updated_at`.
- **D-02:** A member may draft and submit for the **current** cycle or the **previous** one (late Monday submissions). Older cycles are read-only (`cycle_read_only`, 409). `cycle` argument accepts `current | previous | 2026-W45`.
- **D-03:** The reporting roster (the denominator of "6/8 submitted") = active users with role `member`. A lead may also draft and submit; a lead's submission appears in the team report text but leads are not counted in X/Y and never listed as missing. Deactivated users drop out of the roster.

### Draft (REP-01)
- **D-04:** Deterministic, server-side, no LLM. `report_service.build_draft(db, user, cycle)` returns three plain-text sections, one line per ticket, `- UL-12 Title` (Russian status hint appended where useful, e.g. ` (на ревью)`):
  - **Что сделано:** tickets the user is assigned to (at build time) whose DONE event falls in the window; plus tickets the user moved into IN_REVIEW in the window and that are still IN_REVIEW, suffixed ` (на ревью)`.
  - **Что планируем:** the user's assigned open tickets (not DONE/WONTFIX/IDEA) that are in the current cycle or the next cycle, ordered IN_PROGRESS → IN_REVIEW → BLOCKED → TODO → BACKLOG, then priority; deduplicated against «Сделано».
  - **Сложности:** the text starts **empty**. The draft carries a separate `problems_hint` (Russian prompt: «Опишите своими словами, что мешало или может помешать. Если сложностей нет — напишите «Нет».») and lists the user's BLOCKED tickets as hints, never as pre-filled text. This is how «Сложности» always asks for the member's own words.
  - Empty sections stay empty (no filler text). Tickets titles are trimmed to 120 chars.
- **D-05:** Drafts are generated **on demand**: opening my report (UI page, `GET /reports/me`, MCP `draft_weekly_report`) creates the draft row if none exists. "Regenerate from activity" rebuilds the sections and overwrites the draft (UI asks to confirm; MCP `regenerate=true`). The lead has a "Generate drafts" action that creates missing drafts for every roster member (never overwrites an existing draft). Phase 4 calls the same service from the Fri 15:00 MSK schedule.

### Edit and submit (REP-02)
- **D-06:** Table `weekly_reports` (mutable draft, one per user per cycle): `id`, `user_id` FK, `cycle_id` FK, `done_text`, `planned_text`, `problems_text`, `revision` int (optimistic concurrency, bumped on every save), `generated_at`, `updated_at`, `submitted_at` (latest submission, NULL until first submit). Unique `(user_id, cycle_id)`.
- **D-07:** Table `weekly_report_submissions` (append-only, immutable snapshot): `id`, `report_id` FK, `user_id`, `cycle_id`, `version` (1, 2, …), `done_text`, `planned_text`, `problems_text`, `ticket_refs_json` (every referenced key with its title at submit time), `rendered_text` (the member's block in channel format), `submitted_at`, `submitted_by`. SQLite triggers `RAISE(ABORT, 'weekly_report_submissions is append-only')` on UPDATE and DELETE make the snapshot unchangeable at the DB level, not only in code.
- **D-08:** Resubmission is allowed while the cycle is current or previous: it appends version N+1 (old snapshots stay). The team report uses the latest version per user. The UI shows "Submitted · edited after submit" when the draft changed since the latest submission.
- **D-09:** Submit validation (one function, all surfaces): every `UL-n` token in all three sections (regex case-insensitive, `UL-\d+`, also inside words boundaries) must name an existing ticket → else 422 `unknown_ticket_keys` with the list of keys; «Сложности» must be non-empty after strip → else 422 `problems_required`; each section ≤ 4000 chars, total ≤ 10000 → 422 `report_too_long`. Stale `revision` → 409 `stale_draft`.
- **D-10:** Submit is preview/confirm everywhere (MCP-02 rule): `confirm=false` validates and returns the rendered block without writing; `confirm=true` saves the draft sections and appends the snapshot in one transaction. The UI shows the preview in a confirm modal ("Submit report") then calls with `confirm=true`.

### Team report (REP-03, REP-04)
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

### Read model (DASH-01..06)
- **D-13:** One `team_query_service` (computed on read, no caching at 9 users) serves the dashboard REST endpoints, MCP `team_status` / `my_work` / `spec_progress`, and the report draft builder's ticket queries where they overlap.
- **D-14 (team view, DASH-01, DASH-05):** for every active user (members and leads, name order): `current` (assigned IN_PROGRESS), `in_review` (assigned IN_REVIEW), `blocked` (assigned BLOCKED), `last_active_on` (calendar date in `TEAM_TZ` of the user's latest activity event as actor or comment; day granularity only, rendered "today / yesterday / Tue, Nov 3"), `free = no IN_PROGRESS and no IN_REVIEW tickets` (shown as "Free", never "idle"), `suggested_next` for free people (an unassigned open ticket in the active cycle, ordered priority → id; free people in roster order get distinct suggestions while enough exist), and an empty `open_prs: []` slot for Phase 4. No counts per person, no ranking, no ordering by activity.
- **D-15 (stuck, DASH-03):** a ticket is stuck when its status is IN_PROGRESS, IN_REVIEW or BLOCKED and its latest `STATUS_CHANGE` event (or its creation when none) is older than `STUCK_AFTER_DAYS` (setting, default 3 calendar days). Flagged on the ticket ("No status change for 5 days"), listed in a team "Stuck" panel ordered oldest first; `prs_waiting_review: []` slot for Phase 4.
- **D-16 (cycle progress, DASH-04):** active cycle `done / total` where total = tickets currently in the cycle except WONTFIX, done = DONE; plus the cycle key and the Mon–Fri label. Shown as one progress bar (team-level, not per person).
- **D-17 (spec progress, DASH-04):** every label starting with `spec:` across all tickets (not cycle-bound), via `json_each(tickets.labels)`; `closed` = DONE or WONTFIX, `total` = all tickets with the label; sorted by open count desc, then label. Fully closed specs are listed after open ones.
- **D-18 (my work, DASH-02):** for the caller: tickets assigned to me in the active cycle (grouped by status), "waiting on you" = unread `mention` notifications from the last 14 days (ticket key, title, who mentioned, excerpt) plus a `reviews: []` slot that Phase 4 fills from GitHub review requests, and my report status for the current cycle (`not_started | draft | submitted | edited_after_submit`) with a link to the editor.
- **D-19 (REST, DASH-06):** `GET /team/status`, `GET /team/stuck` folded into status (one call: people + stuck + cycle progress), `GET /me/work`, `GET /specs/progress`. All `get_current_user`, all run `ensure_current` and commit (Phase 2 rule).

### @mentions (MENT-01)
- **D-20:** `comment_service` parses `@username` mentions on add and on edit (edit notifies only usernames newly added compared to the previous body). Regex mirrors the username rule `[A-Za-z0-9._-]{2,32}`, preceded by start or a non-word, non-`@` char; mentions inside fenced code blocks and inline code are ignored; resolution is case-insensitive over **active** users; unknown names and self-mentions are ignored. Event payload gains `mentions: [usernames]`.
- **D-21:** `log_event` gains `extra_recipients: dict[int, str] | None` and every notification gets `reason` with precedence **mention > review_requested > assigned > watching** (reporter and watchers = watching). Migration 0011 adds `notifications.reason TEXT NOT NULL DEFAULT 'watching'` with plain `op.add_column` (notifications is not an FTS table). Mentioned people are **not** auto-subscribed as watchers (a mention is a ping, not a subscription). REST `NotificationResponse` and the bell show the reason ("mentioned you").
- **D-22:** UI comment editor gets `@` autocomplete over active users (username + name), inserting `@username `.

### MCP (REP-07, DASH-06, MCP-01..03)
- **D-23:** Six new flat verb-named tools → 24 total (inside the ≤25 budget): `draft_weekly_report(cycle="current", regenerate=False)` → `draft_id`, `revision`, sections, `problems_hint`, rules; `submit_weekly_report(draft_id, done, planned, problems, revision, confirm=False)` → preview or stored snapshot; `team_report(cycle="current")` (lead-only); `team_status()`; `my_work()`; `spec_progress()`. Tool descriptions say: keep one line per `UL-n`, **never add tickets or work that is not in the draft or the member's own words**, «Сложности» must be written by the member, and submit only after the member confirms. Untrusted text (titles, sections, mention excerpts) wrapped with `untrusted()`. `test_mcp.py` locks the 24 names; `_docs/MCP-SETUP.md` documents each (the doc test enforces it); `submit_weekly_report` is not auto-approved in the guide.

### UI (detailed in 03-UI-SPEC.md)
- **D-24:** English UI chrome (ADR 0009), Russian report content. New sidebar entries "Team" and "Report". Home (`/`) becomes "My work" (personal view + cycle progress), the team view lives at `/team` (stuck + cycle + spec progress), the member report editor at `/report` (`?cycle=previous` for last week), the lead assembly at `/report/team`. PR columns render nothing until Phase 4 (no empty "PRs" headers).

### Migration
- **D-25:** One migration `0011_reports_and_mentions.py`: `weekly_reports`, `weekly_report_submissions` (+ the two append-only triggers), `notifications.reason`. No batch mode anywhere; tickets and comments untouched.

### Claude's Discretion
- Exact module and schema names, response field details, query shapes, the plan split (suggested: report backend first because the first team Friday is close; then read model + mentions; then UI), whether the Russian month/day label helper lives in `report_format` or `cycle_calendar`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

- `.planning/ROADMAP.md` §Phase 3 — goal, 5 success criteria, notes (PR data out of scope)
- `.planning/REQUIREMENTS.md` — REP-01..04, REP-07, DASH-01..06, MENT-01 (and the notes that DASH-01/03 PR parts and REP-05/06 belong to Phase 4)
- `.planning/research/SUMMARY.md` — read model, report pitfalls (one line per ticket, key validation, immutable snapshot), dashboard-as-surveillance pitfall, `json_each`, event-based staleness
- `.planning/phases/02-weekly-cycles-and-ticket-keys/02-CONTEXT.md`, `02-VERIFICATION.md`, `02-REVIEW-DISPOSITION.md` — cycles, keys, MCP conventions (D-24..D-26), `ensure_current` + commit rule
- `docs/ARCHITECTURE.md`, `docs/adr/` (0001–0014), `docs/pattern-library/` — design source of truth; deviations become ADRs (next 0015)
- `CLAUDE.md` — hard invariants (no batch_alter_table on tickets/comments; next migration 0011; codegen after route changes; adapters commit)
- `api/src/services/event_logger.py`, `comment_service.py`, `ticket_service.py`, `cycle_service.py`
- `api/src/mcp_server/` — tools, serializers (`untrusted()`), adapter; `api/src/tests/test_mcp.py`, `test_mcp_setup_doc.py`
- `_docs/MCP-SETUP.md`, `_docs/MIGRATIONS.md`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `cycle_service.ensure_current`, `resolve`/key parsing (`cycle_calendar.parse_cycle_key`), `ticket_cycle_info` for badges.
- `log_event` (extend with `extra_recipients` + `reason`), `comment_service.add_comment/edit_comment` (mention hook point).
- `api/v1/dashboard.py` (existing per-user dashboard: my open tickets, watched updates, global counts) — kept for compatibility; Home moves to the new My work data.
- `mcp_server/serializers.untrusted`, `_ticket_brief`; `core/ticket_keys.parse_ticket_ref/format_ticket_key`.
- UI: `widgets/MyTicketsPanel`, `RecentActivityPanel`, `UnassignedPanel`, `TakeTicket` feature, `CopyBranch` (clipboard pattern), `features/MarkdownEditor`, `features/CommentForm`, `NotificationBell`, `entities/Notification describeEvent`.

### Integration Points
- `api/src/api/v1/__init__.py` router registration; `ui/src/shared/const/router.ts`; `widgets/Sidebar`; `app/providers/router/AppRouter.tsx`.
- Contract: `api/openapi.json` + `ui/src/shared/api/generated/` regenerated after route changes.
- `test_forced_change.py` / `test_authz_matrix.py` route matrices must include every new route.

</code_context>

<specifics>
## Specific Ideas

- The channel is «Еженедельные отчёты»; each member's block uses exactly the three headings «Что сделано / Что планируем / Сложности».
- "Free", not "idle"; flags on tickets, not people; day granularity for activity.

</specifics>

<deferred>
## Deferred Ideas

- Scheduled drafts + reminder (Phase 4), GitHub facts and PR columns (Phase 4), Telegram post and mention DMs (Phase 6), per-user report roster opt-out, report templates/config (anti-Jira: rejected), mentions in ticket bodies (only comments in MENT-01).

</deferred>

## Gate decisions log

- 2026-11-07 — discuss-phase skipped (YOLO); decisions D-01..D-25 chosen by the orchestrator from the user's relayed Phase 3 decisions (deterministic draft, on-demand generation, immutable snapshot, team report copy-only, team + personal view with no per-person metrics, "free" not "idle", mentions with `extra_recipients` + `notifications.reason`, PR slots for Phase 4, ~25 flat MCP tools) plus recommended defaults for the open points (roster = active members; resubmission appends versions; team report and missing list lead-only; `STUCK_AFTER_DAYS=3`; «Сложности» starts empty with a hint; current or previous cycle only).

---

*Phase: 03-friday-report-and-team-dashboard*
*Context gathered: 2026-11-07*
- 2026-11-07 — ui-phase: UI-SPEC approved on the first checker pass (0 BLOCK, 1 copy FLAG: the My work report-card error action "Reload" → "Reload report status", fixed by the orchestrator). Researcher picks U1–U29 accepted as-is, notably: U3 report autosave (1500 ms debounce + blur, `revision`, no Save button; `stale_draft` → Copy my text / Reload draft); U10 `/` is My work and `/dashboard` redirects; U11 sidebar My work · Team · Report (Users icon → IdcardOutlined); U12 Take only on my own Free card; U15 progress as "12 of 30 tickets done", no percentages; U18 week selector This week · Last week (+ read-only past weeks); U24 AntD `Mentions` in comment editors only; U27 the Phase 1 phone-width app-shell todo is folded into this phase (sidebar → Drawer below `md`). The team status response must carry `today` (TEAM_TZ local date). UI Considerations: 41 covered, 6 backstop, 2 unresolved (planner treats as assumptions: spec list < ~30 labels, Waiting on you < ~20 rows).
- 2026-11-07 — research: accepted all researcher recommendations. **Amends D-23:** `my_work` already exists as an MCP tool, so the phase adds 5 new tools (`draft_weekly_report`, `submit_weekly_report`, `team_report`, `team_status`, `spec_progress`) and extends `my_work` additively (keep its current keys; add cycle tickets, waiting-on-you mentions, `reviews: []`, report status) → 23 tools total; the `test_mcp.py` lock goes 18 → 23. `AppError` gains an additive `extra` dict (so `unknown_ticket_keys` returns the key list in REST `{detail, code, keys}`/MCP text) → ADR 0015. Every window bound is UTC and every read of `activity_events.created_at`/`notifications.created_at` is made UTC-aware; day math only via one `team_date()` helper in TEAM_TZ. Append-only triggers: conftest `_truncate` drops and re-creates them around the wipe; `test_migrations.py` asserts them (HEAD 0011). `resolve_cycle` learns `previous` (+ a `prev_week()` in `cycle_calendar`); a previous-week cycle row that never existed → 404 `not_found` + an Empty state ("No report for last week"). Report key regex `(?<![A-Za-z0-9])UL-(\d+)(?!\d)`, case-insensitive. "Moved into IN_REVIEW" counts when the user is an assignee of the ticket (not only the actor), so Phase 4 GitHub moves land too. Ticket titles are collapsed to one line (newlines → spaces) in draft lines. `json_each` uses the `labels.py` guard (`json_type(labels)='array'`, `je.type='text'`) via `.alias()`. Russian en dash written as `"–"` (ruff RUF001). `COMMENT_EDIT` payload gains `excerpt` (for mention rows). Codegen filter + `rtkApi.tagTypes` gain `reports` and `team`. Team text over the Telegram limit is a Phase 6 gap (noted).
- 2026-11-07 — plan-phase: research run, pattern map, spec-less edge probe resolved by the orchestrator (24 edges: 18 explicit, 6 unclassified adopted as flagged assumptions; `03-EDGE-COVERAGE.md`). Planner produced 7 plans / 7 sequential waves (report loop first because the first team Friday is close: 03-01 report backend REST+MCP, 03-02 report UI, 03-03 team report, 03-04 mentions, 03-05 read model REST+MCP, 03-06 Team page, 03-07 My work + shell + docs); reversibility gates off (unattended YOLO, one-way door 03-01 migration 0011 rated and recorded, no checkpoint). Assumption-delta detector fired on "also" (false positive: MCP is a second adapter, not a second identity) → recorded no-change in 03-01. Plan-checker round 1: 0 blockers / 2 warnings / 1 info → (1) RESEARCH Open Questions marked RESOLVED by the orchestrator (and the Telegram 4096-char gap added to 03-07's ARCHITECTURE known-gaps text); (2) per-plan file totals 17–36 accepted without splitting — per-task counts stay ≤ ~15 files and Phase 2 executed plans of 36–44 files (02-03, 02-05) cleanly; the orchestrator watches 03-01/03-03 context during execution (checker's own recommendation: "neither stops execution").
- 2026-11-08 — execute + review: 7/7 plans executed sequentially on main. Code review ran as 3 parallel passes scoped from `git diff 685e0ff..HEAD` (avoiding Phase 2's SUMMARY-scope miss): 3 critical / 11 warning / 25 info; all fixed with regression tests (API fixer agent; UI fixer agent stopped on a usage limit after 5 fixes, the orchestrator finished the rest inline). R2 re-review of the fix diff: 4 new warnings, all fixed. Disposition: 18/18 critical+warning fixed; info triaged in 03-REVIEW-DISPOSITION.md. Accepted reviewer recommendations: IN_REVIEW lines in «Сделано» require assignment (supersedes the research "actor or assignee" reading); regenerate checks `revision` (REST body `{revision}`, MCP `revision` required with `regenerate=true`); a week after the active one is 422 `invalid_cycle_key`.
- 2026-11-08 — secure-phase: register 32 threats (T-03-01..31 + SC), auditor closed 31; T-03-16 (MCP comment body uncapped) fixed instead of accepted (`afed0bc`); T-03-19 and T-03-24 accepted as planned. threats_open 0.
- 2026-11-08 — verify: verifier `human_needed` (no gaps; 3 visual backstops + 4 judgment prohibitions + 1 test-tier prohibition). The orchestrator resolved all 8 itself (user-delegated YOLO): visual checks in the built-in browser and chrome-devtools (true 320 px emulation), judgment sign-offs with evidence, and an AST guard test that only `log_event` builds events/notifications. UAT 13/13 (03-UAT.md); WINDOWS #1–#6 closed.
- 2026-11-08 — UI audit 17/24 (no blockers; top 3 fixed in `3733e58`); verification re-run after the fixes (stale fingerprint) → passed 15/15; UAT completion predicate passed. Deployed release 20261107-180253-d7217cc (production 0010 → 0011, health ok, new routes 401 unauthenticated, CSP enforced). Phase 3 marked complete (ROADMAP, STATE, PROJECT Validated + Key Decisions).
