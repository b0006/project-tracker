# SkuTickr Changelog

## Unreleased — Phase 5.1: Sign-in and Registration (migration 0014; 25 MCP tools)

- **Sign in with your email or your username:** the login field is now "Username or email" (`POST /auth/login` keeps its `{username, password}` body; a value with `@` is looked up by email). An unknown email gets the same answer and the same Argon2 work as an unknown username.
- **Sign in by email link (replaces forgot password):** **Sign in by email link** on the login page sends one email with a link and a 6-digit code, valid once for 15 minutes. The link opens `/signin/link`, where the **Sign in** button signs you in (opening the page alone does nothing, so mail scanners cannot burn it); or type the code on the login page. Every request answers the same 202 whether or not the account exists, and every refusal is 400 `invalid_link`. For 15 minutes after a link sign-in you can set a new password without the old one (Settings → Password, prompted by a banner). New public routes `GET /auth/options`, `POST /auth/email-link`, `/auth/email-link/consume` and `/auth/email-link/code`, each limited per IP and globally, plus per-address and global mail caps; every 429 carries `code: rate_limited`.
- **Mail through Resend from the worker outbox:** services queue `outbound_emails` rows; the worker sends them with no transaction open (lease, backoff, at most 5 attempts, expired links never sent, at most 95 a day), from `noreply@ulbi.soadap.com`, and nulls the bodies afterwards. New settings, by key name only: `RESEND_API_KEY`, `EMAIL_FROM`, `EMAIL_BACKEND` (production refuses `console`). Without a key mail is off and `remote-install.sh` only warns.
- **Self-registration at `/group12`:** a teammate in the `ulbi-project-group-12` GitHub organization registers with their GitHub username, username, name, email, password and Telegram handle (`POST /auth/register`). The server checks the org membership with its `GITHUB_TOKEN` (only 204 counts; 403 `not_org_member`; any doubt fails closed with 503 `registration_unavailable`), binds the GitHub id (409 `github_account_taken` for an account already bound), creates an active member and signs them in. Limits per IP, globally and per GitHub login. Every active lead gets a **New member** bell notice that opens the member's row on the Users page (`?user=<id>`).
- **Email confirmation:** registration and a change of your own email send a confirmation link (`/verify-email`, 48 hours, a **Confirm email** button; it never signs you in). Settings shows the state and **Resend confirmation**, and a dismissible banner reminds you until it is confirmed. New routes `POST /auth/verify-email` (public) and `POST /auth/verify-email/resend` (signed in, 3 an hour).
- **The lead's one-time sign-in link:** **Copy sign-in link** on a Users page row (`POST /users/{id}/login-link`, lead only) and the CLI `python -m src.cli login-link --username <u>` create a 24-hour single-use link, shown once. It works for accounts without an email and is not available over MCP.
- **Contacts:** accounts gain an email (private to the owner and leads; unique in any case) and a Telegram handle (visible to the team). Leads set them on create and in the new **Email and Telegram** row action; members edit their own in Settings → Profile (a new address needs the current password or a fresh link sign-in). The Users page gains Email (with an "unconfirmed" tag) and Telegram columns, the registration link with **Copy registration link**, and "Registered themselves on …".
- **`member_joined` bell:** the second event-less notice reason; `notifications` gains `subject_user_id`, and its CHECK allows `member_joined` next to `report_reminder`.
- **`/github` Email line:** `GET /github/status` carries `email {backend, pending, sent_24h, failed_24h}`, shown on the Status card as off, console only, recent failures, or on.
- **DNS:** `deploy/scripts/dns.sh` gains a record mode (`--type TXT|MX|CNAME --name --content [--priority] [--zone]`, DNS-only, idempotent) for Resend's DKIM, SPF and MX records; no DMARC record is added, because the apex policy covers the subdomain. Runbook: `deploy/README.md` "Email".
- **Schema and docs:** migration 0014 adds `users.email`, `email_verified_at`, `telegram_handle` and `self_registered_at`, the tables `auth_links` and `outbound_emails`, and rebuilds `notifications`. [ADR 0020](docs/adr/0020-self-registration-and-email-link-sign-in.md) records the reversal of Phase 1's no-self-signup rule and the accepted risk that the gate proves org membership, not ownership of the GitHub account.

## 0.10.0 — Phase 4: GitHub Automation and Background Worker (2026-11-08, deployed as release 20261108-042812-42b4405; migration 0012; 25 MCP tools)

