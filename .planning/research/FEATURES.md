# Feature Research

**Domain:** Lean internal team task tracker for one 9-person dev team. Weekly cycles, GitHub-driven status, an auto-drafted Friday report, MCP/API-first.
**Researched:** 2026-11-06
**Confidence:** MEDIUM overall.
- HIGH/MEDIUM for competitor behaviour. Linear, GitHub, Plane and Atlassian behaviour was read from their official docs.
- MEDIUM for GitHub webhook semantics, from the official docs.
- LOW/MEDIUM for report and dashboard "best practice". That comes from practitioner and vendor blogs, so it is opinion, not data.

Scope reminder from PROJECT.md:
- Fixed status flow `IDEA / BACKLOG / TODO / IN_PROGRESS / IN_REVIEW / BLOCKED / DONE / WONTFIX`.
- No configurators, custom fields, points, velocity, burndown or epics.
- Every ticket action takes 1–2 clicks.
- Every mutation goes through `ticket_service` and `log_event`.
- MCP and REST come first; the web UI must also be complete.
- Members use weak or open models (DeepSeek, Qwen, GLM, local) through Cline, Roo, OpenCode and Zed.

---

## How the reference tools actually behave (findings that drive the recommendations)

### Cycles and iterations: start, end, carry-over

| Tool | Start/end | Unfinished work at end | Extras we should NOT copy |
|---|---|---|---|
| **Linear cycles** | Repeating schedule of 1–8 weeks. Starts at 00:00 team time on a chosen weekday. Up to 15 upcoming cycles are auto-created. "Start cycle today" closes the current cycle early. | **Automatic rollover.** Open issues move to the next cycle. Backlog, triage, canceled and completed issues stay. "There is no way to keep unfinished issues in a closed cycle." | Optional cooldowns. A capacity dial based on "velocity of the previous three completed cycles". Effort/scope graphs, saved as snapshots at close. |
| **Linear auto-add** | n/a | Started or completed issues with no cycle are added to the current cycle automatically. | n/a |
| **GitHub Projects iterations** | An iteration field with any duration. Three iterations are auto-generated. Breaks can be inserted. | **No automatic carry-over.** You manually "Move items to…" from the group header. | Built-in workflows, on by default: *Item closed → Done* and *Pull request merged → Done*. |
| **Plane cycles** | Start and due dates; draft if neither is set. State (draft/upcoming/active/completed) comes from the dates. No overlap by default. | **Manual transfer**, allowed once per cycle, on free tiers. Auto-rollover and auto-scheduling (1–3 upcoming cycles) are Business-tier only. Completed and cancelled items stay behind. | Burn-down and build-up charts (Pro). Estimates in points or hours. |
| **Shortcut / Height / Huly** | Not verified. Height shut down in September 2025, so don't use it as a reference. | — | — |

**Takeaway:**
- The best-liked model, Linear's, has three parts:
  - a fixed recurring schedule, so nobody "starts" a sprint;
  - automatic rollover of open work;
  - auto-add of started work, so unplanned work still shows up in the cycle.
- Everything that makes cycles feel like Scrum is a bolt-on we skip: capacity, velocity, cooldowns and burndown.
- GitHub's and Plane's manual carry-over is what people complain about. Work gets stranded in old iterations.

### GitHub ↔ ticket linking and auto-status

| Behaviour | Linear | GitHub native (issues/Projects) | Recommendation for UL-n |
|---|---|---|---|
| Link sources | Issue ID in the branch name, PR title or PR body. Commits need a magic word plus the ID and a commit-linking toggle. **Magic words in PR comments are ignored.** | Keywords in the PR body or commit message, PR to the **default branch only**. Up to 10 manual links per PR. | Scan branch name, PR title, PR body and commit messages. Ignore comments. |
| Closing words | close, fix, resolve, implement, complete, and their variants. | close, closes, closed, fix, fixes, fixed, resolve, resolves, resolved. Colons and any case are fine. | Default to **closing**. A key in the branch, title or body means "this PR completes UL-n", because the team won't reliably type magic words. |
| Non-closing words | ref, references, part of, contributes to, toward(s). These move status but don't close on merge. "relates to" links with no status change. | n/a | Support `part of UL-n` and `ref UL-n` as non-closing. That's one regex and costs nothing. |
| Opt-out | "skip UL-n" or "ignore UL-n" blocks the link. | n/a | Optional (P3). |
| Draft PRs | A separate "PR drafted" automation, configurable per team. | n/a | Draft open means link and IN_PROGRESS, **not** review. `ready_for_review` → IN_REVIEW. `converted_to_draft` → back to IN_PROGRESS. |
| Status steps | Configurable per team: drafted, opened, review requested, ready for merge, merged. Defaults are In Progress on open and Done on merge. Per-target-branch regex rules exist. | Merge to the default branch closes the issue. The Projects workflow sets Done. | **Hard-coded, no configurator:** branch or draft → IN_PROGRESS, ready PR → IN_REVIEW, merged to default branch → DONE. |
| Multiple PRs per ticket | Status changes "only when the final linked PR reaches the required state". The doc's example: both PRs must merge. | Any closing PR that merges closes the issue. | Linear's rule: DONE only when **no closing PR is still open** and at least one has merged. |
| Closed without merge | Not documented. | Nothing happens. | If no other linked PR is open, go back to IN_PROGRESS (PROJECT.md decision). Never go below IN_PROGRESS automatically. |
| Reverted merge | Not documented. Linear doesn't reopen. | Nothing happens. The issue stays closed. | **Do not auto-reopen.** Detect the revert, flag "reverted" on the Development panel, and notify the assignees. See the pitfall below. |
| Ticket completed by hand | Completing an issue does not close its PRs. Cancelling an issue closes linked PRs. | n/a | Never write back to GitHub in this milestone. |
| Linkback | Bot comment on the PR with the issue title (needs an App). | Autolink references for private repos may need a paid plan (unverified). | Defer write-back (Tier 3 in the team plan). |

