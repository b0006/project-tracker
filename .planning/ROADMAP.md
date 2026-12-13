# Roadmap: Project Tracker (ulbi-project-group-12)

## Overview

This milestone turns the working single-user SkuTickr fork into the 8-person team's daily tool, core first.

- **Phases 1–3 are the first real team week.** They need no external services:
  - Phase 1 is a hard security gate, and it is where the team is invited (accounts, forced password change, lead/member roles).
  - Phase 2 is weekly cycles with `UL-n` keys.
  - Phase 3 is the Friday report and the "who runs what" dashboard.
- **Phase 4** adds a single background worker and makes the board follow GitHub automatically.
- **Phase 5** gives the team its conventions and the product's architecture in the tracker and over MCP.
- **Phase 6** adds Telegram as an optional channel. The in-app bell stays the guaranteed one.

Each phase is a vertical slice: service + REST + MCP + UI, with business logic living once in services and every ticket change going through `ticket_service` / `log_event`.

**Why 6 phases (coarse targets 3–5):**

- Phases 1 and 3 are already at the upper size limit for a coarse phase, and both are on the first-week critical path.
- GitHub and Telegram are separate external integrations. Each is flagged for research and needs live validation against the real service. Merging them would give one phase about 15 requirements and two unknowns, and Telegram is optional by design.
- Docs (DOCS-01..04) was added after research. It is an independent slice that would either bloat a first-week phase or make an incoherent mixed phase.

## Cross-Cutting Rules (every phase)

- Every feature ships as **service + REST + MCP + UI** together. REST, MCP, webhooks and the worker are thin adapters over services.
- MCP conventions (MCP-01..03, set in Phase 2) apply to every later phase:
  - flat, verb-named tools, about 20–25 in total;
  - human keys (`UL-42`, usernames, `2026-W46`, `spec:auth`);
  - a preview or confirm step for bulk or irreversible actions;
  - untrusted text delimited as data;
  - the MCP setup guide updated with each new tool.
- `docs/ARCHITECTURE.md` (PLAT-03, set in Phase 1) is updated by every phase that changes the architecture.
- Deviations from `docs/pattern-library/` (PLAT-04, set in Phase 1) are recorded as ADRs in `docs/adr/`.
- New endpoints use the generated OpenAPI client (PLAT-02). CI (PLAT-01) must be green on every PR.
- Anti-Jira rule: common ticket actions stay at 1–2 clicks, and no feature adds configuration surface.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Secure Team Onboarding** - Hardened auth and attachments, lead-created accounts with forced password change, lead/member roles, CI and architecture docs (the gate before any invite) (completed 2026-11-07)
- [x] **Phase 2: Weekly Cycles and Ticket Keys** - `UL-n` keys everywhere, Mon–Fri ISO-week cycles with planning, take-a-ticket, auto-add and carry-over, and the MCP tool conventions (completed 2026-11-07)
- [x] **Phase 3: Friday Report and Team Dashboard** - Deterministic Russian Friday draft → edit → submit → team copy, plus the team and personal dashboard with stuck work, cycle and spec progress, and @mentions (completed 2026-11-07)
- [x] **Phase 4: GitHub Automation and Background Worker** - One worker container, a scheduled Friday draft, a verified org webhook that drives ticket status from `UL-n`, a Development panel, and GitHub facts in the dashboard and report (completed 2026-11-08)
- [x] **Phase 5: Team Docs and Architecture Space** - A Docs section with the pattern library, architecture and ADRs, lead-edited versioned pages, `get_conventions` over MCP, and product architecture linked to `spec:*` labels (completed 2026-11-08)
- [x] **Phase 5.1: Sign-in and Registration** (INSERTED) - Username/email + password sign-in with an email-link alternative that also replaces forgot-password (Resend), and self-registration at the fixed link `/group12`, gated by GitHub org membership, with email confirmation (active at once, the leads notified)
- [x] **Phase 5.2: Roadmap** (INSERTED) - Phases with dependencies and a 999.x backlog, tickets assigned to phases, a lead-edited Roadmap page, MCP roadmap tools, and an importer for the Slack-analog roadmap
- [x] **Phase 5.3: ТЗ Coverage** (INSERTED) - ТЗ items with stable IDs imported from the spec, statuses with suggestions from linked tickets, ticket ↔ ТЗ links and a coverage page
- [x] **Phase 5.4: WIP Limits and Async Daily** (INSERTED) - Soft WIP warnings (never blocking) and an async Progress / Blocker / Help daily that feeds stuck flags and the Friday report
- [x] **Phase 6: Telegram Notifications** - Deep-link account linking, "needs you" DMs, and one-click posting of the team report to the chat, never breaking the bell (completed 2026-11-09)
- [x] **Phase 7: Meeting Calendar and Time Zones** - Per-user IANA time zones, a lead-run meeting calendar with recurrence, RSVP, reminders over the bell and Telegram, an ICS subscription and MCP `upcoming_meetings`
- [x] **Phase 8: Sub-lead Ticket Assignment** - A lead-set per-user `can_assign` flag lets the FE and BE sub-leads assign and unassign tickets to others, checked once in `ticket_service` for REST and MCP (completed 2026-11-12)
- [x] **Phase 9: Ticket Dependencies** (completed 2026-11-13)
- [ ] **Phase 10: Telegram Bot Queries** - Read-only bot commands (ticket card, who does what, the week, stuck, review, daily, meetings, phase, roadmap, ТЗ, search) answered in the bound team chat and in linked teammates' private chats
- [x] **Phase 11: DB Schema View** (completed 2026-11-15) - Mermaid diagrams rendered in Docs, and a read-only Docs page generated from planktonic's `schema.prisma` (ER diagram + per-model tables), refreshed on push and by the lead
- [ ] **Phase 12: PR Digest** - An hourly Telegram DM to the lead listing the org's new pull requests and those waiting for review, from PR snapshots the webhook already delivers
- [ ] **Phase 13: UI Localization (RU/EN)**

## Phase Details

### Phase 1: Secure Team Onboarding

**Goal:** As a team lead, I want to invite all 8 teammates into a hardened tracker with their own accounts and lead/member roles, so that the team can start working in it without anyone being able to take over another account.
**Mode:** mvp
**Depends on**: Nothing (first phase; builds on the shipped SkuTickr baseline)
**Requirements**: SEC-01, SEC-02, SEC-03, SEC-04, SEC-05, SEC-06, ACCT-01, ACCT-02, ACCT-03, ROLE-01, ROLE-02, ROLE-03, PLAT-01, PLAT-02, PLAT-03, PLAT-04
**Success Criteria** (what must be TRUE):

  1. The lead creates a teammate's account on the Users page and sees a one-time temporary password. The teammate can do nothing until they set their own password, and this is enforced the same way in the UI, REST, API-token creation and MCP.
  2. A member can change only their own password, and must enter the current one. A password change, a lead's reset or a deactivation immediately logs that user out everywhere: their old access tokens, refresh tokens and sessions stop working. The lead can deactivate and reactivate users.
  3. A member gets "forbidden" on lead-only actions (managing users) from the UI, REST and MCP alike. The last lead cannot be demoted or deactivated, and a CLI recovery command can grant the lead role back.
  4. Unsafe inputs and defaults are refused:
     - an uploaded HTML or SVG file downloads instead of rendering, and only allowlisted images show inline;
     - the web app's CSP blocks injected scripts (report-only first, then enforced);
     - `Andrey` and `andrey` cannot both exist, and login works in any letter case;
     - production refuses to start with the default JWT secret and refuses to run the seed command.
  5. Every push and PR to the tracker repo runs CI: lint, type checks, backend and UI tests, build, migration checks, and an OpenAPI-vs-client drift check that fails on drift. `docs/ARCHITECTURE.md` describes the components, data model, request flows and deploy topology. `CLAUDE.md` no longer describes the Skuware era. The first pattern-library deviation (the layer-first backend layout) is recorded as an ADR in `docs/adr/`.

**Plans:** 9/9 plans complete in 5 waves

Plans:
**Wave 1**

- [x] 01-01-PLAN.md — Wave 1: backend platform baseline (CI api job, ruff + uv.lock, BEGIN IMMEDIATE + transactional Alembic, migration 0006)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 01-02-PLAN.md — Wave 2: security hardening (attachment sniffing/serving, CSP Report-Only + report sink, production guards, Dockerfile on uv.lock)
- [x] 01-03-PLAN.md — Wave 2: forced first login (AppError, require_lead, user_service, change-password, forced-change gate on REST + MCP)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 01-04-PLAN.md — Wave 3: session revocation (token_version), lead reset/deactivate/reactivate, case-insensitive usernames, CLI temp passwords
- [x] 01-05-PLAN.md — Wave 3: OpenAPI export + generated client + drift check, ESLint, CI ui/contract jobs

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 01-06-PLAN.md — Wave 4: roles over REST/MCP/CLI with last-lead guard, mcp_server/ package split, comment/search services
- [x] 01-07-PLAN.md — Wave 4: UI forced change-password, logout reasons, Settings change-password + role

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 01-08-PLAN.md — Wave 5: UI Users admin (create + one-time reveal, row actions, lead gating, header role)
- [x] 01-09-PLAN.md — Wave 5: docs/ARCHITECTURE.md, ADRs 0001–0011, CLAUDE.md rewrite

**UI hint**: yes
**Research flag**: partial. Run `/gsd-plan-phase 1 --research-phase` for two things: the exact CSP source list against the built AntD 6 bundle, and the SQLAlchemy `BEGIN IMMEDIATE` wiring with aiosqlite, the FTS5 triggers and Alembic.
**Notes**:

- Suggested split (3 plans):
  - security hardening plus the platform seams;
  - accounts and roles (Users admin UI and the forced change-password screen);
  - CI, OpenAPI codegen, `ARCHITECTURE.md` and ADRs.
- Foundation seams that land here are verified indirectly by later phases:
  - the `AppError` hierarchy, mapped once per adapter;
  - authorization inside services (`require_lead`);
  - the "adapters commit, services only flush" rule;
  - the `mcp/` package split;
  - `comment_service` / `search_service` extraction (check whether @mention parsing already exists);
  - SQLite `busy_timeout`, `BEGIN IMMEDIATE` and the `last_used_at` throttle (load-tested by PLAT-05 in Phase 4);
  - the `UTCDateTime` type.
