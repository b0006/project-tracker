# Project Tracker (ulbi-project-group-12)

## What This Is

A lean, deliberately anti-Jira task tracker for the 8-person **ulbi-project-group-12** team: 6 frontend-leaning devs, 2 backend devs and the team lead. Most of the team is in Russia. It is a brownfield fork of SkuTickr, live at https://ulbi.soadap.com.

The team plans and runs work in **weekly cycles**. GitHub moves tickets **automatically**. The lead gets a **ready-to-paste Friday report** and an at-a-glance view of who's doing what and what's stuck. **MCP and the REST API are the main way people work with it**, because most of the team works through AI clients. The web UI must still be fully workable for everything.

It is an internal tool for this team only, not a product.

## Core Value

The board must reflect reality with near-zero effort, so the lead can run the team and produce the Friday report «Что сделано / Что планируем / Сложности» without chasing anyone or clicking through Jira-style ceremony.

## Requirements

### Validated

<!-- Shipped in the SkuTickr baseline + this session's work; relied upon. -->

- ✓ Username + password login. Access JWT plus httpOnly refresh cookie, Argon2id hashes, rate-limited login. (existing)
- ✓ Tickets: title, markdown body, area, status, priority, type, labels, due date, multiple assignees. (existing)
- ✓ Kanban board (TODO / IN_PROGRESS / IN_REVIEW / BLOCKED). Backlog and archive lists with URL-driven filters. (existing)
- ✓ Comments, watchers, in-app notification bell, per-ticket activity timeline. Every change goes through `log_event`. (existing)
- ✓ Attachments with clipboard-paste screenshots, 25 MB cap. (existing)
- ✓ Full-text search over tickets and comments (SQLite FTS5). (existing)
- ✓ Per-user `skut_` API tokens in Settings. (existing)
- ✓ MCP endpoint `/mcp` with 10 tools. Writes are attributed to the token owner. There are no delete tools. (v0 work, 2026-11-06)
- ✓ Production deploy to the shared DigitalOcean droplet behind the Cloudflare-proxied Caddy edge. Nightly backups. `deploy/scripts/deploy.sh`. (v0 work, 2026-11-06)
- ✓ Team areas (FRONTEND/BACKEND/FULLSTACK/INFRA/DESIGN/QA/DOCS/TRACKER) and a configurable app name. (v0 work, 2026-11-06)
- ✓ Security hardening before any invite: password changes only by the owner (with the current password) or a lead reset; `token_version` revocation of access and refresh JWTs (single-use refresh JWTs with a denylist); safe attachments (magic-byte type, inline allowlist, nosniff + sandbox CSP); an ENFORCED SPA CSP; production refuses the dev JWT secret and `seed`; usernames unique regardless of case. — Phase 1
- ✓ Team onboarding: a lead creates accounts on the Users page (or with the CLI), a one-time temporary password is shown once, and the user must set their own password before the UI, REST, API-token creation or MCP work. Lead reset, deactivate and reactivate. — Phase 1 (temporary passwords instead of invite links)
- ✓ Light roles `lead` / `member`, enforced inside services so UI, REST and MCP refuse members identically; last-lead guard; `cli set-role` recovery. No permission configurator. — Phase 1
- ✓ Platform: CI (api / ui / contract jobs), a client generated from the OpenAPI schema with a drift check, `docs/ARCHITECTURE.md`, ADRs 0001–0012, a rewritten CLAUDE.md, BEGIN IMMEDIATE SQLite transactions, the `src/mcp_server/` package (12 tools). — Phase 1
- ✓ Weekly cycles: one active ISO-week cycle in TEAM_TZ (Mon–Fri planning, Mon→Mon window), lead planning with preview → apply, member Take, auto-add on IN_PROGRESS, lazy idempotent close with carry-over and per-cycle history, This week / Next week filters, `UL-n` keys and copy-branch. — Phase 2
- ✓ Friday report: a deterministic (no LLM) Russian draft «Что сделано / Что планируем / Сложности», one line per `UL-n` from the week's activity, «Сложности» always in the member's own words; edit with autosave, submit with key validation into an append-only snapshot (DB triggers); the lead's "X/Y submitted" with who is missing and a one-click copy in the «Еженедельные отчёты» format; the whole loop over MCP (preview/confirm). Never auto-posted. — Phase 3
- ✓ Team dashboard: one read model (`team_query_service`) behind REST and MCP — who runs what (current / in review / blocked, "Free" + suggested next, last active by day, no per-person metrics), stuck tickets, cycle progress, `spec:*` label progress, the personal My work view (cycle tickets, mentions waiting on me, report status); `@username` mentions ring the bell even without watching. PR columns arrive with Phase 4. — Phase 3
- ✓ GitHub automation and the background worker: a verified webhook receiver (HMAC over the raw body, fail-closed, dedupe by delivery id, 202) feeds a DB inbox drained by one `worker` container; a pure snapshot + recompute rule moves tickets from `UL-n` in branch names and PR titles (draft/branch → IN_PROGRESS, ready → IN_REVIEW, merged into the default branch → DONE once no other driving PR is open, closed unmerged → IN_PROGRESS), never touches BLOCKED/WONTFIX/IDEA, never leaves DONE, and only links/flags reverts; `github_login` + numeric `github_user_id` with a `github` system user and a one-click unmapped-account mapping; a Development panel, PR badges, team/My work PR rows, GitHub facts in the Friday draft, Friday 15:00 MSK drafts + bell reminder, lead resync and a one-shot `migrate` service. Verified live against real GitHub deliveries in production. — Phase 4

