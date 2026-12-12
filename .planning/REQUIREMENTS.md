# Requirements: Project Tracker (ulbi-project-group-12)

**Defined:** 2026-11-06
**Core Value:** The board must reflect reality with near-zero effort, so the lead can run the team and produce the Friday report «Что сделано / Что планируем / Сложности» without chasing anyone or clicking through Jira-style ceremony.

Cross-cutting rule for every requirement:

- It ships as **service + REST + MCP + UI** together, with business logic only in services.
- It follows `docs/pattern-library/`.

## v1 Requirements

### Security (gate before any teammate logs in)

- [x] **SEC-01**: Changing passwords:
  - A user can change only their own password, and must enter the current one.
  - Only a lead can reset someone else's password.
- [x] **SEC-02**: These events immediately invalidate that user's existing sessions (access and refresh tokens):
  - a password change;
  - an admin reset;
  - deactivation.
- [x] **SEC-03**: Attachments are served safely:
  - the type is detected from the file's content, not the uploader's claim;
  - only allowlisted images are shown inline, and everything else downloads;
  - `nosniff` and sandbox CSP are set, and no uploaded file can run script on the tracker's origin.
- [x] **SEC-04**: The web app is served with a Content-Security-Policy that blocks inline or injected scripts. It ships report-only first, then enforced.
- [x] **SEC-05**: Production refuses unsafe defaults:
  - the API won't start with the default JWT secret;
  - the demo/seed command refuses to run in production.
- [x] **SEC-06**: Usernames are unique regardless of case. Login and every lookup (UI, REST, MCP) are case-insensitive.

### Accounts & Roles

- [x] **ACCT-01**: A lead can create an account for a teammate. The tracker generates a temporary password and shows it once.
- [x] **ACCT-02**: A user with a temporary password must change it before doing anything else. This is enforced server-side for the UI, REST, API-token creation and MCP.
- [x] **ACCT-03**: A lead can reset a member's password and deactivate or reactivate a user.
- [x] **ROLE-01**: There are exactly two roles:
  - **lead**: manages users, cycles and labels, and posts the team report;
  - **member**: does everything ticket-related, except changing other people's assignment: since Phase 8 a plain member adds or removes only themselves, and a lead or a sub-lead (a member with the lead-set `can_assign` flag) assigns others (SUBLEAD-03).
  - There is no permission configurator (the sub-lead flag is one capability, not a catalog: ADR 0026, amending ADR 0010).
- [x] **ROLE-02**: Role checks behave identically in the UI, REST and MCP (a member gets "forbidden" on lead-only actions through every surface).
- [x] **ROLE-03**: The tracker can never be left without a lead (a last-lead guard), and there is a CLI recovery command to grant the lead role.

### Ticket keys & mentions

- [x] **KEY-01**: Every ticket has a `UL-n` key, shown and accepted everywhere: UI, REST, MCP and search. A bare number also works as input.
- [x] **KEY-02**: A user can copy a ready-made branch name from a ticket (`git checkout -b feat/UL-42-<slug>`).
- [x] **MENT-01**: Writing `@username` in a comment notifies that person (bell, and Telegram when linked), even if they don't watch the ticket.

### Weekly Cycles

- [x] **CYC-01**: Work runs in one cycle per ISO week:
  - planning runs Monday to Friday, Europe/Moscow time;
  - cycles are created automatically, and exactly one is active at a time.
- [x] **CYC-02**: A lead can plan the current or next cycle (add and remove tickets), with a preview before applying when done over MCP.
- [x] **CYC-03**: A member can see the unassigned tickets in the current cycle and take one with a single action.
- [x] **CYC-04**: Moving a ticket to IN_PROGRESS adds it to the current cycle automatically, marked "added mid-cycle".
- [x] **CYC-05**: At the end of the week the cycle closes automatically:
  - unfinished tickets carry over to the next cycle;
  - closing is idempotent and safe to repeat.
- [x] **CYC-06**: Carry-over tracking:
  - tickets that slipped show a "carried ×N" badge;
  - the cycle history (what was planned, added and slipped) is kept per cycle.
- [x] **CYC-07**: The board and lists can be filtered to "This week" and "Next week".

### Friday Report

- [x] **REP-01**: Each member gets a Friday draft «Что сделано / Что планируем / Сложности»:
  - it is built deterministically from that week's activity, one line per `UL-n` ticket;
  - «Сложности» always asks for the member's own words.
- [x] **REP-02**: A member can edit and submit their report:
  - submit checks that every referenced `UL-n` exists;
  - the submitted report is stored as an unchangeable snapshot.
- [x] **REP-03**: The team report is assembled from the submissions and can be copied in the format of the «Еженедельные отчёты» channel.
- [x] **REP-04**: The lead sees who has and hasn't submitted (e.g. "6/8 submitted").
- [x] **REP-05**: Drafts are generated automatically on Friday at 15:00 MSK, and members get a reminder (bell, and Telegram when linked).
- [x] **REP-06**: The draft includes GitHub facts: merged PRs, and PRs stuck in review or failing CI.
- [x] **REP-07**: A member can draft, polish and submit their report entirely from an AI client over MCP.

