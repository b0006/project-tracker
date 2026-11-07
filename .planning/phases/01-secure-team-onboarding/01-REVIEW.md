---
phase: 01-secure-team-onboarding
reviewed: 2026-11-07T04:09:11Z
depth: standard
scope_note: Whole phase-1 source scope (82 files). Reviewed by two parallel gsd-code-reviewer agents (backend/infra 45 files, UI 37 files) and merged by the orchestrator; tests and docs were read as context, not as targets. The evaluation-scope resolver under-reported the phase files, so the orchestrator widened the scope to every non-planning source file changed since dc2e29e except files touched only by the mechanical ruff-baseline commit c0b74b9.
files_reviewed: 82
files_reviewed_list:
  - .github/workflows/ci.yml
  - api/Dockerfile
  - api/alembic/env.py
  - api/alembic/versions/0006_roles_and_account_security.py
  - api/pyproject.toml
  - api/src/api/v1/__init__.py
  - api/src/api/v1/api_tokens.py
  - api/src/api/v1/attachments.py
  - api/src/api/v1/auth.py
  - api/src/api/v1/comments.py
  - api/src/api/v1/csp_report.py
  - api/src/api/v1/search.py
  - api/src/api/v1/tickets.py
  - api/src/api/v1/users.py
  - api/src/cli.py
  - api/src/core/config.py
  - api/src/core/db.py
  - api/src/core/deps.py
  - api/src/core/errors.py
  - api/src/core/security.py
  - api/src/core/types.py
  - api/src/export_openapi.py
  - api/src/main.py
  - api/src/mcp_server/__init__.py
  - api/src/mcp_server/auth.py
  - api/src/mcp_server/serializers.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/__init__.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/mcp_server/tools/users.py
  - api/src/models/api_token.py
  - api/src/models/attachment.py
  - api/src/models/user.py
  - api/src/schemas/__init__.py
  - api/src/schemas/auth.py
  - api/src/schemas/user.py
  - api/src/services/__init__.py
  - api/src/services/attachment_service.py
  - api/src/services/auth_service.py
  - api/src/services/authz.py
  - api/src/services/comment_service.py
  - api/src/services/search_service.py
  - api/src/services/user_service.py
  - deploy/compose.yml
  - deploy/scripts/deploy.sh
  - ui/eslint.config.js
  - ui/nginx.conf
  - ui/openapi-config.mjs
  - ui/package.json
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/app/providers/router/AuthGuard.tsx
  - ui/src/app/providers/router/RequireLead.tsx
  - ui/src/entities/User/api/cacheTags.ts
  - ui/src/entities/User/index.ts
  - ui/src/entities/User/lib/loginMessage.ts
  - ui/src/entities/User/model/authSlice.ts
  - ui/src/entities/User/model/selectors.ts
  - ui/src/entities/User/model/types.ts
  - ui/src/entities/User/ui/RoleTag/RoleTag.tsx
  - ui/src/entities/User/ui/RoleTag/index.ts
  - ui/src/features/AuthByCredentials/LoginForm.tsx
  - ui/src/features/ChangePassword/ChangePasswordForm.tsx
  - ui/src/features/ChangePassword/index.ts
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/features/UserAdminActions/index.ts
  - ui/src/features/UserForm/UserForm.tsx
  - ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
  - ui/src/pages/ChangePasswordPage/index.ts
  - ui/src/pages/LoginPage/LoginPage.tsx
  - ui/src/pages/SettingsPage/SettingsPage.tsx
  - ui/src/pages/UsersPage/UsersPage.tsx
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/api/tokenManager.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/ui/OneTimeSecret/OneTimeSecret.tsx
  - ui/src/shared/ui/OneTimeSecret/index.ts
  - ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx
  - ui/src/widgets/Header/Header.tsx
  - ui/src/widgets/Sidebar/Sidebar.tsx
  - ui/vitest.config.ts
findings:
  critical: 2
  warning: 21
  info: 23
  total: 46
status: issues_found
---

# Phase 1: Code Review Report (backend / infra half)

**Reviewed:** 2026-11-07T04:09:11Z
**Depth:** standard
**Files Reviewed:** 45
**Status:** issues_found

> **Scope:** this report covers only the backend/infra half of the phase scope: `api/`, `deploy/compose.yml`, `deploy/scripts/deploy.sh` and `.github/workflows/ci.yml`. A parallel reviewer covers the UI half, and the orchestrator merges the two. Context files were read but are not findings targets: the tests, `deploy/scripts/remote-install.sh`, `deploy/edge/ulbi.caddy`, `ui/nginx.conf` and migrations 0002/0003.

## Summary

**UI half:**
I reviewed the 37 UI files changed since `dc2e29e` against CLAUDE.md (FSD rules), 01-UI-SPEC.md and 01-CONTEXT.md, using the generated client, `store.ts` and the installed `@reduxjs/toolkit@2.11.2` source for cross-reference. `npm run lint` is clean (one unrelated warning in TicketList). `vitest run` passes 94/94.

The structure is sound: the access token lives only in module memory, a 400 from `/auth/change-password` cannot reach the logout path, the forced-change guard re-redirects on Back, the inline-image allowlist matches the server's `INLINE_ALLOWLIST`, and the CSP is set only on the SPA locations. Two problems still have to be fixed before this ships:

1. **The one-time temporary password stays in the Redux store.** The "read once, then drop it from the mutation cache" `reset()` calls in UserForm and UserAdminActions do nothing on the first use, because they capture a stale hook closure. I proved this with a throwaway harness (real store + real `UserForm` + stubbed `fetch`). After the reveal, `store.getState().api.mutations` still held `{"endpointName":"createUser", ..., "temporary_password":"SECRET-TEMP-PW-123"}`. The unit tests mock `reset` as a `vi.fn()` spy, so they pass and hide the bug.
2. **The "a user demoted mid-session gets the correct nav" contract (UI-SPEC §1, line 311) does not work for any session that began on the Login page.** The base query invalidates the `auth` tag on a 403 `forbidden`, but nothing subscribes to `me` in that flow, so nothing refetches.

