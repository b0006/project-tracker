---
phase: "4"
slug: "github-automation-and-background-worker"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-11-08"
---

# Phase 4 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| GitHub → `POST /api/v1/github/webhook` | Public, unauthenticated route behind Cloudflare → Caddy → nginx; only HMAC-SHA256 over the raw body with `GITHUB_WEBHOOK_SECRET` admits a delivery (fail-closed 503 without a secret, 401 on a bad signature, 5 MB cap) | Untrusted PR/branch/commit/review/CI payloads (titles, bodies, refs, logins) |
| Inbox → worker | `github_deliveries` rows drained by the single worker, one short BEGIN IMMEDIATE unit per delivery; payload parsed by narrow Pydantic models | Stored verified payloads → ticket status changes via `ticket_service`/`log_event` |
| Tracker → GitHub REST (optional `GITHUB_TOKEN`) | Outbound httpx client (reconcile, delivery sweep, org invite), never inside a DB transaction, no redirects, api.github.com only, token never logged | Server token; PR/review/CI/branch state; invitations |
| Lead-only admin surface | `/github/*` status/jobs/deliveries/unmapped/resync, handle + invite on `/users`, `require_lead` in services before existence | Worker health, job runs, delivery metadata (never payloads/secrets), GitHub identities |
| MCP / UI rendering | PR titles, branch names, logins and hint text reach AI clients (wrapped by `untrusted()`) and the browser (React text only, links through `safeGithubUrl`) | Untrusted GitHub text |
| Deploy box | `remote-install.sh` generates the webhook secret on the box (0600 env file, never printed), runs `migrate` before replacing the stack | Webhook secret, production database schema |

---

## Threat Register