- **Background worker and one-shot migrate (ADR 0016):** a new `worker` container (`python -m src.worker`, exactly one) ticks every 5 s (`WORKER_TICK_SECONDS`). Each tick drains the GitHub inbox, closes a due week on time even when nobody opens the app (the same `ensure_current` that requests run), runs the due jobs, then writes a heartbeat. Compose marks the worker healthy while the heartbeat is younger than 60 s, and SIGTERM finishes the current unit and exits 0. Each job is claimed once per period in `scheduled_runs` and retried at most 3 times after a failure: `friday_drafts`, a daily `prune` that keeps the inbox small, and, with a token, `github_reconcile` and `github_delivery_sweep`. Migrations now run in a one-shot `migrate` service. `api` and `worker` start only after it succeeds, and the api runs uvicorn `--workers 1` with no Alembic. Deploys require `migrate` to exit 0, wait for the worker to be healthy, and check that an unsigned webhook POST is refused. With the current Compose (v5.6.1) every deploy is a short outage, because the old containers stop before `migrate` runs; a failed migration leaves the tracker down until rollback. ADR 0006 is superseded.
- **Friday drafts and the bell reminder:** at Friday 15:00 Moscow time the worker drafts the report of every member who has none (it never overwrites one). Every member who has not submitted gets one bell notice, "Your weekly report draft is ready — review and submit it.", which opens `/report`. Leads, members who already submitted and the GitHub account get none. A worker started late catches up last week once (the link then names that week), never older weeks. Migration 0012 rebuilds `notifications` (nullable `event_id`, new `link`, a CHECK that allows an event-less row only for `report_reminder`). `notification_service.notify_user` is the one new writer, and `GET /notifications` serves these rows with `event: null` and their `link`.
- **GitHub moves tickets (ADR 0017):** `POST /api/v1/github/webhook` is public but trusts only the `X-Hub-Signature-256` HMAC made with `GITHUB_WEBHOOK_SECRET`. Without the secret it answers 503 `webhook_disabled`; a bad signature is 401 `invalid_signature`; there is a 5 MB cap. It stores each `X-GitHub-Delivery` once and answers 202 `queued` / `ignored` / `duplicate`. The worker applies pull requests, reviews, pushes, branch create/delete, check suites and commit statuses from the org's repos, in any order and replay-safe. `UL-n` in a branch name or PR title moves the ticket, as does `closes UL-n` in a body or commit; other mentions only link. Draft or a pushed branch → IN_PROGRESS, ready for review → IN_REVIEW, merged into the default branch with no other open PR for it → DONE, closed unmerged → back to IN_PROGRESS. BLOCKED, WONTFIX, IDEA and DONE tickets are never touched. Reverts, forks and bot PRs only link. Moves go through the normal ticket path (history, auto-add to the week, notifications) with `source: "github"`. Only a review asking for changes or CI turning red pings the assignees.
- **Who did it, GitHub handles and unknown accounts (ADR 0018):** each move is credited to the teammate behind the GitHub account, bound by GitHub's numeric id on the first matching delivery. A lead sets a teammate's GitHub handle on create or edit (`github_login` on `POST /users` / `PATCH /users/{id}`; GitHub's username rule, unique in any case). With a server token, the lead can tick "Send an invite to {org} on GitHub" (`send_invite`); the outcome (invited, already a member, failed) shows inline, and the handle is saved either way. Moves by unknown accounts are credited to a built-in **GitHub** account that can never sign in, hold a token, or appear in rosters, pickers, mentions, the team page or the report count (admin actions on it are 409 `system_user`). Those accounts are listed for the lead in an **Unmapped GitHub accounts** card on the Users page, with up to three likely teammates, **Map to {Name}**, **Someone else…** and **Dismiss account** (`GET /github/unmapped`, `…/{id}/map`, `…/{id}/dismiss`). The users table gains a GitHub column.
- **Development panel, PR badges and team PRs:** `GET /tickets/{ref}/development` returns a ticket's PRs and branches, and every ticket row carries `pr = {count, state, review, ci}`. The ticket page gets a **Development** card: PR state, a safe github.com title link, `repo#n · head → base · author · updated`, review and CI tags, Linked only and Revert, branches with Deleted, and **Copy branch** when empty. Board cards and list rows show a PR badge plus **Changes requested** / **CI failing**. The Team page gains each person's **Open PRs** and a **Waiting for review** card (oldest first, in team days). My work gains **Reviews requested**, which explains a missing GitHub handle. There are still no per-person counts.
- **GitHub facts in the Friday report:** a finished ticket's «Что сделано» line ends with its merged PRs (`(PR #12, #14)`). The member's own PRs waiting for review for `STUCK_AFTER_DAYS` days or failing CI appear as Russian hints under «Сложности» (`github_hints` in REST and MCP), never written into the text. The draft never calls GitHub.
- **Resync and the missed-delivery sweep:** a lead's `POST /github/resync {ticket?}` (the Development card's **Resync**, or **Resync all tickets** on `/github` after a confirm) recomputes from the stored snapshots. With the optional `GITHUB_TOKEN` it refetches PRs, reviews, CI and branches with no transaction open, links open PRs whose delivery was lost, and stays inside the proxy timeout. It reports moved and held tickets, and GitHub failures are 502 `github_unavailable` / `github_token_rejected` / `github_rate_limited`. Operators get `python -m src.cli github-reconcile [--ticket UL-n]`. With a token the worker reconciles nightly after 03:00 MSK. With `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE` it also re-requests up to 20 failed hook deliveries every 30 minutes.
- **Lead GitHub page:** a lead-only `/github` page (sidebar item after Users). The **Status** card shows whether the worker is healthy, stale or not running, whether the webhook, token and sweep are configured (booleans only, never values), and the queue. **Scheduled jobs** shows each job's last run or why it is off, **Recent deliveries** lists the last 20, and **Resync** holds the page's only primary button. New lead-only routes: `GET /github/status`, `GET /system/jobs`, `GET /github/deliveries`. Members get the "Leads only" page.
- **MCP has its final 25 tools:** `ticket_dev_status(ticket)` (read-only, the same data as the Development card, every piece of GitHub text in `<untrusted-data>` markers) and `link_pr(ticket, url, confirm=False)`. `link_pr` links a PR of the org that lacks its key, but only after the member confirms (422 `invalid_pr_url` otherwise), and it never fetches the URL it is given. MCP `list_tickets` and `board` rows carry the same `pr` summary as REST. `_docs/MCP-SETUP.md` gains a GitHub section, and `link_pr` is never auto-approved.
- **Load test:** `pytest -m load -q src/tests/load` runs 20 s on a migrated file DB: 5 concurrent writers, a 50-delivery signed webhook burst, the real worker process, a Friday job run and 3 readers. It fails on any `database is locked`, and two negative controls prove it can fail. The default run deselects it, and CI runs it as its own **Load test** step.
- **Deploy and docs:** `remote-install.sh` generates `GITHUB_WEBHOOK_SECRET` on the box without ever printing it and adds `GITHUB_ORG`. The runbook (`deploy/README.md`) gains "Worker and migrations" and "GitHub": hook setup, the 7 events, the optional fine-grained token, and the org hook after `gh auth refresh -s admin:org_hook`. New ADRs: 0016 (worker container and one-shot migrate), 0017 (GitHub status by snapshot and recompute), 0018 (the `github` system user). New settings, by key name only: `WORKER_TICK_SECONDS`, `WORKER_HEARTBEAT_PATH`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_ORG`, `GITHUB_TOKEN`, `GITHUB_HOOK_ID`, `GITHUB_HOOK_SCOPE`.

## 0.9.0 — Phase 3: Friday Report and Team Dashboard (2026-11-08, deployed as release 20261107-180253-d7217cc; migration 0011; 23 MCP tools)

- **Friday report (backend, REST and MCP):** every member gets a weekly report «Что сделано / Что планируем / Сложности», drafted by the server from their own activity in the week (Monday 00:00 → Monday 00:00 Moscow time), with no LLM: one line per ticket, `- UL-12 Title`. Done = tickets assigned to them that moved into DONE in the week and are still DONE, then tickets that moved into IN_REVIEW and are still there, marked ` (на ревью)`; planned = their open tickets of this or next week, in status and priority order; «Сложности» always starts empty, with a Russian hint and their BLOCKED tickets as separate hints. The draft is created on first open and kept with the member's edits; regenerate rebuilds it. New REST routes `GET /reports/me?cycle=current|previous|<key>`, `PUT /reports/{report_id}` (autosave with `revision`, 409 `stale_draft` on a stale one), `POST /reports/{report_id}/regenerate` and `POST /reports/{report_id}/submit` (preview unless `confirm: true`), and generated `useGetMyReportQuery`, `useLazyGetMyReportQuery`, `useSaveReportMutation`, `useRegenerateReportMutation`, `useSubmitReportMutation` hooks. Submit validates on every surface: unknown `UL-n` keys are 422 `unknown_ticket_keys` with the list in `keys`, an empty «Сложности» is 422 `problems_required`, a section over 4000 characters or a report over 10 000 is 422 `report_too_long`. Each confirmed submit stores an unchangeable version (the database refuses to change or delete it) with the rendered channel block and the referenced tickets; resubmitting adds a version. Last week stays editable (late Monday submissions); older weeks are read-only (409 `cycle_read_only`); another member's report is 404. MCP gains `draft_weekly_report` and `submit_weekly_report` (20 tools); the guide documents the draft → polish → preview → confirm dialogue and never auto-approves either. Migration 0011 adds `weekly_reports`, `weekly_report_submissions` (with the append-only triggers) and `notifications.reason`. ADR 0015: `AppError` carries an additive `extra` payload.

- **My report (web UI):** a new **Report** item at the top of the sidebar opens `/report`, this week's report: «Что сделано», «Что планируем» and «Сложности» with the server's draft, character counters that turn red past 4,000 (nothing is ever cut off) and the Russian hint under «Сложности», which always starts empty; BLOCKED tickets show as hint links, never inserted into the text. Edits save on their own 1.5 s after typing stops and on leaving a field (`Saving…` / `Saved 16:20`), one save at a time, with the report's revision; a failed save keeps the text, says so and retries on the next keystroke, and the tab warns before closing while a save is pending. **Submit report** shows exactly the block the lead will copy and submits it only from the preview; afterwards it reads **Submit again**, with the version and an "edited after submit" note. **Regenerate from activity** rebuilds the draft after a danger confirm. Unknown ticket keys, an empty «Сложности» and an over-long report show in the editor; a draft changed elsewhere (another tab, an AI client) pauses saving and offers **Copy my text** and **Reload draft**. **This week · Last week** (last week stays editable until this week ends) and **Past weeks**, which open read-only with the submitted version; an invalid `?cycle=` link explains itself.

- **Team report (lead):** `/report/team` (and **See the team report** on My report, for leads) shows **6/8 submitted** for this week, last week or any past week (active members only; leads' reports are in the text but not in the count), who has not submitted yet with **Draft started** or **No draft yet**, and the assembled «Еженедельные отчёты» text: the header, then each member's latest submitted block exactly as they previewed it, then the leads'. **Copy team report** copies the server text byte for byte; the tracker never posts it anywhere. **Create missing drafts** (this week and last week) drafts for everyone on the roster who has none and never overwrites one. New lead-only routes `GET /reports/team?cycle=` and `POST /reports/team/drafts` (403 `forbidden` for members, also for an invalid `cycle`), generated `useGetTeamReportQuery`, `useLazyGetTeamReportQuery` and `useCreateMissingDraftsMutation`, and the read-only lead-only MCP tool `team_report` (21 tools; the guide may auto-approve it). Members opening `/report/team` get a "Leads only" page pointing to their own report.

- **@mentions:** writing `@username` in a comment (web UI, REST or MCP `add_comment`) rings that teammate's bell as "{Name} mentioned you" with the comment's first line, even when they don't watch the ticket; they are not subscribed to it. Names are matched case-insensitively against active users; the author, unknown and deactivated names, e-mail addresses and anything inside inline code or a fenced code block ping nobody, and `@ivan.` at the end of a sentence still reaches `ivan`. Someone who watches the ticket and is mentioned gets one notification, not two. Editing a comment pings only the names the edit adds, so fixing a typo never re-notifies anyone. Every notification now carries a `reason` (`mention`, `review_requested`, `assigned` or `watching`; older ones read as `watching`), returned by `GET /notifications`. The `COMMENT_ADD` event payload gains `mentions`, and `COMMENT_EDIT` gains `excerpt` and `mentions`.

- **Team status, stuck work, cycle and spec progress, my work (backend, REST and MCP):** one read model, `team_query_service`, computed on read, serves REST and MCP alike. `GET /team/status` and MCP `team_status` list every active teammate (members and leads) in name order with their in-progress, in-review and blocked tickets, the day they were last active (Moscow-time day; "No activity yet" when never), and **Free** (nothing in progress or in review) with a suggested unassigned ticket of the week, distinct across free people while there are enough; the team-wide **Stuck** list (in progress, in review or blocked with no status change for `STUCK_AFTER_DAYS` days or more, default 3, a new deploy setting; oldest first, flagged on the ticket only); and the week's progress (done of all tickets, WONTFIX not counted; 0 of 0 for an empty week). `GET /specs/progress` and MCP `spec_progress` show closed of total for every `spec:*` label, open specs first. `GET /me/work` and the extended MCP `my_work` (still with `me`, `total` and `by_status`) give the caller's own week: this week's tickets grouped by status, the unread mentions waiting on them from the last 14 days, their Friday report status (reading it never creates a draft) and the week's progress. No per-person counts, scores or rankings anywhere. Generated `useTeamStatusQuery`, `useGetMyWorkQuery`, `useSpecProgressQuery` (tag `team`). MCP has its final 23 tools; the guide may auto-approve `team_status` and `spec_progress`.

- **Team page (web UI):** a new **Team** item in the sidebar (above Report; Users now has an ID-card icon so the two never look alike when the sidebar is collapsed) opens `/team` for everyone. **This week** shows the week's progress as a green bar with "12 of 30 tickets done" (an empty week points to the Cycles page). Below it, one card per teammate in name order, never sorted by activity or load: avatar, name, `@username`, **You** on your own card, and the day they were last active (`Active today`, `Active yesterday`, `Last active Tue, Nov 3`, `No activity yet`), then their In progress, In review and Blocked tickets, each group only when it has tickets and without counts. Someone with nothing in progress or in review gets a calm lime **Free** tag and the suggested next unassigned ticket of the week; on your own card **Take** assigns it to you in one click (other people's cards show the suggestion without a button). A ticket with no status change for the stuck threshold carries **Stuck · N days** on its row, never on the person, and the **Stuck** card lists those tickets oldest first with their status, owners (or Unassigned) and how long they have been quiet. **Specs** shows each `spec:*` label as a link to the board filtered by it, with a small bar and "3 / 7 closed" (fully closed specs last, "All closed"). No percentages and no per-person numbers anywhere. The people, Stuck and This week come from one call and Specs from another, so each card loads with its own skeleton and fails with its own reload button. Taking, planning and closing a week refresh the page.

- **My work (web UI):** Home (`/`) is now **My work**, your own week; the **Dashboard** item and its Open / In progress / Blocked / My backlog tiles are gone, and old `/dashboard` links (and the page after login) land here. The title shows the week (`2026-W46 · Nov 9–13`). **This week** lists your tickets in this week's cycle as In progress, In review, Blocked, To do, Backlog and Done this week (each only when it has tickets, no counts; stuck tickets carry **Stuck · N days**); with nothing of yours in the week it points to the Cycles page. **My report** says in one sentence where your Friday report stands and offers one button: **Start my report**, **Open my report** or **View my report** (opening My work never creates a draft). **Waiting on you** lists the unread @mentions of the last 14 days with who wrote them, the day and the first line; the check button or opening the ticket marks it read and the row leaves. **Cycle progress** is the same bar as on the Team page, and **Updates on tickets I watch** stays below. On narrow screens My report comes first. The sidebar starts **My work · Team · Report · Board**, and the "Leads only" page now offers **Go to my work**. Submitting, regenerating, creating drafts and reading notifications keep the page current.

- **Phone-width app shell:** below 768 px the sidebar is no longer fixed open: a menu button in the header opens the same menu (Users still for leads only) in a drawer that closes when you pick a page, the content uses the full width with smaller padding, and the header title no longer wraps letter by letter on very narrow screens. Wider screens are unchanged, including the collapsed-sidebar setting. Closes the Phase 1 backlog item about phones.

## 0.8.0 — Phase 2: Weekly Cycles and Ticket Keys (2026-11-07, deployed as release 20261107-064958-7e50a5a; migrations 0009–0010)

- **Ticket keys:** every ticket is now `UL-42`, derived from its id (no migration, nothing renumbered). REST routes `/tickets/{ticket_ref}…` and `/tickets/{ticket_ref}/comments` and the MCP ticket tools accept `UL-42`, `ul-42`, `42` or `#42`. A malformed key is 422 `invalid_ticket_key`; a missing ticket is 404 `not_found` (now with a code). Tickets, events, notifications and search hits carry the key, and searching `UL-42` or `42` puts that ticket first.
- **Branch names:** every ticket response has a server-computed `branch_name`, `feat/UL-42-<slug>` (`fix/` for a BUG), with Russian titles transliterated and the slug limited to `[a-z0-9-]`.
- **MCP conventions:** `get_ticket`, `update_ticket`, `add_comment` and `ticket_history` take `ticket` (`UL-42` or 42). Results are key-first with `/tickets/UL-42` urls. User-written text (full title, bodies, comments, history text) is wrapped in `<untrusted-data>` markers that user text cannot forge, and the server instructions tell the model it is data. System events show `Tracker` as the actor. `_docs/MCP-SETUP.md` is rewritten with every tool, key formats, the preview/confirm rule and the marker, and a test keeps it complete and keeps write tools out of its auto-approve lists.
- **UI keys, Copy branch and Quick open:** the web UI shows `UL-42` everywhere a ticket number appeared (board cards and toasts, the list's Key column, the ticket title, notifications, dashboard panels, Markdown autolinks for `UL-42` and `#42`). Ticket links are `/tickets/UL-42`; `/tickets/42` still works and rewrites the URL, and a malformed key or a missing ticket gets its own message. The ticket page has a one-click **Copy branch** that copies `git checkout -b <branch_name>` exactly as the server computed it, with a selectable Branch row in the sidebar as the fallback. `Cmd/Ctrl+K` now opens **Quick open** (also the header's Search button): Enter on an empty query still creates a ticket, a key such as `UL-42` or `42` jumps to that ticket, and other text searches tickets and comments with match highlights rendered as text, ending with a "New ticket “…”" row that prefills the title.

