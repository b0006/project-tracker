---
id: 0012
title: Single-use refresh JWTs with a jti denylist
status: accepted
date: 2026-11-07
deciders: Andrew (lead), Claude
---

## Context
- ADR 0004 made both JWTs stateless and revoked them only by bumping `token_version`. Logout only cleared the cookie in one browser, and `/auth/refresh` issued a new refresh JWT while the old one stayed valid for its full lifetime: 14 days in production (`JWT_REFRESH_TOKEN_EXPIRE_DAYS=14` in the box env file), 7 days by default (code review WR-02). The denylist rows live as long as the JWT they block.
- So a copied refresh cookie kept working after "Log out" (borrowed machine, profile export, malicious extension), and only a password change, a lead reset or a deactivation could stop it.
- Constraints: there are nine users and one SQLite DB, and deploys must be data-preserving. A deploy must not log everyone out.

## Options considered
1. **Bump `token_version` on logout:** no new table. But "Log out" on one device would end every device's session, and rotation would still leave the old refresh JWT valid.
2. **Session allowlist (`refresh_sessions`):** every valid refresh JWT has a row. This is the library-standard approach, but every existing cookie dies at deploy, and it needs a per-device lifecycle.
3. **Denylist of spent or logged-out `jti`s:** a refresh JWT is valid unless its `jti` is listed or its `tv` is stale. One small table, and existing cookies keep working.

## Decision
Option 3. Table `revoked_refresh_tokens(jti PK, user_id, reason, revoked_at, expires_at, successor_jti)` (migration 0007; `successor_jti` added in 0008). The logic is in `auth_service.spend_refresh_token` / `revoke_refresh_token`:
- **Refresh:** a refresh JWT without a `jti` is refused. `check_session` runs first. A valid JWT is spent: its `jti` is listed with `reason='rotated'` and the `successor_jti` of the refresh JWT issued in its place, and a new access JWT and refresh JWT are issued.
- **Reuse inside `REFRESH_REUSE_GRACE` (30 s):** if a spent JWT comes back within 30 s, it is honoured. Two tabs share one cookie and can refresh at the same moment, so this is not theft. The re-issued refresh JWT carries the **same** `successor_jti`, so both tabs stay on one chain and a later replay of either copy is still detected (IN-32). If the successor was logged out meanwhile, the reuse is refused.
- **Reuse after the grace window, successor used:** the successor has been presented to `/auth/refresh` or `/auth/logout`, so two parties held this session. That is theft: `token_version` is bumped, which ends every session of that user (the thief's too), and the response is 401 `session_revoked`.
- **Reuse after the grace window, successor never used:** the usual cause is a lost refresh response (the server rotated, the browser kept the old cookie, the user reloaded). There is no evidence of a second holder, so nothing is bumped: the unused successor is listed with `reason='superseded'`, so a thief who spent the JWT first cannot keep using it, and the response is 401 `invalid_token`. Only that browser signs in again (WR-31). Rows spent before 0008 have no successor and get the same answer, without the cancel.
- **Logout:** the presented refresh JWT is listed with `reason='logout'`. That also closes the grace window for a JWT that was already spent. If the presented JWT was already spent (a refresh raced the logout and rotated the cookie), the newest still-valid JWT of its chain is listed too, so the rotated cookie the browser may have kept dies with the logout. The UI also waits for an in-flight refresh before it logs out, and a session epoch stops a late refresh from re-arming the access token (WR-33). Other devices keep their sessions. A missing, expired or foreign cookie is ignored, and logout always succeeds.
- **Pruning:** rows are deleted once their JWT's `exp` has passed (plus a 60 s margin for grace-window copies of one successor), on every insert.

## Consequences
**Easier:**
- "Log out" now revokes that session.
- A stolen refresh JWT is usable only until the owner's next refresh. If the thief refreshed first and keeps using the chain, the owner's next refresh is detected as theft and every session ends. If the thief refreshed first and then stopped, the owner's next refresh cancels the thief's unused successor (the thief keeps only the access JWT already minted, up to 12 h).
- Tabs racing inside the grace window share one chain, so a replay of either copy is detected too.
- Deploying 0007 or 0008 logs nobody out.

**Harder:**
- `/auth/refresh` and `/auth/logout` now write. They are short BEGIN IMMEDIATE transactions.
- A lost refresh response, where the server rotated but the browser never got the new cookie, ends that browser's session on its next refresh more than 30 s later (401 `invalid_token`, no banner). The user signs in again on that device; other devices are not affected (WR-31; before 0008 it ended every session).
- A theft is recognised only once the thief and the owner have both used the chain. A thief who spends a stolen JWT and stops is not reported as theft, only cut off.
- A logout does not end the 12 h access JWT already in memory. The UI drops it.

**Revisit when:** someone needs a per-device session list, or audit of active sessions.

## Follow-ups
- 2026-11-07, code review iteration 2: WR-31 (a lost refresh response no longer logs out every device; theft needs a used successor) and IN-32 (the grace window keeps one chain) were folded into the Decision above, with migration 0008. WR-33 (a logout racing a refresh left the rotated cookie valid) is closed in the Logout bullet.