58 threats (T-04-01 … T-04-57 from the 24 plan `<threat_model>` blocks, plus one phase-wide T-04-SC): 56 mitigate, 2 accept, 0 transfer. Audited at HEAD `d0f63eb` (after the R1 and R2 review fixes) by `gsd-security-auditor`; the Mitigation column cites the evidence (file:line and tests).

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-04-01 | Elevation of privilege | `github` system user via login, JWT, API token, MCP | high | mitigate | `api/src/services/auth_service.py:55` (is_system → dummy hash + invalid_credentials); `api/src/core/deps.py:64` (check_session), `:93` (_resolve_api_token); `api/src/mcp_server/auth.py:39,49` (verifier), `:72` (_actor); `api/src/services/user_service.py:73` (unusable `!` hash); `api/alembic/versions/0012_github_and_worker.py:50`; tests `api/src/tests/test_github_system_user.py:105,119,135,147` | closed |
| T-04-02 | Elevation of privilege | lead admin routes and CLI on the system user | high | mitigate | `user_service.py:139-145` (_refuse_system → 409 system_user), called after require_lead at `:286` reset_password, `:329` deactivate, `:346` reactivate, `:366` set_role, `:391` update_profile, `:461` set_github_login; `:62` RESERVED_USERNAMES has `github`; `api/src/cli.py:34-36` (_fail → Exit(1)); tests `test_github_system_user.py:164,209,263` | closed |
| T-04-03 | DoS (notification spam) | `friday_drafts` reminders | medium | mitigate | `api/src/worker/scheduler.py:221-245` (claim ON CONFLICT (job, period_key)), `:58-59` (MAX_ATTEMPTS 3, RETRY_AFTER 60 s); `api/src/worker/jobs.py:41-66` (members only, so leads are skipped; submitted users and is_system skipped) | closed |
| T-04-04 | Tampering (data loss) | notifications batch rebuild in 0012 | high | mitigate | `0012_github_and_worker.py:206` CHECK `event_id IS NOT NULL OR reason = 'report_reminder'` (mirrored `api/src/models/notification.py:18`); `api/src/services/notification_service.py:25-28` (other reasons raise); `api/src/tests/test_migrations.py:639` (0011 rows, indexes and triggers survive); `deploy/scripts/remote-install.sh:119-129` snapshot before migrate `:141` | closed |
| T-04-05 | DoS ("database is locked") | worker transactions | medium | mitigate | `api/src/core/db.py:61` (BEGIN IMMEDIATE); `api/src/worker/inbox.py:37-65` (one fresh session per delivery, failure recorded in a separate session); `scheduler.py:425-429` (network claim committed before work); `api/src/worker/loop.py:90` (heartbeat outside any session); `api/src/tests/load/test_concurrency.py:267` | closed |
| T-04-06 | DoS (double-run jobs) | second worker or crash | medium | mitigate | `deploy/compose.yml:61-77` (one worker, no deploy/replicas); `api/src/tests/test_compose_worker.py:60-71`; `scheduler.py:233,340` (idempotent claims); `api/src/tests/test_worker_loop.py:175` (concurrent ensure_current closes once) | closed |
| T-04-07 | Tampering | heartbeat file on shared `/data` | low | accept | Rationale checked: `deploy/compose.yml:25-29` binds `/data` only on the api-image services (api, worker, and also the one-shot `migrate`, same image); ui has no `/data`; worker healthcheck `compose.yml:71-77` reads the same file. A forged heartbeat only hides a dead worker from the status line. The accepted-risk log row is still to be written | closed (accepted; needs ar log row) |
| T-04-08 | Spoofing / Tampering | forged webhook moving tickets | critical | mitigate | `api/src/api/v1/github_webhook.py:78-81` (HMAC-SHA256 over the raw bytes, `hmac.compare_digest` on bytes); `:87-91` (503 webhook_disabled with no secret, before the body is read); `:93-99` (401 before any parse or DB write); `api/src/core/config.py:143-151` (production refuses a secret under 32 chars); tests `api/src/tests/test_github_webhook.py:115` (one byte), `:218` (sha1 only), `:229` (re-serialized), `:244`, `:125` | closed |
| T-04-09 | Tampering / Repudiation | replayed or redelivered delivery | high | mitigate | `api/src/services/github_service.py:161-172` (ON CONFLICT DO NOTHING on delivery_id); `github_webhook.py:119-120` (`duplicate`); staleness `github_service.py:617`; tests `test_github_webhook.py:78,89,554`, `api/src/tests/test_github_scenarios.py:359` | closed |
| T-04-10 | DoS | oversized/slow bodies, inbox flood | medium | mitigate | `github_webhook.py:48,61-75` (5 MB by Content-Length and while streaming → 413); `github_service.py:124-158` (ignored rows have payload_json None); `loop.py:39` (INBOX_BATCH 50); `jobs.py:33,69-80` (prune done/ignored after 30 d); tests `test_github_webhook.py:163-210,307-351` | closed |
| T-04-11 | DoS | poison delivery | medium | mitigate | `inbox.py:27` (MAX_DELIVERY_ATTEMPTS 5), `:54-65` (rollback + record_failure); `github_service.py:178-191` (ordered by attempts, then id; skip_ids), `:213-223`; leading-zero key guard `api/src/core/report_format.py:58-64` used at `api/src/core/github_keys.py:44`; test `test_github_webhook.py:642` | closed |
| T-04-12 | Tampering (prompt injection) | GitHub text in MCP `ticket_history` | high | mitigate | `api/src/mcp_server/serializers.py:137-150` (GIT_LINK title/ref/author_login, and the `ref` of GitHub-sourced moves, wrapped by untrusted()) | closed |
| T-04-13 | Repudiation (log forging) | logged header values and errors | low | mitigate | `github_webhook.py:54-58` (_clean), `:95-98` (401 log has the cleaned delivery id only), `:109-110,121` (regex-validated id/event before the info log); `inbox.py:59`; `api/src/worker/errors.py:21-35` (single line, ≤500 chars); test `test_github_webhook.py:361` | closed |
| T-04-14 | Tampering (automation abuse) | org member naming a branch after another's ticket | medium | accept | Rationale checked: org-only `github_service.py:139-149`; revert/fork/Bot only link `:584,:642-643,:889`, `api/src/services/github_parser.py:255-263`; protected statuses `github_service.py:1405,1436`; every move attributed with `source: github` + ref (`:771-777`). The accepted-risk log row is still to be written | closed (accepted; needs ar log row) |
| T-04-15 | Information disclosure | webhook secret in errors | high | mitigate | `config.py:33` (`hide_input_in_errors=True`), `:148-151` (the message names the key only); `github_service.py:2434` (status exposes `bool(...)` only); secret never logged (`github_webhook.py:18-19,95-121`) | closed |
| T-04-16 | Elevation of privilege | identity binding by login | medium | mitigate | `github_service.py:271-324`: id wins `:298-314`; login binds only when no id `:315-317`; refresh never steals `:307-312` (_login_holder except_id); deactivated → system `:314,:324`; Bot → system `:296` | closed |
| T-04-17 | Tampering (prompt injection) | MCP `team_status` / `my_work` PR text | high | mitigate | `serializers.py:117-129` (untrusted_pr_rows on title, head_ref, author.login); `api/src/mcp_server/tools/team.py:46-48`; `api/src/mcp_server/tools/tickets.py:184`; test `api/src/tests/test_team_prs.py:323` | closed |
| T-04-18 | Tampering (XSS) | PR titles and URLs in REST | medium | mitigate | `github_service.py:808-809` (pr_url), `:1563-1565` (branch_url, quoted), `:1678`; PR url = GitHub html_url; the UI guards every link with `ui/src/shared/lib/safeGithubUrl.ts:8-19` | closed |
| T-04-19 | Information disclosure | `UserResponse` | low | mitigate | `api/src/schemas/auth.py:24-39` (github_login + github_linked; github_user_id dropped); test `test_team_prs.py:349` | closed |
| T-04-20 | EoP / social harm (surveillance) | team read model | medium | mitigate | `api/src/schemas/team.py:51-62` (TeamPerson: PR rows, no counts); test `test_team_prs.py:228-241` (PERSON_KEYS set) | closed |
| T-04-21 | DoS | N+1 on ticket lists | low | mitigate | `github_service.py:1689-1714` (one ticket_git_links query); tests `api/src/tests/test_github_development.py:415-430`, `api/src/tests/test_mcp_github.py:575-593` | closed |
| T-04-22 | Information disclosure | `GITHUB_TOKEN` | high | mitigate | `api/src/integrations/github_client.py:247-258` (token only in the Authorization header, follow_redirects False), `:246` + `loop.py:110` (httpx logger WARNING), `:58-71` (errors carry code + status), `:282-287` (`from None`), `:297-306` (next-page link must stay on api.github.com); `api/src/api/v1/github.py:96` (static 502 detail); `api/src/schemas/github.py:171-183` (booleans only); `api/src/api/v1/users.py:62-81` (invite crash log withholds messages) | closed |
| T-04-23 | Spoofing / SSRF | `link_pr` URL | high | mitigate | `github_keys.py:95-114` (PR_URL_RE anchored to https://github.com + org check); `api/src/mcp_server/tools/github.py:136-151` (the URL is never fetched; fetch_pr uses the parsed repo/number); `github_client.py:37,342` (fixed base, checked path); tests `test_mcp_github.py:349-352,426` | closed |
| T-04-24 | DoS ("database is locked") | network inside a transaction (resync) | high | mitigate | `api/src/api/v1/github.py:86` (auth transaction committed first); `api/src/worker/runners.py:153-156` (scope in its own session), `:479-523` (fetch with no session, per-ticket short writes); test `api/src/tests/test_github_reconcile.py:891` | closed |
| T-04-25 | DoS | rate limits, nginx 60 s | medium | mitigate | `runners.py:181` (Semaphore(4)), `:460` (budget 40 s → incomplete), `:85` (nightly 600 s), `:531` (≤20 redeliveries); tests `test_github_reconcile.py:1048,1097` | closed |
| T-04-26 | Elevation of privilege | resync by a member | medium | mitigate | `github_service.py:2034` (require_lead first in reconcile_scope); `api/src/services/authz.py:29-34`; `api/src/tests/test_authz_matrix.py:38`; `cli.py:130-132` + `api/src/worker/jobs.py:83-101` pass SYSTEM | closed |
| T-04-27 | Tampering (prompt injection) | `ticket_dev_status`, `link_pr` previews | high | mitigate | `mcp_server/tools/github.py:55-70,98-109` (untrusted() on titles, refs, logins); docstrings `:81-82,:116-130` (untrusted; confirm only after the user agreed); `api/src/mcp_server/server.py:99-107` | closed |
| T-04-28 | Tampering (path injection) | repo/ref in API paths | medium | mitigate | `github_client.py:45,113-118` (_REPO_RE, rejects `.`/`..`), `:133-142` (ref quoted with safe=""), `:121-168` (number/sha/login/hook checks), every path at `:332-474` built from checked parts | closed |
| T-04-29 | Tampering | redelivery storms | low | mitigate | `runners.py:580` (guids absent from the inbox), `:620` (no 2xx attempt), `:621` (quiet 30 min), `:631` (cap 20), `:537,543` (give up on permanent refusals / 6 per guid); tests `api/src/tests/test_github_sweep.py:125,148` | closed |
| T-04-30 | Tampering (XSS) | Development panel text | high | mitigate | `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx:40-69,138,166` (React text); no `dangerouslySetInnerHTML` anywhere in `ui/src` (grep, 0 matches); markup test `DevelopmentPanel.test.tsx:355` | closed |
| T-04-31 | Spoofing (phishing link) | external links | medium | mitigate | `safeGithubUrl.ts:8-19` (https + host exactly github.com, no credentials or port); `DevelopmentPanel.tsx:49,60-62` (`rel="noopener noreferrer"`); tests `ui/src/shared/lib/safeGithubUrl.test.ts:9-23`, `DevelopmentPanel.test.tsx:355-356` | closed |
| T-04-32 | Information disclosure | GitHub avatars | low | mitigate | no `<img>` in GitHub UI (the only `<img>` in ui/src are the pre-existing `shared/ui/Markdown/Markdown.tsx:26` and `widgets/AttachmentsPanel/AttachmentsPanel.tsx:121`); `ui/nginx.conf:57,67` img-src 'self' blob:; `api/src/models/github.py:14` (avatar_url stored, never rendered) | closed |
| T-04-33 | Elevation of privilege | Resync button | low | mitigate | `ui/src/features/ResyncGitHub/ResyncTicketButton.tsx:39-46` (selectIsLead); server `github_service.py:2034` | closed |
| T-04-34 | Information disclosure | `/github/status`, `/system/jobs`, `/github/deliveries` | high | mitigate | require_lead first: `github_service.py:2408` (status), `:2471` (job_states), `:2520` (recent_deliveries); `schemas/github.py:151-157,171-183,212-223` (booleans/counts, no payload); tests `api/src/tests/test_github_status.py:125-137,301-302`; `test_authz_matrix.py:40-42` | closed |
| T-04-35 | Information disclosure | job and delivery error text | medium | mitigate | `worker/errors.py:15-35` (describe_error: ≤500 chars, no SQL params or inputs); `scheduler.py:308,437`; `inbox.py:57`; `github_service.py:2457` (_JOB_ERROR_MAX 500); React text `ui/src/widgets/GitHubStatus/JobsCard.tsx:62-79`, `DeliveriesCard.tsx:70-83` | closed |
| T-04-36 | DoS | polling | low | mitigate | `ui/src/widgets/GitHubStatus/StatusCard.tsx:32-33` (15 s, skipPollingIfUnfocused); the only other polling is `NotificationBell.tsx:10`, which predates Phase 4 (baseline 230ae8a) | closed |
| T-04-37 | Tampering (mass change) | Resync all | medium | mitigate | `ui/src/features/ResyncGitHub/ResyncAllButton.tsx:57-64` (confirm: "may move several tickets"); `github_service.py:1405,1436` (forward-only, protected statuses); moves logged via update_ticket | closed |
| T-04-38 | Spoofing (identity takeover) | member setting own `github_login` | high | mitigate | `user_service.py:56` (GITHUB_IDENTITY_KEYS), `:386-387` (require_lead before the self check), `:460`; tests `api/src/tests/test_github_handle.py:191,198,212`, `api/src/tests/test_github_invite.py:287,435` | closed |
| T-04-39 | Tampering | handle collisions | medium | mitigate | `0012_github_and_worker.py:183-184` (unique lower(github_login), unique github_user_id); `user_service.py:437-444` (409 github_login_taken), `:469-470` (a new handle clears the id), `:492-496` (no bind of an id held elsewhere); `github_service.py:2701-2710` (map_unmapped holder check) | closed |
| T-04-40 | Elevation of privilege | unmapped list/map/dismiss by a member | medium | mitigate | `github_service.py:2650,2695,2724` (require_lead first); `test_authz_matrix.py:44,50-51` (MISSING_ID entries) | closed |
| T-04-41 | DoS / abuse | invitation spam | medium | mitigate | `api/src/api/v1/users.py:126,159` (only on send_invite); `user_service.py:386-387` (lead only); `runners.py:670-701` (one attempt, no retry, rate_limited) | closed |
| T-04-42 | DoS ("database is locked") | invite network call | high | mitigate | `users.py:55` (commit before the invite, no session open); test `test_github_invite.py:448` | closed |
| T-04-43 | Repudiation | history after mapping | low | mitigate | `github_service.py:2687-2717` (map_unmapped touches users/unmapped only, never ActivityEvent); test `api/src/tests/test_github_unmapped.py:212` | closed |
| T-04-44 | Tampering (XSS) | logins on the Users page | low | mitigate | `ui/src/entities/GitHub/lib/githubHandle.ts:8,20-21` (login regex then safeGithubUrl); `ui/src/pages/UsersPage/UsersPage.tsx:76-81` (React text, rel) | closed |
| T-04-45 | Information disclosure | secret in deploy output | high | mitigate | `remote-install.sh:57-63` (`openssl rand -hex 32` → printf builtin into the env file, only "added GITHUB_WEBHOOK_SECRET" logged), `:21,44,52,102` (umask 077, root 0600 checks), `:79-100` (preflight never prints the value or its length); tests `api/src/tests/test_deploy_worker.py:78,162,286` | closed |
| T-04-46 | DoS | secret rotation by redeploy | high | mitigate | `remote-install.sh:47-57` (append only when `grep -q '^GITHUB_WEBHOOK_SECRET='` misses); test `test_deploy_worker.py:104` | closed |
| T-04-47 | Tampering | failed migration with services started | high | mitigate | `compose.yml:44-46,64-66` (service_completed_successfully); `remote-install.sh:119-124` (snapshot), `:139-148` (migrate as its own step, exit-code check, log dump, nothing replaced), `:172-176`; tests `test_deploy_worker.py:219,243` | closed |
| T-04-48 | Repudiation (false assurance) | load test that cannot fail | medium | mitigate | `test_concurrency.py:382-405` (control A deferred → locked), `:414-438` (control B held transaction → locked); `.github/workflows/ci.yml:59-60` | closed |
| T-04-49 | Information disclosure | runbook and README | medium | mitigate | `deploy/README.md:78,86-91` (names only; the secret is piped box → gh, never shown), `:108` (forbids the personal gh token); grep for `GITHUB_*=`/`JWT_SECRET=` values found none | closed |
| T-04-50 | Spoofing | public webhook route after deploy | high | mitigate | `remote-install.sh:206-211` (unsigned POST must be 401; 503 dies "secret missing"), `:95-99` (preflight refuses empty or <32); test `test_deploy_worker.py:276` | closed |
| T-04-51 | Tampering (prompt injection) | `draft_weekly_report` hint text | high | mitigate | `api/src/mcp_server/tools/reports.py:101` (`untrusted(h.text)`) | closed |
| T-04-52 | Spoofing / XSS | hint links in report editor | medium | mitigate | `safeGithubUrl.ts:8-19`; `ui/src/features/EditReport/ReportEditor.tsx:459-470` (safeGithubUrl, rel, React text); `safeGithubUrl.test.ts:9-23` | closed |
| T-04-53 | DoS ("database is locked") | `link_pr` fetch | medium | mitigate | `mcp_server/tools/github.py:132-143` (first session committed), `:146-166` (fetch with no session open), `:168-183` (second session); test `test_mcp_github.py:448` | closed |
| T-04-54 | Tampering (XSS) | badge tooltip, bell/timeline GIT_LINK copy | high | mitigate | `ui/src/entities/GitHub/ui/PrBadge.tsx` (four summary fields only); `ui/src/entities/Notification/lib/describeEvent.ts:70-95` (plain strings); tests `describeEvent.test.ts:143-144`, `ui/src/entities/GitHub/GitHub.test.tsx:110-113` | closed |
| T-04-55 | Tampering (XSS) / phishing link | `PrRow` (Team page, My work) | high | mitigate | `ui/src/entities/GitHub/ui/PrRow.tsx:69-90` (safeGithubUrl, rel, React text); tests `ui/src/widgets/TeamView/TeamView.test.tsx:306-312`, `ui/src/widgets/MyWork/MyWork.test.tsx:262-267` | closed |
| T-04-56 | Tampering (XSS) | unmapped logins and sample refs | low | mitigate | `ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx:47,66-77` (UserAvatar initials, githubProfileUrl, rel, React text) | closed |
| T-04-57 | Information disclosure | ADRs, ARCHITECTURE, CLAUDE.md, CHANGELOG, MIGRATIONS | medium | mitigate | grep of `docs/adr/*.md`, `docs/ARCHITECTURE.md`, `CLAUDE.md`, `CHANGELOG.md`, `_docs/MIGRATIONS.md`: no secret `KEY=value`; the only hit is the non-secret literal `GITHUB_HOOK_SCOPE=org` (`docs/ARCHITECTURE.md:253`) | closed |
| T-04-SC | Tampering (supply chain) | npm/pip installs (phase-wide) | low (04-08: medium) | mitigate | `git diff 9d1378d..HEAD`: `api/pyproject.toml` moves `httpx>=0.28.0` from the dev extra to main deps; `api/uv.lock` changes 2 lines (specifier/marker only, no `[[package]]` added, version unchanged); `ui/package.json` and `ui/package-lock.json` unchanged; CI `uv sync --locked` / `npm ci` (`ci.yml:35,77`) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-04-01 | T-04-07 (Tampering: worker heartbeat file on `/data`, low) | Only the api-image services mount `/data` (api, worker and the one-shot `migrate`); the ui does not. A forged heartbeat only hides a dead worker from the lead's status line; compose's healthcheck reads the same file. Evidence `deploy/compose.yml:25-29,71-77`. | orchestrator (YOLO, user-delegated), as planned | 2026-11-08 |
| AR-04-02 | T-04-14 (Tampering: an org member names a branch after someone else's ticket, medium) | Only org repos are processed; fork, Bot and revert PRs only link; BLOCKED/WONTFIX/IDEA/DONE never move and moves are forward-only; every automated move is credited and visible in history with the PR/branch ref. Evidence `api/src/services/github_service.py:139-149,584,1405,1436`, `api/src/services/github_parser.py:255-263`. | orchestrator (YOLO, user-delegated), as planned | 2026-11-08 |

*Accepted risks do not resurface in future audit runs.*

Informational (outside the register): `api/src/worker/scheduler.py:309` (`_run_db_job`) uses `log.exception`, so a failed DB job's traceback (possibly with SQL parameters) reaches the worker container log; the stored and rendered error stays sanitised (`describe_error`), so T-04-35 is unaffected. Container logs are root-only on the box.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-08 | 58 | 58 | 0 | gsd-security-auditor (ASVS L1, block_on high) at d0f63eb |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-08