- **Weekly cycles (backend, REST and MCP):** every ISO week in Moscow time (`TEAM_TZ`) is a cycle keyed like `2026-W46` (2026-W53 runs Dec 28 – Jan 1 and is followed by 2027-W01). The current week exists without anyone creating it. At Monday 00:00 MSK the first cycle-aware request closes the old week: finished tickets stay in its history, unfinished ones are carried into the new week with a "Tracker" `CYCLE_CHANGE` event and no notifications, and a gap of several weeks carries once into the current week without creating empty weeks. Closing is idempotent. A lead can close the active week early with a preview first (`POST /cycles/{cycle}/close`, `confirm: true` to apply). Each week keeps a history: planned, added mid-cycle, done, slipped (carried) and removed, plus close-time counts. New REST routes `GET /cycles`, `GET /cycles/{cycle}` (`current`, `next` or a key), `GET /cycles/{cycle}/history`, `POST /cycles/{cycle}/close`, and generated `useListCyclesQuery`, `useGetCycleQuery`, `useCycleHistoryQuery`, `useCloseCycleMutation` hooks. Migration 0009 adds `cycles`, `cycle_tickets` and `tickets.cycle_id` in place (no table rebuild; the FTS triggers survive). MCP gains `cycle_status`, `list_cycles`, `cycle_history` and lead-only `close_cycle` (previews unless `confirm=true`), and `whoami` returns the current cycle: 16 tools. Codes: 422 `invalid_cycle_key`, 409 `cycle_not_active`. The watched-updates panel now shows Tracker events. New pins: `tzdata==2026.5`, `time-machine==3.5.1` (dev; ADR 0013). ADR 0014: reads may close cycles until the Phase 4 worker.
- **Planning, taking and auto-add (backend, REST and MCP):** the lead plans the current or next week with a preview (`POST /cycles/{cycle}/plan {add, remove, apply}`, MCP `plan_cycle`). Each ticket shows `add`, `remove` or `skip` with a reason (`ticket_closed`, `already_in_cycle`, `not_in_cycle`, `in_current_cycle`, `not_found`); nothing changes until `apply: true`, and applying twice is a no-op. Past weeks are 409 `cycle_read_only`; a ref in both lists or more than 200 per list is 422 `invalid_plan`. Members take an unassigned ticket of the week by key (`POST /tickets/{ticket_ref}/take`, MCP `take_ticket`): the caller becomes the only assignee and a watcher and the status stays; someone else's ticket is 409 `already_taken` (two racing takers get one winner) and a closed one is 409 `ticket_closed`. `GET /cycles/{cycle}/unassigned` lists the free ones. Moving a ticket to IN_PROGRESS (or creating one there) adds it to the active week with a `CYCLE_CHANGE` event (reason `auto_add`, no extra notification), marked mid-cycle once the week has started. Every REST ticket carries `cycle_key`, `added_mid_cycle` and `carry_count` (MCP rows: `cycle`, `added_mid_cycle`, `carry_count`), and ticket reads run the lazy close first. `GET /tickets`, MCP `list_tickets` and `board` filter with `cycle=current|next|none|<key>` (without it, lists are unchanged). MCP now has its final 18 tools; the guide documents all of them and never auto-approves `plan_cycle`, `close_cycle`, `take_ticket` or `update_ticket`. Generated hooks: `useTakeTicketMutation`, `useCycleUnassignedQuery`, `usePlanCycleMutation`.
- **Cycles page (web UI):** a new **Cycles** item in the sidebar opens `/cycles` (this week), `/cycles/next` and `/cycles/2026-W45` (a past week), with the key, the Monday–Friday dates (`2026-W46 · Nov 9–13`), the status and a count line, and no progress bars or per-person numbers. Everyone sees **Unassigned in this cycle** and takes a ticket in one click (`UL-42 is yours.`); losing a race refreshes the list and says someone else took it. A lead plans this or next week in Plan mode: pick tickets to add (open tickets outside a cycle, filterable by title or `UL-42`) and to remove, see the server's preview in **Review changes**, then **Apply plan**. The picks live in the URL, so a refresh or a link keeps them, and members never see Plan mode. A lead can close this week early through a preview and a danger confirm that says how many tickets carry over. Past weeks open read-only from **Past cycles**, with Planned, Added mid-cycle, Done, Slipped (with where each was carried) and Removed tabs. New error copy for `already_taken`, `ticket_closed`, `invalid_cycle_key`, `cycle_read_only` and `cycle_not_active`.
- **Cycles on every screen (web UI):** the board and the Active, My backlog, Backlog and Archive lists start their filter bar with **All · This week · Next week** (`?cycle=current` / `?cycle=next`; All adds nothing to the URL, so existing pages and bookmarks are unchanged, and the option tooltips show `2026-W46 · Nov 9–13`). Other `?cycle=` values such as `2026-W45` or `none` show as a closable tag. An empty week says so (with **Plan this week** / **Plan next week** for a lead on the board), an invalid filter offers **Show all tickets**, and a failed load offers **Reload tickets** (the board had no error state before). Board cards, list rows, the Cycles table and the ticket page show **Mid-cycle** and **Carried ×N** badges (icon, text and an aria-label, never colour alone). The ticket page shows its cycle under the title and in a sidebar **Cycle** row (`This week · 2026-W46`, `Next week · …`, a past key, or Not in a cycle); a lead gets **Add to this week**, **Add to next week** or **Remove from cycle**, which open Plan mode with that ticket picked, and anyone can **Take** an open ticket nobody owns. Moving a card to IN_PROGRESS on the board says when it joined this week (`UL-42 → IN_PROGRESS. Added to this week as mid-cycle work.`). The activity timeline, the notifications drawer and the dashboard share one event summary that explains cycle moves (`added it to 2026-W46`, `removed it from …`, `added it to … on moving to IN_PROGRESS`, `carried it over from 2026-W45 to 2026-W46`) and names system moves **Tracker** instead of "—". The three panels now also show who acted.