GitHub webhook facts that shape implementation (official docs):
- `pull_request` actions include `opened`, `converted_to_draft`, `ready_for_review`, `review_requested`, `synchronize`, `edited`, `closed` and `reopened`. `closed` carries `merged: true/false`.
- `pull_request_review` has the actions `submitted`, `edited` and `dismissed`. The review state (approved, changes_requested, commented) is inside the payload.
- `check_suite`: org and repo webhooks only receive `completed`. `workflow_run` has `requested`, `in_progress` and `completed`.
- `push`: the commits array holds at most 2048 commits. No event fires for tags when more than 3 tags are pushed at once.
- `create`: not delivered when more than 3 tags are created at once.
- Payloads over 25 MB are not delivered.
- **PR title and body edits arrive as `edited`.** A key added after opening must link at that point.

### MCP servers of existing trackers: tool shapes

| Server | Shape | Lesson |
|---|---|---|
| **GitHub MCP** | Toolsets (`default` = context, repos, issues, pull_requests, users), plus `--read-only` and `--tools` allowlists. Consolidated `method`-param tools: `issue_read` (get, get_comments, get_sub_issues), `issue_write` (create, update), `pull_request_read`, `projects_write`. Its README says "Enabling only the toolsets that you need can help the LLM with tool choice and reduce the context size." | Tool count hurts tool choice. Read-only mode is a cheap safety feature. |
| **Plane MCP** (Python, current) | About 177 per-operation tools collapsed into about 30 resource tools with an `action` param, e.g. `workitem(action="create"\|"update"\|"list"\|"count"\|"search")` and `cycle(action=...)`. PQL filter language with a `get_pql_reference` helper. Old names kept as hidden aliases. | Even a big vendor found hundreds of tools unusable. A query language needs a "reference" tool, which is a sign that it's too complex for weak models. |
| **Atlassian Rovo MCP** | 40+ Jira tools in permission groups: read, write, search, delete (off by default), manage (off by default). Examples: `getJiraIssue`, `transitionJiraIssue`, `listJiraIssueTransitions`, `searchJiraIssuesUsingJql`, `lookupJiraAccountId`. `getAccessibleAtlassianResources` is the "required first call" to get a `cloudId`. Only a few tools are visible up front; the rest go through `discover` plus `executeRead`, `executeWrite` or `executeDestructive`. | The anti-pattern made concrete: a mandatory bootstrap call, account-ID lookups and a transitions dance. Tool indirection is needed only because the surface exploded. |
| **Linear MCP** (hosted, `mcp.linear.app/mcp`) | Streamable HTTP. OAuth 2.1 or an API key as Bearer. A separate `/mcp/readonly` endpoint. Tools for find, create and update on issues, projects, comments and documents. Third-party listings name `list_issues`, `get_issue`, a unified `save_issue` (create or update), `list_cycles` and `list_comments`. **The exact names were not verified against an official source (LOW).** | Human-readable identifiers (`ENG-123`) everywhere. A read-only endpoint. One upsert-style write tool. |

Anthropic's tool-design guidance (official engineering post, MEDIUM–HIGH):
- Prefer workflow-level tools over thin endpoint wrappers ("More tools don't always lead to better outcomes").
- Namespace tools.
- Return names, not UUIDs.
- Offer a `concise`/`detailed` response format; concise used about a third of the tokens in their test.
- Paginate or truncate by default.
- Make errors actionable, with examples.
- Use unambiguous parameter names (`user_id`, not `user`).

**Takeaway for this team:**
- The weak open models favour a **small, flat set of verb-named, workflow-level tools (about 20 or fewer)** that take human keys (`UL-42`, `username`, `spec:auth`).
- Don't copy Plane-style `action` mega-tools. Conditional-required parameters per action are where small models fail.
- Don't copy Atlassian-style discover/execute indirection either.

### Async weekly reports and team dashboards (practice, LOW–MEDIUM)

- Good async status updates have a fixed set of sections. They are short (read in under 5 minutes), lead with outcomes rather than activity, always state next steps, and phrase blockers as asks: "what I need, from whom".
- They are useful because they're consistent every week. The sources are GitLab's handbook and the Geekbot, Atlassian and Friday templates.
- Linear's equivalents are project updates with a health value (On track / At risk / Off track) and an auto-appended "summary of changes since last update". Pulse is an AI digest delivered daily or weekly.
- Dashboard backlash consistently targets **individual metrics used for comparison**: lead time per person, stack-ranking, commit counts.
- Team-level and work-item-level signals (WIP, stuck items, review queues) are accepted as flow signals.
- The guardrail people cite most: "individual data is for the individual, team data is for the manager." For a 9-person team that works in the open, a better equivalent is **symmetric visibility**. Everyone, the lead included, sees the same board of work-item states. Nobody sees person scores.