- Before sending invites:
  - audit the production `users` table for leftover seed accounts and case-duplicate usernames before the username migration runs;
  - measure the Cloudflare ~16 KB throttling from teammates' Russian connections.

### Phase 2: Weekly Cycles and Ticket Keys

**Goal:** As a team lead, I want to plan each Monday–Friday cycle while members take its unassigned tickets by UL-n key from the UI or their AI client, so that the week's plan stays accurate and unfinished work carries over without manual bookkeeping.
**Mode:** mvp
**Depends on**: Phase 1
**Requirements**: CYC-01, CYC-02, CYC-03, CYC-04, CYC-05, CYC-06, CYC-07, KEY-01, KEY-02, MCP-01, MCP-02, MCP-03
**Success Criteria** (what must be TRUE):

  1. Every ticket shows its `UL-n` key on the board, in lists, on the ticket page, in search, and in REST and MCP results. `UL-42` or a bare `42` both work as input. A member copies `git checkout -b feat/UL-42-<slug>` from the ticket in one click.
  2. The current cycle exists without anyone creating it. It is the ISO week, shown Mon–Fri in Europe/Moscow time, and exactly one cycle is active. The board and lists filter to "This week" and "Next week". The lead adds and removes tickets for the current or next cycle in the UI, or from an AI client through a plan that is previewed before it is applied.
  3. A member sees the unassigned tickets in the current cycle and takes one with a single action, in the UI or over MCP. Moving any ticket to IN_PROGRESS adds it to the current cycle, marked "added mid-cycle".
  4. When the week ends, the cycle closes on its own, and repeating the close changes nothing. Unfinished tickets appear in the next cycle with a "carried ×N" badge. The cycle history shows what was planned, what was added mid-cycle and what slipped. This also holds across the 2026-W53 New Year week.
  5. An AI client (Cline, OpenCode or Zed) can do all of the above with flat, verb-named tools that take human keys (`UL-42`, usernames, `2026-W46`). Closing a cycle requires an explicit confirm. Ticket bodies and comments come back clearly delimited as untrusted data, and the MCP setup guide lists every tool.

**Plans:** 7/7 plans complete in 7 waves (7/7 executed, sequential on main; 02-07 is a UAT gap closure)

Plans:
**Wave 1**

- [x] 02-01-PLAN.md — `UL-n` keys + branch names on REST/MCP/search, `ticket: str | int` MCP tools, untrusted-data wrapping, the Russian guide + its contract test

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 02-02-PLAN.md — UI: `UL-n` everywhere, `/tickets/UL-42` route, Copy branch, Cmd+K quick open

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 02-03-PLAN.md — cycle core: ISO-week module tested first (W53), migration 0009, lazy `ensure_current`, idempotent close + carry-over, early close with confirm, history + carry counts, MCP `cycle_status`/`list_cycles`/`cycle_history`/`close_cycle`, ADRs 0013–0014

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 02-04-PLAN.md — take (race-proof), unassigned, plan preview → apply, IN_PROGRESS auto-add, badge fields on every ticket, `?cycle=` filters, MCP `take_ticket`/`plan_cycle` (18 tools), membership invariant

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 02-05-PLAN.md — UI: Cycles page (this/next week, Unassigned + Take, Plan mode with review, Close cycle, history)

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 02-06-PLAN.md — UI: cycle filter on board and lists, badges, ticket-page Cycle row + Take, auto-add toast, `describeEvent` with `CYCLE_CHANGE`

**Wave 7** *(gap closure, blocked on Wave 6 completion)*

- [x] 02-07-PLAN.md — UAT gaps G-02-13/14/18: the UL-n key never wraps on board cards, the Cycles table keeps 260px for titles at 768 px, and row checkboxes are named ("Add UL-n to the plan", "Select UL-n")

**UI hint**: yes
**Research flag**: no (standard patterns).
**Notes**:

- Suggested split (2–3 plans): `UL-n` keys plus the MCP conventions; the cycle service and ISO-week math; the cycle UI (filters, planning, take, carry badge).
- Write the boundary tests first, including 2026-W53 (2026-12-28 to 2027-01-03), labelled by ISO year.
- `tickets.cycle_id` is the current pointer. The `cycle_tickets` history table is written at plan, auto-add and close time.
- Close is lazy and automatic, so no worker is needed.
- MCP-01..03 are set here and apply to every later phase: report submit (Phase 3) and report posting (Phase 6) use the same preview/confirm rule.

### Phase 3: Friday Report and Team Dashboard

**Goal:** As a team lead, I want to collect a ready-to-paste Friday report and see who runs what and what is stuck, so that I can run the team without chasing anyone.
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: REP-01, REP-02, REP-03, REP-04, REP-07, DASH-01, DASH-02, DASH-03, DASH-04, DASH-05, DASH-06, MENT-01
**Success Criteria** (what must be TRUE):

  1. Each member opens a Friday draft «Что сделано / Что планируем / Сложности» built from the week's activity:
     - it has one line per `UL-n` ticket;
     - «Сложности» asks for their own words;
     - they can edit and submit it;
     - submit rejects unknown `UL-n` keys and stores an unchangeable snapshot;
     - the whole draft → polish → submit loop also works from an AI client over MCP.
  2. The lead sees "6/8 submitted" along with who is missing, and copies the assembled team report in the «Еженедельные отчёты» channel format in one click.
  3. Everyone sees the team view. For each person it shows current, in-review and blocked tickets and last activity by day, with no per-person metrics or rankings. A person with nothing in progress shows as "free", with a suggested next unassigned ticket from the cycle.
  4. Each user's personal view shows their cycle tickets, what's waiting on them and their report status. Writing `@username` in a comment notifies that person through the bell, even if they don't watch the ticket, and the mention shows up in their "waiting on you" list.
  5. The dashboard flags tickets with no status movement for N days. It shows the cycle's progress (done/total) and progress per `spec:*` label (closed/total). The same team status, my-work and spec-progress data is available over REST and MCP.

**Plans:** 7/7 plans complete in 7 waves (sequential on main; the report loop first because the first team Friday is close)

Plans:
**Wave 1**

- [x] 03-01-PLAN.md — Member Friday report over REST + MCP: migration 0011 (reports, append-only snapshot triggers, `notifications.reason`), `report_format`, `report_service` (draft, autosave revision, regenerate, submit preview/confirm, validation), `AppError.extra` (ADR 0015), MCP `draft_weekly_report` / `submit_weekly_report` (20 tools), generated report hooks

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 03-02-PLAN.md — UI: `/report` editor (autosave, regenerate, submit preview → confirm, validation and `stale_draft` states, This week · Last week · read-only past weeks)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 03-03-PLAN.md — Lead team report end to end: "6/8 submitted", missing list, create missing drafts, channel text from stored snapshots, MCP `team_report` (21 tools), `/report/team` with Copy team report

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 03-04-PLAN.md — @mentions end to end: parser, `log_event(extra_recipients)` with reason precedence, edit diff, "mentioned you" in the bell, `@` autocomplete in comment editors

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 03-05-PLAN.md — Read model over REST + MCP: `team_query_service` (team status, Free + suggested next, last active by day, stuck, cycle and spec progress, my work), MCP `team_status` / `spec_progress` + extended `my_work` (23 tools)

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 03-06-PLAN.md — UI: `/team` page (person cards, Free + Take on my card, Stuck panel, cycle and spec progress)

**Wave 7** *(blocked on Wave 6 completion)*

- [x] 03-07-PLAN.md — UI: My work at `/` (`/dashboard` redirects), waiting on you, report status card, final sidebar, phone-width shell, phase docs

**UI hint**: yes
**Research flag**: no (standard patterns).
**Notes**:

- Suggested split (2–3 plans): the read model plus the dashboard; the Friday report. Build the report first if the first team Friday is close. Whichever ships first creates `team_query_service`.
- PR data is out of scope for this phase's verification. The per-person open PRs (DASH-01) and the PRs waiting for review (DASH-03) are filled in by Phase 4 through the same read model.
- Here, drafts are generated on demand (a button or MCP). Phase 4 schedules them.
- There is no server-side LLM and no auto-posting.
- Decide in discuss-phase:
  - what members see versus the lead on the dashboard;
  - the report edit window and posting time.

### Phase 4: GitHub Automation and Background Worker

**Goal:** As a team member, I want to have my branches and pull requests that mention a UL-n key move my tickets and feed my Friday draft automatically, so that the board reflects the code with zero manual status updates.
**Mode:** mvp
**Depends on**: Phase 3
**Requirements**: GH-01, GH-02, GH-03, GH-04, GH-05, GH-06, GH-07, REP-05, REP-06, PLAT-05, PLAT-06
**Success Criteria** (what must be TRUE):

  1. Tickets follow the code without fighting people:
     - pushing `feat/UL-42-x` or opening a draft PR moves UL-42 to IN_PROGRESS;
     - a PR ready for review moves it to IN_REVIEW;
     - merging into the default branch moves it to DONE;
     - closing the PR unmerged moves it back to IN_PROGRESS;
     - BLOCKED and WONTFIX tickets are left alone, DONE is never reopened, DONE waits until no closing PR is still open, and revert PRs only link and flag;
     - forged webhooks change nothing, and redelivered ones are not applied twice.
  2. The lead records a teammate's GitHub handle on their account, and can optionally send the org invite in the same step. Activity from an unmapped org account still updates tickets, credited to a `github` user, and the lead gets a one-click "map @login → user" prompt with suggested matches.
  3. Each ticket has a Development panel showing branches, PRs with their state, review status and CI result, and board cards show a PR badge. The dashboard shows each person's open PRs and the PRs waiting for review. The lead can resync one ticket or the whole team, which recovers missed deliveries.
  4. Friday drafts appear on their own at 15:00 MSK, and each member gets a bell reminder. Drafts list merged PRs and PRs stuck in review or failing CI.
  5. One background worker container runs the scheduled jobs and the GitHub queue, and migrations run once before the api and worker start. A load test with concurrent UI, MCP, webhook and worker writes shows no "database is locked" errors.

**Plans:** 24/24 plans complete in 17 waves (re-sliced after plan-check iteration 1 so every plan stays under 15 files and every task under 10; numbered in execution order, sequential on main with one executor; waves 2, 6, 10, 11, 12, 14 and 15 hold two independent plans each)

Plans:
**Wave 1**