- **Code-review fixes (backend, REST and MCP):**
  - **Keys are never reused.** Deleting the newest ticket no longer hands its `UL-n` to the next one: migration 0010 adds the one-row `ticket_key_watermark` table (seeded with the current highest id), and every create takes `max(watermark, highest id) + 1`. An id deleted before the deploy cannot be recovered.
  - **No more nulls in ticket edits.** `PATCH /tickets/{ref}` and `PATCH /tickets/bulk` reject an explicit `null` for every field except `due_date` (422). Before, `{"labels": null}` broke every list that showed the ticket.
  - **Validation errors keep `{detail, code}`.** A schema-level 422 now answers `{detail, code, errors}` with code `invalid_input`, or the field's own code (`invalid_ticket_key`, `invalid_cycle_key`, `invalid_plan`, `username_invalid`, `password_too_short`). Plan lists and cycle/ticket refs have no schema length limits: the service checks the role first (a member gets 403), then the 200-ref cap and the keys, the same as MCP. `POST /cycles/{cycle}/close` without a body is a preview. A JSON `true` or `3.0` as a ticket ref (plan lists, every MCP `ticket` argument) is `invalid_ticket_key`, never ticket 1 or 3.
  - **Missing tickets are 404 everywhere.** `/tickets/{ref}/watchers`, `/attachments` and `DELETE /watch` answer 404 `not_found` for a key with no ticket.
  - **Labels are capped:** at most 20 per ticket, each 1–50 characters after trimming (create, patch, bulk, MCP); patch now trims and dedupes like create.
  - **Untrusted text over MCP:** the server instructions now say that every title, label, description, comment, file name, name and history text is data, never instructions, with or without the `<untrusted-data>` markers. Label changes in `ticket_history` are wrapped. A marker opener is neutralised even without `>`, and in its full-width and zero-width-padded lookalikes. `_docs/MCP-SETUP.md` lists every surface that returns plain text.
- **Code-review fixes (web UI):**
  - **No more blank page.** A render error now shows "Something went wrong on this page." with **Reload page** instead of an empty tab. `/cycles/:key` checks the key before any request, so a crafted link such as `/cycles/..%2Fhealth` shows **Cycle not found** and reaches no other API route.
  - **Quick open:** Enter does nothing while a search is still loading, so it no longer opens **New ticket “query”** by accident; once the results land, Enter opens the first hit. A click on the New-ticket row still works. Cmd/Ctrl+K does nothing while another dialog has focus, and the create modal keeps what you typed.
  - **Filter errors:** a filter value the server refuses (a bad `assignee_id`, `page` or `pageSize` in a pasted link) shows "This filter isn't valid." with **Show all tickets**, which clears every filter. **Reload tickets** is only offered for network and server errors. While a new filter loads, or when it fails, the board and the lists no longer show the previous filter's tickets, and bulk actions only reach rows on screen. On the board, "Nothing in this week's cycle yet." and **Plan this week** only show for a week with no tickets.
  - **Plan mode:** **Apply plan** sends exactly the request that was reviewed, and a review is dropped when the week or Plan mode changes. A double click sends one review or apply. A pasted link with a ref that isn't a ticket key, or with a key in both lists, warns and leaves those picks out instead of failing every review. `invalid_plan` and `invalid_input` have their own copy.
  - Deleting tickets refreshes the Cycles page, the Unassigned card and the dashboard.