The warnings cover lost one-time reveals (a failed list refetch, closing during an in-flight create), cached data surviving a manual logout, the logout reason lost on reload, secrets visible in Redux DevTools, and some robustness gaps.

**Backend/infra half:**

The security core holds up when traced end to end:
- `tv` is required by `decode_token` and checked on the access path (`deps._authenticate`) and the refresh path (`auth.refresh`). Both go through `check_session`.
- The forced-change gate is on every non-auth router. I grepped every router module: only `/auth/me` and `/auth/change-password` use `get_current_user_allow_pending`. Every MCP tool calls `_actor`, which refuses a pending user.
- Lead-only checks live in `user_service`, and the MCP tools repeat them before the user lookup.
- No MCP tool returns a temporary password.
- Attachments: type sniffing, the inline allowlist, the Content-Disposition fallback, `nosniff` and the sandbox CSP are all correct.
- The download handler ends the transaction before `FileResponse`.
- The production guard runs at `Settings()` construction, so it covers the api, alembic and the CLI.
- Migration 0006 is safe for the audited production data: one user `andrew` (id 1), revision 0005, 0 tickets. The duplicate check runs before any DDL, the CHECK constraint is column-level so `downgrade()` can drop it, and the FTS triggers are created before the rebuild.

No finding rises to BLOCKER. The most important ones:

- **WR-01:** after the API-token `last_used_at` touch commits, the rest of the request runs in a new transaction on stale identity-map data. The authorization checks and the last-lead / password logic then rely on rows read in a transaction that has already committed.
- **WR-02:** a refresh cookie can never be revoked by logout or by rotation. It stays valid for 7 days unless `token_version` is bumped.
- **WR-04:** `me` is a valid new username but a reserved word in MCP.
- **WR-07:** the public CSP sink can write up to 10 log lines per request. That is enough to push real API logs out of the 30 MB json-file rotation.
- **WR-10:** `alembic/env.py` sets `render_as_batch=True`, so autogenerate defaults to the batch mode that destroyed the tickets FTS triggers in 0003.

## Critical Issues

### CR-UI-01: Temporary password persists in the RTK Query mutation cache (stale `reset` closure)