- [x] 04-01-PLAN.md — Migration 0012 (every Phase 4 table, `github` system user row, notifications rebuild) + the ticket-less bell reminder (`notify_user`, event-less rows on `GET /notifications`)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 04-02-PLAN.md — `github` system user: refused by login, JWT, API token, MCP, lead admin routes and the CLI; excluded from every roster and picker
- [x] 04-03-PLAN.md — Worker: `scheduled_runs` scheduler, Friday 15:00 MSK drafts + reminder, prune, loop/heartbeat/SIGTERM, compose `migrate` one-shot + single `worker`

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 04-04-PLAN.md — Webhook receiver: HMAC over raw bytes, fail-closed, 5 MB cap, dedupe, 202, ignored events, secret guard

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 04-05-PLAN.md — Engine: inbox drain, key matcher, PR parser + snapshot, pure `desired_status` with guards, `event_extra`, poison safety

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 04-06-PLAN.md — Every handled event (push, create/delete, reviews, CI), `GIT_LINK` events, MCP history wrapping, identity binding + unmapped capture

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 04-07-PLAN.md — `GET /tickets/{ref}/development` + `pr` summary on every REST ticket row (codegen `github` tag)
- [x] 04-08-PLAN.md — GitHub REST client (httpx to main deps, typed errors, token-optional) + REST → snapshot converters

**Wave 7** *(blocked on Wave 6 completion)*

- [x] 04-09-PLAN.md — Team read model PR slots (`open_prs`, `prs_waiting_review`, `reviews`), `github_login` on users, MCP wrapping

**Wave 8** *(blocked on Wave 7 completion)*

- [x] 04-10-PLAN.md — Friday draft GitHub facts: merged-PR suffix, review/CI hints (REST, MCP), `ru_days`, report editor hint block, `safeGithubUrl`

**Wave 9** *(blocked on Wave 8 completion)*

- [x] 04-11-PLAN.md — Resync one ticket: reconcile runner (recompute-only and fetched), `POST /github/resync`, error codes

**Wave 10** *(blocked on Wave 9 completion)*

- [x] 04-12-PLAN.md — Resync all (discovery, 40 s budget), CLI `github-reconcile`, nightly reconcile and 30-minute delivery sweep jobs
- [x] 04-13-PLAN.md — UI: `entities/GitHub`, Development panel on the ticket page, lead per-ticket Resync

**Wave 11** *(blocked on Wave 10 completion)*

- [x] 04-14-PLAN.md — MCP `ticket_dev_status` + `link_pr` (25 tools), `pr` on MCP rows, MCP-SETUP.md
- [x] 04-15-PLAN.md — UI: PR badges on board cards and list rows, bell reminder row, GitHub event copy

**Wave 12** *(blocked on Wave 11 completion)*

- [x] 04-16-PLAN.md — GitHub handle on create/edit (lead-only) + optional org invite with inline outcome (REST)
- [x] 04-17-PLAN.md — UI: Team page Open PRs + Waiting for review, My work Reviews requested

**Wave 13** *(blocked on Wave 12 completion)*

- [x] 04-18-PLAN.md — Lead admin REST: `/github/status`, `/system/jobs`, `/github/deliveries`, unmapped accounts (suggestions, map, dismiss)

**Wave 14** *(blocked on Wave 13 completion)*

- [x] 04-19-PLAN.md — UI: lead `/github` page with the Status card, `formatAge`, route and sidebar item
- [x] 04-20-PLAN.md — PLAT-05 load test (+ negative controls, CI step), remote-install (secret append, migrate check, worker health, webhook smoke), runbook

**Wave 15** *(blocked on Wave 14 completion)*

- [x] 04-21-PLAN.md — UI: `/github` Scheduled jobs, Recent deliveries, Resync all tickets
- [x] 04-22-PLAN.md — UI: Users page GitHub column, handle modal, create-form handle + invite outcome

**Wave 16** *(blocked on Wave 15 completion)*

- [x] 04-23-PLAN.md — UI: Unmapped GitHub accounts card (Map to, Someone else…, Dismiss)

**Wave 17** *(blocked on Wave 16 completion)*

- [x] 04-24-PLAN.md — Docs: ADRs 0016–0018, ARCHITECTURE, MIGRATIONS, CLAUDE.md, CHANGELOG

**UI hint**: yes
**Research flag**: yes. Run `/gsd-plan-phase 4 --research-phase` and validate against a real test repo. Cover:

- the webhook event matrix: draft vs ready_for_review, multiple PRs, force-push, `create` not being sent for pushes of more than 3 refs, and the revert payload format;
- org-hook permissions on the free plan;
- Cloudflare WAF and Bot Fight Mode behaviour on this zone.

**Notes**:

- Suggested split (3 plans):
  - the worker, the migrate one-shot step, the scheduler, and the Friday drafts and reminder;
  - the webhook receiver, inbox, parser, recompute rules and user mapping;
  - the Development panel, badges, dashboard PR columns, report facts, reconcile, and the load test.
- Prerequisites:
  - the user runs `gh auth refresh -s admin:org_hook`, or creates the org hook in the GitHub UI;
  - a product or test repo exists in the org (today only `project-tracker` exists);
  - a `ping` delivery confirms Cloudflare doesn't challenge GitHub's POSTs, and a WAF skip rule is added if it does.
- Invariants: the api runs with `--workers 1`, and the worker runs exactly one replica.
- This phase completes the PR parts of DASH-01 and DASH-03, which are mapped to Phase 3.
- The reminder is bell-only here. Telegram delivery arrives in Phase 6.

### Phase 5: Team Docs and Architecture Space

**Goal:** As a team member, I want to read the team's conventions and the tracker and product architecture in the tracker and from my AI client, so that my code follows the agreed patterns and architecture.
**Mode:** mvp
**Depends on**: Phase 3
**Requirements**: DOCS-01, DOCS-02, DOCS-03, DOCS-04
**Success Criteria** (what must be TRUE):

  1. A Docs section in the UI has a page tree, full-text search and deep links to sections, and a ticket can link to a doc section. It renders:
     - the pattern library (frontend, backend and infra);
     - the tracker architecture;
     - the ADRs;
     - the MCP setup guide.
  2. The lead creates and edits doc pages in the UI or over MCP. Every edit is versioned, with the author and a viewable history. Members can read and comment but cannot edit.
  3. A member's AI client can list, get and search docs over MCP. `get_conventions` with a topic such as `fsd`, `api-layer`, `migrations` or `testing` returns the matching pattern-library rules.
  4. The lead keeps product architecture pages and ADRs, each with a proposed, accepted or superseded status, linked to `spec:*` labels. Opening a spec's progress on the dashboard leads to its architecture section.

**Plans:** 14/14 plans executed in 13 waves (each plan has at most 15 files and starts with a tracer task; numbered in execution order, sequential on main; wave 2 holds two independent plans)

Plans:
**Wave 1**
- [x] 05-01-PLAN.md — Migration 0013 (docs tables, FTS, append-only versions, visibility), the outline module, the repo sync service, and the REST tree and page read

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 05-02-PLAN.md — The worker job `docs_sync`, the `docs-sync` CLI and `DOCS_SOURCE_DIR`, plus the repo-root image build with `.dockerignore` and the deploy.sh bundle
- [x] 05-03-PLAN.md — The TS slugger port with a fixture shared with pytest, Markdown docs mode, in-app `/docs` links, and the bundle link check

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 05-04-PLAN.md — The lazy DocsPage and DocView (UI tracer), the docs codegen and route helpers

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 05-05-PLAN.md — The Docs sidebar item, the grouped page tree, page meta, ADR status tags and supersede links

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 05-06-PLAN.md — Docs search (FTS5, prefix terms, visibility), the outline, Copy link and deep-link scrolling

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 05-07-PLAN.md — Lead writes over REST: create, save with revision and `stale_doc`, versions, restore, archive, validation, and the authz matrix

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 05-08-PLAN.md — The editor UI (New page / Edit, ADR fields, spec labels, Visible to) and its error copy

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 05-09-PLAN.md — The History drawer, old-version view, Restore, and Archive / Unarchive in the UI

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 05-10-PLAN.md — Ticket `doc_links` and the ticket page Docs card

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 05-11-PLAN.md — Doc comments (backend + UI) and "Linked from tickets"

**Wave 11** *(blocked on Wave 10 completion)*
- [x] 05-12-PLAN.md — MCP `list_docs`, `get_doc`, `get_conventions`, `save_doc`, the `search` scope, ADR 0019 (cap 30) and `_docs/MCP-SETUP.md`

**Wave 12** *(blocked on Wave 11 completion)*
- [x] 05-13-PLAN.md — Spec progress `docs`, the Team page "Architecture →" link, and the lead-only page leak sweep

**Wave 13** *(blocked on Wave 12 completion)*
- [x] 05-14-PLAN.md — ARCHITECTURE.md, CLAUDE.md (MCP 29/30, next migration 0014), CHANGELOG and the Docs sync job row

**UI hint**: yes
**Research flag**: no.
**Notes**:

- Suggested split (2 plans): the Docs service, versioning and UI; the MCP docs tools plus the product architecture space.
- This phase does not depend on Phase 4. It can be pulled ahead of it (`/gsd-phase`) if the product's architecture work starts before the first product repos and PRs exist. The product spec arrives after the kick-off call.
- Decide in discuss-phase: whether the repo-maintained docs (the pattern library, `ARCHITECTURE.md`, ADRs) are the source of truth synced into the Docs section, and how that fits with lead-edited pages.
- Not a wiki: no spaces, page permissions, WYSIWYG or real-time co-editing.

### Phase 5.1: Sign-in and Registration (INSERTED)

