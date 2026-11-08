# Project Tracker

Lean, anti-Jira task tracker for team **ulbi-project-group-12** (the lead plus 8 teammates, most of them in Russia). A brownfield fork of SkuTickr. Repo: `ulbi-project-group-12/project-tracker`. Live at **https://ulbi.soadap.com** on the shared DigitalOcean droplet, behind Cloudflare and the shared Caddy edge. Deploy with `deploy/scripts/deploy.sh` (runbook: `deploy/README.md`). MCP and the REST API are the main surfaces (most of the team works through AI clients); the web UI must still do everything.

**Source of truth for the design:** [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) (components, data model, request flows, deploy topology, rules, known gaps) and the ADR index [`docs/adr/README.md`](./docs/adr/README.md). Conventions: `docs/pattern-library/`; every deviation is an ADR. Planning state: `.planning/` (GSD).

## Architecture summary

```
api/   FastAPI + SQLAlchemy 2 async + SQLite (WAL, FTS5) + Alembic; MCP server at /mcp
  src/core/        config (prod guard), db (BEGIN IMMEDIATE), deps (auth), errors (AppError codes), security, doc_outline (docs anchors/sections, pure)
  src/services/    business rules shared by REST, MCP, CLI and the worker (user, auth, signin, registration, auth_link, email, ticket, comment, search, attachment, cycle, report, team_query, mentions, authz, event_logger, notification, github_service, github_parser, docs_service)
  src/api/v1/      REST adapters        src/mcp_server/   MCP package (server, auth, serializers, tools/)
  src/worker/      the background worker (loop, inbox, outbox, scheduler, jobs, runners, health): python -m src.worker
  src/integrations/ github_client.py (httpx GitHub REST, optional GITHUB_TOKEN), resend_client.py (httpx Resend, optional RESEND_API_KEY)
  src/cli.py       Typer CLI            alembic/versions/ 0001..0015
ui/    React 19 + Vite 7 + AntD 6 + RTK Query, FSD; generated client in src/shared/api/generated/
deploy/  compose.yml (migrate one-shot, api, one worker, ui), edge/ulbi.caddy, scripts/ (deploy, backup, edge install, dns), cron/
docs/    ARCHITECTURE.md, adr/, pattern-library/      _docs/  MIGRATIONS.md, MCP-SETUP.md (Russian)
         (docs/ARCHITECTURE.md, adr/, pattern-library/ and _docs/MCP-SETUP.md are also the repo pages of the in-app Docs section)
```

- **Roles:** exactly `lead` and `member` (`users.role`). Leads manage accounts (create, reset password, deactivate/reactivate, change role). Members do everything else. The last active lead can never be demoted or deactivated (`last_lead`).
- **Accounts** (ADR 0021): two ways in.
  - **Self-registration** at the fixed public page `/group12` (`POST /auth/register`, `registration_service`). The gate is GitHub org membership: with no DB session open the server resolves the typed login (`GET /users/{login}`, canonical login and numeric id) and calls `GET /orgs/{GITHUB_ORG}/members/{login}` with the server's `GITHUB_TOKEN` (`GitHubClient.is_member_strict`); only 204 is a member. 403 `not_org_member`; no token or org, a 302 or any other GitHub failure is 503 `registration_unavailable` (fail closed). One account per GitHub account: an id or login already bound to any account is 409 `github_account_taken`. The new user is an active `member` at once (no approval, no forced change, `self_registered_at` set), is signed in, gets a confirmation mail, and every active lead gets a `member_joined` bell notice. The gate proves membership, not ownership of the GitHub account (accepted risk, ADR 0021). `GET /auth/options` says `registration: true` only with `GITHUB_TOKEN` and `GITHUB_ORG` set.
  - **Lead-created accounts** are unchanged: a lead creates the account on the Users page or with `python -m src.cli create-user --role`. The server generates a one-time temporary password (shown once, only the Argon2id hash is stored) and sets `must_change_password`. Until the user sets their own password, every route, API-token request and MCP tool refuses them.
  - **The lead's one-time sign-in link:** Users page row action **Copy sign-in link** (`POST /users/{id}/login-link`, lead only) or `python -m src.cli login-link --username <u>`: a 24-hour single-use `lead_login` link, shown once, never over MCP. Refused for the system user (409 `system_user`) and inactive users (409 `account_deactivated`).
  - **Contacts:** `email` (unique case-insensitively, stored unverified when a lead sets it, no mail sent) and `telegram_handle` (`[A-Za-z0-9_]{5,32}`, stored without `@`), set by a lead (`POST`/`PATCH /users`, the Users page **Email and Telegram** modal) or by the user in Settings → Profile. `email` and `email_verified` are shown only to the owner and to leads; the Telegram handle is visible to the team; MCP exposes neither. Changing your own email needs the current password or a fresh link session (enforced in `user_service.update_profile` through the `EmailChangeProof` that `check_email_change_proof` returns), sends a confirmation link (`/verify-email#<token>`, 48 h; at most 3 an hour (`VERIFY_RESEND_PER_USER_HOUR`) and 6 a day (`VERIFY_EMAIL_DAILY_CAP`) together with resends, above that 429 `rate_limited` and nothing saved) and cancels your unused `login` and `verify_email` links. An email equal to another account's username is 409 `email_taken`.
  - **Mail** goes through Resend from `noreply@ulbi.soadap.com` (`EMAIL_FROM`), only through the worker outbox (`email_service.queue` inside the request transaction; the worker sends). Without `RESEND_API_KEY` production runs with email off: `GET /auth/options` says `email_login: false`, and queued mail waits.
  - The built-in `github` account (`users.is_system`, ADR 0018) exists only to credit GitHub moves: it never signs in, holds a token or appears in any roster or picker, and admin actions on it are 409 `system_user`.
