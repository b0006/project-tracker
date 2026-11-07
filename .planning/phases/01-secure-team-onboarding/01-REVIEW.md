---
phase: 01-secure-team-onboarding
reviewed: 2026-11-07T05:38:39Z
depth: standard
iteration: 2
diff_base: e84d9ffa8ed12043cbaa3ab28921d020c3647dae
scope_note: >-
  Iteration 2. It covers only the 41 source files changed after the first review (e84d9ff): the
  23 `fix(01)` review-fix commits, the two post-audit fixes (legacy ticket forms now use
  errorMessage, and the README) and the CSP enforcement flip (a593f6d). Iteration 1's 46 findings
  (CR-01..09, CR-UI-01..02, WR-01..13, WR-UI-01..08, IN-01..14, IN-UI-01..09) and how each was
  handled are in 01-REVIEW-DISPOSITION.md. New IDs continue at CR-10, WR-30 and IN-30 so they do
  not collide with iteration 1. Tests, CLAUDE.md, docs/ARCHITECTURE.md and ADR 0012 were read as
  context only. A targeted pytest run (refresh denylist, migration guard, CI contract, snapshot,
  CSP report and Argon2 offload: 50 tests) passed.
files_reviewed: 41
files_reviewed_list:
  - .env.example
  - .github/workflows/ci.yml
  - api/alembic/env.py
  - api/alembic/versions/0007_revoked_refresh_tokens.py
  - api/src/api/v1/attachments.py
  - api/src/api/v1/auth.py
  - api/src/api/v1/csp_report.py
  - api/src/api/v1/tickets.py
  - api/src/core/config.py
  - api/src/core/deps.py
  - api/src/core/migration_guard.py
  - api/src/mcp_server/auth.py
  - api/src/models/__init__.py
  - api/src/models/revoked_refresh_token.py
  - api/src/services/__init__.py
  - api/src/services/attachment_service.py
  - api/src/services/auth_service.py
  - api/src/services/user_service.py
  - deploy/scripts/remote-install.sh
  - deploy/scripts/snapshot_db.py
  - ui/nginx.conf
  - ui/src/app/providers/StoreProvider/devTools.ts
  - ui/src/app/providers/StoreProvider/store.ts
  - ui/src/app/providers/router/AuthGuard.tsx
  - ui/src/features/ApiTokens/IssueModal.tsx
  - ui/src/features/AuthByCredentials/LoginForm.tsx
  - ui/src/features/ChangePassword/ChangePasswordForm.tsx
  - ui/src/features/CommentForm/CommentForm.tsx
  - ui/src/features/CreateTicket/CreateTicketModal.tsx
  - ui/src/features/Logout/index.ts
  - ui/src/features/Logout/useLogout.ts
  - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/features/UserForm/UserForm.tsx
  - ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
  - ui/src/pages/SettingsPage/SettingsPage.tsx
  - ui/src/pages/UsersPage/UsersPage.tsx
  - ui/src/shared/api/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx
  - ui/src/widgets/Header/Header.tsx
findings:
  critical: 0
  warning: 4
  info: 10
  total: 14
status: issues_found
---

# Phase 1: Code Review Report (iteration 2)

**Reviewed:** 2026-11-07T05:38:39Z
**Depth:** standard
**Files Reviewed:** 41
**Status:** issues_found
**Iteration:** 2. Iteration 1's 46 findings and their dispositions are in `01-REVIEW-DISPOSITION.md`.

## Summary

This pass checks that the 23 review fixes, the two post-audit fixes and the CSP enforcement flip are correct and did not add new bugs. Most fixes hold up when traced through the code:

- **Fixes verified correct:**
  - **WR-01:** the `populate_existing` re-read after the token-touch commit sees rows from the handler's own transaction.
  - **WR-13:** the savepoints are opened before any mutation, so an IntegrityError rolls back only the savepoint, and the actor is not expired.
  - **WR-09:** login commits before Argon2, `expire_on_commit=False` keeps `user` loaded, and nothing touches the DB after the check.
  - **Migration 0007:** a new table only. The model and migration agree on index and FK names, and existing cookies stay valid.
  - **Theft response:** the refresh adapter commits the `token_version` bump before re-raising. `check_session` runs before the denylist lookup, so one stolen token bumps the version only once.
  - **`snapshot_db.py`:** the image has no `USER`, so the snapshot runs as root, the same as the api, and leaves no root-owned `-wal`/`-shm` files the api cannot open.
  - **`migration_guard`:** wired into both `configure` calls.
  - **CI contract step:** `git add -N` plus the porcelain check catches new untracked generated files.
  - **RTK request-handle `reset()`:** exists in RTK 2.11.2 and clears both the args and the result.
  - **AuthGuard `useMeQuery` subscription:** shares the boot `fetchMe` cache key. `/auth/me` 401s are exempt, so it cannot loop.
  - **devTools:** disabled in production, and in development the sanitizers cover the `token` / `temporary_password` keys.
  - **Enforced CSP:** identical on both locations, and the static test now accepts only the enforced header name.