### Dashboard

- [x] **DASH-01**: Everyone sees the **team view**. For each person it shows:
  - current tickets, in review and blocked;
  - their open PRs;
  - last activity (day granularity).
  
  It shows no per-person metrics or rankings.
- [x] **DASH-02**: Everyone has a **personal view**: their cycle tickets, what's waiting on them (reviews, mentions) and their report status.
- [x] **DASH-03**: Stuck work is flagged on tickets, not people:
  - tickets with no status movement for N days;
  - PRs waiting for review.
- [x] **DASH-04**: The dashboard shows the current cycle's progress (done/total) and progress per spec label (`spec:*`, closed/total).
- [x] **DASH-05**: A person with nothing in progress shows as "free", with a suggested next unassigned ticket from the cycle.
- [x] **DASH-06**: All dashboard data is available over REST and MCP (team status, my work, spec progress).

### GitHub Integration

- [x] **GH-01**: The tracker receives GitHub org webhooks:
  - each request is verified (HMAC over the raw body);
  - each delivery is processed once, however often it is redelivered.
- [x] **GH-02**: The lead records a teammate's GitHub handle when creating or editing their account. No "Sign in with GitHub" is needed:
  - mappings are stored by GitHub's numeric user id, so renames don't break them;
  - optionally, the same step sends the GitHub org invite.
- [x] **GH-07**: Activity from an unmapped GitHub account in the org still updates tickets, credited to a `github` system user. The lead gets a one-click "map @login → user" prompt, with suggested matches.
- [x] **GH-03**: Status follows the code automatically, from `UL-n` in the branch name or PR title:
  - branch created / draft PR → IN_PROGRESS;
  - PR ready for review → IN_REVIEW;
  - merged into the default branch → DONE;
  - closed unmerged → IN_PROGRESS.
  
  Keys in PR bodies and commits only link, unless next to a closing keyword.
- [x] **GH-04**: Automation never fights people:
  - it never touches BLOCKED or WONTFIX;
  - it never reopens DONE;
  - with multiple PRs, DONE waits until no closing PR is open;
  - revert PRs only link and flag.
- [x] **GH-05**: Each ticket has a Development panel: branches, PRs with state, review status and CI result. Board cards show a PR badge.
- [x] **GH-06**: A lead can resync GitHub state for a ticket or the whole team (reconcile), and missed deliveries are recovered.

### Telegram

- [x] **TG-01**: A user can link Telegram with a one-time `/start` deep link from Settings, and can unlink or stop at any time.
- [x] **TG-02**: A linked user gets a Telegram DM when they are assigned, requested for review or @mentioned.
- [x] **TG-03**: A lead can post the team Friday report to the team Telegram chat with one click. Long reports are split cleanly.
- [x] **TG-04**: A Telegram failure never breaks a tracker action. The in-app bell always receives every notification.

### Sign-in and Registration (Phase 5.1)