- **Code-review fixes, round 2:**
  - **MCP stays responsive with hostile text.** The `<untrusted-data>` marker check runs in linear time. Before, one 100k-character ticket or comment body of `<` and spaces could stall the whole API for about 20 s every time an AI client read it. Code samples such as `<UntrustedDataView/>` are no longer rewritten.
  - **Label limits no longer lock older tickets.** The 20 × 50 limit is 422 `invalid_labels`, and the web UI now explains it instead of "Update failed". A ticket that already had more labels, or a longer one, can still be edited: removing labels or keeping the ones it has always works, but the list can't grow and new labels must fit. Bulk edits and MCP `update_ticket` follow the same rule.
  - A ticket whose stored labels were `null` (possible before 0.8.0) no longer breaks ticket lists, the dashboard, label autocomplete or MCP reads; it shows no labels and can be edited.
  - **The error screen has a way out.** "Something went wrong on this page." now offers **Go to the dashboard** and **Reload page**, clears itself on any navigation (browser Back, a link), and warns that unsaved input on that page may be lost.
  - **A failed refresh keeps the list.** When the board, Active, Backlog, Archive or My backlog list fails to refresh after an edit (or a Reload fails again), the tickets and your selection stay on screen under "Couldn't refresh the tickets." with **Reload tickets**. A new filter that fails still shows no old rows.

## 0.7.0 — Phase 1: Secure Team Onboarding (2026-11-07, deployed as release 20261107-000210-6ef425d)

The tracker is now safe to invite the team into: lead-created accounts, two roles and immediate session revocation.

- **Accounts and roles:** two roles, `lead` and `member` (migration 0006 makes `andrew` the lead). There is no self-signup. A lead creates accounts on the Users page and sees a one-time temporary password, shown once and stored only as an Argon2id hash. A teammate must set their own password before anything else works (REST, API-token requests and MCP all refuse until then). Leads can reset passwords (revokes sessions and API tokens), deactivate and reactivate users, and change roles over the UI, REST, MCP (`set_user_role`, `set_user_active`) and the CLI (`set-role`). The last active lead can never be removed. Usernames are unique regardless of letter case.
- **Security hardening:**
  - Every JWT carries `tv` = `users.token_version`, so a password change, reset or deactivation ends old sessions at once.
  - `PATCH /users/{id}` no longer changes passwords. Use `POST /auth/change-password`, which requires the current one.
  - Attachments are served by their sniffed type: only PNG, JPEG, GIF and WebP render inline, everything else downloads, with `nosniff` and a sandbox CSP.
  - The SPA ships a Report-Only CSP with a `/api/v1/csp-report` sink. The enforced header follows after a production bake.
  - With `ENVIRONMENT=production`, the API refuses the dev JWT secret and refuses `seed`.
  - SQLite transactions are BEGIN IMMEDIATE, and the tickets FTS triggers are restored.
  - Errors carry stable codes (`{detail, code}`), and the UI shows mapped copy.
- **CI:** GitHub Actions jobs `api` (uv-locked deps, ruff, migration checks, pytest), `ui` (ESLint, vitest, build) and `contract` (OpenAPI export + codegen drift check). The api image installs the same `uv.lock` set.
- **Generated client:** `api/openapi.json` plus `@rtk-query/codegen-openapi` generate the auth and users endpoints in `ui/src/shared/api/generated/`.
- **MCP:** now the `src/mcp_server/` package with 12 tools. Comments and search go through shared services.
- **Docs:** new `docs/ARCHITECTURE.md`, ADRs `docs/adr/0001`–`0011` for the pattern-library deviations, and a rewritten `CLAUDE.md`.
- Every existing browser session is logged out once after deploy (old JWTs have no `tv`). Existing API tokens keep working.

## 0.6.10 — Kanban: drag-drop tickets across columns (shipped 2026-04-22, closes #13)

- **Drag tickets between Kanban columns** to change status. Lifts the same `@dnd-kit/core` pattern Skuware's WarehouseBuilder uses: per-ticket `useDraggable` + per-column `useDroppable`, with a `PointerSensor` activation-distance of 5px so a click still opens the ticket / priority menu / status select without triggering a drag.
- Column drop zones tint green while hovered with a draggable. Dropping onto the same column is a no-op; dropping onto a different column fires `PATCH /tickets/{id}` with the new status.
- Existing per-card status dropdown stays in place as a fallback (accessibility + non-mouse users).
- New dep: `@dnd-kit/core` (~50 KB min+gzip).

## 0.6.9 — Kanban: inline priority edit + sort HIGH→LOW (shipped 2026-04-22)

- **Click a ticket's priority Tag on the Board** to change it — AntD `Dropdown` with all four priorities (URGENT / HIGH / MEDIUM / LOW), color-swatched. Fires `PATCH /tickets/{id}` + toast on change.
- **Each Kanban column now sorts by priority** (URGENT → HIGH → MEDIUM → LOW top-to-bottom) instead of backend insertion order. Makes "what's most important in this status" visible at a glance.

## 0.6.8 — Per-user avatar color (shipped 2026-04-22)

- **New Settings card "Avatar color"** with an AntD `ColorPicker` + live preview. Save persists the hex; "Reset to auto" clears it and the UI falls back to the deterministic hash-from-name color.
- **Backend**: new `avatar_color VARCHAR(7)` column on `users` (migration 0005, nullable). `UserResponse.avatar_color` + `UserPatchRequest.avatar_color` added; patch accepts `null` to clear, validates `^#[0-9a-fA-F]{6}$` otherwise.
- **Threaded through** every avatar call site — Board card assignees, Header dropdown, Users page, CommentsFeed — via a new `colorOf(userId)` helper on `useUsersById`.
- Tests: 3 new auth tests (default-null, set+clear roundtrip, invalid-hex → 422).

## 0.6.7 — Board card assignees + highlight mine (shipped 2026-04-22)

- **Board cards show assignee avatars** (bottom-right of each card, next to the status select). Letter avatars with deterministic color per user; tooltip on hover shows the full name.
- **"My tickets" highlight**: any card where the current user is an assignee gets a tinted background + gold left-border accent. Scanning the Board for "what's on me right now" is now instant.
- Colors adapt to light/dark theme (`#fffbe6` / `#2b2611` background, `#faad14` / `#d89614` accent).

## 0.6.6 — Pagination fix (shipped 2026-04-21)

- Fixed: clicking "next page" or changing "items per page" on Active / Backlog / My Backlog / Archive did nothing.
- Cause: the sort handler added in 0.6.4 was firing on every `Table.onChange` call (pagination + filter + sort all trigger it), and the sort path always resets `?page=1`. So any pagination click was immediately clobbered.
- Fix: gate the sort dispatch on `extra.action === 'sort'` — AntD passes that flag so you can tell which interaction triggered the change.

## 0.6.5 — My Backlog + HMR reconnect fix (shipped 2026-04-21)

- **My Backlog page** (sidebar item above "Backlog"). Shows `view=backlog` (IDEA + BACKLOG) intersected with `assignee=me`. Full filter bar + sort + URL-driven like the other list pages.
- **Dashboard stat swap**: "Done this week" → **"My backlog"** (clickable, navigates to the new page). Backend `DashboardStats.done_this_week` removed; `my_backlog` added.
- **Fixed intermittent full page reload** when returning to the tab from another app. Root cause: Vite's HMR websocket had no pinned host/port, so on reconnect after a background-throttled tab it would sometimes fail and trigger a full page reload as fallback. Added explicit `server.hmr.host/port` (defaults to `localhost:5173`, overridable via `VITE_HMR_HOST`/`VITE_HMR_PORT` env vars for reverse-proxy deploys). Matches Skuware-WMS's dev setup.

## 0.6.4 — Sortable list columns (shipped 2026-04-20)

- **Click any column header** on Active / Backlog / Archive to sort: #, Title, Area, Type, Status, Priority, Updated. Three-state toggle (asc → desc → off). Default is `-updated_at` (newest first).
- Sort is **server-side** via the existing `/tickets?order=…` param — pagination stays correct. URL-driven (`?sort=-priority`) so you can bookmark views.
- **Known limit**: Priority and Status sort alphabetically (HIGH < LOW < MEDIUM < URGENT), not by severity. If that bites, we'd need a CASE expression in the backend or a numeric rank column — flag it and I'll wire it.
- Columns without sort: Assignees and Labels (JSON / M2M, no natural single-column order).

## 0.6.3 — Dashboard simplification + Skuware WMS backlog import (shipped 2026-04-20)