- **Finding 1, CSP report limiter:** slowapi evaluates the new all-clients limit *before* the per-address limit, so one client can use up the global CSP-report budget in a single burst. Now that the CSP is enforced, that blinds violation reporting for an hour.
- **Finding 2, theft response:** the refresh denylist's theft response also fires on an ordinary lost refresh response followed by a reload. That logs the user out on every device.
- **Finding 3, change-password lock:** change-password keeps the BEGIN IMMEDIATE write lock, which every request needs, across up to three Argon2id runs.
- **Finding 4, logout race:** a logout that races an in-flight refresh can still leave a valid session, even though ADR 0012 now promises "Log out revokes that session". This is iteration 1's IN-UI-04, made concrete by the denylist design.

No critical issues were found.

## Narrative Findings (AI reviewer)

## Warnings

### WR-30: The all-clients CSP-report limit is checked before the per-address limit, so one client exhausts it in one burst

**File:** `api/src/api/v1/csp_report.py:102-105` (the limit values are in `api/src/core/config.py:61-64`)
**Issue:** slowapi appends static limits in the order the decorators are applied, bottom-up, and `__evaluate_limits` hits them in list order. It stops at the first failure, but every limit checked before that failure has already been counted. The runtime order is:

`src.api.v1.csp_report.csp_report [('300 per 1 hour', '_global_key'), ('60 per 1 minute', 'get_remote_address')]`

So every request first takes a slot from the global bucket and only then hits the per-address check. A single client sending 300 POSTs in one second gets 60 x 204 and 240 x 429, and the global bucket (300/hour) is already empty. For the rest of the hour, every real browser's report gets a 429.

With the CSP now enforced (a593f6d), these reports are the only signal of an injection attempt being blocked. The per-address limit was meant to make this take at least 5 addresses, but it does not. The login limiter does not have this problem: its global limit is dynamic, and slowapi evaluates dynamic limits after static ones.

A related unverified concern: if the Cloudflare beacon's RUM POST ever goes cross-origin (to `cloudflareinsights.com`) rather than to the same-origin `/cdn-cgi/rum` that the nginx comment assumes, `connect-src 'self'` would produce one report per page view. That noise would use up the same 300/hour budget.

**Fix:** Put the per-address decorator closest to the function so it is evaluated first, and give it an hourly budget well below the global one. Then exhausting the global bucket takes several addresses. Add a test where one address sends 400 requests and a second address still gets 204.
```python
@router.post("/csp-report", status_code=204, include_in_schema=False)
@limiter.limit(settings.CSP_REPORT_GLOBAL_RATE_LIMIT, key_func=_global_key)  # evaluated second
@limiter.limit(settings.CSP_REPORT_RATE_LIMIT)                               # evaluated first
async def csp_report(request: Request) -> Response: ...

# config.py
CSP_REPORT_RATE_LIMIT: str = "20/minute;60/hour"   # >= 5 addresses to drain 300/hour
```

### WR-31: The refresh "theft" response also fires on a lost refresh response, logging the user out on every device

**File:** `api/src/services/auth_service.py:110-120`, `ui/src/shared/api/rtkApi.ts:37-58`, `ui/src/app/providers/router/AuthGuard.tsx:46-56`
**Issue:** Any refresh JWT presented more than 30 s after it was spent is treated as stolen: `token_version` is bumped, which ends every session of that user, and the response is 401 `session_revoked`. ADR 0012 describes the lost-response case only in passing, but the UI makes it easy to reach:
1. A refresh reaches the server, and the server rotates A to B. The response is lost (a mobile network switch, a Cloudflare/RU reachability blip, a laptop lid closed mid-request), so the browser keeps cookie A.
2. `refreshAccessToken` catches the failure, clears the access token and returns `expired`. The base query dispatches `sessionExpired`, and the user lands on Login.
3. The user reloads the tab a minute later. That is the natural reaction, and it is more likely than typing the password again. AuthGuard's boot refresh sends cookie A, now more than 30 s after it was spent: theft response. Every device of that user is logged out, and the banner says the session was revoked.

