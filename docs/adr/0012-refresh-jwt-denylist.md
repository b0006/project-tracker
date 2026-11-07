---
id: 0012
title: Single-use refresh JWTs with a jti denylist
status: accepted
date: 2026-11-07
deciders: Andrew (lead), Claude
---

## Context
- ADR 0004 made both JWTs stateless and revoked them only by bumping `token_version`. Logout only cleared the cookie in one browser, and `/auth/refresh` issued a new refresh JWT while the old one stayed valid for its full 7 days (code review WR-02).
- So a copied refresh cookie kept working after "Log out" (borrowed machine, profile export, malicious extension), and only a password change, a lead reset or a deactivation could stop it.
- Constraints: there are nine users and one SQLite DB, and deploys must be data-preserving. A deploy must not log everyone out.

## Options considered
1. **Bump `token_version` on logout:** no new table. But "Log out" on one device would end every device's session, and rotation would still leave the old refresh JWT valid.
2. **Session allowlist (`refresh_sessions`):** every valid refresh JWT has a row. This is the library-standard approach, but every existing cookie dies at deploy, and it needs a per-device lifecycle.
3. **Denylist of spent or logged-out `jti`s:** a refresh JWT is valid unless its `jti` is listed or its `tv` is stale. One small table, and existing cookies keep working.

## Decision
Option 3. Table `revoked_refresh_tokens(jti PK, user_id, reason, revoked_at, expires_at)` (migration 0007). The logic is in `auth_service.spend_refresh_token` / `revoke_refresh_token`:
- **Refresh:** a refresh JWT without a `jti` is refused. `check_session` runs first. A valid JWT is spent: its `jti` is listed with `reason='rotated'`, and a new access JWT and refresh JWT are issued.
- **Reuse inside `REFRESH_REUSE_GRACE` (30 s):** if a spent JWT comes back within 30 s, it is honoured. Two tabs share one cookie and can refresh at the same moment, so this is not theft.
- **Reuse after the grace window:** this is treated as theft. `token_version` is bumped, which ends every session of that user (the thief's too), and the response is 401 `session_revoked`.
- **Logout:** the presented refresh JWT is listed with `reason='logout'`. That also closes the grace window for a JWT that was already spent. Other devices keep their sessions. A missing, expired or foreign cookie is ignored, and logout always succeeds.
- **Pruning:** rows are deleted once their JWT's `exp` has passed, on every insert.

## Consequences
**Easier:**
- "Log out" now revokes that session.
- A stolen refresh JWT is usable only until the owner's next refresh, and the replay is detected.
- Deploying 0007 logs nobody out.

**Harder:**
- `/auth/refresh` and `/auth/logout` now write. They are short BEGIN IMMEDIATE transactions.
- A lost refresh response, where the server rotated but the browser never got the new cookie, ends that user's sessions on the next refresh more than 30 s later. The user signs in again.
- A logout does not end the 12 h access JWT already in memory. The UI drops it.

**Revisit when:** someone needs a per-device session list, or audit of active sessions.

## Follow-ups
- None.