---

## Feature Landscape

### Table Stakes (Users Expect These)

Without these, the tracker fails its Core Value: the board reflects reality with near-zero effort.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Security hardening before onboarding** | Teammates log in with real accounts. "Anyone can change anyone's password" is a blocker. | LOW–MEDIUM | Covers password-change authorization, refresh-token revocation, attachment CSP/`Content-Disposition`, prod seed guard, and case-insensitive unique usernames (`COLLATE NOCASE` or a `lower()` unique index). Prerequisite for everything below. |
| **Light roles: `lead` (admin) and `member`** | "Lead plans, team self-serves". Members must not manage users. | LOW | `users.role` enum or an `is_admin` bool. Admin only: create/deactivate users, reset passwords, close or edit cycles, manage labels, view anyone's report draft. Member: everything ticket-related, their own report, their own tokens. The guard lives in a service dependency (`require_lead`), applied the same way in REST and MCP. |
| **Lead-created accounts with temp password and forced change** | No self-signup, no SMTP. The lead DMs credentials. | LOW–MEDIUM | Generate a strong temp password and show it **once**. Set `must_change_password=true`. Login returns a restricted token, or a flag the UI routes to a change-password screen. **While the flag is set, block token issuance and every API/MCP call except change-password**, so a temp password can't be turned into a long-lived `skut_` token. Admin reset reuses the same flow and revokes refresh tokens. |
| **Human ticket key `UL-n` everywhere** | It's the join key for Git and the key MCP clients reference. `#n` collides with GitHub. | LOW | Display `UL-42` in the UI, Markdown autolinks, API responses and MCP output. Accept both `UL-42` and `42` on input. Copy-branch button producing `feat/UL-42-short-slug`; Linear has the same as a shortcut. |
| **Weekly cycles, Mon–Fri, one active** | The rhythm is set by the Friday report. | MEDIUM | A cycle is a row keyed by ISO week, e.g. `2026-W46`. Dates are computed in the team timezone (Europe/Moscow, fixed constant). **Created lazily or automatically. Nobody "starts" a sprint.** A ticket has a nullable `cycle_id`. The board and backlog get a "This week" filter (the default board view) and a "Next week" filter. |
| **Automatic carry-over** | GitHub's and Plane's manual carry-over strands work. Linear's automatic rollover is the expected behaviour. | MEDIUM | At the week boundary, or on the lead's "Close cycle now", tickets that aren't DONE or WONTFIX move to the next cycle. IDEA/BACKLOG tickets are unscheduled instead. Each move goes through `log_event` (`cycle_carried_over`). Store `carry_count` per ticket. Close is **idempotent**: a lazy check on request plus a scheduled job, both safe to run twice. Save a **cycle snapshot** at close (planned, added mid-week, done, carried) so the report and history don't drift when tickets change later. |
| **Members pick up unassigned cycle work** | "Lead plans, team self-serves". Four juniors need an obvious next task. | LOW | An "Unassigned in this cycle" list. "Take it" = assign me and set IN_PROGRESS in one click. MCP `take_ticket(key)`. |
| **Auto-add started work to the current cycle** | Otherwise unplanned work (GitHub-driven or ad hoc) is missing from the report. | LOW | Linear's rule. When a ticket with no cycle enters IN_PROGRESS, IN_REVIEW or DONE, attach it to the current cycle and mark it "added mid-cycle". |
| **Friday report: draft → edit → submit → copy** | Mandatory weekly report in «Еженедельные отчёты». This is the reason the lead wants the tool. | MEDIUM | Per user per cycle, with sections «Что сделано / Что планируем / Сложности». The draft is **deterministic and server-side**, built from the cycle's `ActivityEvent`s (rules below). The user edits Markdown and submits. One click copies a plain-text version that pastes cleanly into Telegram. The team report concatenates the members' reports with a short team header. |
| **Report status for the lead** | Without it the lead chases people, which the Core Value forbids. | LOW | A "Reports this week: 6/8 submitted" list showing who is missing. |
| **Team dashboard ("who runs what")** | The lead's at-a-glance view. Also the juniors' "what's free". | MEDIUM | One row per active user: current IN_PROGRESS tickets, IN_REVIEW tickets, BLOCKED tickets, linked open PRs with review and CI badges once GitHub lands, last activity (coarse, e.g. "today", "2 days ago"), and the user's done/total in this cycle. A user with nothing in progress shows as **"free"**, not "idle". Below the rows: a stuck-work list, cycle progress, and spec progress. Served by one service and exposed as `GET /dashboard/team` and MCP `team_status`. |
| **Stuck-work detection on tickets, not people** | Stale work is the main thing a lead looks for. | LOW–MEDIUM | IN_PROGRESS with no event for 3 or more working days. IN_REVIEW with a PR awaiting first review for over 24h, or changes requested and not addressed for 2 days. BLOCKED for 2 or more days. Carried over twice or more. Thresholds are **code constants**, not settings. Working days skip weekends. |
| **Cycle progress (count-based)** | "Are we on track this week?" | LOW | done/total tickets, a stacked status bar, carried-in count, added-mid-cycle count, days left. **No burndown, no points.** |
| **Spec progress via `spec:*` labels** | "Are we on track per spec?" without epics. | LOW | For each label with prefix `spec:`: done / (total − WONTFIX), plus open, blocked and in-cycle counts. Clicking opens the backlog filtered by `label=spec:auth`. Expose it in the dashboard, `GET /specs/progress` and MCP `spec_progress`. |
| **GitHub webhook with HMAC and dedupe** | GitHub-driven status is "fully automatic". The board must reflect the code. | MEDIUM | Verify `X-Hub-Signature-256`, dedupe on `X-GitHub-Delivery`, return 2xx fast and process afterwards. Use one org-level webhook. Unknown repos are fine, since the org covers all of them. |
| **Key parsing: case-insensitive `UL-\d+`** | Branch tooling and people lowercase branch names (`feat/ul-42-login`). | LOW | Use `(?i)\bUL-(\d+)\b`. Sources: branch ref, PR title, PR body and push commit messages; re-run on `pull_request.edited`. Ignore PR comments, as Linear does. Ignore unknown ticket numbers silently and log them. |
| **Forward-only auto-status** | Automation must never fight humans or regress finished work. | MEDIUM | Branch created or push with key: `TODO`/`BACKLOG` → `IN_PROGRESS`. Draft PR: link only, or → IN_PROGRESS. Ready PR (`opened` non-draft or `ready_for_review`) → `IN_REVIEW`. `converted_to_draft` → IN_PROGRESS. Merged to the **repo's default branch** with all closing PRs resolved → `DONE`. Closed unmerged with no other open PR → `IN_PROGRESS`. **Never move a ticket out of DONE or WONTFIX automatically.** **Never override a manual BLOCKED** except on merge; merge is strong evidence. Every change goes through `ticket_service` with actor "via GitHub (@login)". |
| **Development panel on the ticket** | Linear and GitHub both show linked PRs; it's expected. | MEDIUM | Branches. PRs with number, title, author, state (draft/open/merged/closed), review state (review requested / approved / changes requested) and CI state (pending/success/failure from `check_suite`/`workflow_run` on the head SHA). The 5–10 most recent commits. A PR icon with state on the board card. |
| **`users.github_login` mapping** | Needed for attribution, "review requested" notifications and auto-assign. | LOW | Editable in Settings and by the lead. Unknown logins are shown raw ("@octocat via GitHub"). |
| **In-app bell as the guaranteed channel** | Telegram is about 95% blocked in Russia. | — (exists) | Every notification type that Telegram sends must also land in the bell. |
| **MCP + REST parity for every feature** | Most of the team works through AI clients. | MEDIUM (spread across features) | Business logic lives in services; REST and MCP are thin adapters. Every feature above ships its tools in the same phase. |
| **Web UI parity** | The non-AI path must work fully. | MEDIUM (spread across features) | Cycles, reports, dashboard, spec progress and the Development panel are all reachable in 1–2 clicks from the sidebar or the ticket. |

