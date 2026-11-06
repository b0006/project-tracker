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

### Active

<!-- This milestone. Core-first: the team must be able to start using it ASAP. -->

- [ ] Security hardening before any teammate logs in:
  - users cannot change other users' passwords;
  - refresh tokens are revoked on password change;
  - attachments are served safely (no script execution from uploads, CSP);
  - the seed command is guarded in production;
  - usernames are unique regardless of case.
- [ ] Team onboarding: the lead creates accounts or invite links for 8 people with temporary passwords, and users must change the password on first login.
- [ ] Light roles: **lead/admin** manages users, cycles and labels; **member** does everything ticket-related. No permission configurator.
- [ ] Weekly cycles:
  - one active cycle at a time, Monday to Friday;
  - the lead plans the cycle and members pick up unassigned work in it;
  - closing a cycle carries unfinished work over.
- [ ] Friday report generator: drafts «Что сделано / Что планируем / Сложности» per person and for the team from that week's activity, editable and copyable.
- [ ] Complete team dashboard ("who runs what"), in the UI and via MCP and the API:
  - per person: current ticket(s), in review, blocked, idle, linked open PRs, and last activity;
  - stuck work: no movement for N days, PRs waiting for review;
  - the current cycle's progress and progress per spec label.
- [ ] Spec progress via **labels** (e.g. `spec:auth`): closed/total per label. No epic/story hierarchy.
- [ ] GitHub integration, fully automatic:
  - org/repo webhook with HMAC verification;
  - `UL-n` keys found in branch names, PR titles/bodies and commits;
  - branch → IN_PROGRESS, PR opened → IN_REVIEW, merged → DONE, closed unmerged → back to IN_PROGRESS;
  - a Development panel on the ticket (branch, PRs, review state, CI);
  - `github_login` on users.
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
| Weekly cycles (Mon–Fri) aligned with the Friday report | One rhythm for planning and reporting; no Scrum ceremony | — Pending |
| Spec progress via labels, not epics | No hierarchy; the cheapest concept that answers "are we on track" | — Pending |
| GitHub drives status fully automatically via `UL-n` keys | The board reflects the code with zero manual status updates | — Pending |
| Ticket key `UL-n` (not `#n`) in Git | `#n` collides with GitHub issue/PR numbers | — Pending |
| English UI; Friday report in Russian | i18n cost isn't worth it for devs | — Pending |
| Light roles (lead/admin vs member) | "Lead plans, team self-serves" without a permission system | — Pending |
| Telegram bot with the in-app bell as fallback | The team chats in Telegram, but it is ~95% blocked in Russia | — Pending |
| MCP + API as the primary interface, UI fully workable | Members work through AI clients (Cline/OpenCode + open models); the UI covers everyone else | — Pending |
| Pattern library as repo conventions | One set of conventions across the user's projects; planners and executors can cite it | — Pending |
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
*Last updated: 2026-11-06 after initialization*
