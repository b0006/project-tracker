---
id: 0004
title: Stateless JWTs revoked by token_version
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §5.1: 15-minute access JWT, a random refresh token stored sha256-hashed in the DB, rotation with reuse detection, optional Redis sessions for instant revocation.
- The tracker has a 12 h access JWT and a refresh JWT in an httpOnly cookie (code default 7 d; production sets 14 d via `JWT_REFRESH_TOKEN_EXPIRE_DAYS`), no session store, and needed immediate revocation for password change, lead reset and deactivation (SEC-02, D-16).
- Nine users, one SQLite DB, no Redis. Every request already loads the user row.

## Options considered
1. **Hashed refresh store + 15 min access:** library-standard; a new table, rotation and reuse logic, and a still-valid access token for up to 15 minutes after a reset.
2. **Stateless JWTs with a `tv` claim checked against `users.token_version` on every request:** one integer column, revocation is immediate for access and refresh alike; no per-device session list.

## Decision
Both JWTs carry `tv`; `check_session` (`api/src/core/deps.py`) refuses an inactive user, then any `tv` that differs from the user's current `token_version`. A self password change, a lead reset and a deactivation bump the version; a role change does not. The access TTL stays 12 h (D-38) because revocation no longer depends on expiry, and the UI refreshes on 401 anyway. The refresh cookie is reissued on login, refresh and password change.

## Consequences
**Easier:** no session table; revocation is immediate and shared by REST, refresh and the UI.
**Harder:** revocation is all-or-nothing per user (no "log out that one device"); refresh reuse is not detected; pre-phase JWTs without `tv` were invalidated once. (Refresh JWTs are no longer fully stateless: ADR 0012 adds single-use rotation, reuse detection and logout revocation on top of `tv`.)
**Revisit when:** someone needs per-device sessions or audit of active sessions, or the team grows past one SQLite instance.

## Follow-ups
- ADR 0012 (2026-11-07, review WR-02): logout and refresh rotation did not revoke the old refresh JWT. Fixed with a `jti` denylist; `tv` stays the all-sessions kill switch.