- **Usernames** are kept as typed but unique case-insensitively; new ones match `[A-Za-z0-9._-]{2,32}` (no `@`). Login is `{username, password}`, where `username` takes a username or an email (a value with `@` is looked up by email first); an unknown one gets the same dummy-Argon2 check and `invalid_credentials`.
- **Email-link sign-in** (`signin_service`, `auth_link_service`): `POST /auth/email-link {email}` always answers the same 202, never faster than `EMAIL_LINK_MIN_RESPONSE_SECONDS` (0.3 s, so the timing reveals no account), and, for an active non-system account under the caps, queues one mail with `/signin/link#<token>` and a 6-digit code (15 minutes, single use, older login links superseded). The page's **Sign in** button spends the token (`/auth/email-link/consume`), or the code does (`/auth/email-link/code`; the code is dead after 5 wrong tries, the token never dies of wrong codes, and once a user's links took `LINK_CODE_MAX_WRONG_PER_DAY` (15) wrong codes in 24 h no code is checked); every refusal is 400 `invalid_link`. Links are stored as hashes only (`auth_links`). A link sign-in's access JWT carries `amr: "link"` and `auth_time`; for 15 minutes `POST /auth/change-password` needs no current password (forgot password = sign in by link, then set one). Refreshed tokens never carry `amr`. A password change and a lead reset cancel unused `login`/`lead_login` links; a deactivation cancels every unused link, so a reactivation never revives one.
- **Sessions:** access JWT (12 h) + refresh JWT (7 d by default, 14 d in production; httpOnly cookie, single-use with a denylist, ADR 0012), both carrying `tv` = `users.token_version`. Password change, lead reset and deactivation bump it, so old sessions die immediately (ADR 0004).
- **API tokens** (`skut_…`, Settings → API tokens): sha256-hashed, used for MCP and scripts. A lead reset revokes them; deactivation blocks them; a self password change keeps them.
- **MCP** (`api/src/mcp_server/`, mounted at `/mcp`): 29 tools with a cap of 30 (ADR 0019 raised D-24's 25; `test_mcp.py` locks the names and the cap), including the report tools `draft_weekly_report`, `submit_weekly_report`, `team_report`, the team tools `team_status`, `spec_progress` (with `my_work` extended) and the GitHub tools `ticket_dev_status` (read-only) and `link_pr` (`api/src/mcp_server/tools/github.py`) and the docs tools `list_docs`, `get_doc`, `get_conventions` (read-only) and `save_doc` (lead-only, `confirm`, `revision` to edit; `api/src/mcp_server/tools/docs.py`), every write attributed to the token owner. `search` takes `scope` (`tickets` | `docs` | `all`), and `get_ticket` carries `doc_links`. No delete tools, no user-creation or password-reset tools. `set_user_role`, `set_user_active`, `plan_cycle`, `close_cycle`, `save_doc` and `team_report` (read-only) are lead-only; `plan_cycle` (`apply`), `close_cycle` (`confirm`), `submit_weekly_report` (`confirm`), `link_pr` (`confirm`; it never fetches the URL it is given) and `save_doc` (`confirm`) are the preview/confirm tools. Conventions: flat verb-named tools (no `action=`), `ticket` arguments that take `UL-42` or 42 (typed `TicketRefInput`: the raw value reaches `parse_ticket_ref`, so `true` or `3.0` is `invalid_ticket_key`, never ticket 1 or 3), key-first results, `_actor(db)` first in every tool, user text wrapped by `untrusted()` in `<untrusted-data>` markers, preview by default with `apply`/`confirm` for bulk or irreversible tools. Team setup guide: `_docs/MCP-SETUP.md` (Russian); `test_mcp_setup_doc.py` fails if a tool is missing from it or a write tool is auto-approved there.
- **Tickets:** keys `UL-42` derived from `tickets.id` (never stored; `api/src/core/ticket_keys.py`, `parse_ticket_ref` is the only parser). Ids are never reused, even after a delete: `ticket_service.create_ticket` assigns them from the one-row `ticket_key_watermark` table (0010). REST paths and MCP tools accept `UL-42`, `ul-42`, `42` and `#42`; ids inside request bodies stay ints. `branch_name` (`feat/UL-42-<slug>`, `fix/` for a BUG) is computed server-side; enums in `api/src/core/enums.py` (area `FRONTEND | BACKEND | FULLSTACK | INFRA | DESIGN | QA | DOCS | TRACKER`, status `IDEA / BACKLOG / TODO / IN_PROGRESS / IN_REVIEW / BLOCKED / DONE / WONTFIX`), mirrored by hand in `ui/src/entities/Ticket/model/types.ts`. Multi-assignee, watchers, in-app notifications only, FTS5 search, attachments up to 25 MB with clipboard-paste screenshots.
- **Cycles:** every ISO week in `TEAM_TZ` (default Europe/Moscow) is a cycle keyed like `2026-W46` (`api/src/core/cycle_calendar.py`; 2026-W53 is followed by 2027-W01), planned Monday–Friday, windowed Monday 00:00 → Monday 00:00. Nobody creates or closes them: `cycle_service.ensure_current` runs on every cycle-aware request, closes due cycles oldest first and carries unfinished tickets into the successor (never into empty past weeks) as `SYSTEM`, with `CYCLE_CHANGE` events and no notifications (ADR 0014). The worker also runs it every tick, so the week closes on time with no traffic; requests keep calling it. A lead plans the current or next week with a preview (`POST /cycles/{cycle}/plan {add, remove, apply}` / `plan_cycle`; writes only with `apply=true`) and may close the active week early (`POST /cycles/{cycle}/close` / `close_cycle`, preview unless `confirm=true`). Any member takes an unassigned ticket (`POST /tickets/{ticket_ref}/take` / `take_ticket`; list: `GET /cycles/{cycle}/unassigned`). A status change into IN_PROGRESS adds the ticket to the active week (`cycle_service.auto_add`, reason `auto_add`). Ticket responses carry `cycle_key`, `added_mid_cycle` and `carry_count` (MCP rows: `cycle`, `added_mid_cycle`, `carry_count`), and ticket reads run `ensure_current`. Tables `cycles` (one active, partial unique index), `cycle_tickets` (membership history) and `tickets.cycle_id` (current pointer). Codes: 422 `invalid_cycle_key` and `invalid_plan`; 409 `cycle_not_active`, `cycle_read_only`, `already_taken` and `ticket_closed`.
- **Friday report:** `GET /reports/me?cycle=current|previous|<key>`, `PUT /reports/{report_id}` (autosave with `revision`), `POST /reports/{report_id}/regenerate` (`{revision}`, like every write), `POST /reports/{report_id}/submit` (`confirm`), and MCP `draft_weekly_report` / `submit_weekly_report`, all over `report_service`. The draft is deterministic, from the STATUS_CHANGE events in the cycle window on tickets assigned to the member (no LLM); «Сложности» starts empty. Submissions (`weekly_report_submissions`) are append-only, enforced by DB triggers that `tests/conftest.py` mirrors. The current and the previous week are editable, older weeks read-only, a week after the active one is 422 `invalid_cycle_key`; another user's report is 404. Codes: 409 `stale_draft`; 422 `unknown_ticket_keys` (body field `keys`), `problems_required`, `report_too_long`. **Team report (lead only, `require_lead` first in the service):** `GET /reports/team?cycle=` and MCP `team_report` return `{submitted}/{expected}` (active members only; leads are in the text, never in the count), the missing members with `has_draft`, and `team_text` built from each latest submission's stored `rendered_text`, members then leads; `POST /reports/team/drafts {cycle}` (`create_missing_drafts`) drafts for members who have none, never overwriting. The tracker never posts the report; the lead copies it (UI `/report/team`). **Friday job:** at Fri 15:00 `TEAM_TZ` the worker's `friday_drafts` runs `create_missing_drafts` as `SYSTEM` and puts one event-less `report_reminder` bell notice (link `/report`) in front of every member who has not submitted. Done lines name merged PRs (`(PR #12)`); the member's PRs waiting for review or failing CI come back as `github_hints`, never written into «Сложности».
- **Team views:** `team_query_service` is the one read model (computed on read) behind `GET /team/status`, `GET /me/work`, `GET /specs/progress` and MCP `team_status`, `my_work`, `spec_progress`, so REST and MCP return the same data. People in name order with current / in-review / blocked tickets, last active by `TEAM_TZ` day, Free + a suggested unassigned cycle ticket; stuck tickets (no status change for `STUCK_AFTER_DAYS`, default 3, team days; flagged on tickets only); cycle progress (done / total without WONTFIX) and `spec:*` progress. Spec progress is per caller since Phase 5: it is filtered through `docs_service.visible_clause`, each row carries `docs` (`path, title, kind, status`; plain pages first, then ADRs by path; archived pages left out), labels only doc pages carry show as 0/0 rows (sorted last), and MCP `spec_progress` wraps the doc titles. No per-person counts, scores or rankings anywhere. My work is the caller's own: this week's tickets, unread mentions of the last 14 days, the report status (never creates a draft). Phase 4 filled `open_prs`, `prs_waiting_review` and `reviews` from the stored `ticket_git_links` (no GitHub call on read).
- **Worker** (`api/src/worker/`, `python -m src.worker`, exactly one replica, ADR 0016): every `WORKER_TICK_SECONDS` (5 s) it drains the `github_deliveries` inbox (one delivery per transaction, a poison row `failed` after 5 attempts), drains the mail outbox (`worker/outbox.py`: up to 5 sends a tick, `login_link` rows before any other kind, then oldest due first, each claimed with a lease and committed, sent to Resend with no session open, then recorded; backoff, at most 5 attempts, expired links never sent, `EMAIL_SEND_DAILY_BUDGET` 95 per rolling 24 h, of which the last `EMAIL_LOGIN_LINK_RESERVE` 20 go to sign-in links only, bodies nulled after the send or the final failure; expired pending mail is failed under every backend; a Resend 401/403 or `invalid_from_address` is a `hold` that keeps the body and the attempt and retries in 5 minutes; only `sent` and `permanent` go on to the next row, every provider-wide answer ends the tick; each send is cut off after 10 s and the step claims nothing after `OUTBOX_STEP_DEADLINE_SECONDS` 20 s), runs `ensure_current`, runs the due jobs of the code registry (`friday_drafts`, `prune`, `github_reconcile` nightly after 03:00 MSK, `github_delivery_sweep` every 30 min, the last two only with `GITHUB_TOKEN`; `docs_sync` once per docs bundle key, which also rebuilds the team pages' sections), each claimed once per period in `scheduled_runs` (`UNIQUE(job, period_key)`, at most 3 attempts), then writes the heartbeat `WORKER_HEARTBEAT_PATH` (healthy under 60 s). SIGTERM finishes the current unit and exits 0.
- **GitHub** (ADR 0017): `POST /api/v1/github/webhook` verifies the HMAC over the raw body and stores each `X-GitHub-Delivery` once (202 `queued` / `ignored` / `duplicate`); it never touches a ticket. The worker parses it (`github_parser`), upserts a snapshot into `ticket_git_links` and recomputes: `UL-n` in the branch name or PR title drives, `closes UL-n` in a body or commit drives, other mentions only link. Draft or a pushed branch → IN_PROGRESS, ready → IN_REVIEW, merged into the default branch with no other open driving PR → DONE. BLOCKED, WONTFIX, IDEA and DONE are never touched; the only backward move is IN_REVIEW → IN_PROGRESS when a PR closes unmerged. Reverts, forks and Bot PRs only link. Moves are credited to the teammate bound by `users.github_user_id` (or the `github_login` the lead set), else to `github`, with the account queued in `github_unmapped_accounts`. Read side: `GET /tickets/{ref}/development`, a `pr` summary on every ticket row, PR rows on the team views. Lead-only: `POST /github/resync {ticket?}`, `GET /github/status`, `GET /system/jobs`, `GET /github/deliveries`, `GET /github/unmapped` + `…/{id}/map` / `…/dismiss`, the handle and optional org invite on `POST /users` / `PATCH /users/{id}` (`github_login`, `send_invite`), and the `/github` page. `GET /github/status` also carries `email {backend, pending, sent_24h, failed_24h}` (counts only), shown as the Email line on the `/github` Status card (off, console only, failures in the last 24 h, or on). `GITHUB_TOKEN` is optional; without it resync recomputes from the stored snapshots, and registration is 503. The registration gate uses `GitHubClient.is_member_strict` (True only on 204, False only on 404, a 302 raises), while the org invite keeps `is_member` (302 = not a member); `src.api.v1.auth.github_client()` is the seam tests replace with a fake on `httpx.MockTransport`. Codes: 401 `invalid_signature`, 503 `webhook_disabled`, 400 `invalid_delivery`, 413 `payload_too_large`, 415 `unsupported_media_type`, 409 `system_user`, 422 `invalid_pr_url`, 404 `pr_not_found` (`link_pr` with a token: no such PR, or a repo the token cannot see), 502 `github_unavailable` / `github_token_rejected` / `github_rate_limited`.
- **Docs** (`docs_service`, `core/doc_outline.py`, REST `/api/v1/docs`, `/docs` in the UI): two sources in one store. **Repo pages** (`conventions/`, `tracker/`, `guides/`: `docs/pattern-library/`, `docs/ARCHITECTURE.md`, `docs/adr/`, `_docs/MCP-SETUP.md`) are read-only in the app; the api image carries them in `/app/repo-docs` (`DOCS_SOURCE_DIR`), and the worker's `docs_sync` job syncs them once per bundle key (a hash of the files plus `OUTLINE_VERSION`; it fails closed on a broken bundle), as does `python -m src.cli docs-sync`. So editing any of those files changes the in-app docs after the next deploy, and `test_doc_outline.py` checks that every link in them resolves and that every bundled file has a `docAnchor.cases.json` case. **Team pages** (any other root, e.g. `product/`, `project/`) are lead-edited, with versions (`revision` for concurrency), History, Restore, archive/unarchive (never deleted) and visibility `team|lead`. Comments on any visible page, with no notifications (D-06). Search over two indexes since 0014: a term matches as a prefix in `doc_sections_fts` (`unicode61 remove_diacritics 2`, unstemmed) or as a whole word in `doc_sections_stem_fts` (porter); no ё/е folding. Ticket `doc_links` (resolved on read, on `GET`/`PATCH /tickets/{ref}` and MCP `get_ticket`) and "Linked from" (computed on read). UI: the editor reuses `MarkdownEditor` with `attachments={false}` (no upload on paste or drop). Codes: 409 `doc_read_only`, `stale_doc` (body adds `revision`), `doc_path_taken`; 422 `invalid_doc_path`, `invalid_doc_status`, `invalid_spec_labels`, `doc_too_long`, `invalid_doc_title`, `invalid_doc_visibility`, `invalid_change_note`, `invalid_comment`, `revision_required` (MCP `save_doc` confirm without the preview's `revision`).
- **Errors:** services raise `AppError` (`api/src/core/errors.py`); REST returns `{detail, code}` plus the error's additive `extra` fields (ADR 0015), MCP returns `ToolError("… (code: …)")`. Codes are a contract. A malformed ticket key is 422 `invalid_ticket_key` (`UnprocessableError`); a valid key for a missing ticket is 404 `not_found`.

## Public routes

Everything requires auth except: `GET /api/v1/health`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `POST /api/v1/csp-report`, `POST /api/v1/github/webhook` (no user auth; trusted only through the `X-Hub-Signature-256` HMAC with `GITHUB_WEBHOOK_SECRET`, fail-closed 503 without it; hidden from OpenAPI), and the sign-in and registration routes of Phase 5.1:
- `GET /api/v1/auth/options` (`{email_login, password_login, registration}`, advisory flags);
- `POST /api/v1/auth/email-link` (always 202; `EMAIL_LINK_RATE_LIMIT` 5/15 min per IP, then `EMAIL_LINK_GLOBAL_RATE_LIMIT`, plus the per-address and global mail caps counted in the DB, above which it silently sends nothing);
- `POST /api/v1/auth/email-link/consume` and `POST /api/v1/auth/email-link/code` (`LINK_SPEND_RATE_LIMIT` 10/15 min per IP, then `LINK_SPEND_GLOBAL_RATE_LIMIT` 120/hour, each one slowapi shared bucket across both routes; 5 code attempts per link, `LINK_CODE_MAX_WRONG_PER_DAY` 15 wrong codes per user per 24 h);
- `POST /api/v1/auth/register` (201; `REGISTER_RATE_LIMIT` 5/hour per IP, then `REGISTER_GLOBAL_RATE_LIMIT` 30/hour and 100/day, then, once the body is valid, `REGISTER_PER_LOGIN_RATE_LIMIT` 5/hour per GitHub login, in memory, reset by an api restart);
- `POST /api/v1/auth/verify-email` (`VERIFY_EMAIL_RATE_LIMIT` 10/15 min per IP; it never signs in).

Every over-limit answer is 429 `rate_limited`. `POST /api/v1/auth/verify-email/resend` is not public: it needs a signed-in user (and the forced-change gate), with the same per-IP limit and at most 3 confirmation mails per user per hour (`VERIFY_RESEND_PER_USER_HOUR`) and 6 per 24 h (`VERIFY_EMAIL_DAILY_CAP`), shared with self email changes and counted from `auth_links`. The public UI routes, outside `AuthGuard`, are `/login`, `/signin/link`, `/verify-email` and `/group12`. A user with a pending forced change can additionally use only `GET /api/v1/auth/me` and `POST /api/v1/auth/change-password`.

## Hard invariants

- **FSD import direction in `ui/src`:** `app → pages → widgets → features → entities → shared`. Never reverse. Import other slices only through their `index.ts`.
- **Cycle membership changes only through `cycle_service`**, which moves `tickets.cycle_id` via `ticket_service.update_ticket(..., cycle_reason=...)` and alone writes `cycle_tickets`; `cycle_id` is never an editable ticket field. Every handler or tool that calls `ensure_current` commits, GETs included, or the lazy close is rolled back.
- **Every ticket change goes through `ticket_service` / `log_event`** (`api/src/services/event_logger.py`), from REST, MCP, the CLI, the worker and webhooks. Never write `ActivityEvent` or `Notification` rows by hand.
- **`notification_service.notify_user` is the only other `Notification` writer**, and only for the two event-less reasons `report_reminder` and `member_joined` (`notify_leads_member_joined`, one notice per active lead with `subject_user_id`). The DB CHECK `ck_notifications_event_or_reminder` and the `test_layering.py` CHECK mirror (against `EVENTLESS_REASONS` and the migration that set the CHECK) enforce it.
- **GitHub moves tickets only through `github_service.recompute` → `ticket_service.update_ticket`** (`event_extra` `source: "github"`), from the pure `desired_status`. Only `github_service` writes `ticket_git_links`; the webhook route only verifies and stores, the worker applies.
- **Exactly one worker; no scheduler, poller or background task in the FastAPI lifespan.** New background work is a `JOBS` entry claimed in `scheduled_runs`.
- **No network call inside a transaction.** GitHub calls (resync, the sweep, the org invite, `link_pr`) run with no session open; network jobs commit their `running` claim first.
- **The system user is excluded by `is_system`, never by username.** Every new roster, picker, count or auth path filters `User.is_system`; get the account only via `user_service.github_system_user(db)`. Never use `actor_id=None` for GitHub work.
- **Adapters commit, services only flush.** REST handlers, MCP tools and CLI commands own `commit()`.
- **Authorization lives in services:** `require_lead(actor)` from `api/src/services/authz.py`, checked before existence. MCP bypasses FastAPI dependencies, so a router-only check is a hole. The CLI passes `SYSTEM`.
- **New routes use `get_current_user`** (forced-change gate). `get_current_user_allow_pending` is only for `/auth/me` and `/auth/change-password`.
- **No temporary passwords or sign-in links over MCP.** Creating users, resetting passwords and the lead's one-time sign-in link stay UI/REST/CLI-only.
- **Sign-in secrets are stored hashed and never logged.** Link tokens as sha256, codes as an HMAC bound to the link id; logs carry ids only, never a token, code, address or the Resend key (the dev-only `console` mail backend, refused in production, prints the message). Mail is sent only by the worker outbox; a request never calls Resend.
- **Attachments** are stored by UUID, never by original name; served by sniffed type, inline only for PNG/JPEG/GIF/WebP, with `nosniff` and a sandbox CSP.
- **SQLite transactions are BEGIN IMMEDIATE and short.** End the transaction before streaming a response.
- **Migrations are deploy-safe and data-preserving** (`_docs/MIGRATIONS.md`). **Never use Alembic batch mode (`batch_alter_table`) on `tickets` or `comments`**: it drops the FTS5 triggers. Plain `op.add_column` is fine (a FK column needs a raw `ALTER TABLE … ADD COLUMN … REFERENCES`, see 0009). Migrations `0001..0015` exist (0013 `docs`, 0014 `docs_search_dual_index`: `doc_sections_fts` unstemmed plus `doc_sections_stem_fts` with porter, 0015 `signin`); 0012 rebuilt `notifications` in batch mode and 0015 rebuilt it again (allowed there only: no FTS, no triggers, nothing references it). Migrations run in the one-shot `migrate` service, never in the api. Next revision is `0016_<slug>.py`.
- **Docs:** repo pages (`conventions/`, `tracker/`, `guides/`) come only from `docs_service.sync_repo_docs`; writes to them are 409 `doc_read_only`. `doc_page_versions` is append-only (DB triggers, mirrored in `tests/conftest.py`). `doc_sections` / `doc_sections_fts` / `doc_sections_stem_fts` are derived, rebuilt only by `_rebuild_sections`; anchors come only from `core/doc_outline.py` (slugs cut to `SLUG_MAX` = 100 code points before the duplicate suffix, mirrored in `ui/src/shared/lib/docAnchor.ts`; bump `OUTLINE_VERSION` when they change; MCP wraps every anchor in `untrusted()`). **Every docs read goes through `docs_service.visible_clause(actor)`**, the single lead-only filter: a lead page answers 404 `not_found` to members, never 403 (D-19). Version reads also add `version_visible_clause(actor)` and comment reads `comment_visible_clause(actor)` (`doc_comments.lead_only`, set at creation), so versions and comments written while a page was lead-only stay hidden from members after it becomes `team`. A new docs read path gets a case in `api/src/tests/test_docs_visibility.py`. Doc comments never call `log_event` or write a `Notification`. There is no docs archive or delete tool over MCP.
- **Contract:** after changing any route or schema, export the OpenAPI schema and run codegen, and commit both; the CI `contract` job fails on drift. Never hand-edit `ui/src/shared/api/generated/`.
- **No secrets in the repo or in docs.** Name env var keys only; never copy `.env` values or tokens.
- **iCloud Drive:** `api/.venv` → `.venv.nosync` and `ui/node_modules` → `node_modules.nosync` are symlinks so iCloud does not sync them. Never delete or replace the symlinks, never commit them (both are gitignored).

## Quick commands

```bash
# Backend (from api/)
cd api
.venv/bin/python -m pytest -q                       # full suite
uvx ruff@0.17.2 check . && uvx ruff@0.17.2 format --check .   # the version CI locks
.venv/bin/alembic upgrade head                      # also: alembic current | check | heads | downgrade -1
.venv/bin/uvicorn src.main:app --reload --port 8100
.venv/bin/python -m src.worker                      # the background worker (inbox, jobs, heartbeat)
.venv/bin/python -m pytest -m load -q src/tests/load   # 20 s load test, excluded from the default run

# UI
npm --prefix ui test                                # vitest
npm --prefix ui run lint                            # ESLint flat config
npm --prefix ui run build                           # tsc -b + vite build
npm --prefix ui run dev                             # http://localhost:5173

# Contract (after any route/schema change), then commit both files
cd api && .venv/bin/python -m src.export_openapi openapi.json && cd ..
npm --prefix ui run codegen

# CLI (locally from api/, or on the box via `docker compose ... exec api`, see deploy/README.md)
python -m src.cli create-user --username <u> --name "<Name>" --role member   # prints a one-time temp password
python -m src.cli reset-password --username <u>                               # new temp password, sessions + API tokens revoked
python -m src.cli login-link --username <u>                                   # prints a one-time 24 h sign-in link once (the lead's fallback)
python -m src.cli set-role --username <u> --role lead|member                  # recovery; never removes the last lead
python -m src.cli create-api-token --username <u> --name <label>              # prints a skut_ token once (ops smoke tests); revoke-api-token --id <n>
python -m src.cli github-reconcile [--ticket UL-n]                           # resync GitHub (recompute only without GITHUB_TOKEN)
python -m src.cli docs-sync                                                   # sync the bundled repo docs now (also after a rollback), rebuild team sections
python -m src.cli seed                                                        # dev only, refused when ENVIRONMENT=production
```

Local setup (venv, `.env` from `.env.example`, Docker dev compose): `README.md`.

## CI

`.github/workflows/ci.yml` runs on every push to main and every PR, three independent jobs:
- **api:** `uv sync --locked`, ruff check + format, migrations (`upgrade head` on an empty DB, `alembic check`, exactly one head), pytest (the default run deselects the load test), then a **Load test** step (`uv run pytest -m load -q src/tests/load`: writers, a signed webhook burst, the real worker process and readers on a file DB for 20 s).
- **ui:** `npm ci`, ESLint, vitest, `tsc -b` + `vite build`.
- **contract:** export `api/openapi.json`, regenerate the client, `git diff --exit-code`.

Dependencies: Python from `api/uv.lock` (the Docker image installs the same hash-pinned set), npm from `ui/package-lock.json`. Supply-chain rule: no tool release younger than ~14 days, exact pins.

## Deploy

`deploy/scripts/deploy.sh --dry-run` shows the plan; `deploy/scripts/deploy.sh` ships a release over ssh to the shared droplet (compose project `ulbi-tracker`, `deploy/compose.yml`). Path: Cloudflare → Caddy edge site (`deploy/edge/ulbi.caddy`, alias `ulbi-web`) → nginx in the UI image (`ui/nginx.conf`: SPA, CSP, security headers, `/api` + `/mcp` proxy) → api container. Compose order: the one-shot `migrate` service runs `alembic upgrade head`, then `api` (uvicorn `--workers 1`, no Alembic) and exactly one `worker` start once it exited 0 (ADR 0016). `remote-install.sh` refuses an empty or short (< 32) `GITHUB_WEBHOOK_SECRET` before anything changes, snapshots the DB, then runs `migrate` as its own step (`compose run --rm --no-deps migrate`) while the previous release keeps serving: a failed migration stops the deploy with nothing replaced. Only then does it switch `current` and `release.env` to the new release and run `up -d` (Compose v5.6.1 stops the old containers before starting the new ones, so the swap is a few seconds without the api; migrate re-runs there as a no-op). So every migration must work with the previous release's code (`_docs/MIGRATIONS.md`). It then waits for the api and the worker to be healthy and checks that an unsigned webhook POST answers 401. GitHub keys in the box env file (names only): `GITHUB_WEBHOOK_SECRET` (generated on the box, never printed), `GITHUB_ORG`, optional `GITHUB_TOKEN` (a fine-grained token, never the lead's personal `gh` token), `GITHUB_HOOK_ID`, `GITHUB_HOOK_SCOPE`; hook setup in `deploy/README.md` "GitHub". Email keys (names only): `RESEND_API_KEY` (piped into the env file, never echoed; without it mail is off and `remote-install.sh` only warns), optional `EMAIL_FROM` and `EMAIL_BACKEND` (`resend`/`disabled`; production refuses `console`); Resend domain and DNS in `deploy/README.md` "Email" (`dns.sh` record mode takes only plain DNS names and refuses to overwrite a TXT record of another kind unless `--replace`). `ENVIRONMENT: production` in compose makes the api refuse a weak `JWT_SECRET` (and a `GITHUB_WEBHOOK_SECRET` under 32 characters) and refuse `seed`. The api image is built from the repo root (`context: ..`) behind the allow-list `.dockerignore` (api sources plus the docs bundle only; never an env file, `_secrets`, `.git` or `.planning`); every deploy runs `docs-sync` after `migrate` and the `current` switch, before `up` (so a redeploy after a rollback brings its docs back; a broken bundle stops the deploy before `up`, old containers still serving, `current` already on the new release), and after a rollback run `docs-sync` by hand (`deploy/README.md`). Data lives in `/var/lib/ulbi-tracker/data` with nightly backups. Follow the box contract: one edge site file, never touch the edge or other projects. Deploy only when asked.

