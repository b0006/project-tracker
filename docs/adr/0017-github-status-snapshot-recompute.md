---
id: 0017
title: GitHub status by snapshot and recompute
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- GitHub moves tickets (GH-03, GH-04): a `UL-n` key in a branch name or PR title drives the status, and other mentions only link. Draft → IN_PROGRESS, ready → IN_REVIEW, merged into the default branch → DONE.
- GitHub delivers webhooks at least once and in no guaranteed order. Deliveries get lost (the hook was down, the box was being deployed) and are redelivered by hand or by our sweep. One ticket can have several PRs and branches across repos.
- People also move tickets by hand. A manual BLOCKED or WONTFIX must win, and DONE is never left automatically.

## Options considered
1. **Action-driven:** map each event (`opened`, `ready_for_review`, `closed`…) straight to a status change. Simple, but the result depends on delivery order, a replay moves the ticket again, and a lost delivery leaves the wrong status with nothing to recompute from.
2. **Snapshot + recompute:** store the latest known state of every PR and branch linked to a ticket, then compute the ticket's target from all of its links with a pure function.

## Decision
Option 2 (D-14..D-17). `github_service` upserts each parsed delivery into `ticket_git_links`, one row per ticket and PR (`uq_git_links_pr`) or ticket and branch (`uq_git_links_branch`); these are partial unique indexes per `kind`. Staleness is checked per dimension. An older PR snapshot (`gh_updated_at`) is skipped entirely. Branches use `repository.pushed_at`, and a deleted branch becomes `closed`. CI and reviews keep the newest entry per app, context or reviewer, and a new head sha resets CI. After a PR or branch upsert, the pure `desired_status(current, links)` takes the driving links only: a merged PR into the default branch with no other open driving PR gives DONE, else a ready PR gives IN_REVIEW, else a draft, a pushed or deleted branch, or a closed PR gives IN_PROGRESS. Guards: BLOCKED, WONTFIX, IDEA and DONE are never touched. The only backward move is IN_REVIEW → IN_PROGRESS, and only in the delivery that saw the PR close unmerged. Reverts, forks and Bot authors only link. The move goes through `ticket_service.update_ticket` with `event_extra={"source": "github", …}`, so history, auto-add and notifications work as for a person.

## Consequences
**Easier:**
- Replays and shuffled deliveries end in the same links and statuses (`test_github_scenarios.py`, plus the 50-delivery burst in the load test). The inbox (`github_deliveries`, unique `delivery_id`) answers a redelivery with `duplicate`, and a poison row ends `failed` after 5 attempts without blocking the queue.
- Recovery reuses the same path: the lead's Resync (`POST /github/resync`), the CLI `github-reconcile`, the nightly `github_reconcile` job and the 30-minute `github_delivery_sweep` all refetch or redeliver into the same `apply_*` functions.

**Harder:**
- More state: the snapshot columns on every link, and CI or review facts that arrive before their PR link are dropped until the next reconcile.
- `desired_status` and its guards are a contract. A change there changes every ticket's outcome, so it is covered by a table test (`test_github_recompute.py`).

**Revisit when:** the team wants automation on BLOCKED tickets, or a second Git host.

## Follow-ups
- None.