There is no attacker in this chain. Given that the team works mostly from Russia through Cloudflare (deploy/README "Russia/Cloudflare note"), lost responses are a realistic, recurring event. Each one becomes a forced logout on every device, and each looks like a security incident. The theft response has no evidence of a second holder. It only knows the token is old.

**Fix:** Treat a reuse as theft only when there is evidence of two holders, meaning the successor JWT has itself been used. Record the successor on rotation (migration `0008`, a nullable `successor_jti` column). On a reuse after the grace window:
- If the successor was never presented, refuse with a plain 401 and do not bump `token_version`. Only this browser must sign in again.
- If the successor *was* presented, it is theft. Bump `token_version` as now.
```python
row = await db.get(RevokedRefreshToken, payload.jti)
if row.reason == "rotated":
    if utcnow() - row.revoked_at <= REFRESH_REUSE_GRACE:
        return user
    successor_used = row.successor_jti and await db.get(RevokedRefreshToken, row.successor_jti)
    if not successor_used:
        raise AuthenticationError("invalid_token", "Sign in again.")  # lost response, no bump
    user.token_version = (user.token_version or 0) + 1
    await db.flush()
    raise RefreshTokenReusedError()
```
The refresh route must pass the jti it is about to issue into `spend_refresh_token`. `create_refresh_token(..., jti=...)` already accepts one. Update ADR 0012's consequences to match.

### WR-32: change-password holds the global SQLite write lock across up to three Argon2id runs

**File:** `api/src/services/user_service.py:133-152`, `api/src/api/v1/auth.py:152-171`
**Issue:**
- **How long the lock is held:** the auth dependency's `db.get(User, …)` opens the request's transaction with `BEGIN IMMEDIATE`. `change_password` then awaits three Argon2id operations (64 MiB, t=3, p=4) before the route commits:
  1. verify the current password;
  2. the `password_reused` verify;
  3. hash the new password.
- **What that blocks:** under D-27 *every* transaction, including plain reads, starts with `BEGIN IMMEDIATE`. So while those Argon2 runs are in flight, every other REST request, MCP tool call, token touch, refresh and logout waits on `busy_timeout`, roughly 0.5 to 1.5 s per call on the shared droplet.
- **WR-09's own wording:** the fix freed the event loop but kept this lock deliberately to avoid the reset race. That conflicts with the hard invariant "SQLite transactions are BEGIN IMMEDIATE and short".
- **Who can trigger it:** the route is reachable with any access JWT *or* any `skut_` API token (`get_current_user_allow_pending` accepts both), and is limited only per address. A leaked API token, or a script looping on change-password, can therefore keep the whole tracker stalling.

**Fix:** Keep the race protection with an optimistic compare-and-set rather than a held lock:
1. Snapshot `password_hash` and `token_version`.
2. End the transaction in the adapter.
3. Run Argon2 with no transaction open.
4. Re-read with `populate_existing=True`, and write only if both values are unchanged. Otherwise a reset or another change landed in between, so refuse.

Split the service so that the adapter still owns `commit()`:
```python
# user_service
async def prepare_password_change(user, current, new) -> tuple[str, str, int]:
    if not await _verify(current, user.password_hash): raise BadRequestError("invalid_current_password", ...)
    await check_new_password(user, new)
    return await _hash(new), user.password_hash, user.token_version  # DB-free

async def apply_password_change(db, user_id, new_hash, seen_hash, seen_tv) -> User:
    u = await db.get(User, user_id, populate_existing=True)
    if u.password_hash != seen_hash or u.token_version != seen_tv:
        raise AuthenticationError("session_revoked", "Your session was revoked. Log in again.")
    u.password_hash, u.must_change_password = new_hash, False
    u.token_version = (u.token_version or 0) + 1
    await db.flush(); return u

# auth.change_password: await db.commit() before prepare_..., then apply_..., then commit.
```

### WR-33: A logout that races an in-flight refresh still leaves a valid session (IN-UI-04, now a broken ADR 0012 guarantee)

**File:** `ui/src/features/Logout/useLogout.ts:19-33`, `ui/src/shared/api/tokenManager.ts:50-54`, `ui/src/shared/api/rtkApi.ts:33-64`
**Issue:**
- **What ADR 0012 now promises:** "Log out" revokes this session, and the new `useLogout` is the only manual logout path.
- **How the race goes:**
  1. `useLogout` calls `clearAccessToken()`, which also sets `refreshPromise = null` but cannot cancel a refresh already on the wire.
  2. It then sends `/auth/logout` with the cookie the browser holds at that moment, A.
  3. The server serializes the two. The refresh spends A and issues B. The logout then flips A's row to `logout`. **B is never listed.**
  4. The refresh response then calls `setAccessToken(B's access token)` after the logout. Depending on which `Set-Cookie` the browser applies last, it also stores cookie B.
