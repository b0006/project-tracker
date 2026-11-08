---
id: 0018
title: A github system user marked is_system
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- GitHub automation writes ticket events. Each move should be credited to the teammate behind the GitHub account, but deliveries also come from accounts nobody has mapped yet.
- Phase 2 uses `actor_id=None` for the tracker's own moves (carry-over, shown as "Tracker"). Using NULL for GitHub as well would make "GitHub moved it" and "the tracker carried it" look the same, and any query that joins on the actor would drop those rows.
- An account that exists only for attribution must never become a way in: no login, no tokens, no password, no role, and no place in rosters or pickers.

## Options considered
1. **`actor_id=None` with `source: "github"` in the payload:** no schema change, but it is ambiguous with SYSTEM moves and every reader has to know the payload convention.
2. **A plain user named `github` with a random password:** credits work, but it shows up in the users list, assignee pickers, mentions, team status and the report roster, and a reset could make it a live login.
3. **A `github` system user with a new `users.is_system` flag:** a real row to credit, excluded by flag everywhere.

## Decision
Option 3 (D-18). Migration 0012 inserts the account: `github` (or `github-system` when a human already owns `github`), name GitHub, active member, the unusable hash `!system-account-no-login`, `is_system = 1`. `user_service.github_system_user(db)` is the one way code gets it, looked up by `is_system`, never by username. Moves by unmapped accounts are credited to it, and the account is queued in `github_unmapped_accounts`; mapped accounts are credited to the teammate (numeric `github_user_id` first, then a case-insensitive `github_login` match that binds the id). Exclusions:
- Sign-in: login answers `invalid_credentials` after the same dummy-hash check as for a missing user. `check_session`, API-token auth, `ApiTokenVerifier` and `_actor` refuse it.
- Admin actions: lead and CLI resets, deactivate, reactivate, role and profile changes are 409 `system_user` (after `require_lead`). `github` is a reserved username.
- Rosters and pickers: `list_users`, `get_user`, assignee validation, MCP `whoami` and username resolution, mentions, the team status and the Friday report roster all filter `is_system`. The first-run banner ignores it.

## Consequences
**Easier:**
- Every GitHub move has a real actor; the UI shows "GitHub" for it, and mapping an account later credits new moves to the teammate (past events are not rewritten).
- One flag covers every exclusion, and `test_github_system_user.py` checks each path.

**Harder:**
- Every new roster, picker or auth path must filter `is_system`. Forgetting it puts GitHub on the team page or in the report count.

**Revisit when:** another integration needs its own attribution account (for example Telegram in Phase 6).

## Follow-ups
- None.