**Goal:** As a teammate, I want to join the tracker myself at the team's registration link, proving I'm in the GitHub org, and sign in with my password or an emailed link, so that onboarding needs no hand-made accounts and a forgotten password is never a blocker.
**Mode:** mvp
**Depends on**: Phase 5 (code base only)
**Requirements**: AUTH-PL-01, AUTH-PL-02, AUTH-PL-03, AUTH-PL-04, AUTH-PL-05, AUTH-PL-06, AUTH-PL-07
**Success Criteria** (what must be TRUE):

  1. A user signs in with their username or email plus a password (passwords stay). Alongside it, "Sign in by email link" sends one message with a magic link and a 6-digit code; the link opens a page whose button POSTs, it is single-use, valid for 15 minutes and rate-limited, and the response is identical whether or not the account exists. The email link also replaces the forgot-password flow.
  2. Mail goes through Resend from `noreply@ulbi.soadap.com`, with SPF and DKIM added via `deploy/scripts/dns.sh`; the key is `RESEND_API_KEY` (the lead keeps the value in `~/.ulbi/resend-api-key`, never in the repo).
  3. A visitor at the fixed link `/group12` registers with their GitHub username, username, name, email, password and Telegram @handle. The server lets them in only when `GET /orgs/ulbi-project-group-12/members/{login}`, called with the production `GITHUB_TOKEN`, answers 204. It stores the numeric `github_user_id`, so one GitHub account means one tracker account; an id already bound is 409. A non-member is refused with a clear message. A missing token or a GitHub outage fails closed ("registration temporarily unavailable"). Requests are rate-limited per IP and globally. There are no invite tokens and no lead-managed links (lead decision, 2026-11-08).
  4. The email is confirmed by a link. A self-registered account is active straight away (no pending state, no approval) and is always a member, never a lead. As the compensating control, each lead gets a bell notification for every new self-registration and can deactivate the account from the Users page as usual. Every step is rate-limited. An ADR records the reversal of Phase 1's "no self-signup" rule.
  5. Lead-created accounts and the lead's "copy one-time sign-in link" fallback (Users page and CLI `login-link --username`) still work; existing lead-created users get an email added by the lead; sessions and the `skut_` API / MCP tokens are unchanged.

**Plans:** 21/21 plans executed in 10 waves

Plans:
**Wave 1**
- [x] 05.1-01-PLAN.md — Migration 0014 (whole schema; renumbered 0015 at the merge with Phase 5), email + password sign-in
- [x] 05.1-02-PLAN.md — `dns.sh` record mode (`--zone`, TXT/MX/CNAME), `remote-install` RESEND_API_KEY warning

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 05.1-03-PLAN.md — Worker outbox, `resend_client`, mail backend settings, prune
- [x] 05.1-04-PLAN.md — Email/Telegram on accounts, D-04 privacy, password proof for own email change

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 05.1-05-PLAN.md — Email-link sign-in API (options, request, consume, code), `amr`/`auth_time`, limits, 429 code

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 05.1-06-PLAN.md — Fresh-link window for change-password (forgot password), link cancellation
- [x] 05.1-07-PLAN.md — UI: three-step login card with OTP, error copy

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 05.1-08-PLAN.md — Email confirmation API
- [x] 05.1-09-PLAN.md — UI: `/signin/link` page, fragment hook
- [x] 05.1-10-PLAN.md — UI: link-window state on the password forms

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 05.1-11-PLAN.md — Lead one-time sign-in link (REST + CLI `login-link`)
- [x] 05.1-12-PLAN.md — UI: `/verify-email` page, resend confirmation

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 05.1-13-PLAN.md — `member_joined` bell (API + bell row)
- [x] 05.1-14-PLAN.md — UI: Settings email/Telegram, account banners
- [x] 05.1-15-PLAN.md — UI: Users page contacts and sign-in link reveal

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 05.1-16-PLAN.md — Registration API with the GitHub org gate (fail closed, unique binding)
- [x] 05.1-17-PLAN.md — UI: Users page registration link, self-registered line, `?user=` highlight

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 05.1-18-PLAN.md — Per-GitHub-login registration cap and limit tests
- [x] 05.1-19-PLAN.md — UI: `/group12` registration page
- [x] 05.1-20-PLAN.md — Email outbox line on `/github` status

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 05.1-21-PLAN.md — ADR 0020 and docs (renumbered ADR 0021 at the merge with Phase 5)
**UI hint**: yes
**Notes**:

- Runs in Lane A (its own worktree branch, in parallel with Lane B); merge and deploy are coordinated one at a time by the main session.
- Changes the account rules in CLAUDE.md (no self-signup, no email): the ADR and CLAUDE.md update are part of the phase. Email notifications stay out of scope.
- The new-registration bell is a second event-less notice reason beside `report_reminder` (via `notification_service.notify_user`); the notifications CHECK and `test_layering.py` change with it.

### Phase 5.2: Roadmap (INSERTED)

**Goal:** As a team lead, I want the product roadmap — phases, dependencies, backlog and the tickets in each phase — inside the tracker and over MCP, so that the team and their AI clients see what comes next and why.
**Mode:** mvp
**Depends on**: Phase 5
**Requirements**: RMAP-01, RMAP-02, RMAP-03, RMAP-04, RMAP-05
**Success Criteria** (what must be TRUE):

  1. A phase has a number (decimals allowed), a title in the form "Theme — a, b, c", an area, a goal, success criteria, a status and `depends_on` / `blocks` links; a 999.x backlog holds unscheduled phases.
  2. Tickets can be assigned to a phase, and a phase shows its tickets and their progress.
  3. A lead-edited Roadmap page shows counts by status, the open phases with their dependencies, and the recently closed ones (format modelled on project.affini.us).
  4. MCP has `roadmap`, `list_phases` and `get_phase`.
  5. An importer loads `ulbitv/reports/slack-analog-roadmap.json` (15 phases, 118 tickets, 13 backlog items) idempotently.

**Plans**: 11 plans (11 waves, executed serially on `lane-b/5.2-roadmap`)

- [x] 05.2-01-PLAN.md — tracer: migration 0016, models, `phase_nums`, read model, GET /roadmap, GET/POST /phases
- [x] 05.2-02-PLAN.md — lead edits: PATCH with revision / `stale_phase`, renumber, loop check, DELETE with `phase_has_tickets`
- [x] 05.2-03-PLAN.md — tickets in phases: `phase_id`, `PHASE_CHANGE`, `?phase=`, MCP `phase` argument
- [x] 05.2-04-PLAN.md — importer: strict model, preview/apply, `POST /roadmap/import`, CLI `import-roadmap --as`, D-18a test on the real file
- [x] 05.2-05-PLAN.md — UI tracer: `entities/Phase`, lazy RoadmapPage, tiles and open phases
- [x] 05.2-06-PLAN.md — sidebar item, readiness / blocks / progress, recently closed, backlog
- [x] 05.2-07-PLAN.md — PhasePage and PhaseDetail, lead status Select and Delete, error copy
- [x] 05.2-08-PLAN.md — the lead's phase editor
- [x] 05.2-09-PLAN.md — ticket Phase field, PHASE_CHANGE activity line, Import roadmap dialog
- [x] 05.2-10-PLAN.md — MCP `roadmap` / `list_phases` / `get_phase`, name lock, MCP-SETUP, ADR 0022
- [x] 05.2-11-PLAN.md — ARCHITECTURE, CLAUDE.md, MIGRATIONS, CHANGELOG, MCP-01 note, rebase/renumber list

**Completed:** 2026-11-09 — merged to main and deployed (release 20261108-234046-a8bbb62, alembic 0016); 3 code-review rounds (R3 0 critical / 0 warning); security 40/40, threats_open 0; verification 9/9; UAT 8/8 locally on the real file (one bug found and fixed in a9903ce). Lead-pending: deploy the fix, production import, live look (05.2-UAT.md).
**UI hint**: yes
**Notes**:

- Lane B (on `main`, after Phase 5). The MCP tool budget (ADR 0019, cap 30) needs a new decision before these tools land.

### Phase 5.3: ТЗ Coverage (INSERTED)

**Goal:** As a team lead, I want every item of the product ТЗ tracked with a status and linked to the tickets that implement it, so that I can see at a glance how much of the spec is covered and what is still untouched.
**Mode:** mvp
**Depends on**: Phase 5.2
**Requirements**: TZ-01, TZ-02, TZ-03, TZ-04, TZ-05
**Success Criteria** (what must be TRUE):

  1. ТЗ items have stable IDs (`TZ-<SECTION>-<nn>`), the original Russian text, a section and a required/optional flag, imported from `tz_requirements` in `slack-analog-roadmap.json` (191 items).
  2. Each item has a status — not started / in progress / done / dropped — set by the lead, with a suggestion computed from its linked tickets.
  3. Tickets link to ТЗ items (`tz_refs`) in the UI and over MCP.
  4. A ТЗ page shows coverage per section and overall (%), and an "uncovered" list.
  5. MCP `tz_coverage` returns the same data.

**Plans:** 9/9 plans executed in 5 waves (sequential on `lane-b/5.3-tz`; merged with main after Phase 6 as migration 0018, no new ADR, MCP 34/36)

Plans:
**Wave 1**

- [x] 05.3-01-PLAN.md — migration 0018 (tz_items, ticket_tz_links, tz_link_imports), the code and section rules, the `tz_service` read model and the lead's status over REST (tracer)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 05.3-02-PLAN.md — `tz_refs` on ticket create/patch/bulk and the MCP ticket tools, one `TZ_CHANGE` per change, `tz_items` on ticket answers
- [x] 05.3-03-PLAN.md — MCP `tz_coverage` (read-only), the name lock, the Russian guide, the server instructions
- [x] 05.3-04-PLAN.md — the `/tz` page: sidebar item, tiles, Sections, Uncovered, the Required / All switch, page states

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 05.3-05-PLAN.md — the importer: `POST /tz/import`, the shared body reader, CLI `import-tz --file <path|-> --as <lead> [--apply]`
- [x] 05.3-06-PLAN.md — the Items card with URL filters and `?item=`, the lead's status Select and Accept suggestion
- [x] 05.3-07-PLAN.md — the ticket page ТЗ card, the `TZ_CHANGE` activity line, the error copy, the ticket cache tags

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 05.3-08-PLAN.md — the lead's Import ТЗ dialog

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 05.3-09-PLAN.md — docs close-out (ARCHITECTURE flow, CLAUDE.md, MIGRATIONS, CHANGELOG, MCP-01 note, the production `import-tz` command in deploy/README.md)

**UI hint**: yes
**Notes**:

