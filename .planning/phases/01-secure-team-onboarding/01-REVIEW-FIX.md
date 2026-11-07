---
phase: 01-secure-team-onboarding
fixed_at: 2026-11-07T05:59:15Z
review_path: .planning/phases/01-secure-team-onboarding/01-REVIEW.md
iteration: 2
# Totals cover both iterations.
# Iteration 1: UI (CR-UI-01, CR-UI-02, WR-UI-01..08 = 10) + backend/infra (WR-01..WR-13 = 13) = 23.
# Iteration 2: WR-30..WR-33 (4) + IN-32 (folded into WR-31) + IN-33 (docs only) + the UI audit's
#   three priority fixes (UI-AUDIT-1..3) = 9.
findings_in_scope: 32
fixed: 32
skipped: 0
status: all_fixed
iterations:
  - iteration: 1
    findings_in_scope: 23
    fixed: 23
    skipped: 0
  - iteration: 2
    findings_in_scope: 9
    fixed: 9
    skipped: 0
    deferred_info: [IN-30, IN-31, IN-34, IN-35, IN-36, IN-37, IN-38, IN-39]
---

# Phase 1: Code Review Fix Report

**Fixed at:** 2026-11-07T04:26:35Z (UI pass), 2026-11-07T04:51:20Z (backend pass)
**Source review:** .planning/phases/01-secure-team-onboarding/01-REVIEW.md
**Iteration:** 1 (below), then 2 (see [Iteration 2 pass](#iteration-2-pass) at the end)

**Totals (iteration 1, both passes):** 23 findings in scope (2 critical, 21 warnings); 23 fixed; 0 skipped. The Info findings (IN-*) were out of scope (`critical_warning`).

## UI pass

**Scope:** CR-UI-01, CR-UI-02, WR-UI-01 to WR-UI-08. Nothing in `api/`, `deploy/` or `.github/` was touched. No endpoint or schema changed, so no codegen was needed, and `ui/src/shared/api/generated/` was not edited.

**Summary:**
- Findings in scope: 10
- Fixed: 10
- Skipped: 0

**Verification:** run in the **main checkout** on `main`, with no worktree (as instructed): `cd ui && npm test && npm run lint && npm run build`.
- Tests: 120/120 pass (94 before this pass).
- Lint: 0 errors. One warning remains in `TicketList.tsx:125`; it predates this pass.
- Build: `tsc -b` and `vite build` pass.

Every new test was also run against the pre-fix version of the file it covers, restored temporarily from `HEAD` and then put back. Each one failed there, apart from the exceptions noted under WR-UI-05.

### Fixed Issues

#### CR-UI-01: Temporary password persists in the RTK Query mutation cache (stale `reset` closure)

**Files modified:** `ui/src/features/UserForm/UserForm.tsx`, `ui/src/features/UserAdminActions/UserAdminActions.tsx`, `ui/src/features/UserForm/UserForm.test.tsx` (new), `ui/src/features/UserAdminActions/UserAdminActions.store.test.tsx` (new), `ui/src/features/UserAdminActions/UserAdminActions.test.tsx`, `ui/src/pages/UsersPage/UsersPage.test.tsx`
**Commit:** 6d67f1c
**Applied fix:** Both call sites now clear the result through the request's own handle: `const req = trigger(...); const res = await req.unwrap().finally(() => req.reset())`. The unused hook `reset` destructuring is gone.

The new tests use the REAL `configureStore` with `rtkApi` and a stubbed `fetch`, and no mocked hooks. They assert that `JSON.stringify(store.getState())` does not contain the password after the reveal and that `api.mutations` is empty, for both create and reset. Both tests fail against the old code. The spy-based tests now mock `reset` on the returned request object.

#### CR-UI-02: Demotion is never detected for sessions started on the Login page

**Files modified:** `ui/src/app/providers/router/AuthGuard.tsx`, `ui/src/app/providers/router/AuthGuard.test.tsx`
**Commit:** a2da789
**Status:** fixed: requires human verification (session state handling; check the nav in a real browser)
**Applied fix:** AuthGuard now holds `useMeQuery(undefined, { skip: !isAuthenticated || isInitializing })` for the whole signed-in session, so the base query's `auth` invalidation on a 403 `forbidden` has a subscriber to refetch.

New test: the session starts through `setUser` (no boot), a probe endpoint returns 403 `forbidden`, and the test asserts that `/auth/me` is fetched again, that `selectIsLead` turns false and that RequireLead shows "Leads only". It fails against the old AuthGuard. The forced-change test's fetch mock is now URL-aware.

**Side effect:** a normal login now sends one extra `GET /auth/me`, because LoginForm's `setUser` does not fill the `me` cache.

#### WR-UI-01: Manual logout leaves the whole RTK cache in place

**Files modified:** `ui/src/features/Logout/useLogout.ts` (new), `ui/src/features/Logout/index.ts` (new), `ui/src/features/Logout/useLogout.test.tsx` (new), `ui/src/widgets/Header/Header.tsx`, `ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx`
**Commit:** 2ba98ac
**Applied fix:** A new `features/Logout` slice provides `useLogout()`, used by both the Header and the forced-change page. It runs these steps in order:
1. Clear the access token first, so the `me` refetch triggered by the logout mutation's `auth` invalidation does not run as the user who is leaving.
2. Call logout (best effort).
3. Clear the token again.
4. Dispatch `clear()` and `rtkApi.util.resetApiState()`.
5. Navigate to Login.

Imports follow the FSD direction (pages/widgets → features → entities/shared) and go through barrels only. The new test fails without `resetApiState`.

#### WR-UI-02: On a reload, a revoked or deactivated session gets no Login banner

**Files modified:** `ui/src/app/providers/router/AuthGuard.tsx`, `ui/src/app/providers/router/AuthGuard.test.tsx`, `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/index.ts`
**Commit:** bdfeeb7
**Applied fix:** `refreshAccessToken` (single-flight) is now exported from `shared/api`, and AuthGuard's boot uses it in place of its own `fetch`. `session_revoked` and `account_deactivated` dispatch `sessionExpired({ reason })`; a plain miss dispatches `setUser(null)` and shows no banner. Under StrictMode the two boot runs now share one refresh request.

Tests cover all three refusal codes plus a valid-cookie boot. The two reason cases fail against the old code.

#### WR-UI-03: The reset-password reveal is destroyed if the users list refetch fails

**Files modified:** `ui/src/pages/UsersPage/UsersPage.tsx`, `ui/src/pages/UsersPage/UsersPage.test.tsx`
**Commit:** 516af3b
**Applied fix:** The page shows the existing "Couldn't load users." Alert in place of the table only when `isError && !data`. A failed refetch now keeps the table mounted, which keeps the row's reveal, and adds a warning Alert above it with Retry. Its copy is new: "Couldn't refresh users." / "Showing the last loaded list. Check your connection and try again."

**UI-SPEC follow-up:** this copy is not yet in 01-UI-SPEC.md. Add it to the Users-page states table (line 148 / line 391).

The reviewer's stronger option, moving the reveal up into UsersPage, was not done. The table no longer unmounts on a failed refetch. A 401 that ends the session still loses the reveal, but the lead is logged out in that case anyway.

#### WR-UI-04: Closing "Create account" while the request is in flight loses the temporary password

**Files modified:** `ui/src/features/UserForm/UserForm.tsx`, `ui/src/features/UserForm/UserForm.test.tsx`
**Commit:** 003639e
**Applied fix:** While `isLoading` is true, the form Modal sets `closable={false}`, `maskClosable={false}` and `keyboard={false}`, and Cancel is disabled.

The real-store test holds the response open, checks that there is no close button, that Cancel is disabled and that Esc does nothing, then resolves the response and checks that the reveal appears. It fails against the old code.

#### WR-UI-05: Passwords, the temporary password and access tokens are recorded by Redux DevTools in production

**Files modified:** `ui/src/app/providers/StoreProvider/store.ts`, `ui/src/app/providers/StoreProvider/devTools.ts` (new), `ui/src/app/providers/StoreProvider/devTools.test.ts` (new), `ui/src/features/AuthByCredentials/LoginForm.tsx`, `ui/src/features/ChangePassword/ChangePasswordForm.tsx`, `ui/src/features/ChangePassword/ChangePasswordForm.store.test.tsx` (new), `ui/src/features/ChangePassword/ChangePasswordForm.test.tsx`, `ui/src/features/ApiTokens/IssueModal.tsx`, `ui/src/features/ApiTokens/IssueModal.test.tsx` (new), `ui/src/pages/LoginPage/LoginPage.test.tsx`, `ui/src/pages/SettingsPage/SettingsPage.test.tsx`
**Commit:** c8c39e3
**Applied fix:**
- **DevTools:** the store now sets `devTools: devToolsOptions(import.meta.env.DEV)`, which is `false` in production builds. In development, an action sanitizer and a state sanitizer deep-copy and redact `password`, `current_password`, `new_password`, `temporary_password`, `access_token` and `token`.
- **Mutation results:** LoginForm, ChangePasswordForm and IssueApiTokenModal now reset through the request handle, so no mutation entry that carries a password or token stays in `state.api.mutations`. IssueApiTokenModal holds the raw `skut_` token. It was not in the review's file list, but it fell under the "no token-bearing mutation result stays in the store" rule.

**Tests:**
- Real-store tests for login, change-password and token issue assert that no secret is in `store.getState()` after a success or a refusal.
- A unit test checks that `devToolsOptions(false) === false` and that the sanitizer redacts and does not mutate.
- The success cases fail against the old forms. The refusal cases already passed before the fix: RTK did not keep these strings for rejected mutations. They stay as regression guards.

#### WR-UI-06: The `/auth/` exemption also skips the proactive refresh

**Files modified:** `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/rtkApi.test.ts`
**Commit:** 57a48b2
**Applied fix:** `SESSIONLESS_AUTH_URLS` (`/auth/login`, `/auth/refresh`, `/auth/logout`) is the only set that skips the pre-request refresh. The D24 401 exemption (`url.includes('/auth/')`) is unchanged.

Tests:
- An expiring token followed by change-password calls refresh first, then sends the new Bearer token. This test fails against the old code.
- Logout never triggers a proactive refresh.

#### WR-UI-07: AttachmentsPanel download and delete have no error handling

**Files modified:** `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx`, `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.test.tsx`
**Commit:** 574998b
**Applied fix:**
- **Download:**
  - It checks `r.ok` and turns an error response into `{status, data}`, so `getErrorCode`/`errorMessage` give the mapped copy. A `TypeError` gets the network copy.
  - The anchor is attached to the DOM for the click and then removed.
  - `revokeObjectURL` now runs in a `setTimeout(…, 0)`.
- **Delete:** the handler has a try/catch with the mapped toast, and the button has an `aria-label`.

All four new tests fail against the old code.

#### WR-UI-08: Settings profile form wipes unsaved edits whenever the `me` object changes

**Files modified:** `ui/src/pages/SettingsPage/SettingsPage.tsx`, `ui/src/pages/SettingsPage/SettingsPage.test.tsx`
**Commit:** fa456ab
**Status:** fixed: requires human verification (form state logic)
**Applied fix:** The seeding effect depends on `me.id`, `me.username` and `me.name`, and re-seeds only fields that are not touched. A successful save writes the saved values back as untouched.

**Library note:** in this `@rc-component/form` version, `setFieldsValue` marks fields as touched (confirmed at runtime). Seeding therefore uses `setFields([{ name, value, touched: false }])`. With `setFieldsValue`, the form would stop re-seeding after the first seed.

Tests:
- A new `me` object keeps a typed name and still updates the untouched username. This test fails against the old code.
- After a save, a later `me` change updates the fields again.

### Notes for later (not fixed, outside this pass)

- `/auth/api-tokens` falls under the D24 `url.includes('/auth/')` 401 exemption, so a 401 there never refreshes and never logs out. WR-UI-06's proactive refresh covers the common case of an expiring token. A tighter exemption list belongs with IN-UI-03.
- IN-UI-04, a refresh in flight during logout bringing the session back: `useLogout` clears the token before and after the logout call, which narrows the window. It does not add the session-epoch guard that IN-UI-04 suggests.

## Backend pass

**Scope:** WR-01 to WR-13, covering `api/`, `deploy/`, `.github/`, `docs/` and `_docs/`. Nothing in `ui/` was touched by hand. WR-02 changed the `/auth/refresh` and `/auth/logout` route docstrings, so `api/openapi.json` gained only two `description` strings, and the regenerated `ui/src/shared/api/generated/trackerApi.ts` is byte-identical. Logout reads the cookie from `request.cookies` on purpose: a declared `Cookie()` parameter would have changed the generated `logout()` signature.

**Summary:**
- Findings in scope: 13
- Fixed: 13 (4 of them flagged "requires human verification")
- Skipped: 0

**Verification:** everything ran in the **main checkout** on `main`, with no worktree (as instructed).
- API: `.venv/bin/python -m pytest -q` → 399 passed (323 before this pass). `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- Contract: export + `npm run codegen`, then `git status --porcelain` on the contract paths, which is empty.
- UI (unchanged by this pass): `npm test` 120/120, `npm run lint` 0 errors (the old TicketList warning remains), `npm run build` passes.
- Each new test was also run against the pre-fix file, restored temporarily from `HEAD` into the scratchpad and then put back. Each one failed there, except where a note below says otherwise.

### Fixed Issues

#### WR-01: API-token touch commit splits the request into two transactions; authz then runs on stale data

**Files modified:** `api/src/core/deps.py`, `api/src/mcp_server/auth.py`, `api/src/tests/test_lead_controls.py`
**Commit:** 292aa73
**Status:** fixed: requires human verification (transaction/state logic)
**Applied fix:** A new `_resolve_api_token(db, hashed, fresh=)` does the token + owner checks. After the touch commit, `_authenticate` calls it again with `fresh=True`, which re-SELECTs both rows with `populate_existing`, so `require_lead`, the forced-change gate and the password checks see rows from the handler's own transaction. The MCP verifier re-reads the same way, for symmetry.

Tests: a `get_db` override injects a write from another session right after the request's first commit. The cases are demotion → 403 `forbidden` (and the reset did not happen), deactivation → 401 `account_deactivated`, token revocation → 401 `invalid_token`, and forced change → 403 `password_change_required`. All 4 fail against the old `deps.py`.

#### WR-02: Logout and refresh "rotation" never invalidate the old refresh token

**Files modified:** `api/alembic/versions/0007_revoked_refresh_tokens.py` (new), `api/src/models/revoked_refresh_token.py` (new), `api/src/models/__init__.py`, `api/src/services/auth_service.py`, `api/src/services/__init__.py`, `api/src/api/v1/auth.py`, `api/openapi.json`, `api/src/tests/conftest.py`, `api/src/tests/test_refresh_denylist.py` (new), `api/src/tests/test_migrations.py`, `docs/adr/0012-refresh-jwt-denylist.md` (new), `docs/adr/0004-stateless-jwt-with-token-version.md`, `docs/adr/README.md`, `docs/ARCHITECTURE.md`
**Commit:** 7328752
**Status:** fixed: requires human verification (session logic; try two tabs and a logout in a real browser after deploy)

**Decision:** a real fix, not a deferral. Bumping `token_version` on logout was rejected: it would log out every device, and rotation would still leave old refresh JWTs valid. Instead there is a small `jti` denylist, `revoked_refresh_tokens(jti PK, user_id FK CASCADE, reason, revoked_at, expires_at)`, created in migration 0007 with plain `op.create_table`. No existing table is touched.

**Behaviour:**
- `/auth/refresh` spends the presented JWT (`reason='rotated'`) and refuses a JWT without a `jti`.
- A spent JWT that comes back within `REFRESH_REUSE_GRACE` (30 s) is honoured. This covers two tabs refreshing with the same cookie.
- A spent JWT that comes back later is treated as theft: `token_version` is bumped and committed before the 401 `session_revoked`, so every session of that user dies, the thief's too.
- `/auth/logout` denylists the presented JWT (`reason='logout'`). That also closes the grace window of an already-spent JWT. Other devices stay signed in. Logout never fails on a missing, expired, forged or access-type cookie.
- Rows are pruned once their JWT has expired.
- Existing cookies stay valid across the deploy, because a JWT is refused only once it is listed.

**Tests:**
- 11 behaviour tests. 6 of them fail against the old routes; the logout-without-cookie and grace-window cases also passed before and stay as regression guards.
- Migration tests: empty-DB upgrade to 0007; upgrade from a 0006 state, checking that data, FTS triggers and search survive; a UNIQUE jti; downgrade to 0006 and re-upgrade. The existing `downgrade -1` test now downgrades to `0005` explicitly, and the head assertions now expect `0007`.

**Docs:** ADR 0012 records the decision, ADR 0004 got a follow-up note, and ARCHITECTURE.md was updated (data model, rule 10, the Sessions bullet).

#### WR-03: Case-insensitive lookup folds Unicode in Python but ASCII-only in SQLite

**Files modified:** `api/src/services/user_service.py`, `api/src/tests/test_usernames.py`
**Commit:** e6053f3
**Applied fix:** There is now one rule: ASCII-only folding by SQLite `lower()` on both sides (`func.lower(User.username) == func.lower(normalize_username(username))`). That matches `uq_users_username_lower` and the 0006 duplicate check.

Tests:
- A legacy `Иван` can log in and be looked up.
- `иван` is a different name.
- `Kate` (the Kelvin sign) no longer reaches `kate`.

Both tests fail against the old code.

#### WR-04: `me` is an allowed new username but a reserved word in MCP

**Files modified:** `api/src/services/user_service.py`, `api/src/tests/test_usernames.py`
**Commit:** c36cf46
**Applied fix:** `validate_new_username` refuses `me` in any case, on both create and rename. The error is **409 `username_taken`** with a "reserved" detail, not the reviewer's 400 `username_invalid`. The reason: the UI shows its own copy per code, and the `username_invalid` copy ("Use 2–32 letters…") would be misleading here, while "already taken" is accurate. The new constant is `RESERVED_USERNAMES`.

Tests cover create (`me`, `Me`, `ME`, ` me `), rename, and `meow` still being accepted.

#### WR-05: Deleting an attachment unlinks the file before the DB commit

**Files modified:** `api/src/api/v1/attachments.py`, `api/src/services/attachment_service.py`, `api/src/tests/test_attachments_security.py`
**Commit:** fcc6faa
**Applied fix:**
- Delete unlinks the file only after `commit()`, as a best effort.
- Upload removes the file it just wrote if the flush (in `save_upload`), the event or the commit fails.

Tests: a failing `log_event` leaves the file in place on delete, and the download still returns 200; a failing upload leaves no orphan file; a successful delete removes the file. The two failure tests fail against the old code.

#### WR-06: An upload can carry a `ticket_id` and a `comment_id` that belong to different tickets

**Files modified:** `api/src/services/attachment_service.py`, `api/src/tests/test_attachments_security.py`
**Commit:** dd7524a
**Applied fix:** `save_upload` checks the comment and rejects a mismatching `ticket_id` with 400 `bad_request`. It does this before anything is written, so any future adapter gets the rule too. The reviewer's other option, overriding `ticket_id`, was not chosen: it would change what gets stored.

The test checks for no file, no listing on either ticket, and that a matching pair still works. It fails against the old code.

#### WR-07: The public CSP sink amplifies each request into 10 log lines and can rotate real logs away

**Files modified:** `api/src/api/v1/csp_report.py`, `api/src/core/config.py`, `api/src/tests/test_csp_report.py`, `docs/ARCHITECTURE.md`
**Commit:** dcda07d
**Applied fix:**
- At most one WARNING line per request: the first violation, plus `count=N` when the request held more.
- A new `CSP_REPORT_GLOBAL_RATE_LIMIT` (`300/hour`, one bucket for all clients) sits next to the per-address limit.
- `_MAX_REPORTS_PER_REQUEST` stays at 10, because it now only bounds the count.

Tests: a 10-item list produces one line with `count=10`, and 300 requests from 6 addresses succeed while the 301st from a new address gets 429. Both fail against the old code.

#### WR-08: `GET /tickets?order=` reads arbitrary model attributes and crashes with a 500

**Files modified:** `api/src/api/v1/tickets.py`, `api/src/tests/test_ticket_order.py` (new)
**Commit:** 5d9c66a
**Applied fix:** `_ORDERABLE` is an allowlist: the 7 columns the UI sorts by, plus `created_at`, `due_date` and `closed_at`. Any other name falls back to `updated_at`, as before.

Tests: `metadata`, `-assignees`, `__table__`, `registry`, `__class__`, `_sa_class_manager` and `-` all return 200 (6 of them returned 500 before), and the allowlisted sorts still order correctly.

#### WR-09: Argon2 runs on the event loop inside the write-lock transaction on public endpoints

**Files modified:** `api/src/api/v1/auth.py`, `api/src/services/auth_service.py`, `api/src/services/user_service.py`, `api/src/core/config.py`, `api/src/tests/conftest.py`, `api/src/tests/test_argon2_offload.py` (new), `docs/ARCHITECTURE.md`
**Commit:** 53f7b97
**Status:** fixed: requires human verification (transaction handling)
**Applied fix:**
- Every Argon2 call in the services runs in `asyncio.to_thread`: login, change-password, reset and create.
- Login now looks the user up, commits to end the read and release the BEGIN IMMEDIATE lock, and then calls the new DB-free `auth_service.check_credentials`. It commits rather than rolls back because `expire_on_commit=False` keeps `user` loaded, while a rollback would expire it.
- **change-password deliberately keeps its transaction.** Ending it would let a lead reset land between the verify and the write, and the write would silently undo it: the WR-01 race. The event loop is still freed.
- A new `LOGIN_GLOBAL_RATE_LIMIT` (`60/minute`, all clients together) is read per request. Trade-off, documented in ARCHITECTURE.md: a flood can delay new sign-ins for a minute, but existing sessions keep refreshing. The suite sets it high in `conftest.py`.
- `authenticate_user` is kept as a wrapper.

Tests: verify runs off the main thread with no transaction open (3 login cases); the 3 change-password Argon2 steps and the reset/create hashes run off the loop; the global limit returns 429 on the 4th login from a new address. All 6 fail against the old code.

#### WR-10: `render_as_batch=True` makes autogenerate default to the batch mode that killed the FTS triggers

**Files modified:** `api/alembic/env.py`, `api/src/core/migration_guard.py` (new), `api/src/tests/test_migration_guard.py` (new), `_docs/MIGRATIONS.md`
**Commit:** 8beebca
**Applied fix:** A `process_revision_directives` hook is wired into both the online and offline `configure` calls. For `tickets` and `comments`, it unwraps add/drop column and create/drop index ops into plain `op.*` calls, and raises `BatchOnFtsTableError` for anything that would need a rebuild. `render_as_batch` stays on for the other tables. MIGRATIONS.md now marks the 0003 `batch_alter_table("tickets")` line as the one that broke search, and states the rule.

Tests:
- An AST guard fails on any revision other than the grandfathered 0003 that calls `batch_alter_table` on either table.
- Unit tests check that the hook unwraps plain ops and refuses rebuilds.
- A real autogenerate test (a tickets column added against a DB at head) shows the rendered code goes from `batch_alter_table('tickets'` to a plain `op.add_column('tickets', …)`.
- A check confirms `env.py` wires the hook in both places.

#### WR-11: The CI contract job misses new untracked generated files

**Files modified:** `.github/workflows/ci.yml`, `api/src/tests/test_ci_contract.py` (new)
**Commit:** 86eb03f
**Applied fix:** The "Fail on drift" step now runs `git add -N` on the contract paths, then `git diff --exit-code`, then fails on any non-empty `git status --porcelain --untracked-files=all`.

The test pulls the step's real `run:` script out of `ci.yml` and runs it in a scratch git repo. A clean tree passes; a changed tracked file fails; a new untracked generated file fails, and that last case fails against the old step.

#### WR-12: The migration runs on container start with no pre-deploy DB snapshot

**Files modified:** `deploy/scripts/remote-install.sh`, `deploy/scripts/snapshot_db.py` (new), `deploy/README.md`, `docs/ARCHITECTURE.md`, `api/src/tests/test_predeploy_snapshot.py` (new)
**Commit:** ea4eed1
**Status:** fixed: requires human verification (not run on the droplet; check the next deploy log for the `snapshot … alembic 0006` line)
**Applied fix:** After `compose build` and before `compose up`, `remote-install.sh` runs `snapshot_db.py` in a throwaway `docker run --rm -i --network none -v "$DATA:/data" ulbi-tracker-api:$REL` container. It uses the SQLite online backup, checks integrity, prints the alembic revision, and writes atomically through a `.partial` file to `backups/pre-deploy-<release>.sqlite`. It keeps the last 5 snapshots and dies before anything changed if the snapshot fails. A first deploy with no DB is skipped.

**Box contract:** only the tracker's data dir and image are used: no host sqlite3, no network, no edge, nothing host-wide. deploy.sh needed no change.

**Restore:** `deploy/README.md` has the restore runbook: stop api, keep a copy of the current DB, copy the snapshot in, delete the old `-wal`/`-shm`, then start the older release.

**Tests:**
- `snapshot_db.py` runs for real against a WAL DB whose rows have not been checkpointed. It copies all 50 rows, prints `alembic 0006` and leaves no `.partial` file.
- A missing source is refused, and no empty DB is created.
- `bash -n` passes on `remote-install.sh`.
- A static check confirms the snapshot runs between build and up and stays inside the box contract.

#### WR-13: Services roll back the adapter's transaction

**Files modified:** `api/src/services/user_service.py`, `api/src/tests/test_accounts.py`, `api/src/tests/test_layering.py`
**Commit:** 8322ed8
**Status:** fixed: requires human verification (transaction handling)
**Applied fix:** `create_user` and `update_profile` now flush inside `db.begin_nested()` and no longer call `db.rollback()`.

**Library note:** `begin_nested()` flushes pending work before it emits SAVEPOINT. Unique-violation changes made before the savepoint therefore fail outside it, and that rolls back the whole transaction. I confirmed this at runtime: the first version of the rename fix still expired the actor. So the savepoint is opened before any change: `db.add` sits inside it in `create_user`, and the profile mutations sit inside it in `update_profile`.

`test_layering` now forbids `.rollback()` as well as `.commit()` in `src/services/`.

New service-level race tests check that the caller's transaction is still open, the actor is not expired, and the caller's earlier flushed work persists after commit. Both fail against the old code.

### Notes for later (not fixed, outside this pass)

- **Root `CLAUDE.md` is now stale on migrations:** it says `alembic/versions/ 0001..0006`, "latest `0006_roles_and_account_security.py`" and "Next revision is `0007_<slug>.py`". 0007 now exists, so the next one is `0008_<slug>.py`. I did not edit CLAUDE.md (project instructions file); please update those three spots. A future agent following it could otherwise create a second 0007.
- `.env.example` does not list the two new optional settings, `LOGIN_GLOBAL_RATE_LIMIT` and `CSP_REPORT_GLOBAL_RATE_LIMIT`. Their defaults are fine for production.
- WR-02 adds DB writes to `/auth/refresh` and `/auth/logout`, as short BEGIN IMMEDIATE transactions. If a refresh response is lost after the server rotated (network blip), that user's sessions end on their next refresh more than 30 s later. This is recorded in ADR 0012.


## Iteration 2 pass

**Fixed at:** 2026-11-07T05:59:15Z
**Source review:** 01-REVIEW.md, iteration 2 (WR-30..WR-33, IN-30..IN-39), plus the "Top 3 Priority Fixes" from 01-UI-REVIEW.md.
**Scope:** `critical_warning` (WR-30, WR-31, WR-32, WR-33) plus the three UI audit priority fixes. IN-32 was fixed as part of WR-31 (the new design changes its documented consequence), and IN-33 was fixed docs-only, as instructed. The other Info findings are deferred (listed below).

**Summary:**
- Findings in scope: 9 (4 warnings, IN-32, IN-33, 3 UI audit fixes)
- Fixed: 9 (WR-31, WR-32 and WR-33 flagged "requires human verification": session and transaction logic)
- Skipped: 0

**Verification:** everything ran in the **main checkout** on `main`, with no worktree, branch switch, stash or reset (as instructed).
- API: `.venv/bin/python -m pytest -q` → 416 passed (399 before this pass). `uvx ruff@0.17.2 check .` and `format --check .` are clean.
- UI: `npm test` → 126/126 (120 before), `npm run lint` 0 errors (the old `TicketList.tsx:125` warning remains), `npm run build` passes.
- Contract: `python -m src.export_openapi openapi.json` + `npm run codegen`, then `git status --porcelain`, which is empty. Only route docstrings changed (`/auth/refresh`, `/auth/change-password`), so `api/openapi.json` gained two `description` changes, committed with WR-31 and WR-32. The generated client is byte-identical.
- Each new test was also run against the pre-fix file, restored temporarily from `HEAD` into the scratchpad and then put back. Each one failed there.

### Fixed Issues

#### WR-30: The all-clients CSP-report limit is checked before the per-address limit

**Files modified:** `api/src/api/v1/csp_report.py`, `api/src/core/config.py`, `api/src/tests/test_csp_report.py`, `.env.example`, `docs/ARCHITECTURE.md`
**Commit:** f6c4d68
**Applied fix:** The per-address decorator now sits closest to the function, so slowapi evaluates it first. A client over its own budget is refused before it takes a slot from the shared bucket. `CSP_REPORT_RATE_LIMIT` is now `20/minute;60/hour`, so draining the global 300/hour takes at least five addresses. The box env file does not set this key, so production picks up the new default.

**Tests:**
- One address sends 400 reports and gets 20 x 204 and 380 x 429. A second address still gets 204.
- The runtime order of `limiter._route_limits` is pinned: `_global_key` is last, and the per-address set has an hourly limit.
- `global hourly / per-address hourly >= 5` is pinned.
- The old tests now use 20/minute, and the global test uses 15 addresses x 20.

The two behaviour tests fail with the decorators in the old order.

#### WR-31: The refresh "theft" response also fires on a lost refresh response

**Files modified:** `api/alembic/versions/0008_refresh_successor_jti.py` (new), `api/src/models/revoked_refresh_token.py`, `api/src/services/auth_service.py`, `api/src/api/v1/auth.py`, `api/openapi.json`, `api/src/tests/test_refresh_denylist.py`, `api/src/tests/test_migrations.py`, `docs/adr/0012-refresh-jwt-denylist.md`, `docs/ARCHITECTURE.md`
**Commit:** 5e0bb90
**Status:** fixed: requires human verification (session logic; try a lost refresh, two tabs and a logout in a real browser after deploy)
**Applied fix:** I used the reviewer's successor-jti design.
- **Migration 0008:** adds `revoked_refresh_tokens.successor_jti` (nullable) with a plain `op.add_column`. No batch mode, and tickets/comments are not touched. The downgrade is a plain `op.drop_column` (SQLite 3.35+ drops in place).
- **Route:** `/auth/refresh` generates the new jti first and passes it to `spend_refresh_token(..., successor_jti=)`. The service returns a `RefreshGrant(user, jti)`, and the route issues the refresh JWT with that jti.
- **Reuse after the 30 s grace window:**
  - **Successor used** (a row for it exists with `rotated` or `logout`): two holders, so theft. `token_version` is bumped, as before, and the response is 401 `session_revoked`.
  - **Successor never used** (the lost-response case): nothing is bumped. The successor is listed as `reason='superseded'`, so a thief who spent the JWT first cannot keep it. The response is 401 `invalid_token`, so AuthGuard shows Login with no banner, on that browser only. A `superseded` row does not count as "used", so presenting the stale cookie again is still not theft.
  - **Rows written before 0008** (no successor): the same `invalid_token`, without the cancel.
- **Inside the window (IN-32):** the re-issued JWT carries the existing `successor_jti`, so racing tabs share one chain and a later replay of either copy is still detected. A row from before 0008 is linked to the new jti on first reuse. If the successor was logged out meanwhile, the reuse is refused (`session_revoked`).
- **Commit before re-raise:** both refusals that write (`RefreshTokenReusedError`, `RefreshTokenSupersededError`) subclass `RefreshRefusedAfterWriteError`. The adapter commits before re-raising, so neither the bump nor the cancel is rolled back.
- **Pruning margin:** rows are pruned 60 s after their `exp`. Copies of one successor issued inside the grace window carry slightly later `exp` values than the copy whose row was written.

**Tests:**
- Lost response: only this browser is refused, `token_version` stays 0, the other device keeps its access JWT and refresh cookie, the undelivered successor is dead, and a repeat is still not theft.
- Theft: the successor was used, so all sessions die and `tv` becomes 1.
- The spent row records its successor.
- Grace re-issue keeps one chain, and a later replay of the other copy is caught (IN-32).
- Grace does not re-arm a logged-out successor.
- A pre-0008 row is linked in the window and is not theft after it.
- Five of these fail against the old code.

**Migration tests:**
- Empty DB → head has `successor_jti`.
- A 0007 state with a denylist row → 0008 keeps the row with `successor_jti NULL`, triggers and indexes are unchanged, and FTS search still works.
- Downgrade 0008 → 0007 drops only the column and keeps rows, indexes and triggers, then re-upgrades.
- The 0007 tests now target `0007` explicitly, and the head assertions use `HEAD = "0008"`. `alembic check` and the single-head check pass.

**Docs:** the ADR 0012 Decision and Consequences are rewritten for the new rule. The lost-response consequence now says "that browser only". The ADR also records the residual case: a thief who spends a stolen JWT and then stops is cut off, not reported. In ARCHITECTURE.md: the components row (0001..0008), the data-model row (`superseded`, `successor_jti`), the Sessions bullet and rule 10.

#### WR-32: change-password holds the global SQLite write lock across three Argon2id runs

**Files modified:** `api/src/services/user_service.py`, `api/src/api/v1/auth.py`, `api/openapi.json`, `api/src/tests/test_argon2_offload.py`, `docs/ARCHITECTURE.md`
**Commit:** ec19033
**Status:** fixed: requires human verification (transaction/race logic)
**Applied fix:** `user_service.change_password` is split in two:
- **`prepare_password_change(user, current, new)`:** DB-free. It snapshots `password_hash` and `token_version`, then runs verify current → D-13 rules including the `password_reused` verify → hash new. All three Argon2 runs are in worker threads.
- **`apply_password_change(db, prepared)`:** re-reads the row with `populate_existing=True`. Under BEGIN IMMEDIATE, that first statement takes the write lock, so the check and the write cannot interleave with another writer. It writes only if both snapshot values are unchanged.
  - The user is gone or inactive → 401 `account_deactivated`.
  - Either value changed → 401 `session_revoked`, nothing written. Every concurrent reset, password change or deactivation bumps `token_version`, so this session really is dead.
- **Route:** commits the auth lookup's transaction before `prepare_…`. It uses commit, not rollback, because `expire_on_commit=False` keeps `current_user` loaded. It then runs `apply_…`, commits and refreshes.
- **Contract:** the adapter still owns every `commit()`, and the service never ends a transaction (`test_layering` passes). The old `change_password` had no other caller and was removed.

**Tests:**
- No transaction is open during any of the three Argon2 calls, and none runs on the loop.
- WR-01 race: a lead reset landing during the hash is not undone. The response is 401 `session_revoked`, and the DB keeps the reset's hash, `must_change_password=True` and the reset's `tv`.
- A deactivation landing mid-change is not undone (401 `account_deactivated`).
- An unrelated writer, with `busy_timeout=200`, completes during the hash.
- All four fail against the old code.

**UI note:** `/auth/change-password` falls under the D24 `/auth/` 401 exemption. On this rare race the form shows the mapped "You've been logged out." copy, and the base query does not log out until the next non-auth request does. That is acceptable for a race that only happens during a lead reset or deactivation. Logging out at once would need a dedicated handler in ChangePasswordForm.

#### WR-33: A logout that races an in-flight refresh still leaves a valid session

**Files modified:** `ui/src/shared/api/tokenManager.ts`, `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/index.ts`, `ui/src/features/Logout/useLogout.ts`, `ui/src/features/Logout/useLogout.test.tsx`, `ui/src/shared/api/rtkApi.test.ts`, `api/src/services/auth_service.py`, `api/src/tests/test_refresh_denylist.py`, `docs/adr/0012-refresh-jwt-denylist.md`, `docs/ARCHITECTURE.md`
**Commit:** 64b47c1
**Status:** fixed: requires human verification (session state across the UI and server)
**Applied fix:**
- **UI epoch:** `clearAccessToken()` bumps a session epoch (`getEpoch()`). The refresh IIFE records the epoch it started in. If the epoch has moved, then:
  - on success it does not call `setAccessToken`;
  - on failure it does not clear a newer session;
  - in `finally` it does not null the shared slot, which may now hold a newer refresh.
  A `settled` flag also stops a synchronously finished refresh from being parked in the slot forever.
- **UI logout:** `useLogout` awaits `getRefreshPromise()` (newly exported from `@/shared/api`) before it clears the token and calls logout, so the logout presents the newest cookie.
- **Server, defense in depth (beyond the review's suggestion):** a logout that presents an already spent JWT also lists the newest still-valid link of its chain (`_revoke_live_successor`, which follows `successor_jti` with a hop bound). This covers a refresh that starts during the logout (for example a 401 retry from a query in flight) and that no client-side wait can see. It needs WR-31's `successor_jti`.

**Tests:**
- UI: with a refresh held open while Log out is clicked, the request order is refresh sent → refresh answered → logout sent, and no token is in memory afterwards.
- UI: a refresh that lands after `clearAccessToken()` resolves to `{token: null}`, leaves no token, and does not drop a newer in-flight refresh (a third caller still joins it).
- Server: logout with spent A revokes B. With A → B → C, logout with A revokes C. `tv` stays 0 (other devices are unaffected).
- All four fail against the old code.

#### IN-32: Reuse inside the grace window forks an independent refresh chain

**Commit:** 5e0bb90 (part of WR-31). The grace window re-issues `jti=row.successor_jti`, and ADR 0012's consequence now holds for replays inside the window. Tested by `test_grace_window_reissues_the_same_chain`.

#### IN-33: Docs say the refresh JWT lasts 7 days; production issues 14

**Files modified:** `docs/adr/0004-stateless-jwt-with-token-version.md`, `docs/adr/0012-refresh-jwt-denylist.md`, `docs/ARCHITECTURE.md`, `deploy/scripts/remote-install.sh` (comment only)
**Commit:** d45fe8c
**Applied fix:** Docs only, as instructed. The docs now state 14 d in production (`JWT_REFRESH_TOKEN_EXPIRE_DAYS=14` in the box env file) and 7 d as the code default. `remote-install.sh` has a comment next to the template; the template value itself is unchanged, and `bash -n` passes. The live env file was not touched. Root `CLAUDE.md` still says "7 d" (see notes).

#### UI-AUDIT-1: The Header user-menu trigger can't be reached by keyboard

**Files modified:** `ui/src/widgets/Header/Header.tsx`, `ui/src/widgets/Header/Header.test.tsx` (new)
**Commit:** f1f3a8d
**Applied fix:** The trigger is now an AntD `<Button type="text" aria-label="Account menu for {name}">`, inline-flex with an 8px gap, holding the same avatar and the ellipsized name. The Dropdown has `trigger={['click']}`, like the row-actions menu, which also fixes hover-only behaviour on touch.

**Tests:** the named button takes focus, and a click opens the menu with Settings and Log out (Log out calls `useLogout`). Both fail against the old Header.

#### UI-AUDIT-2: Reactivate has no loading state or double-submit guard

**Files modified:** `ui/src/features/UserAdminActions/UserAdminActions.tsx`, `ui/src/features/UserAdminActions/UserAdminActions.test.tsx`
**Commit:** ba4a444
**Applied fix:** `reactivate` returns early while a request is in flight. A `useRef` guards synchronously, because hook state only updates after a render. A `reactivating` state sets `loading` on the row trigger button and `disabled` on the Reactivate menu item. The guard is cleared in `finally`. The existing success and error toasts (`run`) are unchanged.

**Test:** with a held request, the trigger shows `ant-btn-loading`, a second pick does not call the mutation again, and the loading state clears after the success toast. It fails against the old code (two calls).

#### UI-AUDIT-3: Settings cards are `size="small"` (12px body padding)

**Files modified:** `ui/src/pages/SettingsPage/SettingsPage.tsx`, `ui/src/pages/SettingsPage/SettingsPage.test.tsx`
**Commit:** 99b81c4
**Applied fix:** I removed `size="small"` from all five cards (Appearance, Avatar color, Profile, Change password, API tokens). They now use AntD's default 24px body padding, which matches the spacing table. No spec exception was needed. The small Revoke button inside the token table is unchanged; the spec allows small table buttons.

**Test:** every card renders without `ant-card-small`. It fails against the old page.

### Deferred (Info, out of scope for this pass)

| ID | Disposition |
|---|---|
| IN-30 | Deferred. Narrowing `script-src` to the beacon path, or turning off Cloudflare auto-injection, needs a dashboard decision and a pinned-CSP test update. |
| IN-31 | Deferred. It belongs with IN-02, which gives the attachment and ticket routes `AppError` codes. |
| IN-34 | Deferred. Upload cleanup on a `CancelledError` after the commit. A real but narrow window; it needs its own test harness. |
| IN-35 | Deferred. Warming `_dummy_hash` at startup is a one-line lifespan change in a file this pass did not touch. |
| IN-36 | Deferred. Replacing the global login counter with a semaphore changes a documented trade-off; that needs a decision. |
| IN-37 | Deferred. A runbook note about the snapshot window and attachments belongs with the next deploy-docs change. |
| IN-38 | Deferred. The attachment download refresh-and-retry is a UI change outside these files. |
| IN-39 | Deferred. The `?order=` tiebreaker and priority rank touch the ticket list contract; that needs its own fix and tests. |

Further UI audit recommendations (the hard-coded `fontSize: 12`, the legacy Settings toasts, the Table overlay on refetch, competing primary buttons) were not in the Top 3 and are not done.

### Notes for later (not fixed, outside this pass)

- **Root `CLAUDE.md` is stale after this pass.** I did not edit it, because it is the project instructions file. It says:
  - `alembic/versions/ 0001..0007` → should be `0001..0008`;
  - "Migrations (latest `0007_revoked_refresh_tokens.py`)" → should be `0008_refresh_successor_jti.py`;
  - "Next revision is `0008_<slug>.py`" → **now `0009`**, so a future agent following it could create a second 0008;
  - "refresh JWT (7 d, httpOnly cookie)" → should be 14 d in production (IN-33).
- Deploying 0008 logs nobody out: the column is nullable, and existing spent rows behave as "successor unknown".
- `.claude/CLAUDE.md` is GSD-generated and still describes the old tracker. Not touched.

---

_Fixed: 2026-11-07T04:26:35Z (UI pass), 2026-11-07T04:51:20Z (backend pass), 2026-11-07T05:59:15Z (iteration 2)_
_Fixer: Claude (gsd-code-fixer), UI pass + backend pass, iteration 2 pass_
_Iteration: 2_