### Differentiators (Competitive Advantage)

Aligned with the Core Value: reality with zero effort, and a report without chasing.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Report draft from GitHub plus tracker facts** | No mainstream tracker drafts a per-person weekly report in the team's own required format. Linear has project updates and Pulse digests, not per-person reports. | MEDIUM | Rules: **Сделано** = tickets that reached DONE in the window with the user as assignee, plus merged PRs authored by the user's `github_login`. Group by ticket: "UL-42 Login form (PR #17)". **Планируем** = the user's open tickets in the next cycle, plus anything carried over, plus open PRs. **Сложности** = BLOCKED tickets, `carry_count ≥ 1`, PRs with changes requested, failing CI or no review for 2+ days, and tickets stuck 3+ days. Sections are pre-filled but **Сложности always gets a free-text prompt.** Only the human knows the real blocker. Phrase blockers as asks ("нужен ревью от …"). |
| **MCP workflow tools: `draft_weekly_report`, `submit_weekly_report`, `plan_cycle`** | "Draft my Friday report" and "plan next week" work in a single turn from Cline or OpenCode with weak models. | MEDIUM | `draft_weekly_report(username?, week?)` returns **structured facts plus a rendered Russian draft**. The client's LLM polishes the wording and calls `submit_weekly_report(week, done_md, planned_md, blockers_md)`. **No LLM inside the server** (cost, Russia access, determinism). `plan_cycle(week, assignments=[{key, username?}])` is a lead tool. A **preview mode** (`apply=false` returns a diff) avoids surprise bulk writes. |
| **Carry-over badge ("перенесено ×2")** | Chronic rollover is the most honest signal of trouble, and it feeds Сложности automatically. | LOW | Uses `carry_count`. Shown on the card, the dashboard and the report. |
| **"Free for pickup" plus a suggestion** | Juniors self-serve without asking the lead. | LOW | The dashboard row shows "free" and a "Pick from: 3 unassigned in this cycle" link. MCP `my_work` includes `suggested_next` (the highest-priority unassigned ticket in the cycle, filtered by the user's usual area). |
| **Friday reminder** | Removes the "chasing" the Core Value forbids. | LOW | On Friday at a fixed time (e.g. 15:00 MSK), a bell notification, plus Telegram if linked, for users without a submitted report. A code constant, not a setting. |
| **Post the team report to Telegram** | The report lands where the team already reads it. | LOW–MEDIUM | Lead-triggered "Post to chat". **Not automatic**, because the lead reviews first. Split into messages of 4096 characters or fewer (Telegram's limit). Use HTML parse mode; MarkdownV2 needs heavy escaping. |
| **Telegram personal "needs you" notifications** | Fast nudges for VPN users without spamming. | MEDIUM | Link via a deep link `t.me/<bot>?start=<one-time code>` from Settings. Send only these: assigned to you, review requested from you (GitHub), @-mentioned in a comment, changes requested on your PR, and your ticket marked BLOCKED by someone else. **Not every watcher event**; the bell gets those. One mute toggle. Retry with backoff and never block the request path. |
| **Auto-assign the PR author** | Board reality with zero clicks. Linear does a version of this with `ENG-NEW`. | LOW | If a linked ticket has no assignees and the PR or branch author maps to a user, add them as assignee via `ticket_service`. |
| **Commit-on-default-branch closing** | Free GitHub private repos can't enforce branch protection, so some work lands as direct pushes to `main`. | LOW | A push to the default branch whose commit message has a closing keyword plus the key ("fix UL-42") → DONE, matching GitHub's own semantics. A bare key mention only links the commit and moves the ticket to IN_PROGRESS. |
| **Revert detection** | Prevents a silently wrong "DONE". Neither Linear nor GitHub handles this. | LOW–MEDIUM | A merged PR whose body contains `Reverts <org>/<repo>#N`, or a revert branch `revert-N-…`, where PR N is linked to a ticket. Mark that PR "reverted" in the Development panel, log the event and notify the assignees. **No automatic reopen.** |
| **Read-only MCP tokens** | Safe "ask about the team" use from experimental local models. Linear has `/mcp/readonly`; GitHub has `--read-only`. | LOW | A token scope flag `read_only` that hides write tools at list time. |
| **MCP prompts (`friday_report`, `plan_next_week`)** | The server ships the workflow script, so each member doesn't have to write prompts for a weak model. | LOW | MCP `prompts/list`. Client support in Cline, OpenCode and Zed is **unverified (LOW)**. Treat it as a bonus, not a dependency. Tools alone must be sufficient. |
| **Cycle "focus" line** | A one-sentence weekly goal from the lead seeds the team «Что планируем». | LOW | An optional text field on the cycle. **Not** Scrum sprint goals with tracking. |
| **Spec link on the label** | Turns `spec:auth` into a jump-off to the actual spec document. | LOW | Optional description/URL on a label row. Only if labels are already a table; otherwise skip. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Story points, estimates, velocity, capacity dial | "How much fits in a week?" Linear and Plane both offer it. | This is the Scrum ceremony the user rejected. With 9 people and weekly cycles, counts are enough. Estimates rot and invite gaming. | Count-based cycle progress plus the carry-over badge. |
| Burndown / build-up charts | Plane Pro and Linear graphs. | A daily line chart for a 5-day cycle of about 40 tickets is noise, and it pressures people. | A status bar and "N days left". |
| Epics, sub-tasks, hierarchy, milestones | "Track the spec as a parent". | It adds a second concept, rollup rules and a tree UI. | `spec:*` labels with done/total. |
| Configurable GitHub rules (per team, per branch regex, per event) | Linear has a full matrix. | Configuration surface is the explicit anti-Jira rule, and one team doesn't need it. | Hard-coded forward-only rules, documented in `docs/ARCHITECTURE.md`. |
| Workflow / status configurator | "Our process is different". | This is what made Jira a monstrosity. | One fixed status enum. |
| Two-way GitHub Issues sync | "Devs live in GitHub". | Two sources of truth, conflict resolution, and an App permission scope. | One-way events. Disable Issues in product repos. |
| Per-person productivity metrics: commits, LOC, cycle time per person, leaderboards, "online now" | "Lead wants visibility". | This is the documented surveillance backlash: stack-ranking kills psychological safety, and people game the metric. With 4 juniors on a volunteer community project, it would poison the team. | Work-item states (in progress, review, blocked, stuck), coarse last activity (day granularity), symmetric visibility. Stuck flags go on **tickets**, never "person X inactive". |
| Time tracking / hours logging | Common in Plane and YouTrack. | Overhead, distrust, and no need for an internal volunteer team. | None. |
| Server-side LLM report generation | "Make the report write itself". | Cost and keys, Russia-blocked providers, non-deterministic output, and prompt maintenance on the server. The members' AI clients already exist. | A deterministic draft on the server; polishing happens in the client via MCP. |
| Automatic posting of the team report to chat | "Zero clicks". | Unreviewed drafts go public, including wrong carry-overs and private blockers. | A one-click "Post to chat" by the lead after review. |
| Report approval workflow / scoring | "Lead signs off". | Ceremony. | Submit is final, and edits are allowed until the cycle closes plus 2 days. |
| Cooldown weeks, configurable cycle length, parallel cycles | Linear and Plane options. | Configuration plus edge cases in carry-over and auto-add. | A fixed Mon–Fri ISO week. The lead can close a cycle early, but the length is not configurable. |
| Permission matrix, groups, per-project roles | "Future-proofing". | One team, one project. | Two roles. |
| Invite-by-email / SSO now | "Modern onboarding". | No SMTP is a decision. GitHub OAuth risks "sanctioned region" flags. | Temp password plus forced change. GitHub sign-in stays a later, optional tier. |
| Telegram bot as a two-way UI (create or move tickets from chat) | "We live in Telegram". | It's a second UI to maintain, and it's unreachable for about 95% of the team without a VPN. | Notifications plus the report post only. MCP is the "chat UI". |
| Huge MCP surface / action mega-tools / discover-execute indirection | Mirrors the REST API 1:1, as GitHub, Plane and Atlassian do. | Weak open models mis-select tools and fail on conditional schemas, and the tool list eats their context. | About 20 or fewer flat, verb-named, workflow-level tools with human keys and concise output. |

---

## Feature Dependencies

```
Security hardening
    └──required by──> Roles ──required by──> Invites/temp passwords
                         └──required by──> Cycle admin ops (close early, plan) ──> MCP plan_cycle
                         └──required by──> Viewing others' reports

UL-n key (display + parse)
    └──required by──> GitHub webhook auto-status
                          └──required by──> Development panel
                          └──required by──> Dashboard "open PRs" + review/CI badges
                          └──required by──> Report facts from PRs (merged / changes requested / failing CI)
                          └──required by──> Stuck-PR detection, revert detection, auto-assign
users.github_login ──required by──> attribution, auto-assign, "review requested" notifications

Weekly cycles (ISO-week rows, cycle_id on ticket)
    └──required by──> Carry-over (+ carry_count, cycle snapshot)
    └──required by──> Auto-add started work
    └──required by──> Friday report window ──required by──> Report status, Friday reminder, Telegram team post
    └──required by──> Dashboard cycle progress, "unassigned in this cycle", MCP plan_cycle

ActivityEvent log (exists, via log_event)
    └──required by──> Report draft, last-activity, stuck detection

Labels (exist) ──required by──> Spec progress (spec:* prefix)

Telegram account linking ──required by──> personal Telegram notifications
Comment @mention parsing (verify whether it exists) ──required by──> "mentioned" notifications

GitHub automation ──enhances──> Friday report (Сделано from merges, Сложности from review/CI)
GitHub automation ──enhances──> Cycles (auto-add via IN_PROGRESS on branch push)
Auto-add to cycle ──conflicts (mildly)──> "lead plans the cycle" (resolved by showing "added mid-cycle")
Auto-status ──conflicts──> manual status edits (resolved by forward-only + never leave DONE/WONTFIX + BLOCKED respected except merge)
Fully automatic report ──conflicts──> honest «Сложности» (resolved by always prompting free text)
```

### Dependency Notes

- **Roles require security hardening.** A role check is meaningless while any user can reset another user's password.
- **Invites require roles.** Only the lead creates accounts. The forced-change flag must also gate token issuance, so this touches `deps.get_current_user` and the MCP auth path.
- **The report requires cycles.** The report window is the cycle's dates. Without the cycle snapshot at close, re-running last week's report later gives different answers.
- **The report is better with GitHub, but GitHub is not required.** Ship the report from tracker events first, in the first real team week. Merged PRs and review/CI hardships come in once the webhook lands. Keep the draft builder pluggable per "fact source".
- **The dashboard's PR columns require GitHub.** The dashboard can ship first with ticket-only columns; PR and CI badges light up later.
- **Auto-add needs cycles and benefits from GitHub.** GitHub-driven IN_PROGRESS is the main source of unplanned work.
- **Telegram depends on nothing core.** It is deliberately last and optional, because the bell is the guarantee.

---

## MCP / REST Tool Surface (recommended shape)

Keep the existing 10 tools (`whoami`, `my_work`, `list_tickets`, `get_ticket`, `search`, `board`, `create_ticket`, `update_ticket`, `add_comment`, `ticket_history`), switched to `UL-n` keys. Add these 10, for 20 in total:

| Tool | Who | Returns / does |
|---|---|---|
| `team_status(include_free=true)` | all | Dashboard rows per person, the stuck list, cycle progress and spec progress. Concise by default. |
| `cycle_status(week="current"\|"next"\|"2026-W46")` | all | Tickets by status, done/total, carried-in, added mid-cycle, unassigned. |
| `plan_cycle(week, assignments[], apply=false)` | lead | Preview diff when `apply=false`; on apply, writes go through `ticket_service`. |
| `take_ticket(key)` | member | Assign me, move to IN_PROGRESS, add to the current cycle. |
| `draft_weekly_report(username?, week?)` | own; lead: anyone | Structured facts plus a rendered Russian Markdown draft. |
| `submit_weekly_report(week, done_md, planned_md, blockers_md)` | own | Upsert. Editable until the cycle closes plus 2 days. |
| `team_report(week?)` | all (read) | The assembled team report, plus who hasn't submitted. |
| `spec_progress(label_prefix="spec:")` | all | Per label: done, total, blocked and in-cycle counts. |
| `ticket_dev_status(key)` | all | Branches, PRs (state, review, CI), recent commits, and the suggested branch name. |
| `link_pr(key, url)` | member | Manual fallback when the webhook missed a link or the key was absent. |

Shape rules, from GitHub, Plane, Atlassian and Linear plus Anthropic's guidance:
- Use human keys only: `UL-42`, `username`, `spec:auth`, `2026-W46`. Never require numeric user IDs; resolve names server-side, which the codebase already does in `_resolve_usernames`.
- List the valid enum values in each tool's description.
- Use flat parameters. **No `action=` multiplexing.** No bootstrap call like Atlassian's `cloudId`.
- Output is concise by default and capped at about 50 items. Include `"truncated": true` plus a hint when cut.
- `ToolError` messages give a corrected example (`"Unknown status 'review'. Use one of: TODO, IN_PROGRESS, IN_REVIEW, BLOCKED, DONE"`).
- Bulk or lead-level writes have a preview step.
- No delete tools (existing invariant).
- REST endpoints mirror these one-to-one (`/dashboard/team`, `/cycles/{week}`, `/cycles/{week}/plan`, `/reports/{week}/me`, `/reports/{week}`, `/specs/progress`, `/tickets/{key}/dev`).

---

## MVP Definition

### Launch With (v1: the first real team week)

- [ ] Security hardening. No teammate logs in before it's done.
- [ ] Roles (lead/member), plus lead-created accounts with temp passwords and forced change that also blocks token issuance.
- [ ] `UL-n` key display and input everywhere, plus a copy-branch-name button.
- [ ] Weekly ISO-week cycles: automatic carry-over with `carry_count` and a snapshot, auto-add of started work, an "unassigned in this cycle" list, and `take_ticket`.
- [ ] Friday report from tracker events: draft, edit, submit, copy. Includes the team assembly and the "who hasn't submitted" list.
- [ ] Team dashboard with ticket-only columns: free/in-progress/review/blocked, coarse last activity, stuck tickets, cycle progress and spec progress.
- [ ] MCP and REST for all of the above (`team_status`, `cycle_status`, `plan_cycle`, `take_ticket`, `draft_weekly_report`, `submit_weekly_report`, `team_report`, `spec_progress`).

### Add After Validation (v1.x: right after, same milestone)

- [ ] GitHub webhook: HMAC, dedupe, case-insensitive keys, and the forward-only status rules including draft, ready and converted-to-draft. *Trigger:* the first product repo exists and the team starts opening PRs.
- [ ] `github_login`, the Development panel, PR badges on cards and the dashboard, `ticket_dev_status` and `link_pr`.
- [ ] Report facts from GitHub (merged PRs → Сделано; changes requested, failing CI, unreviewed PRs → Сложности), plus stuck-PR detection.
- [ ] Telegram: account linking, the "needs you" notifications, the lead's "Post to chat" for the team report, and the Friday reminder.
- [ ] CI for the tracker repo.

### Future Consideration (v2+)

- [ ] Revert detection and auto-assign of the PR author. Low cost, but wait for real revert incidents.
- [ ] Commit-on-default-branch closing keywords. Only if the team actually pushes directly to `main`.
- [ ] Read-only MCP tokens and MCP prompts. Wait until client support for prompts is verified.
- [ ] GitHub App write-back (PR comment, "Ticket linked" check) and GitHub sign-in. Needs an App, plus the sanctions-flag risk.
- [ ] Cycle focus line and spec link on labels.

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Security hardening | HIGH | LOW–MEDIUM | P1 |
| Roles + temp-password onboarding | HIGH | LOW–MEDIUM | P1 |
| `UL-n` keys + copy branch name | HIGH | LOW | P1 |
| Weekly cycles + auto carry-over + auto-add | HIGH | MEDIUM | P1 |
| Friday report (tracker facts) + submit/copy + status | HIGH | MEDIUM | P1 |
| Team dashboard (ticket columns) + stuck work + cycle/spec progress | HIGH | MEDIUM | P1 |
| MCP/REST workflow tools for the above | HIGH | MEDIUM | P1 |
| GitHub webhook + forward-only auto-status | HIGH | MEDIUM | P1 (v1.x) |
| Development panel + PR/CI badges + `github_login` | HIGH | MEDIUM | P1 (v1.x) |
| Report facts from GitHub | HIGH | LOW (once the webhook exists) | P1 (v1.x) |
| Telegram personal notifications | MEDIUM | MEDIUM | P2 |
| Telegram team-report post + Friday reminder | MEDIUM | LOW | P2 |
| Carry-over badge, "free + suggestion" | MEDIUM | LOW | P2 |
| Auto-assign PR author, revert detection, commit closing | MEDIUM | LOW–MEDIUM | P3 |
| Read-only tokens, MCP prompts, cycle focus, spec links | LOW–MEDIUM | LOW | P3 |

**Priority key:**
- P1: Must have for launch.
- P2: Should have; add when possible.
- P3: Nice to have; future consideration.

---

## Competitor Feature Analysis

| Feature | Linear | GitHub Projects | Plane | Our Approach |
|---------|--------|-----------------|-------|--------------|
| Cycle schedule | Recurring, 1–8 weeks, chosen start day, cooldowns, 15 upcoming | Iteration field of any length; 3 generated; breaks | Dated cycles; auto-schedule on Business | Fixed ISO week, Mon–Fri, team TZ, lazily created, nothing to configure |
| Carry-over | Automatic. Open issues roll; done, canceled and backlog stay | Manual "Move items to…" | Manual once per cycle; auto on Business | Automatic, plus `carry_count` and a snapshot at close |
| Unplanned work | Auto-add started or completed issues to the current cycle | None | None | Auto-add on IN_PROGRESS/IN_REVIEW/DONE, flagged "added mid-cycle" |
| Progress | Effort/scope graph, capacity from velocity | Insights charts (custom) | Burn-down/build-up (Pro) | Counts and a status bar only |
| PR linking | ID in branch, title or body; closing and non-closing magic words; skip/ignore | Closing keywords, default branch only; manual link up to 10 per PR | Via integration (not researched) | Case-insensitive `UL-n` in branch, title, body and commits; closing by default; `ref`/`part of` non-closing |
| Draft PRs | Separate configurable automation | n/a | — | Draft → IN_PROGRESS; ready → IN_REVIEW; back to draft → IN_PROGRESS |
| Multiple PRs | Status changes only when the final PR reaches the state | Any closing merge closes | — | DONE when no closing PR is still open and one has merged |
| Revert / closed unmerged | Not handled | Not handled | — | Closed unmerged → IN_PROGRESS (if no other open PR); revert → flag and notify, no reopen |
| Status reporting | Project updates with health, AI change summary, Pulse digest | None | None | Per-person and team weekly report in the team's Russian format, deterministic draft, AI polish in the client |
| Team view | Workload-ish views per assignee | Board grouped by assignee | Workload analytics | "Who runs what" rows with work-item states, stuck tickets, no person metrics |
| MCP | Hosted; human IDs; read-only endpoint; unified save tool (names unverified) | Toolsets, read-only mode, `method`-param consolidated tools | About 30 resource tools with `action`, PQL | About 20 flat workflow tools, human keys, concise output, preview for bulk |

---

## Sources

Official docs, fetched 2026-11-06 (MEDIUM–HIGH):
- [Linear: Cycles](https://linear.app/docs/use-cycles): schedule, rollover, auto-add, capacity.
- [Linear: GitHub integration](https://linear.app/docs/github): magic words, automations, multiple PRs, linkbacks.
- [Linear: MCP server](https://linear.app/docs/mcp): transport, auth, `/mcp/readonly`.
- [GitHub Docs: About iteration fields](https://docs.github.com/en/issues/planning-and-tracking-with-projects/understanding-fields/about-iteration-fields).
- [GitHub Docs: Built-in project automations](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations).
- [GitHub Docs: Linking a pull request to an issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue): keywords, default-branch rule, 10-link limit.
- [GitHub Docs: Webhook events and payloads](https://docs.github.com/en/webhooks/webhook-events-and-payloads): pull_request actions, push/create limits, check_suite and workflow_run, 25 MB cap.
- [GitHub MCP server README](https://github.com/github/github-mcp-server): toolsets, read-only mode, consolidated tools.
- [Plane: Cycles](https://docs.plane.so/core-concepts/cycles): states, transfer, auto-rollover tiering.
- [Plane MCP server](https://github.com/makeplane/plane-mcp-server): consolidation into resource tools with `action`, PQL.
- [Atlassian Rovo MCP: Supported tools](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/supported-tools/): permission groups, cloudId bootstrap, discover/execute.
- [Anthropic: Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents).

Secondary (LOW):
- Linear hosted MCP tool names (`list_issues`, `get_issue`, `save_issue`, `list_cycles`): third-party listings, e.g. [mcpplaygroundonline.com](https://mcpplaygroundonline.com/mcp-servers/linear) and [Portkey docs](https://portkey.ai/docs/integrations/mcp-servers/linear-mcp-server). Not verified against an official source.
- Linear Pulse and project-update health: [Linear changelog, Pulse](https://linear.app/changelog/2025-04-16-pulse).
- Async report practice: [GitLab handbook, Weekly Async Updates](https://handbook.gitlab.com/handbook/engineering/ai/ai-coding/how-we-work/async-updates/) (the body wasn't readable, only the title and location), [Geekbot](https://geekbot.com/blog/weekly-status-update/), [Atlassian team playbook](https://www.atlassian.com/team-playbook/plays/weekly-project-updates). These are vendor blogs.
- Dashboard vs surveillance: [BrightHub PM](https://www.brighthubpm.com/software-reviews-tips/dashboard-metrics-that-help-without-turning-into-surveillance/), [LinearB on dev.to](https://dev.to/linearb_inc/how-to-run-a-data-driven-dev-team-without-being-a-performance-tyrant-30fo), [Jellyfish Team Pulse](https://jellyfish.co/?p=26793). Practitioner and vendor opinion.
- Height shutdown (September 2025): [rework.com](https://resources.rework.com/tools/project-management/best-height-alternatives).

Not verified, so flag for phase research if needed:
- Shortcut iteration rollover and Huly sprints.
- GitHub revert-PR body format (`Reverts org/repo#N`) and revert branch naming. Both come from training knowledge (LOW); confirm with a real revert in a test repo.
- Autolink references on free private repos.
- MCP `prompts` support in Cline, OpenCode and Zed.
- Whether comment @mention parsing already exists in the codebase.

---
*Feature research for: lean internal team tracker (weekly cycles, GitHub automation, Friday report, MCP-first)*
*Researched: 2026-11-06*