## Calling the live API

```bash
BASE=https://ulbi.soadap.com/api/v1
TOKEN=...   # your personal skut_ token from Settings → API tokens; never commit or paste it

curl -s -H "Authorization: Bearer $TOKEN" "$BASE/auth/me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/tickets?view=active&assignee=me"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/dashboard"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/team/status"
curl -s -H "Authorization: Bearer $TOKEN" "$BASE/me/work"
curl -s -X POST "$BASE/tickets" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"...", "area":"FRONTEND", "type":"TASK", "assignees":[2]}'
```

`/tickets` filters: `area`, `status` (CSV), `assignee_id`, `assignee=me`, `reporter=me`, `watcher=me`, `label`, `type`, `priority`, `q`, `view=active|backlog|archive`, `cycle=current|next|none|<key>` (`none` = no cycle or a closed one), `order=-updated_at`, `limit`, `offset`. MCP endpoint: `https://ulbi.soadap.com/mcp/` (trailing slash).

## Key file paths

| What | Path |
|---|---|
| App, error handler, MCP mount | `api/src/main.py` |
| Auth dependencies, `check_session`, token touch | `api/src/core/deps.py` |
| JWT (`tv`), Argon2id, temp passwords | `api/src/core/security.py` |
| Error codes | `api/src/core/errors.py` |
| Settings + production guard | `api/src/core/config.py` |
| Engine, BEGIN IMMEDIATE | `api/src/core/db.py` |
| Accounts, roles, last-lead guard | `api/src/services/user_service.py`, `api/src/services/authz.py` |
| `log_event` + notification fan-out (read before any ticket work) | `api/src/services/event_logger.py` |
| Ticket / comment / search services | `api/src/services/ticket_service.py`, `comment_service.py`, `search_service.py` |
| Attachment serving policy | `api/src/services/attachment_service.py` |
| MCP tools and auth | `api/src/mcp_server/tools/`, `api/src/mcp_server/auth.py` |
| CLI | `api/src/cli.py` |
| Migrations (latest `0015_signin.py`) | `api/alembic/versions/` |
| Cycles: lazy lifecycle, close, carry-over, history, plan, take, auto-add, `?cycle=` filter | `api/src/services/cycle_service.py`, `api/src/api/v1/cycles.py`, `api/src/mcp_server/tools/cycles.py` |
| Cycle membership invariant test | `api/src/tests/test_cycle_invariants.py` |
| Friday report: draft, save, regenerate, submit, validation, status | `api/src/services/report_service.py`, `api/src/api/v1/reports.py`, `api/src/mcp_server/tools/reports.py` |
| Report channel format, `UL-n` key regex, Russian date range (pure) | `api/src/core/report_format.py` |
| Team read model: team status, stuck, cycle and spec progress, my work | `api/src/services/team_query_service.py`, `api/src/api/v1/team.py`, `api/src/mcp_server/tools/team.py` |
| ISO-week math in `TEAM_TZ` (pure) | `api/src/core/cycle_calendar.py` |
| Ticket keys `UL-42`, `branch_name` (pure) | `api/src/core/ticket_keys.py` |
| Route-by-route forced-change and role matrices | `api/src/tests/test_forced_change.py`, `api/src/tests/test_authz_matrix.py` |
| RTK Query base (refresh, 403 handling) | `ui/src/shared/api/rtkApi.ts` |
| Error copy map | `ui/src/shared/api/getErrorCode.ts` |
| Generated client / codegen config | `ui/src/shared/api/generated/trackerApi.ts`, `ui/openapi-config.mjs` |
| Auth guard, lead-only routes | `ui/src/app/providers/router/AuthGuard.tsx`, `RequireLead.tsx` |
| Role selector | `ui/src/entities/User/model/selectors.ts` (`selectIsLead`) |
| Users admin page (Email and Telegram columns, the registration link footnote and the onboarding Alert, both with Copy registration link, "Registered themselves on …", the `?user=<id>` highlight the `member_joined` bell opens) | `ui/src/pages/UsersPage/` |
| My work (Home `/`; `/dashboard` redirects here) and its cards | `ui/src/pages/MyWorkPage/`, `ui/src/widgets/MyWork/` |
| Team page (`/team`) | `ui/src/pages/TeamPage/`, `ui/src/widgets/TeamView/`, `ui/src/entities/Team/` |
| My report (`/report`) and the report editor (autosave, regenerate, submit) | `ui/src/pages/ReportPage/`, `ui/src/features/EditReport/`, `ui/src/entities/Report/` |
| Team report (`/report/team`, lead only) | `ui/src/pages/TeamReportPage/` |
| App shell (phone Drawer below `md`), sidebar, header | `ui/src/widgets/AppShell/`, `ui/src/widgets/Sidebar/`, `ui/src/widgets/Header/` |
| CSP and security headers | `ui/nginx.conf` |
| GitHub webhook receiver (public, HMAC, inbox) | `api/src/api/v1/github_webhook.py` |
| GitHub REST: development, resync, status, jobs, deliveries, unmapped | `api/src/api/v1/github.py` |
| GitHub automation: inbox, apply, `desired_status`, `recompute`, identity, read side | `api/src/services/github_service.py` |
| GitHub payload parsing (pure) | `api/src/services/github_parser.py` |
| `UL-n` matching in refs, titles, bodies, commits; PR URLs; handle rule (pure) | `api/src/core/github_keys.py` |
| Worker: loop, inbox drain, scheduler + `JOBS`, jobs, network runners, heartbeat | `api/src/worker/` |
| GitHub REST client | `api/src/integrations/github_client.py` |
| Sign-in routes: login, options, email link, code, register, verify email | `api/src/api/v1/auth.py` |
| Email-link sign-in, code, confirmation, the lead's sign-in link | `api/src/services/signin_service.py`, `api/src/services/auth_link_service.py` |
| Self-registration at `/group12` (GitHub org gate) | `api/src/services/registration_service.py` |
| Mail: queue and builders, Resend client, worker outbox step | `api/src/services/email_service.py`, `api/src/integrations/resend_client.py`, `api/src/worker/outbox.py` |
| Event-less bell notices (`notify_user`, `notify_leads_member_joined`) | `api/src/services/notification_service.py` |
| MCP GitHub tools (`ticket_dev_status`, `link_pr`) | `api/src/mcp_server/tools/github.py` |
| Load test | `api/src/tests/load/` |
| GitHub page (`/github`, lead only) | `ui/src/pages/GitHubPage/`, `ui/src/widgets/GitHubStatus/` |
| Development card, PR badge, PR rows, Resync | `ui/src/widgets/DevelopmentPanel/`, `ui/src/entities/GitHub/`, `ui/src/features/ResyncGitHub/` |
| Unmapped GitHub accounts and handles (Users page) | `ui/src/widgets/UnmappedAccountsPanel/`, `ui/src/features/MapGitHubAccount/`, `ui/src/features/UserAdminActions/` |
| Users page lead tools: Copy sign-in link (`SignInLinkReveal`), Email and Telegram (`ContactDetailsModal`) | `ui/src/features/UserAdminActions/` |
| Shared email and Telegram rules (`contactRules.ts`) | `ui/src/entities/User/lib/` |
| Login page: username or email, Sign in by email link, code step | `ui/src/pages/LoginPage/`, `ui/src/features/AuthByCredentials/`, `ui/src/features/AuthByEmailLink/` |
| Link page (`/signin/link`) and email confirmation (`/verify-email`) | `ui/src/pages/SignInLinkPage/`, `ui/src/pages/VerifyEmailPage/`, `ui/src/features/VerifyEmail/` |
| Registration (`/group12`): form, code-to-field map, GitHub error with Sign in | `ui/src/pages/RegisterPage/`, `ui/src/features/RegisterAccount/` |
| Settings email, Telegram and current-password fields | `ui/src/features/EditProfile/` |
| Link-session and confirm-email banners (rendered by AppShell) | `ui/src/widgets/AccountBanners/` |
| Fragment token reader, link-session window | `ui/src/shared/lib/hooks/useFragmentToken.ts`, `ui/src/shared/api/useLinkSession.ts` |
| Docs: sync, reads, writes, versions, archive, search, conventions, doc links, comments, `visible_clause` | `api/src/services/docs_service.py` |
| Docs outline: anchors, sections, the repo bundle, link rewriting (pure) | `api/src/core/doc_outline.py` |
| Docs REST (`/api/v1/docs`) | `api/src/api/v1/docs.py` |
| MCP docs tools (`list_docs`, `get_doc`, `get_conventions`, `save_doc`) | `api/src/mcp_server/tools/docs.py` |
| Docs schema (`doc_pages`, `doc_page_versions`, `doc_sections` + FTS, `doc_comments`) | `api/alembic/versions/0013_docs.py` (search indexes: `0014_docs_search_dual_index.py`) |
| Docs bundle allow-list (api image built from the repo root) | `.dockerignore`, `api/Dockerfile`, `deploy/compose.yml` |
| D-19 leak sweep over every REST and MCP docs read path (add new ones here) | `api/src/tests/test_docs_visibility.py` |
| Docs page (`/docs`, `/docs/<path>`, `/docs?q=`, `/docs/_new`), tree, page view | `ui/src/pages/DocsPage/`, `ui/src/widgets/DocsTree/`, `ui/src/widgets/DocView/` (incl. `CommentsSection`, `LinkedFromSection`), `ui/src/entities/Doc/` |
| Doc editor (create/edit), archive, history/restore, comments | `ui/src/features/EditDoc/` (+ `ArchiveActions`), `ui/src/features/DocHistory/`, `ui/src/features/DocComments/` |
| Ticket page Docs card | `ui/src/widgets/TicketDocLinks/` |
| Heading slugger (browser port) and its shared fixture | `ui/src/shared/lib/docAnchor.ts`, `ui/src/shared/lib/docAnchor.cases.json` |

## See also

- [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) and [docs/adr/README.md](./docs/adr/README.md): the design and its recorded deviations.
- [deploy/README.md](./deploy/README.md): deploy, rollback, logs, backups, the Russia/Cloudflare note.
- [_docs/MIGRATIONS.md](./_docs/MIGRATIONS.md): writing migrations, backups and restores.
- [_docs/MCP-SETUP.md](./_docs/MCP-SETUP.md): MCP client setup for the team (Russian).
- [CHANGELOG.md](./CHANGELOG.md), [README.md](./README.md).
- `_docs/DEPLOYMENT.md` is the historical SkuTickr recipe for a different server; it does not describe this deployment.
- `.claude/CLAUDE.md` is generated by GSD from `.planning/codebase/`; do not hand-edit it. Where it disagrees with this file or `docs/ARCHITECTURE.md`, those win.