- **The result:** the user sees the Login page, but a reload boots straight back into the account (AuthGuard's silent refresh with B), and B stays valid for the full refresh lifetime.
- **Likelihood:** low, because the proactive refresh fires near expiry or on a 401. But the failure is silent, and it defeats the exact promise WR-02 was meant to deliver. Iteration 1 deferred this as IN-UI-04 when logout had no server-side effect. With the denylist it is now a correctness gap in a security feature.

**Fix:** Let any in-flight refresh settle before logging out, so the logout presents the *newest* cookie. Also add the epoch guard from IN-UI-04, so a late refresh result cannot re-arm the token:
```ts
// tokenManager.ts
let epoch = 0
export const getEpoch = () => epoch
export function clearAccessToken() { accessToken = null; tokenExpiresAt = null; refreshPromise = null; epoch++ }

// rtkApi.ts, inside the refresh IIFE
const started = getEpoch()
...
if (getEpoch() !== started) return { token: null, reason: 'expired' }  // logged out meanwhile
setAccessToken(data.access_token)

// useLogout.ts
await getRefreshPromise()?.catch(() => undefined)   // logout must see the rotated cookie
clearAccessToken()
await logout().unwrap().catch(() => undefined)
```
Export `getRefreshPromise` from `@/shared/api`. Add a test with a refresh held open while logout runs, asserting that the logout request is sent after the refresh resolves and that no token is in memory afterwards.

## Info

### IN-30: The enforced CSP trusts the whole `static.cloudflareinsights.com` origin

**File:** `ui/nginx.conf:57`, `ui/nginx.conf:67`
**Issue:** `script-src 'self' https://static.cloudflareinsights.com` lets an HTML-injection payload load *any* script on that host, not only the RUM beacon. The risk is small, because the host is Cloudflare's. But it does widen the enforced policy for analytics that the tracker does not use.
**Fix:** Turn off Web Analytics auto-injection for `ulbi.soadap.com` in the Cloudflare dashboard and drop the source. Or narrow it to the beacon path prefix: `https://static.cloudflareinsights.com/beacon.min.js/` (the trailing slash makes it a path prefix, which matches the versioned beacon URL).

### IN-31: Legacy ticket forms now hide actionable reasons (file too large, empty upload, wrong ticket)

**File:** `ui/src/features/MarkdownEditor/MarkdownEditor.tsx:64-67`, `ui/src/features/CommentForm/CommentForm.tsx:22-25`, `ui/src/features/CreateTicket/CreateTicketModal.tsx:72-75`, `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx:31-34,143-145`
**Issue:**
- **Codeless errors:** T-01-31 replaced raw `detail` with mapped copy. But the attachment and ticket routes still raise `HTTPException` with no `code` (IN-02), so an upload over 25 MB (413 from nginx or the api), an empty file (400), a missing comment (404) or a 410 "file missing" all become "Upload failed" or GENERIC_ERROR. Before, the user saw why it failed.
- **Codes with no copy:** codes that do arrive but have no entry, such as `bad_request` from WR-06 and `not_found`, become "Something went wrong. Try again." That copy suggests retrying something that will never succeed.
**Fix:** Have `getErrorCode` return a client code for HTTP 413 (`file_too_large` → "Files can be up to 25 MB."), and add copy for `not_found` and `bad_request`. Better, finish IN-02 so those routes raise `AppError` with codes.

### IN-32: Reuse inside the grace window forks an independent refresh chain that is never detected

**File:** `api/src/services/auth_service.py:114-116`, `api/src/api/v1/auth.py:121-125`
**Issue:** Inside the 30 s grace window, a spent JWT is honoured and the route mints a *new*, unlisted refresh JWT with a new jti. So two presenters within 30 s (two tabs, or the owner and a thief) end up on two independent chains. Neither will ever present the other's spent token, so reuse detection can never fire, and each chain lives for the full refresh lifetime. ADR 0012's consequence "a stolen refresh JWT is usable only until the owner's next refresh, and the replay is detected" does not hold for a replay inside the window.
**Fix:** Record the successor jti on rotation (see WR-31). Inside the grace window, re-issue the refresh JWT with `jti=row.successor_jti` (`create_refresh_token` already accepts `jti=`), so racing tabs share one chain and later reuse is still detected. Correct the ADR wording.

### IN-33: ADR 0012 and CLAUDE.md say the refresh JWT lasts 7 days; production issues 14

**File:** `deploy/scripts/remote-install.sh:27`
**Issue:** The box env file sets `JWT_REFRESH_TOKEN_EXPIRE_DAYS=14`. The new ADR 0012, the denylist row lifetime, and the "a copied cookie keeps working" exposure all assume 7 days. Because this file is written only on first deploy, the live value is 14.
**Fix:** Pick one value. Either change the live env file and the template to 7, or document 14 in ADR 0012, ADR 0004 and CLAUDE.md.

### IN-34: The upload cleanup also runs when the commit actually succeeded

**File:** `api/src/api/v1/attachments.py:55-70`
**Issue:** `except BaseException` around `await db.commit()` also catches a `CancelledError` delivered after aiosqlite's worker thread has already executed `COMMIT`. In that case the file is unlinked while its row persists, and downloads return 410.
**Fix:** Catch `Exception` only. Or, on `CancelledError`, re-check whether the row exists before unlinking, using a fresh session after the cancel.

### IN-35: The first unknown-username login after a restart takes about twice as long

**File:** `api/src/services/auth_service.py:35-48`
**Issue:** `_dummy_hash()` is built lazily inside the first unknown-user verify, so that one response runs hash + verify (2x Argon2). That gives a one-off per-process timing difference between "no such user" and "wrong password".
**Fix:** Warm it at startup, for example `await asyncio.to_thread(auth_service._dummy_hash)` in the app lifespan.

### IN-36: The global login limit is a lockout lever; bounding concurrency would cap memory without one

**File:** `api/src/api/v1/auth.py:62-71`, `api/src/core/config.py:57-59`
**Issue:** `LOGIN_GLOBAL_RATE_LIMIT=60/minute` counts every attempt, including successful ones. Twelve addresses at the per-address limit (or fewer, given IN-14's XFF trust) keep every teammate from signing in. ARCHITECTURE.md documents this trade-off. The goal is to bound concurrent 64 MiB Argon2 work, which an `asyncio.Semaphore` around `check_credentials` does directly, with no lockout.
**Fix:** Wrap the Argon2 call in a module-level `asyncio.Semaphore(2)`, and raise or drop the global counter.

### IN-37: The pre-deploy snapshot covers only the DB and is taken while the old api still writes

**File:** `deploy/scripts/remote-install.sh:53-69`, `deploy/scripts/snapshot_db.py`
**Issue:**
- **Writes after the snapshot:** the old api keeps serving between the snapshot and `compose up` stopping it, so a restore loses those writes.
- **Attachments are not in the snapshot:** a restore brings back rows for attachments deleted since then. WR-05 now unlinks their files after commit, so those rows return 410. Files uploaded since the snapshot become orphans.
**Fix:** Document both in the restore runbook (deploy/README.md "Rollback"). Optionally `$DC stop api` right before the snapshot, which gives a few seconds of downtime but a write-complete snapshot.

### IN-38: Attachment download bypasses the token refresh

**File:** `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx:124-146`
**Issue:**
- **No refresh:** the rewritten download uses raw `fetch` with `getAccessToken() ?? ''`, so an expired or missing access token produces a 401 and a toast. It never refreshes the token.
- **Misleading copy:** for `session_revoked` the toast says "You've been logged out." while the app stays signed in; for `invalid_token` it shows generic copy.
**Fix:** Before fetching, `if (isTokenExpiringSoon()) await refreshAccessToken()`. On a 401, refresh once and retry, and dispatch `sessionExpired` only if the refresh fails.

### IN-39: The `?order=` allowlist has no tiebreaker, so paging is unstable on non-unique columns

**File:** `api/src/api/v1/tickets.py:144-149`
**Issue:** Sorting by `status`, `area`, `type`, `priority`, `due_date` or `closed_at` with `limit`/`offset` and no unique secondary key lets SQLite return equal rows in a different order per page. Tickets can repeat or be skipped across pages, for MCP clients that page as well as for the UI. Also, `priority` sorts alphabetically (HIGH < LOW < MEDIUM < URGENT).
**Fix:** `stmt.order_by(col.desc() if desc else col.asc(), Ticket.id.desc())`. Sort `priority` with a `case()` rank.

---

_Reviewed: 2026-11-07T05:38:39Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
_Iteration: 2 (iteration 1's 46 findings: 01-REVIEW-DISPOSITION.md)_
