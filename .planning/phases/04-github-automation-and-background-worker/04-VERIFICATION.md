---
phase: 04-github-automation-and-background-worker
verified: 2026-11-08T04:20:00Z
status: passed
score: 150/150 must-haves verified (5/5 ROADMAP success criteria + 145/145 plan truths)
covered_files:
  - ".planning/phases/04-github-automation-and-background-worker/04-01-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-01-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-02-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-02-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-03-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-03-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-04-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-04-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-05-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-05-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-06-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-06-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-07-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-07-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-08-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-08-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-09-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-09-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-10-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-10-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-11-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-11-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-12-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-12-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-13-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-13-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-14-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-14-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-15-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-15-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-16-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-16-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-17-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-17-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-18-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-18-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-19-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-19-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-20-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-20-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-21-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-21-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-22-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-22-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-23-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-23-SUMMARY.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-24-PLAN.md"
  - ".planning/phases/04-github-automation-and-background-worker/04-24-SUMMARY.md"
  - "api/alembic/versions/0012_github_and_worker.py"
  - "api/src/api/v1/github.py"
  - "api/src/api/v1/github_webhook.py"
  - "api/src/core/github_keys.py"
  - "api/src/integrations/github_client.py"
  - "api/src/mcp_server/tools/github.py"
  - "api/src/services/github_parser.py"
  - "api/src/services/github_service.py"
  - "api/src/services/notification_service.py"
  - "api/src/services/report_service.py"
  - "api/src/services/team_query_service.py"
  - "api/src/services/user_service.py"
  - "api/src/tests/load/test_concurrency.py"
  - "api/src/worker/health.py"
  - "api/src/worker/inbox.py"
  - "api/src/worker/jobs.py"
  - "api/src/worker/loop.py"
  - "api/src/worker/runners.py"
  - "api/src/worker/scheduler.py"
  - "deploy/compose.yml"
  - "deploy/scripts/remote-install.sh"
  - "ui/src/entities/GitHub/ui/PrBadge.tsx"
  - "ui/src/features/EditReport/ReportEditor.tsx"
  - "ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx"
  - "ui/src/widgets/GitHubStatus/StatusCard.tsx"
  - "ui/src/widgets/KanbanBoard/KanbanBoard.tsx"
  - "ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx"
  - "ui/src/widgets/TeamView/WaitingForReviewPanel.tsx"
  - "ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx"
covered_digest: "v3:sha256:96710f1ebd9803bcff5e356b5cff89c3f57dabc2e3d9779a07821279de446a17"
behavior_unverified: 0
overrides_applied: 0
deferred:
  - truth: "REP-05: the Friday reminder also reaches members on Telegram when linked"
    addressed_in: "Phase 6"
    evidence: "Phase 6 success criterion 2: 'The Friday report reminder reaches them there too.' REQUIREMENTS.md: 'The Telegram delivery of the reminder arrives with Phase 6.'"
  - truth: "PLAT-06: the single worker also runs the Telegram queue"
    addressed_in: "Phase 6"
    evidence: "Phase 6 goal (Telegram DMs and report posting). The worker is the only place for background work (CLAUDE.md invariant: new background work is a JOBS entry), so the Telegram queue joins it there."
---

# Phase 4: GitHub Automation and Background Worker Verification Report

**Phase Goal:** As a team member, I want to have my branches and pull requests that mention a UL-n key move my tickets and feed my Friday draft automatically, so that the board reflects the code with zero manual status updates.
**Mode:** mvp (the user story was checked with `user-story.validate`: valid)
**Verified:** 2026-11-08T04:20:00Z (HEAD 76e008e)
**Status:** passed
**Re-verification:** No. This is the first verification.

## User Flow Coverage

User story: «As a team member, I want to have my branches and pull requests that mention a UL-n key move my tickets and feed my Friday draft automatically, so that the board reflects the code with zero manual status updates.»

