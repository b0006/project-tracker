---
id: 0024
title: Soft WIP limits, async daily and their two MCP tools
status: accepted
date: 2026-11-09
deciders: Andrew (lead), Claude
---

## Context
- The team's process doc asks people to finish before they start: one ticket in progress per person, one more while a ticket is blocked, and the review queue worked before new work is taken. It also replaces the stand-up with a short written daily: Progress, Blocker, Help, by 13:00 team time. The tracker showed neither, and most of the team works through AI clients.
- The pattern library has no rule for either. The phase keeps any blocking WIP rule, per-person scores and comments on dailies out of scope.
- With LLM help, a person's real capacity changes from week to week, so the lead wants to change the limits without a deploy (2026-11-08 scope change; it replaces the earlier "env only" plan).
- [ADR 0022](0022-mcp-tool-budget-36.md) reserved up to two MCP tools for this phase without naming them.

## Options considered
1. **Blocking WIP limits** (the take, the move or the assignment is refused over the limit): enforces the rule, but stops urgent work and pushes people to work around the tracker.
2. **Env-only limits**: simple, but every change needs a deploy, and the lead cannot give one person more room.
3. **Soft limits with env defaults and audited lead settings** (chosen): warnings only, numbers the lead changes at runtime, every change on record.
4. **A daily that writes to tickets** (a Blocker sets the ticket's status, adds an event or notifies): visible in the ticket history, but a daily post would silently change someone else's ticket.
5. **A daily computed on read** (chosen): the post is stored once; the team views derive what they show from it.

## Decision
- **WIP limits warn and never block.** Take, move and assign always go through. A person over their limit or a full review queue shows as counters and banners in the web app, and as additive warning fields on the REST and MCP responses of the write (`take_ticket`, `update_ticket`). Nothing is refused.
- **Env gives the defaults; the lead changes them at runtime.** The lead sets the team values and per-person overrides over REST and from the compact control on the Team page; every effective change writes append-only history rows (who, when, old and new value). There is no MCP tool to change the limits: settings stay a deliberate human action in the web app.
- **The daily feeds the team views on read.** A ticket named in a recent daily's Blocker is flagged as stuck in the team views, computed when they are read: no ticket write, no event, no notification. The Friday report gets the member's own Blockers as display-only hints next to its problems section; the report text is never written by the daily.
- **Two MCP tools fill Phase 5.4's two slots** in ADR 0022's allocation: `post_daily` (the token owner's post for today in team time, preview by default, writes only with `confirm`, `revision` required to edit) and the read-only `team_daily` (the team's day: who posted, when, and who has not). The rest of the cap of 36 stays with Phases 5.3 and 6, as allocated.

## Consequences
**Easier:**
- People see the rule while they work and can still break it when it matters; the lead sees who is overloaded instead of being asked.
- The daily changes no ticket, so a teammate's post can never move or reopen someone else's work, and the history stays clean.
- AI clients post and read the daily with the same rules and error codes as the web app; texts come back as untrusted data.

**Harder:**
- A soft rule is only as good as the team's attention: nothing stops a person from ignoring the warning.
- Stuck flags from dailies are derived on every read, so they cost a query on each team view.
- The MCP surface is full (36 of 36) now that Phases 5.3 and 6 are merged: a new tool needs a new ADR.

**Revisit when:** the team asks for a hard limit, or the daily needs comments, reactions or reminders beyond the bell.

## Follow-ups
- The architecture overview ([ARCHITECTURE.md](../ARCHITECTURE.md)) gains the WIP and daily components and the reminder job (05.4-19).