**File:** `ui/src/features/UserForm/UserForm.tsx:39,62-67` and `ui/src/features/UserAdminActions/UserAdminActions.tsx:53,77-90`
**Issue:** The `reset` returned by `useMutation` is `useCallback(() => { if (promise) setPromise(undefined) ... }, [promise, ...])` (RTK `buildHooks.ts:2224`). Both call sites call a `reset` captured *before* the mutation was triggered:
- `UserForm.handleSubmit` is the closure from the render in which the button was clicked. On the first create, `promise` in that closure is `undefined`, so `forgetResult()` is a no-op.
- `UserAdminActions.confirmReset` builds the `modal.confirm` `onOk` when the menu item is clicked. That captures `forgetResetResult` while `promise` is still `undefined` (or is the previous reset's promise), so the new result is never removed.

The fulfilled entry, including `data.temporary_password`, therefore stays in `state.api.mutations[requestId]` until the next trigger of the same hook or until the component unmounts. `UserForm` is mounted for as long as the Users page is open (`open` only toggles the Modal), and every row keeps its `UserAdminActions` mounted. So the secret outlives "I've saved the password" and the modal close. It can be read through Redux DevTools or any later state dump, which breaks the locked rule "component state only: never Redux, the RTK cache". I confirmed this at runtime: after the reveal, the store contained the temporary password. `UsersPage.test.tsx:18,135` and `UserAdminActions.test.tsx` only assert that a mocked `reset` spy was called, so they cannot catch this.
**Fix:** Drop the result through the request's own promise. Its `reset()` dispatches `removeMutationResult` for that exact `requestId` (`buildInitiate.ts:567`) and does not depend on hook state:
```ts
// UserForm.handleSubmit
const req = createUser({ userCreateRequest: { ... } })
const res = await req.unwrap().finally(() => req.reset())
setReveal({ name: res.user.name, username: res.user.username, password: res.temporary_password })

// UserAdminActions.confirmReset onOk
const req = resetPassword({ userId: user.id })
const res = await req.unwrap().finally(() => req.reset())
```
Remove the now-unused `reset: forgetResult` / `reset: forgetResetResult` destructuring. Replace the spy-based assertions with a test that renders against a real `configureStore` with `rtkApi`, stubs `fetch`, and asserts that `JSON.stringify(store.getState().api.mutations)` does not contain the password after the reveal.

### CR-UI-02: Demotion is never detected for sessions started on the Login page (the 403 `forbidden` invalidation refetches nothing)

**File:** `ui/src/shared/api/rtkApi.ts:97-99`, `ui/src/app/providers/router/AuthGuard.tsx:71-72`, `ui/src/entities/User/model/authSlice.ts:55-60`
**Issue:** On a 403 `forbidden`, the base query dispatches `invalidateTags(['auth'])` and relies on a refetched `/auth/me` to update `state.auth.user` (UI-SPEC line 311: "a user demoted mid-session gets the correct nav on the next render"). Invalidation only refetches queries that have an active subscription. The only app-wide subscriber is AuthGuard's `useLazyMeQuery`, and AuthGuard calls `fetchMe` only when `isInitializing` is true, i.e. after a hard reload. After a normal login, `LoginForm` dispatches `setUser`, which sets `isInitializing=false`, so AuthGuard skips `boot()` and never subscribes. The same happens after the forced change: navigating from `/change-password` mounts a new AuthGuard instance with `isInitializing=false`. The only other subscriber is `KanbanBoard`'s `useMeQuery`, which runs only on `/board`. In the common flow, a lead demoted by another lead keeps the Users nav item and the Users page (`RequireLead`), and gets "Only a lead can do that." toasts until a reload. `rtkApi.test.ts:66-71` only asserts that an `invalidateTags` action was dispatched, not that `/auth/me` was refetched. The server still enforces every lead-only mutation, so this is incorrect behavior against the UI contract, not a privilege escalation.
**Fix:** Keep a `me` subscription alive for the whole signed-in session, so the tag invalidation has something to refetch:
```tsx
// AuthGuard.tsx, after the boot effect
useMeQuery(undefined, { skip: !isAuthenticated || isInitializing })
```
You can also do this inside `AppShell`. The `me.matchFulfilled` matcher already writes the result into the slice. Add a test that logs in through `setUser` (no boot), returns a 403 `forbidden` from a probe endpoint, and asserts that `/auth/me` is fetched and `selectIsLead` turns false.

## Warnings

### WR-01: API-token touch commit splits the request into two transactions; authz then runs on stale data

**File:** `api/src/core/deps.py:84-92` (affects `api/src/services/user_service.py:110-115, 147-163, 204-214` and `api/src/services/authz.py:25-34`)
**Issue:** On the `skut_` path, `_authenticate` commits when the 5-minute touch throttle fires. The ApiToken row, the `User` row, `is_active` and `revoked_at` were all read in that first transaction (T1). `SessionLocal` uses `expire_on_commit=False`, so after the commit the `User` object keeps its T1 values. `db.get(User, id)` then returns that cached object without issuing a SELECT.

Everything the handler does next runs in a new `BEGIN IMMEDIATE` transaction (T2) against those stale values:
- `require_lead(actor)`;
- `get_current_user`'s `must_change_password` check;
- `change_password`'s `verify_password(current_password, user.password_hash)`;
- `set_role` / `deactivate_user` when the target is the actor (the target comes from the identity map).

A lead demoted or deactivated, or a token revoked or reset, between T1 and T2 can still finish one lead action, such as resetting someone's password and receiving the temporary password. In the same window, a racing `change-password` request can verify against the pre-reset hash and silently undo a lead reset.

The `_ensure_not_last_active_lead` docstring promises that the count and the update "cannot interleave". That holds only within T2; the `is_active`/`role` precondition it reads on `target` can come from T1. The window is milliseconds, but this is exactly the class of race the D-27 work is meant to close. The JWT path is not affected, because it never commits in the dependency.
**Fix:** After the touch commit, re-read everything inside the transaction the handler will use:
```python
if touch_api_token(api_token, utcnow()):
    await db.commit()  # ends T1
    # Re-read in the handler's transaction; never trust T1 rows after a commit.
    api_token = await db.get(ApiToken, api_token.id, populate_existing=True)
    if api_token is None or api_token.revoked_at is not None:
        raise AuthenticationError("invalid_token", "Invalid or revoked API token.")
    user = await db.get(User, api_token.user_id, populate_existing=True)
    if user is None or not user.is_active:
        raise AuthenticationError("account_deactivated", "This account has been deactivated.")
return user
```
Do the same in `mcp_server/auth.py:40-41`. That one is harmless today, because `_actor` re-reads in a fresh session, but keep the two paths symmetric. Add a test that interleaves a role change between the touch commit and `require_lead`.

### WR-02: Logout and refresh "rotation" never invalidate the old refresh token

**File:** `api/src/api/v1/auth.py:101-114`
**Issue:** `/auth/logout` only clears the cookie on the current browser. `/auth/refresh` issues a new refresh JWT, but the old one stays valid until it expires: there is no jti store and no reuse detection, so "Rotate" in the comment is misleading. A refresh cookie copied before logout keeps minting 12-hour access tokens for 7 days, for example from a shared or borrowed machine, a browser profile export, or a malicious extension. Only a password change, a lead reset or a deactivation kills it.

Phase 1 is about to hand accounts to 8 people on their own devices, and "Log out" is the control they will reach for. Nothing in D-16/D-17 or the ARCHITECTURE known gaps records that logout does not revoke.
**Fix:** Store the current refresh `jti` server-side and require a match on refresh. Two options:
- a `refresh_jti` column on `users` (single device per user), or
- a small `refresh_sessions(jti, user_id, expires_at, revoked_at)` table (multi-device).

Rotate it on every refresh, and treat reuse of an old jti as theft (revoke the family). `/auth/logout` should revoke the presented jti. At minimum, document the gap in ARCHITECTURE.md "Known gaps" and in ADR 0004.

### WR-03: Case-insensitive lookup folds Unicode in Python but ASCII-only in SQLite

**File:** `api/src/services/user_service.py:56` (also `api/alembic/versions/0006_roles_and_account_security.py:58-63,96`)
**Issue:** `func.lower(User.username) == normalize_username(username).lower()` compares SQLite `lower()`, which folds ASCII only, against Python `str.lower()`, which folds Unicode. I checked this: SQLite `lower('Иван')` returns `'Иван'`, while Python returns `'иван'`.

For any legacy username containing non-ASCII uppercase, login, `reset-password`, `set-role`, MCP `_resolve_usernames` and `_target` can never find the account; legacy names are explicitly kept un-revalidated (D-19). Python also folds some non-ASCII characters into ASCII (`'Kate'.lower() == 'kate'`), so the two sides disagree in both directions. The unique index and the migration's duplicate check use the same ASCII-only `lower()`, so legacy `Иван` and `иван` could coexist. Production today has only `andrew`, so impact is low, but the team is mostly Russian.
**Fix:** Fold the same way on both sides:
```python
stmt = select(User).where(func.lower(User.username) == func.lower(normalize_username(username)))
```
Optionally, reject non-ASCII at the login schema, since new usernames are ASCII-only anyway.

### WR-04: `me` is an allowed new username but a reserved word in MCP

**File:** `api/src/services/user_service.py:30-31,43-50`; `api/src/mcp_server/tools/tickets.py:53-55`
**Issue:** `USERNAME_NEW_RE` accepts `me`, `Me` and `ME`, which are 2 valid characters. `_resolve_usernames` maps any `name.lower() == "me"` to the caller. A teammate named `me` therefore can never be assigned, filtered by `list_tickets(assignee=...)` or shown on `board(assignee=...)` through MCP. Every such call silently targets the caller instead, and writes land on the wrong person's tickets with no error.
**Fix:** Reserve the word in `validate_new_username`:
```python
if name.casefold() == "me":
    raise BadRequestError("username_invalid", "'me' is reserved. Choose another username.")
```

### WR-05: Deleting an attachment unlinks the file before the DB commit

**File:** `api/src/api/v1/attachments.py:117-133`
**Issue:** The file is removed from disk first. Then the handler runs `db.delete`, `flush`, a ticket lookup, `log_event` and `commit`. If any of those fail (for example `database is locked` after `busy_timeout`, or an error in `log_event`), the transaction rolls back. The row survives, its file is gone, and the attachment returns 410 forever. The upload path has the mirror problem (`attachment_service.py:123`): the file is written before the flush and commit, so a failed commit leaves an orphaned file.
**Fix:** Commit first, then unlink (best effort):
```python
stored = a.stored_path
await db.delete(a); await db.flush()
... log_event ...
await db.commit()
with contextlib.suppress(OSError):
    Path(stored).unlink(missing_ok=True)
```
For uploads, wrap flush and commit in `try/except` and unlink `stored_path` on failure.

### WR-06: An upload can carry a `ticket_id` and a `comment_id` that belong to different tickets

**File:** `api/src/api/v1/attachments.py:38-51`; `api/src/services/attachment_service.py:99-116`
**Issue:** When both form fields are sent, the row gets `ticket_id=X` and `comment_id=Y`, even though comment Y belongs to ticket Z. The `ATTACHMENT_ADD` event is logged on Z (`parent_ticket_id = c.ticket_id`), but the file shows up in X's `GET /tickets/X/attachments`. History and attachment lists then disagree, and the delete handler attributes the deletion to X.
**Fix:** If `comment_id` is set, either reject a mismatching `ticket_id` (400) or override it: `ticket_id = c.ticket_id`. Move that rule into `save_upload`, so a future MCP upload tool cannot skip it.

### WR-07: The public CSP sink amplifies each request into 10 log lines and can rotate real logs away

**File:** `api/src/api/v1/csp_report.py:33,65,95,111-117`; `deploy/compose.yml:10-12`
**Issue:** An unauthenticated client can send a Reporting-API list of 10 items in each 8 KB body. That produces 10 WARNING lines of up to about 650 bytes each, and the limit allows 60 such requests per minute per IP: roughly 600 lines (about 400 KB) per minute from a single address. The api container's logs are json-file `max-size 10m, max-file 3`, so one IP fills the full 30 MB in about 75 minutes, and a handful of IPs do it in minutes. That rotates away the access log and the auth-failure evidence a lead would need after an incident. There is no global (all-clients) cap. The per-field sanitising in `_clean` is correct; the problem is volume.
**Fix:**
- Log at most one line per request: the first violation plus `count=N`.
- Add an app-wide limit next to the per-IP one, for example a second `@limiter.limit("300/hour", key_func=lambda r: "csp-global")`.
- Consider dropping `_MAX_REPORTS_PER_REQUEST` to 3.

### WR-08: `GET /tickets?order=` reads arbitrary model attributes and crashes with a 500

**File:** `api/src/api/v1/tickets.py:127-130`
**Issue:** `getattr(Ticket, col_name, Ticket.updated_at)` accepts any attribute name. Values such as `metadata`, `assignees`, `__table__` or `registry` return non-column objects whose `.asc()`/`.desc()` raise, so any member can trigger unhandled 500s with tracebacks in the log. This also exposes ORM internals as a query surface.
**Fix:** Use an allowlist:
```python
_ORDERABLE = {"updated_at", "created_at", "priority", "status", "id", "due_date", "title"}
col = getattr(Ticket, col_name) if col_name in _ORDERABLE else Ticket.updated_at
```

### WR-09: Argon2 runs on the event loop inside the write-lock transaction on public endpoints

**File:** `api/src/services/auth_service.py:33-38`; `api/src/services/user_service.py:110-113`; `api/src/api/v1/auth.py:69,134`
**Issue:**
- **What runs where:** `verify_password` and `hash_password` (Argon2id: t=3, 64 MiB, p=4) are synchronous calls inside `async def`. They block the single uvicorn event loop, and they run after the session's first SELECT, so the `BEGIN IMMEDIATE` write lock is held for the whole call. `change_password` does three Argon2 operations in a row.
- **Exposure:** `/auth/login` is public and limited per IP only.
- **Effect:** a distributed set of clients (or a misconfigured edge `{client_ip}`, see IN-14) can stall every request and every MCP call, because both the loop and the DB writer are blocked.

This is an availability problem on the security gate, not just a performance one.
**Fix:**
- Load the user, end the read (`await db.rollback()` on login), then run `await asyncio.to_thread(verify_password, ...)`.
- In `change_password`, verify in a thread before the write.
- Add a global login limit alongside the per-IP one.

### WR-10: `render_as_batch=True` makes autogenerate default to the batch mode that killed the FTS triggers

**File:** `api/alembic/env.py:41,75`
**Issue:** D-29 and CLAUDE.md say "never use `batch_alter_table` on `tickets` or `comments`". Yet the env configures autogenerate to emit `with op.batch_alter_table(...)` for every table, and `_docs/MIGRATIONS.md:93` still shows `batch_alter_table("tickets")` as the example. Plain `add_column` inside a batch does not rebuild the table, but any autogenerated alter, drop or type change on `tickets` or `comments` will. That recreates the 0003 defect (dropped FTS triggers), and nothing enforces the rule.
**Fix:** Add a guard test that parses `alembic/versions/*.py` with revision > 0006 and fails on `batch_alter_table("tickets"|"comments")`. Alternatively, add a `process_revision_directives` hook in `env.py` that raises on batch ops for those tables. Fix the MIGRATIONS.md example as well.

### WR-11: The CI contract job misses new untracked generated files

**File:** `.github/workflows/ci.yml:108-109`
**Issue:** `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/` compares tracked files only. If codegen emits a new file, for example a new tag or module split, that was never committed, the job still passes. That is drift the gate exists to catch.
**Fix:**
```yaml
run: |
  git add -N api/openapi.json ui/src/shared/api/generated/
  git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/
```
Or: `test -z "$(git status --porcelain -- api/openapi.json ui/src/shared/api/generated/)"`.

### WR-12: The migration runs on container start with no pre-deploy DB snapshot

**File:** `deploy/compose.yml:27-29` (flow in `deploy/scripts/deploy.sh:80-82` → `remote-install.sh` `compose up`)
**Issue:** The new api container runs `alembic upgrade head` as soon as `compose up` starts it, and the only backups are nightly. 0006 is transactional and aborts cleanly on duplicate usernames. Even so, a release that fails *after* the migration (health check, smoke test, edge install) has no restore point. Rolling back to the previous image means running 0005-era code on the 0006 schema with a different unique index. The `restart: unless-stopped` crash loop on a failed migration also causes downtime with no automatic rollback.
**Fix:** In `remote-install.sh`, before `compose up`, take a snapshot. For example, `sqlite3 "$DATA/tracker.db" ".backup '$DATA/backups/pre-$REL.db'"` on the host (or via the running api container). Document the restore step in `deploy/README.md`.

### WR-13: Services roll back the adapter's transaction

**File:** `api/src/services/user_service.py:96-101,246-250`
**Issue:** D-08 says the adapter owns the transaction, yet `create_user` and `update_profile` call `await db.rollback()` on `IntegrityError`. The rollback:
- discards any other pending work in the caller's transaction;
- expires every loaded object, including the `actor`, so a later attribute access triggers lazy-load IO in async code and raises `MissingGreenlet`;
- hides the fact that the transaction ended from the adapter.

`test_layering` checks only for `commit()`, so this slips through.
**Fix:** Use a savepoint, so the service never ends the outer transaction:
```python
try:
    async with db.begin_nested():
        await db.flush()
except IntegrityError as exc:
    raise ConflictError("username_taken", _USERNAME_TAKEN) from exc
```
Extend `test_layering` to flag `.rollback()` in `src/services/`.

### WR-UI-01: Manual logout leaves the whole RTK cache in place (cross-account data in the same tab)

**File:** `ui/src/widgets/Header/Header.tsx:31-40`, `ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx:40-49`
**Issue:** Both logout handlers run `clearAccessToken()` and `dispatch(clear())` but never `rtkApi.util.resetApiState()`, which the session-expired path does call (`rtkApi.ts:111`). Every cached query survives logout: the API token list, notifications, `assignee=me` lists, the users list and `me`. If someone else logs in on the same tab within `keepUnusedDataFor` (60 s), mounted queries with the same args are served the previous user's data first. The logout mutation also invalidates `auth`, which triggers a `me` refetch with the still-valid old token while the user is logging out. The two handlers are copy-pasted.
**Fix:** Put one `useLogout()` in the `entities/User` barrel or a `features/Logout` slice, and use it from both places:
```ts
try { await logout().unwrap() } catch { /* best effort */ }
clearAccessToken()
dispatch(clear())
dispatch(rtkApi.util.resetApiState())
navigate(getRouteLogin(), { replace: true })
```

### WR-UI-02: On a reload, a revoked or deactivated session gets no Login banner (AuthGuard's own refresh drops the reason)

**File:** `ui/src/app/providers/router/AuthGuard.tsx:46-68`
**Issue:** On boot, AuthGuard calls `/auth/refresh` with its own `fetch` and ignores the response body. When the refresh cookie was killed by a lead reset (`session_revoked`) or a deactivation (`account_deactivated`), it dispatches `setUser(null)`, so `logoutReason` stays null and the Login page shows no banner. UI-SPEC §6 and the "Session revoked mid-action" row expect the matching banner. Reloading the tab is the most common way a revoked user notices, and that is exactly where the banner disappears. This also duplicates `refreshAccessToken()` from `rtkApi.ts` without sharing its in-flight promise.
**Fix:** Export `refreshAccessToken` from `shared/api` and reuse it. Only surface the reasons that explain something, so a first visit with no cookie still shows no banner:
```ts
const { token, reason } = await refreshAccessToken()
if (!token) {
  if (!cancelled) dispatch(reason === 'expired' ? setUser(null) : sessionExpired({ reason }))
  return
}
```

### WR-UI-03: The reset-password reveal is destroyed if the users list refetch fails

**File:** `ui/src/pages/UsersPage/UsersPage.tsx:104-132`, `ui/src/features/UserAdminActions/UserAdminActions.tsx:58-59,203-235`
**Issue:** The reveal Modal and its `reveal` state live inside a Table cell (`UserAdminActions`). `resetPassword` invalidates `users`, so the list refetches right after the reveal opens. If that refetch fails (a network blip, a 5xx, a 401 that ends in logout), `isError` becomes true and the page swaps the whole `<Table>` for the error Alert. That unmounts every `UserAdminActions` and the one-time password with them. The teammate has already been logged out and had their tokens revoked, and the lead never saw the password, so it has to be reset again.
**Fix:** Keep the table while cached data exists (`isError && !data ? <Alert/> : <Table/>`, with an inline retry hint otherwise). Better still, lift the reset reveal into `UsersPage`, outside the conditional (an `onRevealed(reveal)` callback), so no list state can unmount it.

### WR-UI-04: Closing "Create account" while the request is in flight loses the temporary password

**File:** `ui/src/features/UserForm/UserForm.tsx:66-67,113-125`
**Issue:** The form Modal's `onCancel`, the mask, Esc and the Cancel button all call `onClose` while `createUser` is pending. When the response arrives, `setReveal(...)` renders the reveal Modal with `open={false}`, so it never shows. `afterClose` never runs either, and the password sits in component state until the next open. Then the `wasOpen` block clears it before it can render. The account exists, but nobody ever saw its password.
**Fix:** Block closing while submitting: `closable={!isLoading}`, `maskClosable={!isLoading}`, `keyboard={!isLoading}`, and `disabled={isLoading}` on Cancel. Alternatively, have the parent reopen the modal when a result arrives after close.

### WR-UI-05: Passwords, the temporary password and access tokens are recorded by Redux DevTools in production

**File:** `ui/src/app/providers/StoreProvider/store.ts:6-13` (cross-reference), `ui/src/features/ChangePassword/ChangePasswordForm.tsx:60-73`, `ui/src/features/AuthByCredentials/LoginForm.tsx:30-45`
**Issue:** `configureStore` enables `devTools` by default in every build. Every RTK Query thunk action carries `meta.arg.originalArgs` and its payload, so the DevTools action history records `login` (`password`), `changePassword` (`current_password`, which is the temporary password in forced mode, and `new_password`), the `access_token` in the login/change-password payloads, and `temporary_password` in the createUser/resetPassword payloads. Fixing CR-UI-01 does not change this. Separately, in Settings mode `ChangePasswordForm` never resets its mutation, so `{access_token, user}` stays in `state.api.mutations` while the Settings page is open. That copies the "memory-only" token into the Redux state tree.
**Fix:** In `store.ts`, set `devTools: import.meta.env.DEV ? { actionSanitizer, stateSanitizer } : false`. The sanitizers should redact `password`, `current_password`, `new_password`, `temporary_password` and `access_token`. In `ChangePasswordForm` and `LoginForm`, use the request-promise reset from CR-UI-01 (`req.unwrap().finally(() => req.reset())`).

### WR-UI-06: The `/auth/` exemption also skips the proactive refresh, so an expired token makes Settings → Change password fail with a generic error

**File:** `ui/src/shared/api/rtkApi.ts:80-85,104`
**Issue:** D24 requires `/auth/change-password` to stay out of the 401 → refresh → logout path, and that part is right. But the same `isAuthEndpoint` flag also skips the *pre-request* refresh at line 83. A tab left open past the 12 h access-token lifetime sends change-password with an expired token. That returns a 401, which is exempt, so the user gets "Something went wrong. Try again." on every retry until some non-auth request happens to refresh the token. `/auth/me` refetches have the same problem: they fail silently.
**Fix:** Use a separate check for the proactive refresh, and leave the 401 exemption as it is:
```ts
const isAuthEndpoint = url.startsWith('/auth/')
const isSessionlessAuth = ['/auth/login', '/auth/refresh', '/auth/logout'].includes(url)
if (!isSessionlessAuth && getAccessToken() && isTokenExpiringSoon()) await refreshAccessToken()
```
Add a test: an expiring token followed by change-password should call refresh first and then send the new token.

### WR-UI-07: AttachmentsPanel download and delete have no error handling (corrupt download, unhandled rejections)

**File:** `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx:48-51,116-129`
**Issue:** `AuthedDownload.download` never checks `r.ok`. A 401, 404 or 500 saves the JSON error body under the attachment's filename. A network failure is an unhandled promise rejection from an `onClick`. `URL.revokeObjectURL(href)` runs synchronously right after `link.click()`, and Safari and older Firefox can cancel the download when that happens. The anchor is also never attached to the DOM. The delete button's `await deleteAttachment(a.id).unwrap()` has no catch either: a failed delete gives an unhandled rejection and no toast. Most of this predates the phase, but the file is in scope, and `AuthedImage` in the same file got the `r.ok` and abort handling.
**Fix:**
```ts
const r = await fetch(...)
if (!r.ok) throw new Error(`HTTP ${r.status}`)
const href = URL.createObjectURL(await r.blob())
const link = Object.assign(document.createElement('a'), { href, download: attachment.filename })
document.body.appendChild(link); link.click(); link.remove()
setTimeout(() => URL.revokeObjectURL(href), 0)
```
Wrap both handlers in `try/catch` with `message.error(errorMessage(getErrorCode(e)))`.

### WR-UI-08: Settings profile form wipes unsaved edits whenever the `me` object changes

**File:** `ui/src/pages/SettingsPage/SettingsPage.tsx:47-49`
**Issue:** `useEffect(() => profileForm.setFieldsValue({username, name}), [me, profileForm])` runs on every new `me` reference. That includes `setUser(updated)` after saving an avatar color (line 55), `patchUser` invalidating `auth`, and any `me` refetch (`me.matchFulfilled`, the KanbanBoard subscription, and the CR-UI-02 fix). A user who types a new display name, then saves an avatar color, loses the typed name without notice.
**Fix:** Depend on the values, not the object (`[me?.id, me?.username, me?.name]`), and skip the update while the form has unsaved edits (`if (!profileForm.isFieldsTouched()) ...`). Or seed the form only once per user id.

## Info

### IN-01: `deploy.sh` header is stale, and remote-shell interpolation is unquoted

**File:** `deploy/scripts/deploy.sh:19-21,97`
**Issue:** The header says the admin password is "generated HERE … sent to the box over ssh stdin … Change it after the first login". The script now has the CLI generate a temporary password on the box and capture it from stdout. Separately, `--username $ADMIN_USER --name \"$ADMIN_NAME\"` is spliced into a remote root shell: a `"`, `$()` or backtick in `TRACKER_ADMIN_NAME` or `TRACKER_ADMIN_USER` runs on the box.
**Fix:** Update the header. Pass the values with `printf %q` (for example `"$(printf %q "$ADMIN_NAME")"`), or validate them against `^[A-Za-z0-9._ -]+$` before use.

### IN-02: Some phase routes return `HTTPException` without the `code` contract

**File:** `api/src/api/v1/users.py:66-68`; `api/src/services/attachment_service.py:99-116`; `api/src/api/v1/attachments.py:42,77,80,109`
**Issue:** CLAUDE.md says REST returns `{detail, code}`, but `GET /users/{id}` returns a 404 with no `code`, while the same "user not found" from `user_service` returns `not_found`. `attachment_service` imports FastAPI and raises `HTTPException` from the service layer, so a future MCP or CLI caller would get an untranslatable exception.
**Fix:** Raise `NotFoundError` / `BadRequestError(...)` with codes, and keep FastAPI out of `services/`.

### IN-03: Request-schema validation runs before the lead check (ROLE-02 precedence)

**File:** `api/src/schemas/user.py:17-19,51`
**Issue:** `UserCreateRequest.role` is a `Literal` and `name` has `min_length=1`; `RoleChangeRequest.role` has `max_length=16`. A member posting `role: "admin"`, an empty name or a 17-character role gets a 422 instead of 403 `forbidden`. That is the precedence `RoleChangeRequest`'s docstring says it avoids.
**Fix:** Make these plain `str` fields with loose bounds and validate them in the service after `require_lead`, as already done for `role` on the role-change path.

### IN-04: The stored file suffix comes from the client's filename, unsanitised

**File:** `api/src/services/attachment_service.py:120-123`
**Issue:** `Path(upload.filename).suffix[:10]` keeps any characters. A NUL byte makes `write_bytes` raise `ValueError` (an unhandled 500), and attacker-chosen extensions (`.html`, `.php`) land in `/data/attachments`. Files are served by id, so this is not exploitable today, but it is a needless foothold.
**Fix:** Drop the suffix, or derive it from the sniffed type: `{"image/png": ".png", ...}.get(mime, "")`.

### IN-05: The production guard covers only `JWT_SECRET`

**File:** `api/src/core/config.py:35,51,67,70-80`
**Issue:** With `ENVIRONMENT=production`, these still start silently:
- `COOKIE_SECURE=False` (the default);
- `JWT_ALGORITHM` set to any value, including `none`, which PyJWT then accepts for both encode and decode;
- the default `MCP_ALLOWED_HOSTS`, which contains the test host `test`.

The box env file sets the correct values today, but the guard is the only thing that fails closed.
**Fix:** Pin `JWT_ALGORITHM: Literal["HS256"]`. In `_production_guard`, also require `COOKIE_SECURE`, and refuse `localhost` / `test` in `MCP_ALLOWED_HOSTS` and `CORS_ORIGINS`.

### IN-06: The production image ships dev tools and runs as root

**File:** `api/Dockerfile:6-10,18,32`
**Issue:** The image is built with `uv export --extra dev`, which installs pytest, httpx and ruff, plus `build-essential`, and it has no `USER`. This adds attack surface and size for no runtime benefit.
**Fix:** Export without `--extra dev`, or use a separate test stage. Drop `build-essential` if every wheel is prebuilt. Add a non-root `USER` that owns `/data`.

### IN-07: The OpenAPI description is stale ("single access level, no roles")

**File:** `api/src/main.py:95`
**Issue:** This text is false after this phase and is baked into the committed `api/openapi.json`, which is the generated-client contract.
**Fix:** Update the description, then re-export and run codegen.

### IN-08: Search snippets embed raw ticket text in HTML markup

**File:** `api/src/services/search_service.py:23,42`
**Issue:** `snippet(..., '<b>', '</b>', ...)` returns user-authored text with HTML markers, without escaping. No UI consumer exists today (grep found none), but any future `dangerouslySetInnerHTML` rendering of `SearchHit.snippet` would be stored XSS.
**Fix:** Use non-HTML markers (for example `\u0002`/`\u0003`) and let the client highlight, or HTML-escape before inserting the markers. Document the contract on `SearchHit`.

### IN-09: The dev seed creates no lead

**File:** `api/src/cli.py:126-131`
**Issue:** On a fresh dev DB, 0006's backfill runs on an empty table, and `seed` then creates `admin`, `claude` and `qa` as members. The dev environment has no lead, so the Users page and every lead flow are unusable without `set-role`.
**Fix:** `User(..., role="lead")` for `admin`.

### IN-10: Dead code and a small robustness gap

**File:** `api/src/schemas/auth.py:76-77`; `api/src/core/security.py:130`
**Issue:** The `EMAIL_RE` alias is unused (grep finds no importer). `int(payload["sub"])` raises `ValueError` (a 500) for a validly signed token with a non-numeric `sub`.
**Fix:** Delete the alias. Catch `ValueError` in `decode_token` and re-raise it as `jwt.InvalidTokenError`.

### IN-11: `SearchResponse.total` is capped and misleading

**File:** `api/src/api/v1/search.py:25`; `api/src/services/search_service.py:78-90`
**Issue:** `total=len(combined)` is at most `2*limit`: up to `limit` ticket hits plus up to `limit` comment hits. It is not the real number of matches.
**Fix:** Either count separately or rename and document the field as "returned candidates".

### IN-12: The 429 response has no `code` and no `Retry-After`

**File:** `api/src/main.py:106-111`
**Issue:** The UI error map keys on `code`, so a rate-limited login shows a generic error, and clients get no back-off hint.
**Fix:** Return `{"detail": ..., "code": "rate_limited"}` with a `Retry-After` header.

### IN-13: Migration 0006 edge cases to document

**File:** `api/alembic/versions/0006_roles_and_account_security.py:58-63,96,103-109`
**Issue:** The duplicate check groups by `lower(trim(username))`, but the index is on `lower(username)`. The check is stricter, which is fine, but a stored legacy username with surrounding whitespace can no longer be matched by the trimmed login lookup. `downgrade()` drops `must_change_password`, so any outstanding temporary password silently becomes a permanent one.
**Fix:** Note both in `_docs/MIGRATIONS.md`. Before downgrading, reset or deactivate pending users.

### IN-14: `--forwarded-allow-ips='*'` trusts any peer that reaches nginx

**File:** `deploy/compose.yml:25-29` (with `ui/nginx.conf:78,89` passing `$http_x_forwarded_for` unchanged)
**Issue:** The UI container sits on the shared `edge` network. Any other project's container on that network can call `ulbi-web:80` directly with a forged `X-Forwarded-For`, and uvicorn takes the leftmost value as the client, which bypasses the per-IP login and CSP limits. The whole chain also depends on the edge's `{client_ip}` being CF-Connecting-IP; if the edge lacks `trusted_proxies`, every visitor collapses onto a few Cloudflare IPs.
**Fix:** Have nginx accept XFF only from the edge container (`set_real_ip_from` + `real_ip_header`, or `map $remote_addr`), and record the edge `trusted_proxies` requirement in `deploy/README.md`.

---

_Reviewed: 2026-11-07T04:09:11Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_

### IN-UI-01: FSD: `entities` imports from `app`, and AuthGuard has a duplicate import

**File:** `ui/src/entities/User/model/selectors.ts:1`, `ui/src/app/providers/router/AuthGuard.tsx:13-14`
**Issue:** `selectors.ts` imports `RootState` from `@/app/providers/StoreProvider/store`, which goes against the `app → … → shared` direction. The line predates the phase, but the new `selectIsLead` depends on it. `shared/lib/hooks/useAppDispatch.ts` does the same. AuthGuard imports from `@/shared/api` twice.
**Fix:** Type the selectors against a local `{ auth: AuthState }` (`(s: { auth: AuthState }) => …`), or move `RootState` to a shared type that `app` augments. Merge the two AuthGuard imports.

### IN-UI-02: The base query couples to the slice through string action types

**File:** `ui/src/shared/api/rtkApi.ts:96,110`
**Issue:** `'auth/passwordChangeRequired'` and `'auth/sessionExpired'` are hard-coded strings. Renaming the slice or the action would silently break forced-change routing and logout. The tests assert the same literals, so they would not catch it.
**Fix:** Define the two `createAction`s in `shared/api` (for example `shared/api/authEvents.ts`), import them in `authSlice` through `extraReducers`, and dispatch the action creators from the base query.

### IN-UI-03: The `url.includes('/auth/')` check is loose, and an undecodable token forces a refresh before every request

**File:** `ui/src/shared/api/rtkApi.ts:81`, `ui/src/shared/api/tokenManager.ts:56-58`
**Issue:** A substring match exempts any URL that contains `/auth/` anywhere, for example a hand-built query string. `isTokenExpiringSoon()` returns true when `tokenExpiresAt` is null (the decode failed), so every non-auth request refreshes first.
**Fix:** Use `url.startsWith('/auth/')`. Treat an undecodable token as "unknown expiry" and rely on the 401 path.

### IN-UI-04: A refresh in flight during logout can bring the session back

**File:** `ui/src/shared/api/tokenManager.ts:50-54`, `ui/src/shared/api/rtkApi.ts:36-59`
**Issue:** `clearAccessToken()` nulls `refreshPromise` but cannot cancel the request. If it completes after logout, `setAccessToken(newToken)` puts a token back in memory, and the server may have set a new refresh cookie after `/auth/logout` cleared it.
**Fix:** Keep a session epoch counter that `clearAccessToken()` increments. Have the refresh IIFE discard its result when the epoch changed while it was in flight.

### IN-UI-05: nginx details: `/healthz` headers, no HSTS/Permissions-Policy, loose MCP regex

**File:** `ui/nginx.conf:83,96-100`
**Issue:** `location = /healthz` uses `add_header`, so it inherits none of the server-level security headers, and `add_header Content-Type` adds a second `Content-Type` next to `default_type`. Neither nginx nor the edge snippet sets `Strict-Transport-Security` or `Permissions-Policy`, which may be acceptable if Cloudflare adds HSTS. The regex `^/(mcp|\.well-known/oauth-protected-resource)` also proxies `/mcpanything`. The CSP placement itself is correct: it is on `/` and `/assets/` only, and the try_files fallback re-enters `location /`.
**Fix:** Use `default_type text/plain; return 200 "ok\n";` in `/healthz`. Confirm HSTS at Cloudflare, or add it. Anchor the regex: `^/(mcp(/|$)|\.well-known/oauth-protected-resource)`.

### IN-UI-06: Sidebar comment does not match its behavior

**File:** `ui/src/widgets/Sidebar/Sidebar.tsx:65-66`
**Issue:** The comment says `/tickets/42 → Board`, but no item key is a prefix of `/tickets/…`, so the fallback highlights Dashboard.
**Fix:** Fix the comment, or map `/tickets/` to the Board key explicitly.

### IN-UI-07: `rate_limited` copy assumes every 429 is a login attempt

**File:** `ui/src/shared/api/getErrorCode.ts:29,46`
**Issue:** Any HTTP 429 maps to "Too many login attempts…". If the API rate-limits other routes (for example change-password), the copy is wrong.
**Fix:** Use neutral copy ("Too many attempts. Wait a minute and try again."), or key the copy on the endpoint.

### IN-UI-08: `maxLength={200}` silently truncates a pasted password

**File:** `ui/src/features/ChangePassword/ChangePasswordForm.tsx:102,129,144`
**Issue:** Pasting a password manager value longer than 200 characters into the new and confirm fields truncates both identically. Validation passes, and the server stores a password different from the one the manager saved.
**Fix:** Drop `maxLength` and add a `{ max: 200, message: 'Use at most 200 characters.' }` rule, so the user sees the limit.

### IN-UI-09: Token revoke `onOk` rejects without feedback

**File:** `ui/src/pages/SettingsPage/SettingsPage.tsx:96-99`
**Issue:** `await revoke(t.id).unwrap()` has no catch. AntD keeps the confirm open, the promise is rejected unhandled, and no error toast appears. This is inconsistent with the `run()` wrapper used in UserAdminActions.
**Fix:** Wrap it in `try/catch` and call `message.error(errorMessage(getErrorCode(e)))`.

---

_Reviewed: 2026-11-07T04:08:09Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