- Lane B, after 5.2.
- On main 2026-11-09 after Phase 6; shipped in the combined release 20261109-121112-4eefeb88 (6 + 5.3 + 5.4). UAT 10/10 (05.3-UAT.md, local dev DB with the real file on the released code; two issues found and fixed in daedf8e4, which ships with the next deploy). Production ТЗ import pending the lead (the agent's ssh run was refused by the permission classifier).

### Phase 5.4: WIP Limits and Async Daily (INSERTED)

**Goal:** As a team lead, I want soft WIP limits and a short async daily, so that people finish before starting, reviews don't pile up, and blockers surface without a meeting.
**Mode:** mvp
**Depends on**: Phase 5
**Requirements**: FLOW-01, FLOW-02, FLOW-03, FLOW-04, FLOW-05
**Success Criteria** (what must be TRUE):

  1. WIP limits are soft and never block: 1 IN_PROGRESS per person (2 when one of them is BLOCKED) and at most 5 IN_REVIEW for the team. Env sets the defaults; the lead adjusts them at runtime from the Team page or REST, and every change is attributed and kept in history.
  2. Over the limit, the board column counter turns red, take/move show a warning, and My work and Team say "review queue full, review first".
  3. Each member posts an async daily — Progress / Blocker / Help, with `UL-n` links — by 13:00 `TEAM_TZ`.
  4. The Team page shows who has posted today.
  5. Daily blockers feed the stuck flags and the Friday report's «Сложности» hints.

**Plans:** 19/19 plans executed in 19 waves (sequential on `lane-c/5.4-flow`; merged with main after Phases 6 and 5.3 as migration 0019_daily, ADR 0024, MCP 36/36)

Plans:
- [x] 05.4-01-PLAN.md — Create the pure WIP rule module, the env defaults in `core/config.py`, the read-only `wip_service` (`effective_limits`, `snapshot`) and `GET /wip`, with the exported…
- [x] 05.4-02-PLAN.md — Create the `entities/Wip` slice (barrel, types, cache tags) and the board's In progress / In review counters with their tooltips, colours and accessible names.
- [x] 05.4-03-PLAN.md — Create migration `0017_daily.py` with the three settings tables, the models, `team_settings_service` (`get_settings`, `update_settings`), `GET` / `PATCH…
- [x] 05.4-04-PLAN.md — Build `features/EditWipLimits` (lead card, members' line, staged overrides, Save with revision, every error state), the `entities/Wip` pieces it needs (ranges, the…
- [x] 05.4-05-PLAN.md — Add `wip_service.warnings_after` and the additive `wip_warnings` field on `POST /tickets/{ref}/take` and `PATCH /tickets/{ref}` (REST `TicketWriteResponse`, MCP…
- [x] 05.4-06-PLAN.md — Add `ReviewQueueAlert`, `OverWipTag` and `LimitOverrideTag` to `entities/Wip`, the two banners on My work, the review banner on Team, and the two tags on the Team…
- [x] 05.4-07-PLAN.md — Add `wipWarningLines` to `entities/Wip`, type the hand-written `patchTicket` result with `wip_warnings`, show the warning toast at the three toast sites (Take, board,…
- [x] 05.4-08-PLAN.md — Add `daily_posts` and `daily_post_tickets` to migration 0017, the models, `DAILY_DUE_TIME`, `daily_service` (write, own read, day view, history) and the REST routes…
- [x] 05.4-09-PLAN.md — Add `'daily'` to the codegen filter and regenerate the client, then create `entities/Daily` (barrel, tags), `features/PostDaily` (the form), `pages/DailyPage` (lazy,…
- [x] 05.4-10-PLAN.md — Add the team-time helpers to `entities/Daily`, the title row, due / saved / edited lines and the dirty-state Save rule to the daily form, and every load, save and…
- [x] 05.4-11-PLAN.md — Add `linkableTicketIds` to the shared Markdown, `DailyPostBody` to `entities/Daily`, the `widgets/DailyFeed` day view and day navigator, and the page's `?day=` handling.
- [x] 05.4-12-PLAN.md — Add the `widgets/DailyFeed` history view, the page's `?user=` switch with the person Select, and the My work Your daily card.
- [x] 05.4-13-PLAN.md — Add `daily_service.status_for_day`, the `daily` blocks on team status (top level and per person), the `DailyStatusLine` entity component, the Team card daily line and…
- [x] 05.4-14-PLAN.md — Add `DAILY_BLOCKER_WINDOW_DAYS`, `daily_service.blocker_mentions` and the `reasons` / `daily_blocker` fields on team-status stuck rows and on ticket rows (team status…
- [x] 05.4-15-PLAN.md — Add the `DailyBlockerTag` to `entities/Team`, the Stuck panel's new subtitle, empty copy and reason meta lines, and the reason-based tags on Team person-card rows and…
- [x] 05.4-16-PLAN.md — Add the optional `limit` to `report_format.one_line_title`, `daily_service.blocker_hints`, `daily_hints` on the report view (REST and MCP `draft_weekly_report`) and…
- [x] 05.4-17-PLAN.md — Widen the notifications CHECK in the flow migration, add `daily_reminder` to `EVENTLESS_REASONS` and the model, add `DAILY_REMINDER_ENABLED`, the `daily_reminder` job…
- [x] 05.4-18-PLAN.md — Add `mcp_server/tools/daily.py` (`post_daily`, `team_daily`), lock the names, document both tools in `_docs/MCP-SETUP.md`, and write ADR 0023 with its index row and…
- [x] 05.4-19-PLAN.md — Close out the documentation (ARCHITECTURE and its anchor case, CLAUDE.md, MIGRATIONS.md, CHANGELOG, env docs), prove the ADR and migration numbers sit only where D-27…

(Plan texts keep the planned numbers 0017 / ADR 0023; renumbered at the merge.)

**UI hint**: yes
**Notes**:

- Lane C (its own worktree branch), merged last after Phases 6 and 5.3 on 2026-11-09; the scope change of 2026-11-08 made the WIP limits lead-adjustable at runtime. Code review R1–R4 (0 critical left), security 60/60 closed, verification human_needed → live UAT 10/12 passed, 2 skipped (05.4-UAT.md) on release 20261109-121517-4eefeb88 (combined deploy of 6 + 5.3 + 5.4).

### Phase 6: Telegram Notifications

**Goal:** As a team lead, I want to post the Friday report to the team Telegram chat in one click and have linked teammates get Telegram DMs when work needs them, so that the team is reached where it already chats without Telegram ever becoming a dependency.
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: TG-01, TG-02, TG-03, TG-04
**Success Criteria** (what must be TRUE):

  1. A user links Telegram from Settings with a one-time `/start` deep link and sees that the link is active. They can unlink in Settings, or stop the bot from Telegram, at any time.
  2. A linked user gets a Telegram DM when they are assigned, requested for review or @mentioned. The Friday report reminder reaches them there too.
  3. The lead previews the team Friday report and posts it to the team chat with one click, from the UI or with an explicit confirm over MCP. A long report arrives as cleanly split messages.
  4. If Telegram is unreachable or a user has blocked the bot, every tracker action still succeeds and the in-app bell still receives every notification.

**Plans:** 15/15 plans executed in 8 waves (sequential on `lane-a/6-telegram`; merged with main as migration 0017, ADR 0023, MCP 33/36)

Plans:
- [x] 06-01-PLAN.md — schema: migration 0016→0017 (users columns, `telegram_link_tokens`, `telegram_state`, `outbound_telegram`, `notifications` AUTOINCREMENT), models, settings
- [x] 06-02-PLAN.md — tracer: `TelegramClient`, the worker poll step, `/start TOKEN` binds on the next tick
- [x] 06-03-PLAN.md — `blocked_on_you` on the GitHub assignee notices, the `review_requested` producer, bell tags
- [x] 06-04-PLAN.md — production guard on `TELEGRAM_API_BASE`, warn-only token check on deploy, env example, prune
- [x] 06-05-PLAN.md — `/telegram/me`, link, unlink, notify; `/stop`, help, blocked bot, 409, idle offset reset
- [x] 06-06-PLAN.md — Settings → Telegram card
- [x] 06-07-PLAN.md — fan-out from the bell (A1 filter), formatter, digest sender
- [x] 06-08-PLAN.md — team-chat binding (startgroup, `/bindchat@bot`, topics, supergroup migration, broken state)
- [x] 06-09-PLAN.md — quiet hours, interval, every send outcome, leases; TG-04 isolation and token-leak suites
- [x] 06-10-PLAN.md — Team chat line and Connect modal (UI)
- [x] 06-11-PLAN.md — report splitter, `POST /reports/team/telegram` preview/confirm, team-report sender
- [x] 06-12-PLAN.md — MCP `post_team_report`, Russian MCP guide, CLI `telegram-test`
- [x] 06-13-PLAN.md — Post to team chat button and preview modal
- [x] 06-14-PLAN.md — `/github` Telegram line, `telegram_linked` on users
- [x] 06-15-PLAN.md — ADR, ARCHITECTURE, CLAUDE.md, MIGRATIONS, CHANGELOG, runbook "Telegram"; merge and UAT checklists
**UI hint**: no
**Research flag**: settled in `06-RESEARCH.md`. The questions were:

- whether «Еженедельные отчёты» is a group, a supergroup topic or a channel (thread id or admin rights);
- group privacy mode;
- httpx2 API parity;
- real reachability for team members.

**Notes**:

- Suggested split (2 plans): the outbox, client and linking poller; the DMs and team-chat posting.
- Inbound uses `getUpdates` long polling from the worker. Never set a webhook.
- Use a separate dev bot token, and redact the token from logs.
- The UI work is small: the Settings link status and a "Post to team chat" button.
- Linking may use the Telegram @handle stored at registration (Phase 5.1) to recognise the user; there is no Telegram sign-in.

### Phase 7: Meeting Calendar and Time Zones

**Goal:** As a teammate spread across time zones, I want every team call (weekly sync, retro, demo, 1:1) in the tracker with its time shown in my own zone, a reminder before it and a calendar subscription, so that nobody misses a call or converts MSK times by hand.
**Mode:** mvp
**Depends on**: Phase 6
**Requirements**: PROF-TZ-01, PROF-TZ-02, CAL-01, CAL-02, CAL-03, CAL-04, CAL-05, CAL-06, CAL-07
**Success Criteria** (what must be TRUE):

  1. Every user has a validated IANA time zone (default `TEAM_TZ`), set at `/group12` registration, in Settings → Profile or by the lead on the Users page, and returned by `/auth/me` and MCP `whoami`; team cycles, the Friday job and the daily deadline still run on `TEAM_TZ`.
  2. The lead creates, edits and cancels one-off, weekly and biweekly meetings (with an end date and per-occurrence skip or move); a member cannot (authz matrix). Occurrences are correct in UTC across DST changes in non-MSK zones.
  3. `/meetings` shows a week list and an agenda list in the viewer's zone with the organizer's zone as a hint, usable at 320 px; My work has an "Upcoming meetings" card; attendees RSVP going / maybe / can't with a reason and the lead sees who is coming; "Create notes" makes `meetings/<date>-<type>` from `meetings/template`, linked both ways.
  4. Created / moved / cancelled notices and the 24 h and 15 min reminders reach the bell and linked Telegram DMs exactly once per occurrence, from a `scheduled_runs`-claimed worker job, each reminder switchable per user and respecting quiet hours (with the per-user 15-minute exception).
  5. Each user subscribes to a revocable, regenerable tokenized ICS feed that imports into Google, Apple and Outlook; MCP `upcoming_meetings` returns the caller's next meetings in their zone (ADR raises the tool cap).

**Plans:** 20/20 plans executed in 20 serial waves (one executor on `lane-7/calendar`)

Plans:
- [x] 07-01-PLAN.md — Add `users.timezone`, the pure zone rule `core/timezones.py`, the effective zone on every `UserResponse`, and the zone write through `user_service.update_profile` (self and lead…
- [x] 07-02-PLAN.md — Add the public zone list `GET /meta/timezones`, the optional `timezone` on `/auth/register`, `--timezone` on `create-user`, and `timezone` / `team_timezone` on MCP `whoami`.
- [x] 07-03-PLAN.md — Build the zone helpers (`shared/lib/timeZone.ts`), the picker entity (`entities/TimeZone`: list query with a one-hour cache, options rule, `TimeZoneSelect`, `TimeZoneNowLine`),…
- [x] 07-04-PLAN.md — Add the Time zone field to the registration form and the lead's **Time zone** row action with its modal on the Users page.
- [x] 07-05-PLAN.md — Write `core/recurrence.py` (expansion in the organizer's zone, exceptions, caps), `core/meeting_time.py` (English wall-time wording and the U3 zone label on the server) and `cor…
- [x] 07-06-PLAN.md — Create the meeting schema (tables + append-only `meeting_changes`), the models, `meeting_service` (create, visibility, list, series, occurrence) and the REST routes under the `m…
- [x] 07-07-PLAN.md — Add `update_meeting` (revision, diff, re-key `orphaned`), `cancel_meeting`, `set_exception` (skip/move) and `clear_exception` (restore) to `meeting_service`, with their routes,…
- [x] 07-08-PLAN.md — Add RSVP (`set_rsvp`, `clear_rsvp`, `rsvp` change rows), the per-user reminder switches (three `users` columns, `GET`/`PUT /meetings/prefs`, `/auth/me` `meeting_prefs`) and the…
- [x] 07-09-PLAN.md — Add `create_notes` (path rule, template, idempotency, visibility), its route and authz row, the `notes_path` sweep case, `ensure_docs_pages` behind the new CLI command `meetings…
- [x] 07-10-PLAN.md — Widen the notifications CHECK and add `meeting_id` / `payload_json` in one rebuild inside `0020_calendar.py`, add the five meeting reasons and the new `notify_user` keyword argu…
- [x] 07-11-PLAN.md — Add the ledger and per-meeting cursor tables, `meeting_notify_service` (change notices with debounce, coalescing, recipients and the ledger), the `meeting_notify` JOBS entry (mi…
- [x] 07-12-PLAN.md — Add the reminder step (24 h and 15 min leads, catch-up, switches, can't, skips, moves) and the RSVP-alert step to `meeting_notify_service.run`, with their tests, the sweep's bel…
- [x] 07-13-PLAN.md — Add the five reasons to `TELEGRAM_REASONS`, a meeting branch in `dm_input` / `DmInput` / `dm_line`, the two `outbound_telegram` columns, the start-time expiry and the 15-minute…
- [x] 07-14-PLAN.md — Add `calendar_feeds`, `calendar_feed_service` (token create/regenerate/revoke/status, feed loading and rendering through `core/ics.py`), the management routes (tag `meetings`),…
- [x] 07-15-PLAN.md — Add MCP `upcoming_meetings`, raise the MCP cap to 37 with ADR 0025 and its index row and anchor case, document the tool in `_docs/MCP-SETUP.md`, revoke the feed on a lead reset…
- [x] 07-16-PLAN.md — Create `entities/Meeting` (re-exported endpoints, the time display rule and its helpers, the tag components), `widgets/MeetingList` (Week, Agenda, navigator, row) and `pages/Mee…
- [x] 07-17-PLAN.md — Add the meeting cache tags, the RSVP feature (control, Can't modal, clear, edit reason), the occurrence Drawer (every member-facing section, the 404 result) with `?occ` deep lin…
- [x] 07-18-PLAN.md — Add `wallToUtc` to the zone helpers, the lead's meeting form (`features/EditMeeting`: create and edit, presets, preview line, validation, re-key and stale handling) and the occu…
- [x] 07-19-PLAN.md — Add the My work **Upcoming meetings** card, the Settings → **Meetings** card (reminder switches, calendar subscription with the reveal-once modal), and the bell rows for the fiv…
- [x] 07-20-PLAN.md — Close out the documentation (ARCHITECTURE and its anchor case, CLAUDE.md, MIGRATIONS.md, CHANGELOG, env docs, the deploy runbook), prove the ADR and migration numbers sit only w…

**UI hint**: yes
**Notes**:

- Lane 7 (its own worktree branch `lane-7/calendar`), nominal migration 0020 and ADR 0025, renumbered at the merge if main moved.
- `TZ-` is taken by the ТЗ items: the time-zone requirement prefix is `PROF-TZ-`.
- Complete 2026-11-10: on main 6c1afadd, release 20261110-114314-6c1afadd; review R1–R4 (no Critical/High open), security 88/88, UAT 12 pass / 5 skipped by the lead (07-UAT.md).

### Phase 8: Sub-lead Ticket Assignment

**Goal:** As a lead moving to small personal tickets, I want to let the FE and BE sub-leads (Александр, Denis) assign and unassign tickets to other members without making them leads, so that they can write, prioritise and hand out work while account admin, the roadmap and the ТЗ stay lead-only.
**Mode:** mvp
**Depends on:** Phase 7
**Requirements**: SUBLEAD-01, SUBLEAD-02, SUBLEAD-03, SUBLEAD-04, SUBLEAD-05, SUBLEAD-06
**Context:** Today assignment is not restricted at all: any active member can set any assignees on REST create/patch/bulk and MCP `create_ticket`/`update_ticket`; `take_ticket` is self-only by design. So the phase introduces a restriction (members may only assign or unassign themselves) plus a per-user `users.can_assign` flag that lifts it. Decided by the lead 2026-11-12: members only take or assign themselves; a sub-lead or the lead assigns others (08-CONTEXT.md D-01).
**Success Criteria** (what must be TRUE):

  1. The lead turns `can_assign` on or off for a member on the Users page and via `PATCH /users/{id}`, `require_lead` first; a member or sub-lead cannot change it (authz matrix).
  2. A member with `can_assign` (or a lead) can assign and unassign anyone on REST create, patch and bulk and MCP `create_ticket`/`update_ticket`; one check in `ticket_service` (via `authz.py`; first on create, and on update after the adapter loaded the ticket but before any write, D-13) covers every path.
  3. A plain member gets 403 `forbidden` when changing anyone's assignment but their own; `take_ticket` is unchanged; every change still goes through `ticket_service`/`log_event`.
  4. `can_assign` is returned on the user (REST, `/auth/me`, MCP `whoami`) so the UI hides the assignee picker for others; migration `0021_<slug>` adds the column with plain `op.add_column`; OpenAPI and codegen are refreshed; CLAUDE.md and ARCHITECTURE describe the rule.

**Plans:** 5/5 plans complete

Plans:
**Wave 1**
- [x] 08-01-PLAN.md — Wave 1: migration 0021 `users.can_assign`, `authz.ensure_assignment_allowed` in `ticket_service` (tracer: a member's REST patch reassigning someone is 403), seed admin as lead, the 43 probe-listed tests kept on intent

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 08-02-PLAN.md — Wave 2: the lead-only flag write on `PATCH /users/{id}`, `can_assign` on `UserResponse` and MCP `whoami`, MCP docstrings, the full authz matrix (five surfaces, sub-lead refusals, bulk all-or-nothing), OpenAPI + codegen

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 08-03-PLAN.md — Wave 3: UI capability selectors, the `sub-lead` role tag, the Users page Make / Remove sub-lead row action

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 08-04-PLAN.md — Wave 4: UI self-only assignee controls for plain members (ticket sidebar, New ticket, bulk bar) and the assignment 403 copy
- [x] 08-05-PLAN.md — Wave 4: ADR 0026 (amends 0010), ARCHITECTURE, CLAUDE.md, MIGRATIONS, the Russian MCP guide, CHANGELOG

## Progress

**Execution Order:**
Phases 1 → 5 executed in order. After Phase 5, lanes: Lane A 5.1 → 6 (its own worktree branch, in parallel); Lane B 5.2 → 5.3; Lane C 5.4. Merges and deploys go one at a time, coordinated by the main session (order: 5.1, 5.2, 6, then 5.3 and 5.4; 6, 5.3 and 5.4 ship in one deploy).

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Secure Team Onboarding | 9/9 | Complete    | 2026-11-07 |
| 2. Weekly Cycles and Ticket Keys | 7/7 | Complete    | 2026-11-07 |
| 3. Friday Report and Team Dashboard | 7/7 | Complete    | 2026-11-07 |
| 4. GitHub Automation and Background Worker | 24/24 | Complete    | 2026-11-08 |
| 5. Team Docs and Architecture Space | 14/14 | Complete    | 2026-11-08 |
| 5.1. Sign-in and Registration | 21/21 | Complete    | 2026-11-08 |
| 5.2. Roadmap | 11/11 | Complete    | 2026-11-09 |
| 5.3. ТЗ Coverage | 9/9 | Complete    | 2026-11-09 |
| 5.4. WIP Limits and Async Daily | 19/19 | Complete    | 2026-11-09 |
| 6. Telegram Notifications | 15/15 | Complete    | 2026-11-09 |
| 7. Meeting Calendar and Time Zones | 20/20 | Complete    | 2026-11-10 |
| 8. Sub-lead Ticket Assignment | 5/5 | Complete    | 2026-11-12 |
| 9. Ticket Dependencies | 8/8 | Complete    | 2026-11-13 |
| 10. Telegram Bot Queries | 6/7 | Executed — UAT deferred (10-07 after Phase 11) | - |
| 11. DB Schema View | 8/8 | Complete    | 2026-11-15 |
| 12. PR Digest | 7/7 | Executed — UAT pending (/github row; real dev-bot DM with the lead's yes) | - |
| 13. UI Localization (RU/EN) | 0/0 | Not started | - |

### Phase 9: Ticket Dependencies

**Goal:** As a lead running small vertical tickets, I want real "needs" links between tickets, so that every ticket shows what it needs and whether those are closed, what it blocks, a dependency tree, and the phase page shows which tickets are ready to start, blocked, or blocking others — without anyone reading dependency lines in ticket bodies.
**Mode:** mvp
**Depends on:** Phase 8
**Requirements**: DEP-01, DEP-02, DEP-03, DEP-04, DEP-05, DEP-06, DEP-07
**Context:** Dependencies live only as body text (`**Зависимости.** Нужны: UL-141, …`). Repeat the `phase_links` approach for tickets. Decided with the lead 2026-11-12 (09-CONTEXT.md): lead and sub-leads edit links; DONE or WONTFIX counts as closed; ticket tree + phase graph without a new library; no notices.
**Success Criteria** (what must be TRUE):

  1. A lead or sub-lead adds "UL-123 needs UL-7" in two clicks on the ticket page (or via REST / MCP `update_ticket`); a plain member gets 403; self links and loops are refused with clear codes; each change writes one `DEPENDENCY_CHANGE` event and notifies nobody.
  2. The ticket page shows "needs UL-7 ✓ closed, UL-8 ✗ open", what the ticket blocks, and an expandable tree, at 320 px too.
  3. The roadmap phase page shows each ticket as Ready / Blocked by … / Blocks N and offers a Graph view by dependency depth.
  4. `backfill-dependencies` produces a dry-run report over the live tickets that lists what it would link and every ambiguous line; `--apply` is idempotent and silent.
  5. OpenAPI + codegen committed; full api and ui suites green locally; docs updated.
**Plans:** 8/8 plans complete in 5 waves

Plans:
- [x] 09-01-PLAN.md — Wave 1: migration 0022 `ticket_links`, the write rule in `ticket_service` (`depends_on`, rights via `authz.ensure_dependency_change_allowed`, self / cap / unknown / loop codes, one silent `DEPENDENCY_CHANGE`), `core/dep_graph.find_cycle` lifted from the roadmap, the layering lock (tracer: a lead links over REST PATCH, a member is 403)
- [x] 09-02-PLAN.md — Wave 2: `dependency_service` read model; `depends_on` + `readiness` on every row, `dependencies` on single answers; `PUT`/`DELETE /tickets/{ref}/dependencies/{dep_ref}`, the capped tree, `GET /phases/{num}/graph`; OpenAPI + codegen
- [x] 09-03-PLAN.md — Wave 2: `backfill-dependencies` CLI (pure parser and planner, `--from-json`, silent idempotent `--apply`) and the dry-run report `09-BACKFILL-DRYRUN.md` over the live copy
- [x] 09-04-PLAN.md — Wave 3: MCP `depends_on` on `create_ticket` / `update_ticket`, needs / blocks on `get_ticket`, readiness on `get_phase`, the Russian guide, the seven-surface authz matrix
- [x] 09-05-PLAN.md — Wave 3: UI readiness pieces (`ReadinessTag`, ✓/✗, won't fix, `TicketDeps` tag), the Readiness column on the phase and Cycles tables, the `DEPENDENCY_CHANGE` history line
- [x] 09-06-PLAN.md — Wave 4: the ticket page Dependencies card (needs, blocks, + Needs / + Blocks pickers, ×, rights, errors) and the dependency tree
- [x] 09-07-PLAN.md — Wave 4: the phase page Table | Graph switch and `widgets/PhaseDependencyGraph` (levels by depth, chips, outside references)
- [x] 09-08-PLAN.md — Wave 5: ADR 0027, ARCHITECTURE (flow 30, rule 35), CLAUDE.md, MIGRATIONS, CHANGELOG, the backfill runbook; the phase's full local gate

### Phase 10: Telegram Bot Queries

**Goal:** As a teammate in the team Telegram chat, I want to ask the bot about a ticket, the week or the team (`/t UL-123`, `/who`, `/week`, …) and get a short, read-only answer in a few seconds, so that nobody has to open the tracker to learn what a ticket is, who is on it, its status and whether it is ready to start.
**Depends on:** Phase 9
**Requirements**: BOTQ-01, BOTQ-02, BOTQ-03, BOTQ-04, BOTQ-05, BOTQ-06
**Context:** Research and proposal 2026-11-13 (session notes `telegram-ticket-card-notes.md`); the lead approved the whole command set. Long polling in the one worker stays; group privacy mode stays on (the bot gets only `/cmd@bot` commands and replies to its own messages); inline mode rejected (it can post cards into any chat). Every answer reuses an existing read model; no migration, no MCP change, no REST contract change. Amends ADR 0023 D-18 through a new ADR 0028.
**Success Criteria** (what must be TRUE):

  1. In the bound team chat `/t@bot UL-123` (also `/t 123`, `#123`, up to 3 keys) answers within one worker tick or two with a plain-text card: key, title, status, area, size, assignees by name (never an @ ping), phase, cycle and carry count, readiness (✓ ready or ✗ waiting for UL-x with status), blocks count, PR state and a link.
  2. `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase N`, `/roadmap`, `/tz`, `/find text` and `/help` answer from the same read models as the Team, My work, Cycles, Roadmap, ТЗ and Meetings pages; long lists are cut with "…and N more" and a link; every message fits Telegram's limit.
  3. The bot answers only in the bound, unbroken team chat (in its topic) and in private chats of linked active non-system users; anywhere else, and to bots, anonymous admins or channel posts, it stays silent; `/me` needs a linked sender; meetings in the group show only team-audience ones with no call link; nothing lead-only (reports, lead docs, lead meetings) is ever shown.
  4. The bot never writes tracker data, never logs message text, rate-limits per chat and per user (silent drops), and a failure in a query never fails the tick, the poll offset or the bind flow.
  5. `setMyCommands` publishes the menu (English descriptions; all bot copy is English); ADR 0028, ARCHITECTURE, CLAUDE.md, deploy/README "Telegram", the Settings → Telegram hint and CHANGELOG are updated; full api and ui suites green locally.
**Plans:** 6/7 plans executed in 5 waves

Plans:
- [x] 10-01-PLAN.md — Wave 1: tracer `/t@bot UL-123` in the bound team chat end to end (pure parser `core/bot_commands` for all 15 commands, query intents out of `apply_updates`, the answers' session with `ensure_current` + savepoint per query + commit in `worker/telegram_queries`, `telegram_query_service`, pure `integrations/telegram_cards` with `safe`), the full card, `/help`
- [x] 10-02-PLAN.md — Wave 2: linked private chats, the D-20 command-list help, the silence matrix, the stale-gate re-check and the bound chat's privacy (BOTQ-02)
- [x] 10-03-PLAN.md — Wave 2: team answers `/who`, `/stuck`, `/review`, `/daily`, `/week`, `/free`, `/blocked` from `team_status`, the cycle and readiness read models and `day_view`; `fit_lines` caps and budgets
- [x] 10-04-PLAN.md — Wave 3: `/meetings` (new `meeting_service.team_upcoming`, no call link, visibility case), `/me`, `/phase`, `/roadmap`, `/tz`, `/find`; every command has a handler
- [x] 10-05-PLAN.md — Wave 3: pacing queue and per-minute limits (D-07, D-18), `setMyCommands` menu, read-only sweep, Monday boundary, failure isolation, log sweep, layering locks
- [x] 10-06-PLAN.md — Wave 4: ADR 0028 (amends ADR 0023 D-18), ARCHITECTURE flow 31 / rule 36, CLAUDE.md, deploy/README "Telegram" (menu, asking, the entity probe), CHANGELOG, the Settings → Telegram hint; the phase's full local gate
- [ ] 10-07-PLAN.md — **Deferred by the lead 2026-11-14 until after Phase 11 (10-UAT.md); do not deploy Phase 10 before it passes.** Wave 5 (not autonomous): with the lead's yes, the dev-bot check in a test group and the D-24 entity probe; the fallback neutraliser if it fails

### Phase 11: DB Schema View

**Goal:** As a teammate reviewing the product's database, I want ` ```mermaid ` diagrams to render in the tracker's Docs and a read-only page generated from planktonic's real `schema.prisma` (an ER diagram plus a table per model), so that the team discusses one always-current picture of the schema in the tracker instead of a pasted draft.
**Depends on:** Phase 10 (stacked branch; no functional dependency)
**Requirements**: DBV-01, DBV-02, DBV-03, DBV-04, DBV-05, DBV-06
**Context:** Research 2026-11-13 (session notes `db-schema-view-notes.md`); the lead chose A + B in one phase (2026-11-14), refresh on push + a lead Resync, the draft review as the team page `product/db-schema` (the lead pastes it) and the generated page separate and read-only. planktonic's schema has no models yet (UL-125), so B is built against a fixture and shows an empty state. MCP cap 37 is full: no new tool, `get_doc` covers MCP.
**Success Criteria** (what must be TRUE):

  1. A ` ```mermaid ` block on any Docs page (repo or team) renders as a diagram in light and dark theme, from a lazily loaded, bundled chunk (no CDN, CSP unchanged or tightened, no `unsafe-eval`), with `securityLevel: 'strict'` and no HTML labels; a block that fails to parse falls back to the plain code block; at 320 px the diagram scrolls inside its own box, never the page.
  2. A pure Prisma parser turns `schema.prisma` into models, fields (name, type, optional/list, attributes such as `@id`, `@unique`, `@default`, `@relation`), enums and relations; a generator renders one Markdown page: an `erDiagram` of all models and relations plus one table per model and per enum, deterministic for the same input; a schema with no models renders a clear empty state.
  3. The worker refreshes the generated page when a push to planktonic's default branch touches the schema path, nightly, and when a lead presses Resync; the fetch uses the GitHub contents API with no session open and no network call inside a transaction; an unchanged schema writes nothing; a fetch or parse failure keeps the last good page and is visible to the lead.
  4. The generated page is read-only in the app (writes refused like repo pages), team-visible, searchable, commentable and readable through MCP `get_doc` / `list_docs`; it shows its source commit and time; no new MCP tool, the cap stays 37.
  5. ADR, ARCHITECTURE (flow, rule), CLAUDE.md, deploy/README, CHANGELOG updated; OpenAPI + codegen committed if any route changed; full api and ui suites green locally; UAT at 320 px.
**Plans:** 8/8 plans executed in 4 waves

Plans:
- [x] 11-01-PLAN.md — Wave 1 (not autonomous: the package legitimacy gate first): mermaid 12.2.0 exactly pinned (`--before=2026-10-31`), `MermaidBlock` + `mermaidLoader` behind `MdPre` for every Markdown mode, strict config, dark mode, loading/error/size fallbacks, 320 px scroll box, real-parser sample, build with no eval and nginx.conf unchanged (tracer: a fence on a Docs page renders)
- [x] 11-02-PLAN.md — Wave 1: pure `core/prisma_schema` parser and `core/schema_doc` generator (erDiagram + tables, escaping, empty state, size fallback), fixture and goldens, `db-schema-preview --file` (tracer: the CLI previews the fixture)
- [x] 11-03-PLAN.md — Wave 1: migration 0023 (`doc_pages` rebuild for `source='generated'`, `db_schema_state`), `docs_service.write_generated_page`, read-only on every REST and MCP write path, reserved `generated/` root, MCP labels, visibility sweep (tracer: a member reads the page, a lead's save is 409)
- [x] 11-04-PLAN.md — Wave 2: token-optional GitHub reads (commits then contents), `DB_SCHEMA_*` settings, `db_schema_service`, the `db_schema_refresh` network job (nightly + requests), failure codes with the last good page kept, the push trigger, `db-schema-refresh [--file]` (tracer: the nightly job writes the page)
- [x] 11-05-PLAN.md — Wave 2: the generated page in the Docs UI (Generated tag and meta, no edit actions, tree group, `Generator` history), the reserved root in the UI, the goldens parsed by the real mermaid
- [x] 11-06-PLAN.md — Wave 3: lead-only `POST /github/schema/resync` (202; 409 `db_schema_off`; 429 floor) and the `db_schema` status block, OpenAPI + codegen, the `/github` DB schema line with Resync schema and the jobs copy (tracer: Resync → worker → status)
- [x] 11-07-PLAN.md — Wave 4: ADR 0029, ARCHITECTURE flow 32 / rule 37, CLAUDE.md, deploy/README, MIGRATIONS, MCP-SETUP, CHANGELOG, .env.example; the phase's full local gate
- [x] 11-08-PLAN.md — Wave 4: no-network UAT smoke on a temp DB and the runbook; six end-of-phase human checks (320 px, dark, draft page, fallbacks and XSS probes, /github Resync, the optional real planktonic check)

### Phase 12: PR Digest

**Goal:** As the lead, I want the tracker's Telegram bot to send me, at most once an hour, a short DM listing the team's pull requests opened since the last digest and those still waiting for review, so that I notice new work without watching GitHub.
**Depends on:** Phase 11 (stacked branch; no functional dependency)
**Requirements**: PRD-01, PRD-02, PRD-03, PRD-04, PRD-05
**Context:** The lead decided 2026-11-25: the digest goes only to the lead, privately; it lists new PRs plus PRs waiting for review. Today only PRs that name a `UL-n` are stored (`ticket_git_links`); the org webhook already delivers every `pull_request` event of the org's repos, so a snapshot of every PR can be kept with no new GitHub call. Telegram DMs come from the bell (ADR 0023); quiet hours apply.
**Success Criteria** (what must be TRUE):

  1. Every pull request of a `GITHUB_ORG` repo delivered by the webhook (or the nightly reconcile) is kept as one snapshot row (repo, number, title, author, state, draft, requested reviewers, review decision, created/updated, url), whether or not it names a ticket; re-deliveries and stale snapshots never move it backwards.
  2. Once an hour the worker builds the lead's digest: "New" (opened since the last digest, not authored by the recipient) and "Waiting for review" (open, not draft, no approval and no changes requested), each row with repo#number, title, author and age; it is sent only when something is new since the last digest (a new PR, or a PR newly waiting), never the same list twice.
  3. The digest reaches only active leads with a linked Telegram and DMs on, through a generic publication path (topics → subscriptions → destinations: today a lead's DM; a future team chat or channel needs no migration) with the existing DM rules (quiet hours, rate interval, retries, expiry); people-written text is escaped/neutralised; nothing is logged but counts and codes; `PR_DIGEST_ENABLED=false` turns it off.
  4. No REST contract or MCP change unless the plan proves one is needed; the `/github` Scheduled jobs card lists the digest job; ADR, ARCHITECTURE, CLAUDE.md, deploy/README, CHANGELOG updated.
  5. Full api and ui suites green locally; the migration is deploy-safe and data-preserving; UAT on the fake transport, plus a real-Telegram check only with the lead's yes.
**Plans:** 7/7 plans executed in 5 waves (12-07's real dev-bot DM check waits for the lead's yes)

Plans:
- [x] 12-01-PLAN.md — Wave 1: migration 0024 (`github_pull_requests`, `telegram_destinations`, `telegram_subscriptions`; one `outbound_telegram` rebuild adding kind `pub`, `destination_id`, `topic`), the models, data-preserving tests both ways and against the 0023 release's rows
- [x] 12-02-PLAN.md — Wave 2: tracer: a webhook PR → the store (`record_pr_snapshot`) → the hourly `pr_digest` job → `publication_service` → `queue_publication` → one DM to the linked lead only (fake Bot API); `PR_DIGEST_ENABLED` and the jobs view; topic rows sent alone under the DM rules; the shared test helpers
- [x] 12-03-PLAN.md — Wave 3: the store complete: review decisions (`record_pr_review`), replay safety and `ready_at`, the reconcile and discovery feeds, the 30-day prune of closed PRs
- [x] 12-04-PLAN.md — Wave 3: the digest content: own PRs, bots, tags, ages, caps, the plain overflow line, the UTF-16 budget, org-only links (end to end and pure edge cases)
- [x] 12-05-PLAN.md — Wave 3: the delivery state machine (quiet-hours hold, one in flight, failures re-included, no backlog after relinking, demotion, stale publications, counts-only log) and the layering locks for every new module
- [x] 12-06-PLAN.md — Wave 4: the `/github` PR digest jobs row; ADR 0030, ARCHITECTURE flow 33 / rule 38, CLAUDE.md, deploy/README, MIGRATIONS, CHANGELOG, .env.example; the phase's full local gate
- [x] 12-07-PLAN.md — Wave 5 (not autonomous): the no-network UAT smoke and runbook; the lead's yes before one real dev-bot DM; the result recorded in ADR 0030 *(smoke and runbook done 2026-11-26; the real dev-bot DM check pending the lead's yes, batched with 10-07)*

### Phase 13: UI Localization (RU/EN)

**Goal:** As a teammate, I want the entire tracker UI in Russian by default with an English option, so that the Russian-speaking team reads every page, form and message in its own language without losing the original English.
**Mode:** mvp
**Depends on:** Phase 12
**Requirements**: L10N-01, L10N-02, L10N-03, L10N-04, L10N-05
**Success Criteria** (what must be TRUE):

  1. Russian is the default interface language on first load; the header switcher (RU/EN, next to the theme toggle) changes it everywhere without a reload, persists the choice, and applies AntD's own texts through the `ConfigProvider` locale (`ru_RU` / `en_US`).
  2. Every page — Settings, Board, Ticket, Team, Report, Team report, Roadmap, Phase, ТЗ, Meetings, Docs, GitHub, Users, Daily, My work — plus its widgets, forms, empty states, tooltips and aria-labels reads Russian under `ru` and English under `en`.
  3. No hardcoded user-facing English remains in the page components: every string goes through `t()` with the flat `en`/`ru` dictionaries, and `ru` is typed to cover every key, so a missing translation fails the type check.
  4. All existing tests pass (English-asserting tests mock the language context, as the shell tests already do), and the full vitest, lint and build gates stay green.

**Plans:** 16 plans in 16 waves — **all 16 executed 2026-12-13** (each wave touches the shared `en.ts`/`ru.ts` dictionaries, so waves are serialized)

Plans:
- [x] 13-01-PLAN.md — Wave 1 (tracer): My Work + notifications + describeEvent
- [x] 13-02-PLAN.md — Wave 2: Settings + WIP/time-zone entities
- [x] 13-03-PLAN.md — Wave 3: Team
- [x] 13-04-PLAN.md — Wave 4: Board + ticket lists + Quick open + list actions
- [x] 13-05-PLAN.md — Wave 5: Ticket page + Ticket entity + comments/attachments/activity
- [x] 13-06-PLAN.md — Wave 6: Report (my + team)
- [x] 13-07-PLAN.md — Wave 7: Roadmap + Phase
- [x] 13-08-PLAN.md — Wave 8: ТЗ coverage
- [x] 13-09-PLAN.md — Wave 9: Meetings
- [x] 13-10-PLAN.md — Wave 10: Docs
- [x] 13-11-PLAN.md — Wave 11: GitHub
- [x] 13-12-PLAN.md — Wave 12: Users
- [x] 13-13-PLAN.md — Wave 13: Daily
- [x] 13-14-PLAN.md — Wave 14: Auth + change password
- [x] 13-15-PLAN.md — Wave 15: Cycles
- [x] 13-16-PLAN.md — Wave 16: Shared (error copy + shared UI + date/age/plural helpers)

**UI hint**: yes
**Notes**:

- UI-only: no REST, MCP, worker or migration change. API and MCP contracts stay in English (they are machine-facing); this phase is the web UI's user-facing text.
- The foundation already landed on main via quick task 261213-1l3: `LanguageProvider` (+ `ConfigProvider` locale), `useLanguage`, the flat dictionaries and `translate()`, the header `LanguageSwitcher`, and the translated shell (header + sidebar). This phase finishes the remaining ~15 pages and their tests.
- The quick task's follow-up (full page translation) is this phase's scope.