| Step | Expected | Evidence | Status |
|------|----------|----------|--------|
| GitHub delivers | The signed delivery is verified over the raw bytes, stored once and answered 202. Forged deliveries get 401. Redeliveries get `duplicate`. | `api/src/api/v1/github_webhook.py` (`_signature_ok` with `compare_digest` over `raw`, fail-closed 503, 5 MB cap). `github_service.enqueue` uses ON CONFLICT DO NOTHING. Live: ping → 202, forged signature → 401, redelivery → 202 duplicate with no new events. | ✓ |
| Key matched | `UL-n` in the branch name or the PR title drives. A body or commit key only links, unless a closing keyword precedes it. Reverts, forks and bots only link. | `api/src/core/github_keys.py` (`pr_keys`, `branch_drives`, `closing_keys`, `is_revert` checked before matching). Live: the UL-7 body "see" link stayed TODO, and the revert PR linked without moving the ticket. | ✓ |
| Ticket moves | branch/draft → IN_PROGRESS, ready → IN_REVIEW, merged to default → DONE, closed unmerged → IN_PROGRESS. Guards hold BLOCKED, WONTFIX, IDEA and DONE. | `github_service.desired_status` / `unguarded_target` (pure). `recompute` goes through `ticket_service.update_ticket(event_extra=…)`. `worker/inbox.drain_once` runs as the first tick step. Live E2E drove every transition, including forward-only, DONE waiting for PR2, and BLOCKED kept. | ✓ |
| Friday draft fed | Merged PRs appear as `(PR #n)` on done lines. PRs waiting for review or failing CI appear as `github_hints`, never written into «Сложности». The worker drafts on its own at Fri 15:00 MSK and puts a bell reminder in front of each member. | `report_service` (`merged_prs_for`, `pr_suffix`, `_github_hints`). `worker/scheduler.friday_due_at` (FRIDAY_DUE_LOCAL 15:00 TEAM_TZ). `jobs.friday_drafts` calls `create_missing_drafts` and then `notify_user`. Live: the W45 catch-up ran in production. | ✓ |
| Outcome | "The board reflects the code with zero manual status updates": the board, the list, the ticket page and the team views show PR state with no manual step. | `PrBadge` in KanbanBoard and TicketList is fed by `pr_summaries` (one query per page). The DevelopmentPanel reads `/development`. TeamPage and MyWork have PR slots. Live: 57 sandbox deliveries replayed to the expected statuses, plus the production E2E. | ✓ |

## Goal Achievement

### ROADMAP Success Criteria (the contract)