- [x] **AUTH-PL-01**: A user signs in with username or email plus a password; passwords stay.
- [x] **AUTH-PL-02**: "Sign in by email link" sits alongside: one email with a magic link and a 6-digit code; the link opens a page with a POST button; single-use, valid 15 minutes, rate-limited, same response whether or not the account exists. It also replaces the forgot-password flow.
- [x] **AUTH-PL-03**: Mail goes through Resend from `noreply@ulbi.soadap.com`, with SPF/DKIM added via `deploy/scripts/dns.sh`; the key is `RESEND_API_KEY` (value kept by the lead outside the repo).
- [x] **AUTH-PL-04**: Registration through the one fixed public link `/group12` (no invite tokens and no lead-managed links), gated by GitHub organization membership. The server checks the typed GitHub username with `GET /orgs/ulbi-project-group-12/members/{login}`, using the production `GITHUB_TOKEN` (204 = member). It also resolves and stores the numeric `github_user_id`. A non-member is refused with a clear message. A missing token or a GitHub outage fails closed with "registration temporarily unavailable". One account per GitHub account: an id already bound to any account is refused (409). Rate-limited per IP and globally. (Amended 2026-11-08 by the lead: this replaces the secret invite links.)
- [x] **AUTH-PL-05**: The registration form takes the GitHub username (required; it feeds Phase 4's `github_login` / `github_user_id` mapping), plus username, name, email, password and Telegram @handle. The email is confirmed by a link.
- [x] **AUTH-PL-06**: A self-registered account is active straight away (no pending state, no approval) and is always a member, never a lead; each lead gets a bell notification for every new self-registration and can deactivate it from the Users page; every step is rate-limited; an ADR records the reversal of Phase 1's "no self-signup" rule, and the accepted risk that the gate proves org membership, not ownership of the GitHub account.
- [x] **AUTH-PL-07**: Lead-created accounts and the lead's "copy one-time sign-in link" fallback (Users page and CLI `login-link --username`) stay; existing lead-created users get an email added by the lead; sessions and `skut_` API/MCP tokens are unchanged.

### Roadmap (Phase 5.2)

- [x] **RMAP-01**: Phases have a number (decimals allowed), a title "Theme — a, b, c", an area, a goal, success criteria, a status and `depends_on` / `blocks`; a 999.x backlog holds unscheduled work.
- [x] **RMAP-02**: Tickets can be assigned to a phase; a phase shows its tickets and progress.
- [x] **RMAP-03**: A lead-edited Roadmap page shows counts by status, open phases with dependencies and recently closed phases (modelled on project.affini.us).
- [x] **RMAP-04**: MCP `roadmap`, `list_phases` and `get_phase` return the same data.
- [x] **RMAP-05**: An idempotent importer loads `ulbitv/reports/slack-analog-roadmap.json` (15 phases, 118 tickets, 13 backlog).

### ТЗ Coverage (Phase 5.3)

- [x] **TZ-01**: ТЗ items have stable IDs `TZ-<SECTION>-<nn>`, the original Russian text, a section and a required/optional flag, imported from `tz_requirements` (191 items).
- [x] **TZ-02**: Each item has a status (not started / in progress / done / dropped) set by the lead, with a suggestion from its linked tickets.
- [x] **TZ-03**: Tickets link to ТЗ items (`tz_refs`).
- [x] **TZ-04**: A ТЗ page shows per-section and overall coverage % and an "uncovered" list.
- [x] **TZ-05**: MCP `tz_coverage` returns the coverage data.

### Flow (Phase 5.4)

- [x] **FLOW-01**: Soft WIP limits, never blocking: 1 IN_PROGRESS per person (2 if one is BLOCKED) and at most 5 IN_REVIEW per team. Env sets the defaults; the lead adjusts them at runtime (REST and a compact Team page control, optional per-person override), every change attributed and kept in history.
- [x] **FLOW-02**: Over a limit: a red column counter, a warning on take/move, and "review queue full, review first" on My work and Team.
- [x] **FLOW-03**: An async daily form (Progress / Blocker / Help, with `UL-n` links) is posted by 13:00 `TEAM_TZ`.
- [x] **FLOW-04**: The Team page shows who has posted today's daily.
- [x] **FLOW-05**: Daily blockers feed the stuck flags and the Friday report's «Сложности» hints.

### Time Zones and Meeting Calendar (Phase 7)

- [x] **PROF-TZ-01**: Every user has an IANA time zone (`users.timezone`, validated against `zoneinfo`), defaulting to `TEAM_TZ` (Europe/Moscow). It is set in the `/group12` registration form (a searchable picker prefilled from the browser's `Intl` zone), in Settings → Profile, and by the lead on the Users page.
- [x] **PROF-TZ-02**: The zone is exposed in `/auth/me` and MCP `whoami`. Meeting times always show in the viewer's zone with the organizer's zone as a hint ("Thu 20:00 (your time) · 20:00 MSK"). Team cycles, the Friday job and the daily deadline stay on `TEAM_TZ`; only display and personal reminders use the user's zone.
- [x] **CAL-01**: The lead creates, edits and cancels meetings (title; type `intro | sync | retro | demo | rehearsal | one_on_one | other`; start and duration in the organizer's zone; attendees = the whole team or selected people; a call link; a markdown agenda; an optional linked Docs page). Members see them and cannot create, edit or cancel them.
- [x] **CAL-02**: A meeting recurs once, weekly or biweekly, with an optional end date and exceptions that skip or move one occurrence. The rule is stored in the organizer's zone and expanded to UTC occurrences with `zoneinfo`, correct across DST changes in any zone.
- [x] **CAL-03**: A Calendar page (`/meetings`, week list and agenda list, usable at 320 px), an "Upcoming meetings" card on My work and the lead's meeting form. "Create notes" makes the Docs page `meetings/<date>-<type>` from `meetings/template`, and the meeting and the notes link to each other. The Docs «Созвоны» page links to `/meetings`.
- [x] **CAL-04**: Attendees RSVP per occurrence: going, maybe or can't, with an optional reason. The lead sees who is coming.
- [x] **CAL-05**: Meeting notices (created, moved, cancelled) and reminders 24 h and 15 min before reach the bell and, for linked users, a Telegram DM, from a worker job claimed in `scheduled_runs`: idle-safe, never double-sent, deduped per occurrence. Each reminder is switchable per user; quiet hours are respected, except that the 15-minute reminder may go through (a per-user setting).
- [x] **CAL-06**: Each user has a calendar subscription: an ICS feed at a secret tokenized URL (`/api/v1/calendar/<token>.ics`), revocable and regenerable in Settings, with UTC times, that works in Google, Apple and Outlook and carries nothing but the meetings.
- [x] **CAL-07**: MCP `upcoming_meetings` (read-only) returns the caller's next meetings in their zone; an ADR raises the MCP tool cap for it.

### Sub-leads (Phase 8)

- [x] **SUBLEAD-01**: `users.can_assign` (BOOLEAN NOT NULL, server default false) exists, added by migration `0021_sub_lead` with a plain `op.add_column` on `users` (no batch mode; `tickets` untouched; deploy-safe with the 0020 release's code). Every user answer carries the raw stored flag as `can_assign` (`UserResponse`: `/auth/me`, `GET /users`, `PATCH /users/{id}`). MCP `whoami` carries `me.can_assign` (the raw flag) and `me.can_assign_others` (effective: an active lead, or an active member with the flag) on `me` only; teammates stay `{id, username, name}`.
- [x] **SUBLEAD-02**: Only an active lead sets or clears `can_assign`: `PATCH /users/{id}` with `require_lead` before the lookup, also on the caller's own row, and the Users page row action **Make sub-lead** / **Remove sub-lead**. There is no MCP or CLI path, and `POST /users` does not take it (a new account starts false; the lead turns it on afterwards). A member or a sub-lead gets 403 `forbidden`, on their own row too, and the flag is unchanged. Role changes (REST `PATCH /users/{id}/role`, MCP `set_user_role`) stay lead-only, so a sub-lead gets 403 `forbidden` there too, including on themselves, and on every other lead-only route and tool (roadmap, ТЗ, meetings, team settings). A role change leaves `can_assign` as it is (a demoted lead with the flag becomes a sub-lead).
- [x] **SUBLEAD-03**: One rule, in `ticket_service` through `authz.ensure_assignment_allowed`: a plain member may add or remove only themselves as an assignee; a lead, an active member with `can_assign` (a sub-lead) and `SYSTEM` may change anyone's. The comparison is on sets, so an equal set (reordered or duplicated) is never refused, and a member editing other fields of a ticket with other assignees is unaffected. A refusal is 403 `forbidden` with nothing written (no ticket row or id consumed on create, no event, no notification). It covers REST `POST /tickets`, `PATCH /tickets/{ref}`, `PATCH /tickets/bulk` and MCP `create_ticket` / `update_ticket`; `take_ticket` and the system callers (cycle plan and carry-over, GitHub moves, the roadmap and ТЗ importers, the worker) are unchanged, and the dev `seed` creates its demo `admin` as a sub-lead (a member with `can_assign`), never a lead (T-08-A7). Create checks first; an update checks after the ticket is loaded and before any write or `ensure_current` (ADR 0026).
- [x] **SUBLEAD-04**: `PATCH /tickets/bulk` applies the rule per item and stays all-or-nothing: one refused item answers 403 `forbidden` for the whole request and no item is written.
- [x] **SUBLEAD-05**: The UI shows the full assignee pickers (New ticket, the ticket sidebar, the bulk bar) only to leads and sub-leads (`selectCanAssignOthers`); a plain member gets self-only controls instead (**Assign to me** on New ticket, **Assign me** / **Unassign me** in the sidebar and the bulk bar, plus Take). The role tag reads `sub-lead` for a member with the flag (Users page, header account menu, Settings → Profile); the lead toggles the flag from the Users row menu with a confirm and a toast; a refused assignment shows "Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself." and refetches `/auth/me`. The server rule stays the guard.
- [x] **SUBLEAD-06**: The OpenAPI schema and the generated client are refreshed and committed. `CLAUDE.md`, `docs/ARCHITECTURE.md` (data model, rules, security model), ADR 0026 (one lead-set capability flag; amends ADR 0010), `_docs/MIGRATIONS.md`, the MCP tool docstrings and server instructions, `_docs/MCP-SETUP.md` and `CHANGELOG.md` describe the rule.

### Ticket dependencies (Phase 9)

- [x] **DEP-01**: A `ticket_links` table (migration `0022`, create-table only, no change to `tickets`, no batch mode) stores "ticket needs ticket" links with a not-self CHECK and cascade on ticket delete; "blocks" is the inverse, computed on read.
- [x] **DEP-02**: One write rule in `ticket_service`: `depends_on` on create/update (whole list; `[]` clears; absent/null unchanged) and single add/remove helpers; only an active lead, an active member with `can_assign` or `SYSTEM` may change links (403 `forbidden`, nothing written; an equal set never refused); unknown tickets, a self link, a loop (with its path) and too many links are 422 with stable codes; each effective change writes one `DEPENDENCY_CHANGE {added, removed}` event through `log_event(..., notify=False)`; nothing else writes `ticket_links`.
- [x] **DEP-03**: Reads: every ticket row carries its `depends_on`; a single ticket carries `needs` and `blocks` with each ticket's key, title, status and closed flag, plus `ready` (all needs in DONE/WONTFIX) and `blocked_by`; a capped transitive tree of needs/blocks; the phase answer gives each ticket `ready`, `blocked_by`, `blocks_count` and its depth for the graph; no N+1 on lists.
- [x] **DEP-04**: MCP: `create_ticket` / `update_ticket` take `depends_on`, `get_ticket` returns needs/blocks/ready/blocked_by (titles wrapped by `untrusted()`); no new tool, the cap stays 37; the Russian MCP guide is updated.
- [x] **DEP-05**: UI: the ticket page Dependencies card (Needs with ✓/✗ and status, Blocks, the expandable tree; **+ Needs** / **+ Blocks** search picker and × remove for leads and sub-leads only, 1–2 clicks), the phase page tickets table **Readiness** column (Ready / Blocked by … / Blocks N) and a **Graph** view by dependency depth, the activity timeline line for `DEPENDENCY_CHANGE`; all usable at 320 px.
- [x] **DEP-06**: Backfill: `python -m src.cli backfill-dependencies` parses the `**Зависимости.** Нужны: …` body lines, dry run by default with a report (applied, skipped with a reason, ambiguous), `--apply` writes links idempotently with no notices and never edits the body; `Разблокирует` is cross-checked, never linked; nothing ambiguous is guessed. The dry-run report over the live data is produced; applying on production waits for the lead.
- [x] **DEP-07**: The OpenAPI schema and generated client are refreshed and committed; `CLAUDE.md`, `docs/ARCHITECTURE.md` (data model, flow, rules), `_docs/MIGRATIONS.md` and `CHANGELOG.md` describe the feature.

### Telegram bot queries (Phase 10)

- [x] **BOTQ-01**: The worker's poll recognises query commands (`/t`, `/who`, `/me`, `/week`, `/free`, `/stuck`, `/blocked`, `/review`, `/daily`, `/meetings`, `/phase`, `/roadmap`, `/tz`, `/find`, `/help`; with or without `@<bot>`, a command for another bot ignored) by a pure parser, with ticket refs through `parse_ticket_ref`; group privacy mode stays on.
- [x] **BOTQ-02**: Access: answers only in the bound team chat while the binding is not broken (into its forum topic, as a reply to the asking message) and in private chats of linked, active, non-system users; silent everywhere else and for bots, `sender_chat` messages and channels; an unlinked private user keeps the existing help text; no oracle on why it stayed silent.
- [x] **BOTQ-03**: The ticket card (`/t`, up to 3 keys): key, title, status, area, size from the `size:*` label, assignees by name, phase, cycle and carry count, readiness and blocked_by with statuses, blocks count, PR summary and the ticket link; plain text, no parse mode, no body text, link previews off; an unknown key answers "not found".
- [x] **BOTQ-04**: The team and plan answers reuse the existing read models (`team_query_service`, `cycle_service`, `dependency_service`, `roadmap_service`, `tz_service`, `meeting_service`, `search_service`): who does what, my work (linked sender only), the week by status with progress, free ready tickets, stuck, blocked, the review queue, today's daily, upcoming meetings (team-audience only and no call link in the group; the user's own visibility in private), phase, roadmap, ТЗ coverage, ticket search; no per-person counts, nothing lead-only; lists capped with "…and N more" and a link; each message within `TELEGRAM_TEXT_BUDGET`.
- [x] **BOTQ-05**: Read-only and isolated: no tracker write, no Notification, no message text in logs; per-chat and per-user rate limits in the one worker (silent drop); a query failure is caught per update and never blocks the offset, the bind or the other sub-steps; the reply cap and budget still bound the tick; `setMyCommands` publishes the menu once per process and daily.
- [x] **BOTQ-06**: ADR 0028 (amending ADR 0023 D-18), `docs/ARCHITECTURE.md` (flow, rule), `CLAUDE.md`, `deploy/README.md` "Telegram", the Settings → Telegram hint and `CHANGELOG.md` describe the feature; full api and ui suites green locally.

### DB schema view (Phase 11)

- [x] **DBV-01**: Docs render ` ```mermaid ` fences as diagrams (light and dark), from a lazily loaded bundled `mermaid` chunk pinned to an exact release at least 14 days old; `securityLevel: 'strict'`, no HTML labels, CSP `script-src 'self'` kept and no `unsafe-eval`; a parse error falls back to the code block; diagrams scroll inside their box at 320 px.
- [x] **DBV-02**: A pure `schema.prisma` parser (models, fields with type, optional, list and attributes, enums, relations) and a deterministic Markdown generator (an `erDiagram` plus a table per model and enum, an empty state for a schema with no models), tested against a fixture schema.
- [x] **DBV-03**: The worker fetches the schema from planktonic's default branch with the GitHub contents API (no session open, no network inside a transaction) on a push touching the schema path, nightly, and on a lead Resync; an unchanged schema writes nothing; a failure keeps the last good page and shows on the lead's status view.
- [x] **DBV-04**: The generated page is a read-only Docs page (writes 409 like repo pages), team-visible, searchable, commentable, and readable over MCP `get_doc` / `list_docs`, showing its source commit and time; no new MCP tool (cap 37).
- [x] **DBV-05**: The draft review lives as the lead-pasted team page `product/db-schema`; its mermaid renders (A), and comments work as on any team page.
- [x] **DBV-06**: ADR, `docs/ARCHITECTURE.md`, `CLAUDE.md`, `deploy/README.md`, `CHANGELOG.md` describe the feature; OpenAPI + codegen committed if a route changed; full api and ui suites green locally; UAT at 320 px.

### PR digest (Phase 12)

- [x] **PRD-01**: Every org pull request the webhook (or the nightly reconcile) delivers is stored as one snapshot row, linked to a ticket or not; idempotent and never moved backwards by a stale or repeated delivery; a deploy-safe, data-preserving migration.
- [x] **PRD-02**: An hourly worker job builds the lead's digest of "New" (opened since the last digest, not by the recipient) and "Waiting for review" (open, not draft, no approval, no changes requested) PRs, and sends it only when something is new since the last digest.
- [x] **PRD-03**: Delivery only to active leads with linked Telegram and DMs on, through the generic publication path (topic → subscription → destination) with the existing DM rules (quiet hours, interval, retries, expiry, unlink on 403); the schema already allows a future channel destination with no migration; people-written text neutralised; logs carry counts and codes only; `PR_DIGEST_ENABLED=false` turns it off.
- [x] **PRD-04**: `/github` Scheduled jobs lists the digest job; no REST or MCP change unless proven necessary (then OpenAPI + codegen committed); ADR, ARCHITECTURE, CLAUDE.md, deploy/README, CHANGELOG describe it.
- [ ] **PRD-05**: Full api and ui suites green locally; UAT on the fake transport; a real-Telegram check only with the lead's yes.

### Localization (Phase 13)

- [ ] **L10N-01**: Russian is the default interface language on first load; the header switcher (RU/EN, next to the theme toggle) changes it everywhere without a reload, persists the choice in localStorage, and applies AntD's own texts through the `ConfigProvider` locale (`ru_RU` / `en_US`).
- [ ] **L10N-02**: Every page — Settings, Board, Ticket, Team, Report, Team report, Roadmap, Phase, ТЗ, Meetings, Docs, GitHub, Users, Daily, My work — plus its widgets, forms, empty states, tooltips and aria-labels reads Russian under `ru` and English under `en`.
- [ ] **L10N-03**: No hardcoded user-facing English remains in the page components: every string goes through `t()` with the flat `en`/`ru` dictionaries, and `ru` is typed to cover every key, so a missing translation fails the type check.
- [ ] **L10N-04**: English-asserting tests mock the language context (as the shell tests already do), and the full vitest, lint and build gates stay green.
- [ ] **L10N-05**: The phase is UI-only: no REST, MCP, worker or migration change; the API and MCP contracts stay in English (they are machine-facing).

### MCP & API

- [x] **MCP-01**: Every v1 feature is available as REST endpoints and as flat, verb-named MCP tools (about 20–25 in total). Tools take human keys: `UL-42`, usernames, `2026-W46`, `spec:auth`. (Phase 5: 29 tools; ADR 0019 raised the cap to 30. Phase 5.2: 32 tools; ADR 0022 raised the cap to 36. Phase 6: 33 tools (`post_team_report`, ADR 0023). Phase 5.3: 34 tools (under ADR 0022's cap of 36).)
- [x] **MCP-02**: Bulk or irreversible MCP actions (plan cycle, close cycle, submit report, post report) require a preview or an explicit confirm step.
- [x] **MCP-03**: Untrusted text (ticket bodies, PR titles, comments) is clearly delimited as data in MCP results. The MCP setup guide documents all tools.

### Docs & Conventions

- [x] **DOCS-01**: The UI has a **Docs** section that renders markdown pages:
  - the pattern library (frontend, backend and infra);
  - the tracker architecture;
  - ADRs;
  - the MCP setup guide.
  
  It has a page tree, full-text search and deep links to sections. Tickets can link to a doc section.
- [x] **DOCS-02**: A lead can create and edit doc pages in the UI or over MCP. Every edit is versioned, with author and history. Members read and comment.
- [x] **DOCS-03**: Members' AI clients can read the docs over MCP:
  - list, get and search;
  - `get_conventions(topic)` returns the relevant pattern-library rules (e.g. `fsd`, `api-layer`, `migrations`, `testing`), so the AI follows the team's patterns while coding the product.
- [x] **DOCS-04**: The team's product gets an architecture space:
  - architecture pages and ADRs with a status (proposed / accepted / superseded), edited by the lead;
  - pages are linked to `spec:*` labels;
  - spec progress on the dashboard links to the matching architecture section.

### Platform

- [x] **PLAT-01**: CI runs on every push and PR to the tracker repo: lint, type checks, backend and UI tests, build, and migration checks (single head, upgrade from empty).
- [x] **PLAT-02**: The UI's API client is generated from the OpenAPI schema, and CI fails when the schema and client drift apart.
- [x] **PLAT-03**: `docs/ARCHITECTURE.md` describes:
  - the components;
  - the data model;
  - request flows (UI, REST, MCP, webhooks, worker);
  - the deploy topology.
  
  It is updated by every phase that changes the architecture, and `CLAUDE.md` no longer describes the Skuware era.
- [x] **PLAT-04**: New code follows `docs/pattern-library/`, and every deviation is recorded as an ADR in `docs/adr/`.
- [x] **PLAT-05**: The tracker shows no "database is locked" errors under concurrent use (UI + MCP + webhooks + worker). This is verified by a load test.
- [x] **PLAT-06**: A single background worker container runs the scheduled jobs and the GitHub and Telegram queues. Migrations run in a one-shot step before the api and worker start.

## v2 Requirements

Deferred. Tracked, but not in the current roadmap.

- **GH2-01**: Revert handling beyond flagging (e.g. reopen on revert merge, with confirmation).
- **GH2-02**: Auto-assign the PR author when a PR links an unassigned ticket.
- **GH2-03**: A GitHub App with write-back (PR comment showing the ticket, a "ticket linked" check) and Sign in with GitHub.
- **MCP2-01**: Read-only MCP tokens and MCP prompts (once client support in Cline, OpenCode and Zed is verified).
- **TG2-01**: A stale-work digest over Telegram, and interactive bot actions.
- **CYC2-01**: A cycle focus line/goal, and spec links attached to labels.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Workflow / scheme / screen configurators | One fixed status flow; configurability is what made Jira a monstrosity |
| Custom fields | Field bloat; a ticket keeps its current fixed fields |
| Story points, velocity, burndown, epic/story/subtask hierarchy | Scrum ceremony; weekly cycles and labels cover the need |
| Per-person metrics, rankings, time tracking | Surveillance for an unpaid, mostly junior team |
| Server-side LLM report writing | Cost, Russian access to model providers, non-deterministic output; members polish via their own AI client |
| Auto-posting the report without the lead | The lead decides what goes to the channel |
| Two-way GitHub Issues sync | The tracker is the source of truth; Issues are disabled in product repos |
| Russian UI / i18n | The team is fine with English; only the report text is Russian |
| Email notifications | The bell and Telegram cover it. Email is used only for sign-in links and registration confirmation (Phase 5.1, via Resend) |
| Multi-tenant / productizing | Internal tool for one team |
| Mobile app | The responsive web UI is enough |
| Telegram as a full UI | The bot notifies and posts; work happens in the tracker or over MCP |
| A full wiki / Confluence (spaces, page permissions, WYSIWYG, real-time co-editing) | Markdown pages with versions cover the need; a wiki is Jira-scale scope |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| SEC-01 | Phase 1 | Complete |
| SEC-02 | Phase 1 | Complete |
| SEC-03 | Phase 1 | Complete |
| SEC-04 | Phase 1 | Complete |
| SEC-05 | Phase 1 | Complete |
| SEC-06 | Phase 1 | Complete |
| ACCT-01 | Phase 1 | Complete |
| ACCT-02 | Phase 1 | Complete |
| ACCT-03 | Phase 1 | Complete |
| ROLE-01 | Phase 1 | Complete |
| ROLE-02 | Phase 1 | Complete |
| ROLE-03 | Phase 1 | Complete |
| KEY-01 | Phase 2 | Complete |
| KEY-02 | Phase 2 | Complete |
| MENT-01 | Phase 3 | Complete |
| CYC-01 | Phase 2 | Complete |
| CYC-02 | Phase 2 | Complete |
| CYC-03 | Phase 2 | Complete |
| CYC-04 | Phase 2 | Complete |
| CYC-05 | Phase 2 | Complete |
| CYC-06 | Phase 2 | Complete |
| CYC-07 | Phase 2 | Complete |
| REP-01 | Phase 3 | Complete |
| REP-02 | Phase 3 | Complete |
| REP-03 | Phase 3 | Complete |
| REP-04 | Phase 3 | Complete |
| REP-05 | Phase 4 | Complete |
| REP-06 | Phase 4 | Complete |
| REP-07 | Phase 3 | Complete |
| DASH-01 | Phase 3 | Complete |
| DASH-02 | Phase 3 | Complete |
| DASH-03 | Phase 3 | Complete |
| DASH-04 | Phase 3 | Complete |
| DASH-05 | Phase 3 | Complete |
| DASH-06 | Phase 3 | Complete |
| GH-01 | Phase 4 | Complete |
| GH-02 | Phase 4 | Complete |
| GH-07 | Phase 4 | Complete |
| GH-03 | Phase 4 | Complete |
| GH-04 | Phase 4 | Complete |
| GH-05 | Phase 4 | Complete |
| GH-06 | Phase 4 | Complete |
| TG-01 | Phase 6 | Complete |
| TG-02 | Phase 6 | Complete |
| TG-03 | Phase 6 | Complete |
| TG-04 | Phase 6 | Complete |
| MCP-01 | Phase 2 | Complete |
| MCP-02 | Phase 2 | Complete |
| MCP-03 | Phase 2 | Complete |
| DOCS-01 | Phase 5 | Complete |
| DOCS-02 | Phase 5 | Complete |
| DOCS-03 | Phase 5 | Complete |
| DOCS-04 | Phase 5 | Complete |
| AUTH-PL-01 | Phase 5.1 | Complete |
| AUTH-PL-02 | Phase 5.1 | Complete |
| AUTH-PL-03 | Phase 5.1 | Complete |
| AUTH-PL-04 | Phase 5.1 | Complete |
| AUTH-PL-05 | Phase 5.1 | Complete |
| AUTH-PL-06 | Phase 5.1 | Complete |
| AUTH-PL-07 | Phase 5.1 | Complete |
| RMAP-01 | Phase 5.2 | Complete |
| RMAP-02 | Phase 5.2 | Complete |
| RMAP-03 | Phase 5.2 | Complete |
| RMAP-04 | Phase 5.2 | Complete |
| RMAP-05 | Phase 5.2 | Complete |
| TZ-01 | Phase 5.3 | Complete |
| TZ-02 | Phase 5.3 | Complete |
| TZ-03 | Phase 5.3 | Complete |
| TZ-04 | Phase 5.3 | Complete |
| TZ-05 | Phase 5.3 | Complete |
| FLOW-01 | Phase 5.4 | Complete |
| FLOW-02 | Phase 5.4 | Complete |
| FLOW-03 | Phase 5.4 | Complete |
| FLOW-04 | Phase 5.4 | Complete |
| FLOW-05 | Phase 5.4 | Complete |
| PROF-TZ-01 | Phase 7 | Complete |
| PROF-TZ-02 | Phase 7 | Complete |
| CAL-01 | Phase 7 | Complete |
| CAL-02 | Phase 7 | Complete |
| CAL-03 | Phase 7 | Complete |
| CAL-04 | Phase 7 | Complete |
| CAL-05 | Phase 7 | Complete |
| CAL-06 | Phase 7 | Complete |
| CAL-07 | Phase 7 | Complete |
| SUBLEAD-01 | Phase 8 | Complete |
| SUBLEAD-02 | Phase 8 | Complete |
| SUBLEAD-03 | Phase 8 | Complete |
| SUBLEAD-04 | Phase 8 | Complete |
| SUBLEAD-05 | Phase 8 | Complete |
| SUBLEAD-06 | Phase 8 | Complete |
| DEP-01 | Phase 9 | Complete |
| DEP-02 | Phase 9 | Complete |
| DEP-03 | Phase 9 | Complete |
| DEP-04 | Phase 9 | Complete |
| DEP-05 | Phase 9 | Complete |
| DEP-06 | Phase 9 | Complete |
| DEP-07 | Phase 9 | Complete |
| BOTQ-01 | Phase 10 | Complete |
| BOTQ-02 | Phase 10 | Complete |
| BOTQ-03 | Phase 10 | Complete |
| BOTQ-04 | Phase 10 | Complete |
| BOTQ-05 | Phase 10 | Complete |
| BOTQ-06 | Phase 10 | Complete |
| DBV-01 | Phase 11 | Complete |
| DBV-02 | Phase 11 | Complete |
| DBV-03 | Phase 11 | Complete |
| DBV-04 | Phase 11 | Complete |
| DBV-05 | Phase 11 | Complete |
| DBV-06 | Phase 11 | Complete |
| PRD-01 | Phase 12 | Complete |
| PRD-02 | Phase 12 | Complete |
| PRD-03 | Phase 12 | Complete |
| PRD-04 | Phase 12 | Complete |
| PRD-05 | Phase 12 | Pending |
| PLAT-01 | Phase 1 | Complete |
| PLAT-02 | Phase 1 | Complete |
| PLAT-03 | Phase 1 | Complete |
| PLAT-04 | Phase 1 | Complete |
| PLAT-05 | Phase 4 | Complete |
| PLAT-06 | Phase 4 | Complete |

**Coverage:**

- v1 requirements: 103 total
- Mapped to phases: 103
- Unmapped: 0

**Per phase:** Phase 1: 16 · Phase 2: 12 · Phase 3: 12 · Phase 4: 11 · Phase 5: 4 · Phase 5.1: 7 · Phase 5.2: 5 · Phase 5.3: 5 · Phase 5.4: 5 · Phase 6: 4 · Phase 7: 9 · Phase 8: 6 · Phase 9: 7

**Split-delivery notes** (each requirement is owned by exactly one phase; a later phase finishes one part of it):

- DASH-01 and DASH-03 are owned by Phase 3. Their PR parts (each person's open PRs, PRs waiting for review) are filled in by Phase 4 through the same read model, and are out of scope for Phase 3 verification.
- MENT-01 is owned by Phase 3 (bell delivery). The Telegram delivery of mentions is TG-02 in Phase 6.
- REP-05 is owned by Phase 4 (scheduled drafts plus the bell reminder). The Telegram delivery of the reminder arrives with Phase 6.
- PLAT-06 is complete for the worker, the scheduled jobs, the GitHub inbox and the one-shot `migrate` step (Phase 4). The Telegram queue it names is added to the same worker in Phase 6.
- GH-06's missed-delivery recovery (fetched resync, nightly reconcile, delivery sweep) is built and tested; in production it switches on once a fine-grained `GITHUB_TOKEN` (+ `GITHUB_HOOK_ID`) is configured. Without it, resync recomputes from stored snapshots.
- MCP-01, MCP-02 and MCP-03 are set in Phase 2, and every later phase ships its tools under them. PLAT-03 and PLAT-04 are set in Phase 1, and every phase that changes the architecture updates `docs/ARCHITECTURE.md` and records deviations as ADRs.

---
*Requirements defined: 2026-11-06*
*Last updated: 2026-11-12 (Phase 8: SUBLEAD-01..06 added, ROLE-01 amended for sub-leads)*