### Active

<!-- This milestone. Core-first: the team must be able to start using it ASAP. -->

- [ ] Telegram bot:
  - personal notifications (assigned, review requested, mentioned);
  - the Friday report posted to the team chat;
  - the in-app bell stays as the always-working fallback.
- [ ] MCP + API first, UI complete:
  - every feature ships as REST API + MCP tools first (cycles, report draft and submit, dashboard, spec progress, GitHub links);
  - "draft my Friday report" and "plan next week" work from an AI client;
  - every feature is also fully usable from the web UI.
- [ ] Architecture summary: `docs/ARCHITECTURE.md` in the repo (components, data model, request flows for UI/REST/MCP/webhooks, deploy topology). It is updated in each phase that changes the architecture, and replaces the stale Skuware-era parts of `CLAUDE.md`.
- [ ] Pattern library adopted: `docs/pattern-library/frontend.md` and `docs/pattern-library/backend-and-infra.md` are the conventions for this repo (FSD layers, API layer, module layout, migrations, testing, deploy). New code follows them, and deviations are recorded as decisions.
- [ ] CI for the tracker repo itself (pytest + vitest + build on every PR).

### Out of Scope

- **Workflow / scheme / screen configurators.** One fixed status flow is the point; configurability is what made Jira a monstrosity.
- **Custom fields and field bloat.** A ticket stays at title, body, assignees, status, priority, type, area, labels and due date.
- **Scrum ceremony.** No story points, velocity, burndown or epic/story/subtask hierarchy; weekly cycles and labels cover the need.
- **Russian UI / i18n.** The team works fine with an English UI. Only the Friday report output is Russian.
- **Multi-tenant or productizing for other teams.** It is an internal tool for one team; generality costs time the team doesn't have.
- **Email notifications.** Telegram and the in-app bell cover it; SMTP adds a dependency.
- **Two-way GitHub Issues sync.** The tracker is the source of truth for work, and GitHub Issues get disabled in product repos.
- **Mobile app.** The responsive web UI is enough.

## Context

**Team:**
- 9 people: Александр (FE, Middle+), Olya (FS→FE, Middle), Murad (FE, Junior+), Владислав (FE, Junior+), Татьяна (FE, Junior), Denis (FS→BE, Middle), Андрей (BE, Junior), plus the lead Andrew (FS, Middle).
- They are participants in a Ulbi TV community project. The technical spec for the team's actual product arrives after the kick-off call (Sunday 15:00).
- Weekly reports are mandatory every Friday in the «Еженедельные отчёты» channel.

**Russia constraints** (see `../reports/Dev tools availability in Russia.md`):
- Jira, Notion, Miro, Slack and Discord are closed or blocked. That is why this tracker exists.
- Claude, ChatGPT, Gemini, Copilot and Cursor are closed to Russian residents, so MCP clients for members are Cline, Roo, OpenCode and Zed with DeepSeek, Qwen, GLM or local models (`_docs/MCP-SETUP.md`).
- Telegram is about 95% blocked, so the bot only reaches people using a VPN.
- Cloudflare-proxied hosts are throttled after about 16 KB on some Russian ISPs. This hasn't been checked from the team's own connections yet.

**Codebase:**
- Mapped in `.planning/codebase/`.
- Backend: FastAPI with async SQLAlchemy, SQLite with FTS5, Alembic (migrations through 0005).
- Frontend: React 19 + Vite 7 + AntD 6 + RTK Query + FSD.
- MCP via `mcp` 2.x `MCPServer`. 42 backend tests and 3 UI test files. No CI yet.
- Known security issues are listed in `.planning/codebase/CONCERNS.md`.

**GitHub:**
- Org `ulbi-project-group-12`, free plan. You are its only member so far.
- Only the `project-tracker` repo exists so far. No webhooks, apps or Actions yet. Branch protection on private repos needs a paid plan.
- The `gh` token lacks `admin:org_hook` (the user can run `gh auth refresh -s admin:org_hook`).

**Design references:**
- `../skutickr-team-plan.md`: §2 phases, §3 MCP tools, §3b GitHub integration.
- `../research_notes/skutickr_analysis.md`.
- `../pattern-library/`.

## Constraints