| # | Success criterion | Status | Evidence |
|---|-------------------|--------|----------|
| 1 | Tickets follow the code, guards hold, forged deliveries change nothing, redeliveries apply once | ✓ VERIFIED | Read `desired_status` (UNTOUCHED = BLOCKED/WONTFIX/IDEA/DONE; forward-only except IN_REVIEW→IN_PROGRESS gated by `closed_unmerged_now` and a driving closed PR; DONE needs a merged-default driving PR **and no open driving PR**). Revert detection precedes matching. The receiver does HMAC before any parse or write. Tests: test_github_recompute, test_github_scenarios, test_github_webhook, test_github_keys (in the 2002 green). Live production E2E covered every transition listed (orchestrator evidence 4). |
| 2 | The lead records a handle with an optional invite. Unmapped activity still moves tickets, credited to `github`, with a one-click map prompt and suggestions. | ✓ VERIFIED | `user_service.set_github_login`. `runners.invite_to_org` runs after commit, outside any transaction. `resolve_actor` binds by the numeric `github_user_id`, then by login, else the system user plus an upsert into `github_unmapped_accounts`. `suggest_users`, `map_unmapped` and `dismiss_unmapped` exist. The UI has UnmappedAccountsPanel on UsersPage, GitHubHandleModal and the UserForm invite. Live: soadap was mapped to andrew, and the next push was credited to actor 1. The invite path is mocked-transport tested only, because no token is provisioned (D-24). |
| 3 | Development panel (branches, PR state, review, CI), board PR badge, dashboard open PRs and PRs waiting for review, lead resync of one ticket or all | ✓ VERIFIED | `GET /tickets/{ref}/development` comes from stored snapshots. DevelopmentPanel is the second card on TicketPage. PrBadge is fed by `t.pr`. `open_prs_by_user`, `prs_waiting_review` and `review_requests_for` feed `/team/status` and `/me/work`, which feed PersonCard, WaitingForReviewPanel and ReviewsRequestedPanel. `POST /github/resync` calls `runners.reconcile` (one ticket, or all with discovery, 4 concurrent fetches and a 40 s budget). `sweep_deliveries` recovers missed deliveries. Live: Development panel, Board and Team were checked under CSP; `/team/status` returned open_prs [#8]; resync without a token returned recompute_only. See Info 1 about token-dependence. |
| 4 | Friday drafts at 15:00 MSK on their own, a bell reminder, and drafts list merged PRs and PRs stuck in review or failing CI | ✓ VERIFIED | `scheduler.friday_due_at` and `friday_periods` (active plus previous only). The claim is UNIQUE(job, period_key). `jobs.friday_drafts` skips leads, submitters and `is_system`. `notify_user` writes the event-less `report_reminder` with link `/report`. NotificationsPanel renders the row. The ReportEditor hint block uses `safeGithubUrl`. Tests: test_worker_scheduler (time-machine), test_reports_github_facts, test_notification_reminder. Live: the W45 catch-up ran and `/system/jobs` shows friday_drafts done. |
| 5 | One worker container runs the jobs and the GitHub queue. Migrations run once before api and worker. The load test shows no "database is locked". | ✓ VERIFIED | `deploy/compose.yml`: `migrate` one-shot with `restart: "no"`. api and worker both `depends_on migrate: service_completed_successfully`. One worker with no replicas or scale, a heartbeat healthcheck and stop_grace_period 30s. The api has `--workers 1` and its lifespan starts no scheduler. `remote-install.sh` runs migrate as its own step before `up`. **Load test run by the verifier: `pytest -m load` → 3 passed in 27.6 s** (the main test plus negative controls A and B, which do produce "database is locked"). CI runs it as a separate step (`.github/workflows/ci.yml:60`). Live: alembic 0012 head; api, worker and ui healthy. |

### Plan must-have truths (145 across 24 plans)

| Plans | Truths | Status | Evidence |
|-------|--------|--------|----------|
| 04-01 migration and notify_user | 4 | ✓ VERIFIED | 0012 exists with `revision "0012"`. `notify_user` refuses other reasons. The layering test allows exactly two writers. test_migrations passes (single head, alembic check). |
| 04-02 system user | 3 | ✓ VERIFIED | `github_system_user` is get-or-create by `is_system`. `check_credentials` follows the dummy-hash path. test_github_system_user passes. |
| 04-03 worker, scheduler, compose | 9 | ✓ VERIFIED | The tick order is inbox → ensure_current → run_due → heartbeat, read in `loop.py`. SIGTERM sets `stop`. `health.heartbeat_age`. Compose as above. test_worker_scheduler, test_worker_loop and test_compose_worker pass. |
| 04-04 receiver | 6 | ✓ VERIFIED | Read `github_webhook.py` and `inbox_row` (another org, ping and unhandled events are stored `ignored` without the payload). test_github_webhook and test_settings_guard pass. |
| 04-05 engine | 8 | ✓ VERIFIED | `drain_once` handles one delivery per transaction, poison rows end failed after 5 attempts, and rows are ordered by attempts then id. `desired_status` is pure. test_github_recompute and test_github_keys pass. |
| 04-06 events and identity | 8 | ✓ VERIFIED | `resolve_actor`, `apply_branch_snapshot`, `apply_ci_fact` and `apply_review_fact` exist. `log_event(only_recipients=)` is in place. 57 fixtures are in place (the tool flagged the directory artifact as "not a file", which is a false negative). test_github_parser, test_github_scenarios, test_github_identity and test_mcp_untrusted pass. |
| 04-07 Development read | 5 | ✓ VERIFIED | `development`, `pr_summaries` and the `/development` route exist. The generated hook `useGetTicketDevelopmentQuery` is used by DevelopmentPanel. test_github_development passes. |
| 04-08 client | 4 | ✓ VERIFIED | `github_client.py` sends the X-GitHub-Api-Version header and has typed errors. `test_the_client_has_no_write_back_methods` passes. |
| 04-09 team PR slots | 3 | ✓ VERIFIED | `team_query_service` calls the `github_service.*` PR functions. `test_people_carry_no_counts_scores_ranks_or_percentages` passes. |
| 04-10 report GitHub facts | 4 | ✓ VERIFIED | `report_service` → `merged_prs_for` / `authored_open_prs`. ReportEditor renders `github_hints` through `safeGithubUrl`. The api and ui tests pass. |
| 04-11, 04-12 resync, CLI, nightly and sweep | 10 | ✓ VERIFIED | `runners.reconcile`, `sweep_deliveries` and `SWEEP_MAX_REDELIVERIES = 20` exist. The jobs are gated on the token and the hook. The CLI has `github-reconcile`. test_github_reconcile and test_github_sweep pass (mock transport). |
| 04-13, 04-15, 04-17, 04-19, 04-21, 04-22, 04-23 UI | 59 | ✓ VERIFIED | Key links were verified by gsd-tools (all WIRED). 930/930 vitest pass. The backstop truths are covered below. |
| 04-14 MCP | 5 | ✓ VERIFIED | `ticket_dev_status` and `link_pr` exist. test_mcp locks 25 tools. `test_link_pr_previews_by_default_and_writes_nothing` and `test_auto_approve_arrays_are_read_only` pass. Live: 25 tools over https. |
| 04-16 handle and invite | 4 | ✓ VERIFIED | `set_github_login`; `invite_to_org` runs after commit. test_github_handle and test_github_invite pass. |
| 04-18 lead admin REST | 4 | ✓ VERIFIED | `/github/status`, `/system/jobs`, `/github/deliveries` and the unmapped routes exist. test_github_status and test_github_unmapped pass, including `test_mapping_credits_the_next_delivery_and_keeps_history`. |
| 04-20 load test and deploy | 7 | ✓ VERIFIED | Load test run by the verifier (3 passed). test_deploy_worker passes (the secret is kept byte for byte and never printed; the smoke expects 401). The README is documented. |
| 04-24 docs and ADRs | 2 | ✓ VERIFIED | ADRs 0016, 0017 and 0018 exist. 0006 is marked superseded by 0016. The index gives 0019 as the next number (`docs/adr/README.md:5`). The tool's key-link failure was a "pattern not usable" tool issue, not a missing link. CLAUDE.md is updated (25 tools, 0001..0012). |

**Score:** 150/150 truths verified (0 present-but-behavior-unverified).

### Backstop (non-inferable) truths and their explicit evidence

| Truth | Evidence (beyond presence and wiring) | Status |
|-------|----------------------------------------|--------|
| 8 PRs and 5 branches grow the Development card with no inner scroll (04-13) | DevelopmentPanel.test.tsx:365 "grows with 8 PRs and 5 branches, with no inner scroll" passes. Live: no overflow at 320 px. | ✓ |
| A drag that starts on the PR badge still moves the card (04-15) | KanbanBoard.test.tsx:208 (a dnd-kit PointerSensor drag from the badge) passes | ✓ |
| Long titles and branches ellipsize at 320 px (04-17) | Style assertions in GitHub.test.tsx:174, TeamView.test.tsx:302 and DevelopmentPanel.test.tsx:292-315 pass. Live chrome-devtools at 320 px: the Development panel has no overflow, the tag does not overlap, and Team has no side-scroll. | ✓ |
| `<img onerror>` titles render as literal text (04-17) | GitHub.test.tsx:110/168, TeamView.test.tsx:306-312 and the DevelopmentPanel tests assert `querySelector('img') == null` and show the literal text | ✓ |
| A stopped worker turns the line stale or "not running" (04-19) | test_github_status covers the age from the file and a missing heartbeat as null. GitHubPage.test.tsx:286 covers "not running" and the stale copy. | ✓ |
| A 2,000-character job error clamps to two lines with the full text in the title (04-21) | GitHubPage.test.tsx:442-476 | ✓ |
| The Users table scrolls inside itself at 320 and 375 px (04-22) | UsersPage.test.tsx:211 (width 880). Live at 320 px: no page side-scroll on Users. | ✓ |

### Prohibitions (all `verification: test`, all with wired enforcement)

| Plan / Req | Must NOT | Enforcement evidence | Disposition |
|------------|----------|----------------------|-------------|
| 04-02 GH-07 | The system account must not sign in, hold a token, get a password, or be counted or reminded | test_github_system_user; test_worker_scheduler `test_a_system_user_row_is_never_reminded` | verified |
| 04-03 REP-05 | The reminder must not reach a lead, a submitter or anyone twice, and must not go to any non-bell channel | test_worker_scheduler (UNIQUE claim, the lead and submitter cases) | verified |
| 04-05 GH-04 | Automation must not change BLOCKED, WONTFIX, IDEA or DONE, and must not move backwards except on closed-unmerged | test_github_recompute; live E2E (BLOCKED kept, ready→draft stayed IN_REVIEW) | verified |
| 04-06 GH-03 | Body-only, revert, fork and bot keys must not move a ticket | test_github_scenarios; live (UL-7 "see", revert PR) | verified |
| 04-08 GH-06 | No write-back to GitHub | `test_the_client_has_no_write_back_methods` | verified |
| 04-09 / 04-17 DASH-01 | No per-person PR counts, tallies or ranking | `test_people_carry_no_counts_scores_ranks_or_percentages`; TeamView.test.tsx:207 "never puts a PR count next to the person" | verified |
| 04-10 REP-06 | GitHub facts must not be written into «Сложности» | test_reports_github_facts `…is_a_hint_not_text` | verified |
| 04-13 GH-05 | No GitHub avatars or images, and CSP img-src 'self' blob: | DevelopmentPanel.test.tsx:192/362 has no `<img>`; `ui/nginx.conf:57,67` img-src 'self' blob:; live: 0 CSP violations | verified |
| 04-14 GH-05 | link_pr stores nothing without confirm, and it is never auto-approved | test_mcp_github:257; test_mcp_setup_doc:52; live preview wrote nothing | verified |
| 04-16 GH-02 | No invite unless ticked, and no automatic resend | test_github_invite:410, :245 | verified |
| 04-18 GH-07 | Mapping must not rewrite past credits | test_github_unmapped:212 | verified |
| 04-20 PLAT-06 | A deploy must not overwrite or print the webhook secret | test_deploy_worker:104, :286, :78 | verified |
| 04-21 GH-06 | The /github page offers no configuration or redeliver buttons | GitHubPage.test.tsx:548 "is read-only: no redeliver button"; jobs card is display-only | verified |

### Deferred Items

| # | Item | Addressed In | Evidence |
|---|------|-------------|----------|
| 1 | REP-05: Telegram copy of the Friday reminder | Phase 6 | Phase 6 SC2: "The Friday report reminder reaches them there too." |
| 2 | PLAT-06: Telegram queue in the worker | Phase 6 | Phase 6 goal (Telegram DMs and posting); the worker is the only home for background work |

### Required Artifacts

gsd-tools `verify.artifacts`: 63/64 passed across the 24 plans. The single failure is `api/src/tests/fixtures/github/` (04-06), which is a directory and not a file. It holds 57 fixtures, so this is a tool false negative and the artifact is ✓ VERIFIED. The artifacts were checked at three levels (exists, substantive, wired). Data flow was traced for the UI artifacts that render dynamic data:

| Artifact | Data variable | Source | Real data | Status |
|----------|---------------|--------|-----------|--------|
| PrBadge (Kanban, TicketList) | `t.pr` | `pr_summaries` → ticket_git_links query in `tickets_to_responses` | yes | ✓ FLOWING |
| DevelopmentPanel | `currentData` | `useGetTicketDevelopmentQuery` → `github_service.development` | yes | ✓ FLOWING |
| WaitingForReviewPanel | `status.prs_waiting_review` | `/team/status` → `github_service.prs_waiting_review` | yes (live: [8]) | ✓ FLOWING |
| PersonCard Open PRs | `person.open_prs` | `open_prs_by_user` | yes (live: [#8]) | ✓ FLOWING |
| ReportEditor hints | `latest.github_hints` | `report_service._github_hints` → `authored_open_prs` | yes | ✓ FLOWING |
| StatusCard | `useGetGithubStatusQuery` | `/github/status` reads the heartbeat file and the deliveries table | yes (live) | ✓ FLOWING |

### Key Link Verification

gsd-tools `verify.key-links`: 62/63 verified. The single failure is 04-24 `docs/adr/README.md → 0016`, where the tool reported "pattern is not a usable string, no match attempted". A manual check found index rows 0016, 0017 and 0018 and the next number 0019 at `docs/adr/README.md:5,24-26`, so the link is ✓ WIRED.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full api suite (run once) | `uv run pytest -q` | 2002 passed, 3 deselected (load), 137 s | ✓ PASS |
| PLAT-05 load test and controls | `uv run pytest -m load -q src/tests/load` | 3 passed, 27.6 s | ✓ PASS |
| Full UI suite (run once) | `npx vitest run` | 81 files, 930 tests passed | ✓ PASS |
| MVP user story format | `user-story.validate` | valid: true | ✓ PASS |

### Probe Execution

The phase declares no `scripts/*/tests/probe-*.sh` probes, so this step is not applicable. The live runtime evidence is the orchestrator's production E2E (evidence 2–4).

### Requirements Coverage

| Requirement | Source plans | Status | Evidence |
|-------------|--------------|--------|----------|
| GH-01 | 04-04, 04-05 | ✓ SATISFIED | HMAC over the raw body, dedupe by delivery id, apply-once. Live: forged → 401, redelivery → duplicate. The live hook was repo-level; the code is agnostic to hook scope (Info 2). |
| GH-02 | 04-06, 04-16, 04-22 | ✓ SATISFIED | Handle on create and edit. Binding by numeric id. Optional invite (mocked, no token). |
| GH-03 | 04-05, 04-06 | ✓ SATISFIED | Transitions and link-only rules; live E2E |
| GH-04 | 04-05, 04-06 | ✓ SATISFIED | Guards and DONE-waits behaviour; live E2E |
| GH-05 | 04-07, 04-13, 04-14, 04-15 | ✓ SATISFIED | Development panel, PR badge, MCP `ticket_dev_status` |
| GH-06 | 04-08, 04-11, 04-12, 04-13, 04-18, 04-19, 04-21 | ✓ SATISFIED | Resync for one ticket or all, and the sweep (Info 1: recovery needs GITHUB_TOKEN) |
| GH-07 | 04-02, 04-06, 04-18, 04-23 | ✓ SATISFIED | System-user credit, unmapped capture, suggestions, map and dismiss; live mapping |
| REP-05 | 04-01, 04-03, 04-15 | ✓ SATISFIED (bell part) | Friday 15:00 job and bell reminder. The Telegram part is deferred to Phase 6. |
| REP-06 | 04-10 | ✓ SATISFIED | `(PR #n)` suffix and `github_hints` |
| PLAT-05 | 04-20, 04-24 | ✓ SATISFIED | Load test green, run by the verifier and in CI |
| PLAT-06 | 04-03, 04-18, 04-19, 04-20, 04-24 | ✓ SATISFIED (jobs + GitHub queue) | migrate one-shot and a single worker. The Telegram queue is deferred to Phase 6. |
| DASH-01 (PR part) | 04-09, 04-17 | ✓ SATISFIED | `open_prs` per person, no counts |
| DASH-03 (PR part) | 04-09, 04-17 | ✓ SATISFIED | `prs_waiting_review` with `waiting_days` |

Every ID that REQUIREMENTS.md maps to Phase 4 is claimed by at least one plan, so there are no orphaned requirements. Bookkeeping: REQUIREMENTS.md still shows GH-01..07, REP-05, PLAT-05 and PLAT-06 as `[ ]` / Pending. The orchestrator should tick them, noting the Telegram remainder for REP-05 and PLAT-06.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| CHANGELOG.md | 134 | `XXX` inside a historical Skuware-era sentence ("inline TODO/FIXME/HACK/XXX markers") | ℹ️ Info | This is not a debt marker and it predates the phase. |

A scan of all 209 phase-modified source, deploy and docs files (`git diff 9d1378d..HEAD`, excluding generated client and fixtures) found no unreferenced TBD, FIXME or XXX markers.

### Info (non-blocking)

1. **The missed-delivery recovery is dormant in production until a GITHUB_TOKEN is provisioned.** Without the token, resync recomputes from stored snapshots only (live: `recompute_only`), and `github_reconcile` and `github_delivery_sweep` are off (`needs_token`). This is the deliberate least-privilege decision D-24 (04-CONTEXT gate log). The fetched reconcile, the discovery and the sweep are covered by mocked-transport tests (test_github_reconcile, test_github_sweep). SC3's "recovers missed deliveries" is met in code and turns on with the token. The lead should add a fine-grained PAT, plus GITHUB_HOOK_ID and GITHUB_HOOK_SCOPE, to get it in production.
2. **The live webhook was repo-level, not org-level**, because the gh token lacks admin:org_hook. The receiver and parser do not depend on hook scope. Switching is documented in deploy/README.md.
3. **The PLAT-05 load test drives "MCP-style" writers through the services** on their own engines, not through the MCP transport. The MCP tools are thin adapters over the same services and the same engine with BEGIN IMMEDIATE, so this exercises the same locking path. That design is what plan 04-20 specified.
4. approve and changes_requested reviews, and the real Friday 15:00 firing, are covered by synthetic fixtures and time-machine tests, as noted in the orchestrator evidence. The live catch-up path ran for W45.

### Human Verification Required

None. The items that cannot be checked from code (the CSP and visual layout at 320 px, the deploy topology, and the live webhook transitions) are covered by the orchestrator's recorded live evidence (items 2–4).

### Gaps Summary

There are no gaps. All 5 ROADMAP success criteria and all 145 plan truths are backed by code that was read, wiring that was checked, and passing tests run by the verifier: api 2002, load 3, ui 930. The production E2E evidence covers the full lifecycle. The Telegram parts of REP-05 and PLAT-06 are explicitly Phase 6 scope.

---

_Verified: 2026-11-08T04:20:00Z_
_Verifier: Claude (gsd-verifier)_
