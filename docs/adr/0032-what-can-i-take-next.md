---
id: 0032
title: What can I take next: available tickets and ranked suggestions (MCP cap 39)
status: accepted
date: 2026-12-02
deciders: Andrew (lead), Claude
---

## Context
- The ready-queue analysis of 2026-12-01 found developers idle while ready, unassigned tickets sat in the tracker: in 17 of 18 idle windows a ready ticket existed in a phase whose dates had started, and none was ever in the cycle (79 of 86 cycle entries are `auto_add`, so the week only records work once it starts).
- `team_status.suggested_next` looks only inside the current cycle, so it is always empty. MCP `list_tickets` has no readiness or "free for me" filter, and most of the team works through AI clients.
- Every person's Claude should answer "what can I take?" and "what should I take next?" for that person, from the token's owner, with a reason a person can check.
- MCP was at its cap of 37 tools (ADR 0025).

## Options considered
1. **Extend `list_tickets` with `ready` and `unassigned` filters:** no new tool, but the model would have to rebuild the order and every reason itself, and the cap would stay a reason not to explain the pick.
2. **Widen `team_status.suggested_next` to the open phases:** one suggestion per person on a team view, no history, and still no list for the person.
3. **One read model, two read-only tools and two REST routes:** chosen.

## Decision
- **Available** (`core/next_tickets.py`, pure, the one rule) means all of:
  - status `TODO` or `BACKLOG` (`IDEA` is not shaped work; a started or closed ticket is not on offer);
  - every ticket it needs is DONE or WONTFIX: the same `ready` rule as `dependency_service` (ADR 0027), so these tools never disagree with get_ticket or get_phase;
  - nobody holds it, or the caller is among its assignees (a reservation is shown as `assigned_to_me`);
  - it sits in an open phase: numbered (not the 999.x backlog) and not DONE, the roadmap's own `open` view. A ticket in no phase is not offered.
- **Order:** this week's cycle first, then priority (URGENT → LOW), then phase order (`num_key`), then how many open tickets it unblocks (most first), then id.
- **Suggestions** rank the available tickets for the caller with additive points, each point carrying the reason that earned it, so `why` is the score's own explanation:
  - already assigned to you (+40), planned for this week (+15), priority (URGENT +20, HIGH +12, MEDIUM +5), the phase's window has started (+8, and +4 more when it is behind or overdue, ADR 0031), unblocks open tickets (+2 each, at most +10);
  - affinity to the caller's own history, matched against the tickets they **took before** (assigned to them and done, or started and still held: weight 3). A linked PR they authored (`ticket_git_links` author against `users.github_user_id` or `github_login`, weight 1) and a comment (weight 0.5) are secondary signals (the lead's call, 2026-12-02). Each ticket counts once with its strongest role, and a share under 15% is not a reason. The match is on area, `spec:*` and `needs:*` labels and phase; `size:*` and `complexity:*` describe effort, not domain, and never count. **Every history reason names the past tickets it rests on** (`matched`, the taken ones when there are any, newest first), e.g. "you did UL-179 and UL-185 in spec:realtime; unblocked by UL-185 that you did";
  - continuity: it is unblocked by a ticket the caller did (+20), it is in the same phase (+10) or shares a `spec:*` label (+10) with the caller's open work.
  - The answer also carries the caller's open work (`in_progress`: IN_PROGRESS, BLOCKED, IN_REVIEW), their soft WIP (`wip`), one sentence of `advice` ("Finish UL-x first" at the WIP limit), and `up_next`: blocked tickets whose only open needs are the caller's own open tickets.
- **Surfaces:** `services/next_ticket_service.py` is the one read model; REST `GET /api/v1/me/available-tickets?area=&phase=&limit=` and `GET /api/v1/me/next-tickets?limit=`, MCP `available_tickets(area, phase, limit)` and `suggest_next_tickets(limit)`, both read-only and both commit (they run `ensure_current`, ADR 0014). MCP adds each row's `url` and wraps phase titles with `untrusted()`; ticket titles stay plain like every list row.
- **The MCP cap goes from 37 to 39** for these two read-only tools; `test_mcp.py` locks the names and the cap, and `_docs/MCP-SETUP.md` lists them as safe to auto-approve.
- **People:** only the caller's own history is read, and only the caller sees it. The score ranks tickets for one person; nothing counts, scores or ranks people (the rule of the team views stands).

## Consequences
- "Nothing to take" now has an answer from data: the open phases' ready tickets, ordered the same way for everyone, plus a personal ranking with reasons.
- No migration, no write, no notification and no job: everything is computed on read in a fixed number of statements.
- The weights are a first guess, kept in one pure module; a test pins the order they produce on fixtures, so a change is deliberate.
- Taking a ticket is still `take_ticket` (or a status move), after the person chose; the tools never assign.

## Follow-ups
- A UI card on My work ("What can I take next") over `GET /me/next-tickets`; the generated hooks exist.
- `team_status.suggested_next` could reuse the availability rule instead of the cycle-only list.