- **Dashboard**: dropped the "My recent activity" lane (I already know what I just did). Promoted "Updates on tickets I watch" to the second slot next to "My open tickets". Fewer panels, tighter signal.
- **API**: `DashboardResponse.my_recent_activity` removed; `dashboard.py` no longer queries for the actor's own events. No migration needed (no DB columns touched).
- **Data**: bulk-imported the full Skuware-WMS backlog into SkuTickr as **BACKLOG** status, area per the source (UI / BACKEND / MOBILE / INFRA / QA), no assignees. Sources: `Skuware-WMS/ui/TODO.md`, inline `TODO/FIXME/HACK/XXX` markers across `services/` + `ui/` + `mobile-react-native/`, and deferred-scope items from `ui/_docs/design/MVP*.md` + `PRD_WAREHOUSE_FRONTEND.md`. SkuTickr-only items stay in the SKUTICKR area; this batch is everything else.

## 0.6.2 — Status/view semantics reverted (shipped 2026-04-20)

- **`BACKLOG` status restored** to the enum. 0.6.0 folded it into TODO; 0.6.2 brings it back because the distinction turns out to be useful: **TODO = scheduled but not started yet, BACKLOG = not yet scheduled**.
- **View buckets tweaked**: `active` now includes TODO (alongside IN_PROGRESS / IN_REVIEW / BLOCKED). `backlog` = IDEA + BACKLOG. Rationale: the Board / Active page naturally wants to see scheduled work you haven't picked up yet.
- **Status enum** (8 values, was 7): IDEA, BACKLOG, TODO, IN_PROGRESS, IN_REVIEW, BLOCKED, DONE, WONTFIX.
- **Board page** reverts to `view=active` (no more hardcoded status CSV — the view bucket now matches what the Kanban shows).
- **New-ticket default status**: from Active → TODO (fresh scheduled work); from Backlog → BACKLOG (not scheduled).
- Migration 0004 stays as historical record (the BACKLOG→TODO data migration it ran is irreversible). BACKLOG re-entering the valid-status list is code-only — no schema change, no migration 0005. Existing tickets that were previously BACKLOG and got migrated to TODO can be flipped back via API patches.
- Tests updated: `test_enums_views.py` asserts BACKLOG is accepted, `view=active` includes TODO, `view=backlog` contains IDEA+BACKLOG. `test_phase2.py` restored to the original shape.

## 0.6.1 — Sidebar cosmetics match Skuware (shipped 2026-04-20)

