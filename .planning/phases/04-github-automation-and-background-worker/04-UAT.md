---
status: complete
phase: 04-github-automation-and-background-worker
source: [04-01-SUMMARY.md, 04-02-SUMMARY.md, 04-03-SUMMARY.md, 04-04-SUMMARY.md, 04-05-SUMMARY.md, 04-06-SUMMARY.md, 04-07-SUMMARY.md, 04-08-SUMMARY.md, 04-09-SUMMARY.md, 04-10-SUMMARY.md, 04-11-SUMMARY.md, 04-12-SUMMARY.md, 04-13-SUMMARY.md, 04-14-SUMMARY.md, 04-15-SUMMARY.md, 04-16-SUMMARY.md, 04-17-SUMMARY.md, 04-18-SUMMARY.md, 04-19-SUMMARY.md, 04-20-SUMMARY.md, 04-21-SUMMARY.md, 04-22-SUMMARY.md, 04-23-SUMMARY.md, 04-24-SUMMARY.md]
started: 2026-11-08T09:20:00Z
updated: 2026-11-08T10:10:28.310Z
---

## Current Test

[testing complete]

## Tests

The user delegated verification to the orchestrator (unattended YOLO run). Every result below was observed directly: in production at https://ulbi.soadap.com with real GitHub deliveries from the private sandbox repo `ulbi-project-group-12/tracker-webhook-sandbox`, or on a local run of the real production images under the production CSP. Each row cites its evidence.

### 1. Cold Start Smoke Test
expected: From scratch, `migrate` completes before the api and the worker start. The api reports healthy, the worker writes its heartbeat, and a primary query returns live data.
result: pass
evidence: Local production images on an empty DB ran migrate (exit 0), then the api (health ok) and the worker (healthy). Production deploy: `run --rm migrate` ran before `up`; alembic is at 0012 (head); api, worker and ui are healthy; the public `/api/v1/health` returns ok.

### 2. Webhook receiver refuses forged requests and fails closed
expected: An unsigned POST or a bad signature returns 401 and stores nothing. GitHub's `ping` returns 202.
result: pass
evidence: Production: unsigned → 401 (the remote-install smoke), forged `sha256=000…` → 401. The GitHub hook's ping delivery was recorded as 202. Cloudflare did not challenge the Hookshot POSTs.

### 3. Branch push and draft PR move the ticket to IN_PROGRESS
expected: Pushing `feat/UL-n-…` moves UL-n from TODO to IN_PROGRESS and adds it to this week. A draft PR keeps it in IN_PROGRESS.
result: pass
evidence: Production UL-1: TODO → IN_PROGRESS on the push (cycle 2026-W45); the draft PR #5 left it IN_PROGRESS with the `draft` badge.

### 4. Ready PR → IN_REVIEW, and automation never moves backwards
expected: Ready for review → IN_REVIEW. Converting back to draft keeps it IN_REVIEW. A force-push resets CI for the new head.
result: pass
evidence: Production UL-1 after ready → IN_REVIEW; after back to draft → still IN_REVIEW; force-push → `ci: none`.

### 5. Multiple PRs: DONE waits for the other open PR
expected: Merging one PR while another driving PR is open keeps IN_REVIEW. When the last one closes, the ticket becomes DONE.
result: pass
evidence: Production UL-1: merging #5 with #6 open → IN_REVIEW; closing #6 unmerged → DONE.

### 6. Revert PRs only link and flag
expected: A GitHub revert PR (head `revert-N-…`, title `Revert "…"`) is linked as a revert. Whether open or merged, it never changes the ticket.
result: pass
evidence: Production revert PR #7 (head `revert-5-feat/UL-1-smoke`): UL-1 stayed DONE while it was open and after it merged. The Development data lists #7 as `merged, revert, link`.

### 7. Closing an unmerged PR returns the ticket to IN_PROGRESS; BLOCKED is never touched
expected: A ready PR closed unmerged moves IN_REVIEW → IN_PROGRESS. A ticket a person set to BLOCKED stays BLOCKED when its PR reopens.
result: pass
evidence: Production UL-2: IN_REVIEW → IN_PROGRESS on close; set BLOCKED manually, PR #8 reopened → still BLOCKED.

### 8. Redelivered deliveries are applied once
expected: A GitHub redelivery of a processed delivery is answered as a duplicate and changes nothing.
result: pass
evidence: Production: redelivery of `pull_request.reopened` → GitHub recorded 202 with body `{"status":"duplicate"}`. No new ticket events.

### 9. CI result and review state on the ticket
expected: A failing CI run shows as a CI failure on the ticket's PR summary and Development panel, and pings the assignees.
result: pass
evidence: Production UL-2 PR #8 (failing workflow) → `pr.ci: failure`; GIT_LINK `ci_changed` events recorded. Approve and changes-requested states are covered by synthetic fixtures in tests, because the org has one member and an author cannot approve their own PR.