- **Timeline:** ASAP. Core-first ordering: security, accounts, cycles and the Friday report must be usable in the first real team week. GitHub automation and Telegram follow right after.
- **Tech stack:** keep the existing stack: FastAPI + SQLite + Alembic, React/FSD/AntD/RTK Query, MCP 2.x. SQLite is enough for 9 users.
- **Hosting:** the shared DigitalOcean droplet behind the Cloudflare edge. Follow the box contract: one edge site file, no host-wide changes. Deploy with `deploy/scripts/deploy.sh`.
- **Russia reachability:** no feature may depend on services blocked in Russia for core use. Telegram is an add-on, and the in-app bell is the guaranteed channel.
- **Simplicity:** every feature must keep tickets to 1–2 clicks per common action and add no configuration surface (the anti-Jira rule).
- **Mutations:** every ticket change goes through `ticket_service` / `log_event` (history and notifications), from REST, MCP and webhooks alike.
- **Single maintainer:** the lead plus Claude maintain it. Keep the code small, tested and documented.
- **Interface priority:** API + MCP is the primary surface and the UI is the complete secondary surface. Business logic lives once in services, and REST, MCP and webhooks are thin adapters over it.
- **Conventions:** follow `docs/pattern-library/`. It is the user's own pattern library, distilled from royalCRM, apple-tree, kopkocrm and Affini.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Self-host SkuTickr fork instead of Jira | Atlassian is closed to Russia; Jira is too heavy | ✓ Good |
| Base on the April zip / fork seed, not the Affini fork | The Affini fork is read-only and Affini-specific | ✓ Good |
| Weekly cycles (Mon–Fri) aligned with the Friday report | One rhythm for planning and reporting; no Scrum ceremony | ✓ Good (Phase 2: ISO weeks in TEAM_TZ, lazy close with carry-over, ADR 0014; Phase 3: the report window is the cycle window) |
| Spec progress via labels, not epics | No hierarchy; the cheapest concept that answers "are we on track" | ✓ Good (Phase 3: `spec:*` closed/total via `json_each`) |
| GitHub drives status fully automatically via `UL-n` keys | The board reflects the code with zero manual status updates | ✓ Good (Phase 4: snapshot + recompute, forward-only, ADR 0017; verified live with real deliveries) |
| Ticket key `UL-n` (not `#n`) in Git | `#n` collides with GitHub issue/PR numbers | ✓ Good (Phase 4: branch/title drive, body/commit link unless a closing keyword; revert detection runs first) |
| English UI; Friday report in Russian | i18n cost isn't worth it for devs | ✓ Good (Phase 3: English chrome, Russian draft/channel text) |
| Light roles (lead/admin vs member) | "Lead plans, team self-serves" without a permission system | ✓ Good (Phase 1: `role IN ('lead','member')`, `require_lead` in services, ADR 0010) |
| Telegram bot with the in-app bell as fallback | The team chats in Telegram, but it is ~95% blocked in Russia | — Pending |
| MCP + API as the primary interface, UI fully workable | Members work through AI clients (Cline/OpenCode + open models); the UI covers everyone else | — Pending |
| Pattern library as repo conventions | One set of conventions across the user's projects; planners and executors can cite it | ✓ Good (Phase 1: deviations recorded as ADRs 0001–0012) |
| Lead-issued temporary passwords instead of invite links | No email/SMTP; the lead hands the one-time password over directly | ✓ Good (Phase 1; accepted risk AR-03: the lead sees the temp password) |
| Enforced CSP allowing Cloudflare's injected analytics beacon | The edge injects it; Cloudflare already terminates TLS, so no new trusted party | ✓ Good (Phase 1, after a Report-Only bake) |
| Deterministic Friday draft, no LLM on the server; members polish through their own AI client | No server LLM cost, no invented work; the draft is one line per `UL-n` and «Сложности» is always the member's words | ✓ Good (Phase 3: append-only snapshots, preview/confirm submit, never auto-posted) |
| One read model for dashboard, report and MCP; no per-person metrics | Avoid the dashboard-as-surveillance trap; one place to add PR facts in Phase 4 | ✓ Good (Phase 3: `team_query_service`; "Free" not "idle"; stuck flags on tickets) |
| Separate `worker` container + one-shot `migrate`, DB-backed inbox and `scheduled_runs` | No scheduler in the api lifespan, idempotent jobs, no Redis/APScheduler/cron; migration runs before the stack is replaced | ✓ Good (Phase 4: ADR 0016; load test shows no "database is locked") |
| Optional `GITHUB_TOKEN`, not provisioned from the lead's personal token | Least privilege; webhook automation needs only the HMAC secret | — Pending (fetched resync, sweep and org invites wait for a fine-grained token) |
| Shared DO droplet behind Cloudflare | Reuses the existing edge pattern; Russian reachability is a known risk | ⚠️ Revisit after the team tests from Russia |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-11-08 after Phase 4*