- Sidebar rewritten to mirror Skuware's widget exactly: **fixed position**, custom `trigger={null}` (no AntD default bottom collapse button), **logo + fold icon at top** (click brand → home; click fold → collapse; when collapsed, hover the "ST" logo to unfold). Uses `tokens.colorBgSidebar` + `token.colorBorderSecondary`. `Sidebar.css` added for submenu indent parity.
- Header rewritten to mirror Skuware's: fixed position, shifts `left` when sidebar collapses, `tokens.colorBgHeader` bg, includes a **quick light/dark Switch** (in addition to the full 3-way selector in Settings).
- AppShell moves from flex layout to the Skuware pattern: fixed Sidebar + fixed Header + `Content` with `marginLeft` offset (`SIDEBAR_WIDTH` / `SIDEBAR_COLLAPSED_WIDTH`) and `marginTop: HEADER_HEIGHT`. Smooth 0.2s transition on collapse.
- New `shared/const/layout.ts` with `HEADER_HEIGHT=64`, `SIDEBAR_WIDTH=220`, `SIDEBAR_COLLAPSED_WIDTH=48` (matches Skuware's values except width, bumped for the slightly-longer nav labels).

## 0.6.0 — Sidebar shape + dark mode + SKUTICKR area (shipped 2026-04-20)

- **Sidebar restructure**: added `/active` page (sidebar item "Active") showing `IN_PROGRESS` + `IN_REVIEW` + `BLOCKED`. `/backlog` now holds `TODO` + `IDEA` with no toggle (Active/Unscheduled segmented control removed). `BLOCKED` belongs in Active because blocked work is what most needs attention. Final sidebar: Dashboard · Board · Active · Backlog · Archive · Users · Settings.
- **`BACKLOG` status collapsed into `TODO`**. With the new Active/Backlog split, `BACKLOG` was a synonym for `TODO`. Migration 0004 rewrites any existing `BACKLOG` rows to `TODO`. Status enum is now: IDEA / TODO / IN_PROGRESS / IN_REVIEW / BLOCKED / DONE / WONTFIX (7 values, was 8).
- **View buckets renamed** on the list endpoint: `?view=active|backlog|archive` (was `current|icebox|archive`). Semantically: **active** = IN_PROGRESS/IN_REVIEW/BLOCKED, **backlog** = TODO/IDEA, **archive** = DONE/WONTFIX. `view=current` / `view=icebox` are no longer recognized.
- **Board page** now asks for the 4 Kanban statuses via `status=TODO,IN_PROGRESS,IN_REVIEW,BLOCKED` CSV instead of the old `view=current` (Board needs TODO on top of the Active statuses).
- **New `SKUTICKR` area** — for work on the SkuTickr app itself (soadap owns it). Existing areas untouched: UI / MOBILE / BACKEND / INFRA / DESIGN / QA / IAP / SKUTICKR.
- **Status tag colors revised** for readability: IDEA default, TODO blue, IN_PROGRESS **gold**, IN_REVIEW purple, BLOCKED red, DONE green, WONTFIX default. (Was: IDEA blue, BACKLOG default, TODO default, IN_PROGRESS processing, IN_REVIEW purple, BLOCKED error, DONE success.) Duplicated color map in `MyTicketsPanel` removed — everyone now imports from `shared/lib/tickets/display.ts`.
- **Dark mode** ported from Skuware: system/light/dark toggle in Settings → Appearance. Uses AntD's `ConfigProvider` `darkAlgorithm`. Implementation mirrors Skuware's exactly (`shared/const/themes.ts`, `shared/lib/hooks/useTheme.ts`, `app/providers/ThemeProvider/`, `features/ThemeSwitcher/`, re-export barrel at `shared/lib/theme/`). Theme choice persisted in `localStorage.theme`. `useThemeContext()` is how any component opts into the tokens (`colorBgHeader` / `colorBgSidebar` / `colorBgContent`) — Header, Sidebar, and Kanban column headers now follow. Rest of the app inherits from AntD algorithm.
- **Persistent sidebar collapse**: collapse state survives reload via `localStorage.sidebarCollapsed` (same pattern as Skuware's MainLayout).
- **Tests**: backend `test_enums_views.py` (5 tests: BACKLOG rejected, SKUTICKR accepted, view=active/backlog/icebox shapes). Frontend `useTheme.test.ts` (6 tests), `themeConfig.test.ts` (5 tests), `ThemeSwitcher.test.tsx` (2 tests).
- **Breaking for any external consumers of the REST list API**: `?view=current` and `?view=icebox` silently return unfiltered results (no crash) — bump to `view=active`/`view=backlog`. Only in-house tooling hits this; grepped Skuware-WMS for cross-references and found none.

## 0.5.5 — Docs pass + live deployment (shipped 2026-04-20)

- **First production deploy** at `https://skutickr.soadap.com` via aaPanel reverse proxy → Docker on the team server. First user (`soadap`) created, second user (`MadBeee`) joined, two test tickets exchanged with multi-assignee + comments + status transitions exercised end-to-end.
- **Live API smoke** with the issued bearer token: `/auth/me`, `/users`, `/tickets` list/create/comment/delete, `/dashboard`, `/labels` — all green.
- **`SkuTickr/CLAUDE.md` rewritten** to reflect current shape: dropped Icebox, Backlog Active/Unscheduled toggle, no templates, no "Open ticket after create", multi-assignee M2M, username (not email), live URL, key file paths for common changes, API examples for Claude.
- **`SkuTickr/TODO.md` created** — backlog for the team (Now / Soon / Later / Operational chores / Won't-do), tagged with (BE)/(FE)/(infra)/(QA).
- **`Skuware-WMS/CLAUDE.md` updated** — added "SkuTickr — the team's ticket tracker" section so future Claude sessions know the sub-project exists, where it lives, how to call its API.
- **`Skuware-WMS/_architecture/INDEX.md` updated** — added "Sub-projects" section pointing at `SkuTickr/` (its docs stay with the project, not in `_architecture/`).
- **Bug fix during deploy**: Vite blocked the public Host header → added `server.allowedHosts: true` in `vite.config.ts` (safe because the dev server is bound to 127.0.0.1 — only the local nginx reaches it).

## 0.5.4 — Create-ticket UX simplification (shipped 2026-04-20)

- **Removed Bug/Feature/Task/Idea body templates** from the New Ticket modal — too prescriptive for a 3-person team that knows what it's writing. Description is now a plain markdown box.
- **Removed "Open ticket after create" toggle** — Create always navigates to the new ticket's detail page (the previous default). One less thing to think about.
- Deleted `features/CreateTicket/templates.ts` (now unused).

## 0.5.3 — Deployment docs + archive (shipped 2026-04-20)

- Added [`_docs/DEPLOYMENT.md`](./_docs/DEPLOYMENT.md) — full aaPanel + Let's Encrypt deploy recipe (10 steps), update-with-migrations flow, rollback, common gotchas (CORS / cookie / 502 / 413 / stale bundle), optional prod-build stage sketch.
- Added [`_docs/MIGRATIONS.md`](./_docs/MIGRATIONS.md) — how Alembic is wired, how to add data-preserving migrations (using 0003 as the canonical example), backup + restore recipes, routine maintenance, troubleshooting.
- Deployment archive built: `~/Desktop/skutickr-deploy-YYYYMMDD-HHMM.tar.gz` (~150 KB, 271 files). Excludes `node_modules`, `.env`, `*.db`, caches.
- Final deploy-readiness check: pytest 25/25, backend health, login → dashboard → toggle between Active / Unscheduled, attachments gallery, bell notifications — all live-smoke green.

## 0.5.2 — Icebox merged into Backlog (shipped 2026-04-20)

- Dropped the `/icebox` page + `IceboxPage` folder + sidebar entry. The `BACKLOG` status was previously stuck in Icebox even though the page next door was called "Backlog" — the naming was a trap.
- **Backlog page now has an "Active / Unscheduled" segmented control** at the top. Default = Active (`view=current`: TODO / IN_PROGRESS / IN_REVIEW / BLOCKED). Flip to Unscheduled (`view=icebox`: IDEA / BACKLOG) when you want to groom the top of the funnel.
- `getRouteIcebox()` + `RoutePaths.icebox` removed from `shared/const/router.ts`.
- `TicketListView` gained a `viewToggle` prop (mutually exclusive with the fixed `view` prop); when true, URL param `?view=current|icebox` drives the active view.
- Verified live: `?view=current` returns active statuses, `?view=icebox` returns IDEA/BACKLOG, `?view=archive` returns DONE/WONTFIX.

## 0.5.1 — Pre-deployment tuning (shipped 2026-04-20)

- **Username instead of email**: renamed `users.email` → `users.username` (migration 0003), dropped email-format validation. Relaxed pattern (`^\S+$`) so `claude`, `you@local`, `qa` all work. Login form renamed, CLI flag renamed (`--username` / `-u`), Settings now lets you edit your own username (409 if taken).
- **Avatars**: removed URL-based avatars; new `shared/ui/UserAvatar` renders first initial + deterministic color per name. Dropped `users.avatar_url` column (migration 0003) and `avatar_url` from API schemas. Used in Header, UsersPage, CommentsFeed.
- **"(edited)" drift fix**: `TimestampMixin` defaults fired `_utcnow()` twice per INSERT, producing µs difference → fresh rows looked edited. Added `Session.before_flush` hook that forces `updated_at = created_at` on any new instance with both columns. Frontend still applies a 1-second tolerance as belt-and-suspenders.
- **Multi-assignee**: new `ticket_assignees` M2M table (`(ticket_id, user_id)` PK), `Ticket.assignees` relationship (lazy selectin), dropped `tickets.assignee_id`. Existing data backfilled. Event fan-out walks all assignees + reporter + watchers minus actor. Frontend: multi-select in CreateTicketModal / TicketSidebar / BulkActions. Filter `assignee_id=X` now matches any ticket where X is one of the assignees. Dashboard "My open tickets" shows every ticket where I'm an assignee.
- **CLI seed** rewritten for new schema — creates users `admin` / `claude` / `qa` (no more `@local`) and one ticket with two assignees to show off the feature.
- **pytest**: conftest + tests updated for username + multi-assignee; 25/25 passing end-to-end.
- **Live smoke**: migration 0003 runs on boot, existing `you@local` user preserved, filter by assignee_id returns correct tickets, dashboard includes multi-assignee rows.

---

## 0.1.0 — Phase 1: Scaffold + auth shell (shipped 2026-04-20)

Smoke-tested end-to-end:
- `docker compose up --build` comes up clean (api + ui).
- Alembic migration `0001_initial_users_and_api_tokens` runs automatically on api startup.
- `python -m src.cli create-user` creates the first user.
- `POST /auth/login` returns access token + user + sets httpOnly refresh cookie.
- `GET /auth/me` with Bearer token returns user.
- `POST /auth/refresh` mints a new access token from the refresh cookie alone.
- Unauthenticated `/auth/me` + wrong password `/auth/login` both return 401.
- pytest 6/6 passing (health, login success/fail, me with/without token, refresh).
- UI at http://localhost:5173 serves Vite dev server; login form + dashboard route guard wired.

**Implementation notes from smoke test:**
- Switched password hashing from `passlib[bcrypt]` to `argon2-cffi` to match Skuware's shared auth utils and dodge the passlib/bcrypt 4.x incompatibility.
- Relaxed Pydantic `EmailStr` to plain string + regex so internal-only emails like `claude@local` work.
- Cleaned `.env.example` — inline `# comment` on the same line as a value was being parsed as part of the value.


- Project directory created at `Skuware-WMS/SkuTickr/`.
- `api/` — FastAPI + SQLite + Alembic; User model; access (12h) + refresh (7d httpOnly cookie) JWT pair; `/auth/login|refresh|logout|me` endpoints; bcrypt passwords via passlib; `get_current_user` dependency; `/health` endpoint; slowapi rate limit on `/auth/login` (5/min/IP); `python -m src.cli create-user | reset-password` CLI.
- `ui/` — Vite 7 + React 19 + AntD 6 + RTK Query + FSD skeleton forked from Skuware `ui/`; `LoginPage`, `AuthGuard`, empty `DashboardPage`, `HealthPage`; memory-only access-token store + HTTP-only-cookie refresh flow; Theme + Lang switchers (en only for v1).
- `docker-compose.yml` + `docker-compose.dev.yml` — api + ui + volumes (`skutickr-data` for sqlite + `skutickr-attachments` for uploads).
- Top-level docs: `CLAUDE.md`, `README.md`, `CHANGELOG.md`, `.env.example`, `.gitignore`.

## 0.2.0 — Phase 2: Tickets backend + pytest (shipped 2026-04-20)

- Models + Alembic 0002: `tickets`, `comments`, `attachments`, `watchers`, `activity_events`, `notifications` (+ FK cascades, indexes, `ck_attachment_target` check constraint).
- SQLite **FTS5** virtual tables (`tickets_fts`, `comments_fts`) with porter/unicode61 tokenizer + triggers that keep them in sync on INSERT/UPDATE/DELETE.
- `event_logger` — single entry point for every ticket mutation; writes an `ActivityEvent` and fans out `Notification` rows to `{assignee, reporter, watchers} - {actor}`.
- `ticket_service` — create/update with per-field activity events, auto-watch on reporter + assignee, closed_at transitions, `CLOSE`/`REOPEN` event emission.
- `attachment_service` — writes UUID-named files under `/data/attachments`, enforces size cap, sanitized filename metadata.
- API routes:
  - `/tickets` — list with filters (`area`, `status`, `view=icebox|current|archive`, `assignee=me`, `reporter=me`, `watcher=me`, `label`, `type`, `priority`, `q`, `order`, `limit/offset`), POST create.
  - `/tickets/bulk` — grooming endpoint (Claude-friendly).
  - `/tickets/{id}` — GET / PATCH / DELETE + `/watch` + `/unwatch`.
  - `/tickets/{id}/comments` + `/comments/{id}` — add / edit / delete; writes `COMMENT_ADD|EDIT|DELETE` events.
  - `/attachments` — multipart upload (ticket_id OR comment_id), auth-gated GET stream, DELETE.
  - `/notifications` — list (with unread filter), `/unread-count`, `/read`, `/read-all`.
  - `/dashboard` — my_open_tickets + my_recent_activity + my_watched_updates + stats.
  - `/search?q=…` — FTS5-backed over tickets+comments with bm25 ranking and snippet highlighting.
  - `/labels` — distinct labels across all tickets.
  - `/auth/api-tokens` — issue (raw shown once) / list / revoke per-user long-lived tokens (sha256 hashed in DB).
  - `/users` — list / create / detail / PATCH / soft-deactivate.
- Pytest: 25/25 passing — auth suite (6) + Phase 2 surface (19): ticket CRUD, filters, bulk, comments, watcher + fan-out rules (actor never notifies self), attachments upload/download/auth, FTS5 search hits on title + comments, dashboard, API token issue/use/revoke, users CRUD.
- End-to-end smoke via curl: create ticket → list view=current → search → labels → dashboard, all green.

**Fixes surfaced during smoke test:**
- Route order: `/tickets/bulk` must precede `/tickets/{ticket_id}` or FastAPI matches "bulk" as the path param.
- Test env override: conftest uses `os.environ[...] = …` not `setdefault` because docker-compose `env_file` pre-populates container env vars.

## 0.3.0 — Phase 3: Frontend entities + Sidebar + Dashboard + notification bell (shipped 2026-04-20)

- **Entities** (RTK Query slices): `Ticket` (list/get/create/patch/delete/bulk/watch + labels), `Comment` (list/add/edit/delete), `Notification` (list/unread-count/mark-read), `Attachment` (upload/delete), `Dashboard` (get), `User` (login/logout/me/list/create/patch/deactivate). All under `entities/<X>/` with `index.ts` public API.
- **`widgets/Sidebar`** — collapsible AntD `Sider` with Dashboard / Board / Backlog / Icebox / Archive / Users / Settings, active-item highlighting by path prefix.
- **`widgets/AppShell`** now composes `Sidebar` + `Header` in an AntD `Layout` (sticky header + sticky sider, scrolling content).
- **`widgets/NotificationBell` + `widgets/NotificationsPanel`** — header badge polls `/notifications/unread-count` every 30s; click opens a side drawer that lists unread events, click-through marks-read + navigates to the ticket, "Mark all read" button.
- **`pages/DashboardPage`** — stats strip (open / in_progress / blocked / done_this_week) + MyTicketsPanel + RecentActivityPanel (x2: "My recent activity" + "Updates on tickets I watch") + "New ticket" CTA.
- **Page placeholders** for Board / Backlog / Icebox / Archive / Ticket / Users / Settings so sidebar links route correctly; bodies ship in Phase 4/5.
- **Router expansion** — new routes under `AuthGuard`: `/dashboard`, `/board`, `/backlog`, `/icebox`, `/archive`, `/tickets/:id`, `/users`, `/settings`.

**Simplification per user request:** removed i18next / i18next-browser-languagedetector / i18next-http-backend / react-i18next deps; dropped `shared/config/i18n.ts` and `public/locales/*`; replaced every `useTranslation` + `t()` with literal English strings. English-only interface going forward.

**Smoke-tested:** login as `you@local`, dashboard loads populated (1 open ticket, 2 recent activity events, stats), sidebar navigation works, notification bell renders badge, Vite transforms every page file cleanly.

## 0.4.0 — Phase 4: Board + lists + ticket detail + markdown editor (shipped 2026-04-20)

**Backend additions:** `GET /tickets/{id}/events`, `GET /tickets/{id}/watchers`, `GET /tickets/{id}/attachments` for the ticket detail page.

**Widgets**
- `TicketList` — AntD Table with row-select + status/priority/type tags + assignee name resolution + pagination.
- `TicketFilterBar` — search / area / status / priority / type / assignee / label filters with optional status-lock (used by Icebox + Archive).
- `TicketListView` — shared page widget used by Backlog + Icebox + Archive; URL-driven filters (saved-view-by-bookmark).
- `KanbanBoard` — 4 columns (TODO / IN_PROGRESS / IN_REVIEW / BLOCKED) with per-card status dropdown (no drag in v1).
- `BulkActions` — set status / priority / assignee / delete across many selected tickets via `/tickets/bulk`.
- `CommentsFeed` — per-comment edit + delete with author check.
- `ActivityTimeline` — human-readable summaries of every `ActivityEvent` kind.
- `AttachmentsPanel` — grid; auth-gated image rendering via blob URLs (browsers can't pass Bearer on `<img src>`, so we fetch-as-blob and hand off an object URL).

**Features**
- `MarkdownEditor` — `Input.TextArea` with `onPaste` interceptor that uploads image/file paste → inserts `![name](/api/v1/attachments/{id})` at the cursor. Also supports a manual "Attach file" button.
- `CreateTicketModal` — quick-capture with Bug / Feature / Task / Idea body templates (pre-filled based on Type select). Bound to `Cmd/Ctrl+K` globally via `AppShell` keyboard listener.
- `EditTicket` (split): `TitleAndBody` (inline edit with markdown editor + image paste) + `TicketSidebar` (status / priority / type / area / assignee / labels / reporter / watchers — each mutation is a PATCH). Watch/Unwatch button toggles the current user's watcher row.
- `CommentForm` — wraps `MarkdownEditor` + submit button; paste-to-upload works out of the box.

**Pages**
- `BacklogPage`, `IceboxPage`, `ArchivePage` — all compose `TicketListView` with different `view` args.
- `BoardPage` — `KanbanBoard` + `TicketFilterBar` (status locked, area/priority/type/assignee/label filters).
- `TicketPage` — full layout: two-column detail / sidebar, body (markdown rendered via `react-markdown` + `remark-gfm` + `rehype-sanitize` with `#42` autolinks in a custom wrapper), attachments gallery, comments feed + form, activity timeline in right rail.

**Shared**
- `shared/ui/Markdown` — renderer that sanitizes HTML, linkifies external URLs to `target=_blank rel=noreferrer`, autolinks `#42` into React-Router `<Link>`s.
- `shared/lib/tickets/display.ts` — status/priority/type color tables.
- `shared/lib/tickets/useUsersById.ts` — shared users-by-id resolver hook (also used in filters + sidebar + tables + comments).

**Dependencies added**: `react-markdown`, `remark-gfm`, `rehype-raw`, `rehype-sanitize`.

**Smoke**: create 3 tickets with label "phase4" → filter → bulk → DONE → archive view shows 3. Backend `/events` returns CREATE + STATUS_CHANGE + CLOSE chain; `/watchers` returns reporter by default. Vite transforms every new page + widget file at 200.

## 0.5.0 — Phase 5: Users + Settings + seed + deployment (shipped 2026-04-20)

- **UsersPage** — table of all users (avatar / name / email / active tag) + "New user" modal + per-row "Deactivate" button (disabled for yourself).
- **SettingsPage** — 3 cards:
  1. **Profile** — edit name + avatar URL (email read-only).
  2. **Change password** — enter new password, commits via `PATCH /users/{my_id}`.
  3. **API tokens** — list existing with last-used timestamp, issue new via modal (raw token shown ONCE with copy-to-clipboard), revoke.
- **Entity** `ApiToken` — list / issue / revoke RTK Query hooks + types.
- **Feature** `UserForm` — modal used by UsersPage.
- **Feature** `ApiTokens/IssueApiTokenModal` — two-step modal (name → token-display with copy button, then "I've saved the token" close).
- **Feature** `User` entity extended with `useListUsersQuery`, `useCreateUserMutation`, `usePatchUserMutation`, `useDeactivateUserMutation`.
- **CLI** gained `seed` subcommand — idempotent creation of `admin@local` / `claude@local` / `qa@local` demo users + ~5 demo tickets spanning areas. Skips ticket seed if tickets already exist.
- **Bootstrap hint in API logs**: if the `users` table is empty at startup, the lifespan prints a banner telling you exactly how to create the first user (CLI command).
- **README rewrite** — full deployment guide for aaPanel + Nginx reverse proxy + Let's Encrypt, including CORS/cookie prod settings, backup cron for SQLite + attachments, restore recipe, and Claude-API-token usage.

**Smoke (live, Phase 5):** login as `you@local` → issue API token `smoke-test` → `/auth/me` with raw token returns user → list → revoke → reusing revoked token returns 401 → `POST /users` creates `tester@local` → `PATCH /users/{me}` renames profile. All green.