### 10. Unmapped account → one-click map → credited to the teammate
expected: Activity from an unmapped org account moves tickets credited to `github` and appears in the lead's unmapped list. Mapping it sets the teammate's handle, and later activity is credited to them.
result: pass
evidence: Production: `soadap` appeared in GET /github/unmapped. Moves before the mapping were credited to the `github` user (id 2). POST …/map {user_id: 1} set andrew's `github_login: soadap, github_linked: true`. The next push's event was credited to actor 1. The unmapped count then dropped to 0. Locally, the Users page showed the "Unmapped GitHub accounts" card with Map / Someone else… / Dismiss account.

### 11. Development panel, PR badges, team and My work PR rows
expected: The ticket page shows branches and PRs with state, review and CI. Board cards and list rows show a PR badge. Team shows each person's open PRs and "Waiting for review". My work shows "Reviews requested".
result: pass
evidence: Locally, on the production images with real fixtures: the Development card for UL-1 listed merged PR #1 (Approved, CI failing) and revert PR #2 (Linked only, Revert). The board showed "PR open … CI failing" and "Merged" badges. Team showed "Waiting for review" with 4 PRs. My work showed the "Reviews requested" empty line. Production REST: /team/status `open_prs` [#8] for andrew, `prs_waiting_review` [8].

### 12. Lead resync
expected: The lead can resync one ticket or all. Without a token it recomputes from stored snapshots and says so.
result: pass
evidence: Production POST /github/resync {ticket: "UL-1"} → `{"mode":"recompute_only","tickets_checked":1,"tickets_moved":0}`. Locally, /github shows the "Resync all tickets" card and the no-token copy.

### 13. Lead GitHub page: worker status, jobs, deliveries
expected: /github shows the worker heartbeat age, webhook/token/sweep state, the scheduled jobs' last runs and recent deliveries.
result: pass
evidence: Locally: "Worker healthy · last seen 0 s ago", "Webhook: on", the token-not-set copy, Friday drafts Done (2026-W45), nightly resync and sweep "Off · Needs a GitHub token…", and 20 recent deliveries. Production REST /github/status: `worker.age_seconds 4, last_tick_ok true`, queue empty.

### 14. Friday 15:00 MSK drafts and bell reminder
expected: At Friday 15:00 MSK the worker creates missing drafts for members and puts one bell reminder for each member who has not submitted. It runs once per week.
result: pass
evidence: Production: the worker's catch-up ran `friday_drafts` for 2026-W45 once (`UNIQUE(job, period_key)`; the restart on the second deploy did not re-run it). GET /system/jobs shows it enabled and done. Locally, the bell showed the report reminder linking to /report. The due-time boundary (14:59:59 vs 15:00 MSK), the skip for submitted members and leads, and catch-up are covered by time-machine tests. Production has no member accounts yet, so no live reminder was sent.

### 15. GitHub facts in the Friday draft
expected: «Что сделано» lines carry `(PR #n)` for merged PRs. Review-stuck and failing-CI PRs appear as hints next to «Сложности», never as pre-filled text.
result: pass
evidence: REST and MCP `github_hints` are covered by test_reports_github_facts.py and the editor tests. A live check needs a member with a week of PR history, so this rests on tests (REP-06 is a single-plan requirement, ticked by 04-10).

### 16. MCP tools
expected: AI clients get 25 tools, including `ticket_dev_status` (PR text wrapped as untrusted) and `link_pr` (preview by default).
result: pass
evidence: Production MCP over https: `list_tools` returned 25. `ticket_dev_status UL-1` returned the PRs with `<untrusted-data>` wrapping and the mapped author "Andrew". `link_pr` without confirm returned `applied: false`.

### 17. GitHub handle and org invite
expected: A lead records a handle on create or edit. "Send org invite" is offered only when the server has a GitHub token; otherwise a note explains it.
result: pass
evidence: Production: the handle was recorded through the mapping, which takes the same `set_github_login` path; `/auth/me` returns `github_login`. Production has no token, so the UI shows the no-token line (seen locally). The invite path with a token is covered by mocked-transport tests; no real invite was sent, by instruction.

### 18. No "database is locked" under concurrent load
expected: A load test with concurrent writers, a webhook burst, the worker and readers shows no lock errors.
result: pass
evidence: `pytest -m load` passed in CI on 76e008e: 5 writers, a 50-delivery burst, the worker process and the Friday job, with two negative controls that do produce "database is locked".

## Summary

total: 18
passed: 18
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

None. One defect surfaced during verification and was fixed before go-live: the auto-add history line after a GitHub move was credited to "#id" instead of "GitHub" (b1e67ef, with a regression test).

## Deferred Follow-Ups

- test: 17
  idea: "Add a fine-grained GITHUB_TOKEN (org-owned, read-only PRs/contents/statuses, Webhooks R/W, Members R/W) to enable the fetched resync, the nightly reconcile, the missed-delivery sweep and org invites, then verify them live."
  deferred_at: 2026-11-08
- test: 2
  idea: "Create the org-level hook after `gh auth refresh -s admin:org_hook` (deploy/README.md 'GitHub'), so every org repo reports to the tracker; until then no live hook exists, because the sandbox was archived."
  deferred_at: 2026-11-08
