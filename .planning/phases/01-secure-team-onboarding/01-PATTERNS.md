# Phase 1: Secure Team Onboarding - Pattern Map

**Mapped:** 2026-11-06
**Files analyzed:** 44 new/modified
**Analogs found:** 36 / 44

Note: the project directory is not a git repo here, so the `git ls-files` tracked-source check could not run. Every analog below is a real source path under `api/src`, `api/alembic` or `ui/src`. None is an install or runtime mirror (`.venv.nosync`, `.ruff_cache`, `_test_attachments` and `egg-info` were excluded).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `api/src/core/errors.py` (new) | utility | transform | `api/src/core/deps.py` `AuthError` (l.20-22) + `mcp_server.py` `ToolError` (l.54-56) | role-match |
| `api/src/core/types.py` (new, UTCDateTime) | utility | transform | `api/src/models/base.py` (TimestampMixin) | partial |
| `api/src/core/db.py` (mod) | config | — | itself (l.18-33, connect event) | exact |
| `api/src/core/deps.py` (mod) | middleware | request-response | itself `_resolve_user` (l.25-57) | exact |
| `api/src/core/security.py` (mod, `tv` claim, temp pw) | utility | transform | itself `_encode`/`create_access_token`/`decode_token` (l.49-116), `generate_api_token` (l.118) | exact |
| `api/src/core/config.py` (mod, ENVIRONMENT + secret check) | config | — | itself `Settings` (l.10-49) | exact |
| `api/src/services/authz.py` (new) | service | request-response | none (no authz today); shape like `services/event_logger.py` helpers | no analog |
| `api/src/services/user_service.py` (new) | service | CRUD | `api/src/services/ticket_service.py` (flush-only service) + logic from `api/v1/users.py` | role-match |
| `api/src/services/comment_service.py` (new, extracted) | service | CRUD | `api/src/api/v1/comments.py` l.40-101 + `mcp_server.py` `add_comment` (l.430-446) | exact (move) |
| `api/src/services/search_service.py` (new, extracted) | service | request-response | `api/src/api/v1/search.py` (`_fts_escape`) + `mcp_server.py` `search` (l.309) | exact (move) |
| `api/src/services/auth_service.py` (mod, CI lookup) | service | request-response | itself | exact |
| `api/src/services/attachment_service.py` (mod, sniff) | service | file-I/O | itself (l.~40-68) | exact |
| `api/src/api/v1/users.py` (rewrite) | controller | CRUD | itself | exact |
| `api/src/api/v1/auth.py` (mod: change-password, refresh tv) | controller | request-response | itself `login` (l.49-) + `_set_refresh_cookie` (l.28-38) | exact |
| `api/src/api/v1/attachments.py` (mod download headers) | controller | file-I/O | itself `download_attachment` (l.68-80) | exact |
| `api/src/api/v1/csp_report.py` (new) | controller | event-driven (ingest) | `api/src/api/v1/auth.py` slowapi `@limiter.limit` (l.49-50) + `health.py` (public route) | role-match |
| `api/src/api/v1/__init__.py` (mod) | route | — | itself | exact |
| `api/src/api/v1/comments.py`, `search.py`, `tickets.py`, `api_tokens.py` (mod: delegate, commit stays) | controller | CRUD | themselves | exact |
| `api/src/main.py` (mod: exception handler, generate_unique_id_function, startup checks) | config | — | itself `rate_limit_handler` (l.102) + `lifespan` (l.65) | exact |
| `api/src/export_openapi.py` (new) | utility | file-I/O | `api/src/cli.py` (module entry style) | partial |
| `api/src/mcp_server/__init__.py`, `server.py`, `auth.py`, `serializers.py`, `tools/tickets.py`, `tools/users.py` (package replacing `mcp_server.py`) | adapter | request-response | `api/src/mcp_server.py` (split by sections) | exact (move) |
| `api/src/cli.py` (mod: set-role, seed guard, CI lookup) | utility (CLI) | CRUD | itself `_reset_password` + `@app.command` (l.29-58) | exact |
| `api/src/models/user.py` (mod: role, must_change_password, token_version) | model | — | itself; `avatar_color` column (l.21) | exact |
| `api/src/models/attachment.py` (mod: `index=True`) | model | — | itself | exact |
| `api/src/schemas/user.py`, `schemas/auth.py` (mod) | model (schema) | — | `api/src/schemas/user.py` | exact |
| `api/alembic/versions/0006_roles_and_account_security.py` (+ optional `0007_restore_fts_triggers.py`) | migration | batch | `0005_user_avatar_color.py` (header/add_column) + `0003_username_multi_assignee.py` (backfill) + `0002` (FTS DDL) | exact |
| `api/alembic/env.py` (mod: include_object, transactional) | config | — | itself | exact |
| `api/src/tests/test_roles.py`, `test_accounts.py`, `test_attachments_security.py`, `test_migrations.py`, extend `test_mcp.py`/`test_auth.py` | test | — | `api/src/tests/test_auth.py`, `test_mcp.py`, `conftest.py` | exact |
| `api/pyproject.toml` (ruff config), `api/uv.lock`, `api/Dockerfile` (uv sync --frozen) | config | — | themselves | exact |
| `api/openapi.json` (generated) | config | — | — | generated |
| `ui/nginx.conf` (CSP, Referrer-Policy) | config | — | itself l.26-52 (add_header repeated per location) | exact |
| `deploy/compose.yml` (ENVIRONMENT: production) | config | — | itself api `environment:` block | exact |
| `.github/workflows/ci.yml` | config | batch | none in repo | no analog (use RESEARCH §CI skeleton) |
| `ui/eslint.config.js`, `ui/openapi-config.mjs` | config | — | none | no analog (RESEARCH §ESLint, §Codegen) |
| `ui/src/shared/api/generated/trackerApi.ts` | generated | — | — | generated |
| `ui/src/shared/api/getErrorCode.ts` (new) | utility | transform | `ui/src/shared/api/rtkApi.ts` | partial |
| `ui/src/shared/api/rtkApi.ts` (mod: sessionExpired reason) | utility | request-response | itself l.67-80 | exact |
| `ui/src/entities/User/*` (types role/must_change_password, `selectIsLead`, authSlice `logoutReason`, api re-exports generated hooks) | store/entity | CRUD | `entities/User/api/userApi.ts`, `model/selectors.ts`, `index.ts` | exact |
| `ui/src/shared/ui/OneTimeSecret/` (new) | component | — | `ui/src/features/ApiTokens/IssueModal.tsx` (reveal + copy) + `shared/ui/UserAvatar/` (folder shape) | role-match |
| `ui/src/features/UserForm/UserForm.tsx` (rewrite) | component | CRUD | itself + `IssueModal.tsx` (two-step modal) | exact |
| `ui/src/features/UserAdminActions/` (new) | component | CRUD | `ui/src/features/ApiTokens/` | role-match |
| `ui/src/features/ChangePassword/` (new) | component | request-response | `ui/src/features/AuthByCredentials/` (LoginForm) | role-match |
| `ui/src/pages/ChangePasswordPage/` (new) | page | — | `ui/src/pages/LoginPage/` | exact |
| `ui/src/pages/UsersPage/UsersPage.tsx`, `SettingsPage/SettingsPage.tsx`, `LoginPage` (mod) | page | — | themselves | exact |
| `ui/src/app/providers/router/RequireLead.tsx` (new), `AuthGuard.tsx` + `AppRouter.tsx` (mod) | provider | — | `AuthGuard.tsx` | exact |
| `docs/ARCHITECTURE.md`, `docs/adr/0001..000N-*.md`, `CLAUDE.md`, `.claude/CLAUDE.md` | docs | — | `.claude/CLAUDE.md` Architecture section (content source); no ADRs exist | partial |

## Pattern Assignments

### `api/src/core/errors.py` (utility)

**Analogs:** `api/src/core/deps.py` l.20-22 and `api/src/mcp_server.py` l.54-56
```python
class AuthError(HTTPException):
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)
```
```python
class ToolError(_SdkToolError):
    """A user-facing tool error. Subclasses the SDK's ToolError so the message reaches
    the model (any other exception is masked as a bare "Error executing tool <name>")."""
```
Make `AppError(Exception)` carry `status_code`, `code` and `detail`, with no FastAPI import. Keep `AuthError` in deps.py as is, or map it to `AuthenticationError`. Register the handler in `main.py` next to `rate_limit_handler` (l.102). The MCP wrapper converts `AppError` to `ToolError(str)`.

### `api/src/core/deps.py` (middleware, modified)

**Analog:** itself, l.25-69. Add the `tv` check and the forced-change gate in `_resolve_user` (both the API-token branch and the JWT branch), then switch to `HTTPBearer` (RESEARCH Pattern 4). Existing JWT branch:
```python
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError as exc:  # noqa: BLE001
        raise AuthError(f"Invalid token: {exc}") from exc
    if payload.typ != "access":
        raise AuthError("Wrong token type (expected access)")
    user = await db.get(User, payload.sub)
    if not user or not user.is_active:
        raise AuthError("User is inactive")
    return user
```
Throttle `last_used_at` (D-18). Today l.41-44 writes on every request:
```python
        from datetime import datetime, timezone
        api_token.last_used_at = datetime.now(timezone.utc)
        await db.flush()
```
Extract one `_check_session(user, payload)`. Reuse it in `auth.py /refresh` and in `mcp_server/auth.py` (Pitfall 4).

### `api/src/core/db.py` (config, modified)

**Analog:** itself, l.27-33. Add `busy_timeout` and `synchronous` to this listener. Add a `begin` listener on `engine.sync_engine` that emits `BEGIN IMMEDIATE`, plus driver `isolation_level=None`. RESEARCH Pattern 1 has the verified code.
```python
@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()
```

### `api/src/services/user_service.py` (service, CRUD)

**Analog for structure:** `api/src/services/ticket_service.py`. Its imports (l.2-12) are `from __future__ import annotations`, `AsyncSession`, `from ..models import ...`, and its writes call `await db.flush()` only (l.71, 84, 151), never `commit()`. **Logic to move in:** `api/src/api/v1/users.py`:
- create: l.28-45. Replace `User.username == data.username` with `get_user_by_username_ci`, generate the temp password, set `must_change_password=True`, and replace `db.commit()` with `flush()`.
- patch: l.61-84. Remove the password path (l.78-79, the SEC-01 hole: `u.password_hash = hash_password(patch.pop("password"))`).
- deactivate: l.87-100. Keep the self check. Add the last-lead guard (`ConflictError`) and the `token_version += 1` bump.
Raise `NotFoundError`/`ConflictError` instead of `HTTPException(404/409)`.

### `api/src/services/authz.py` (service, no analog)
There is no permission code in the repo. Use plain functions: `is_lead(user) -> bool` and `require_lead(actor) -> None`, which raises `ForbiddenError(code="lead_required")`. Call it at the top of every lead-only `user_service` function.

### `api/src/services/comment_service.py` / `search_service.py` (extracted)

**Analog:** the duplicated logic in `api/src/mcp_server.py` l.430-446 and `api/src/api/v1/comments.py` l.40-101:
```python
        c = Comment(ticket_id=t.id, author_id=me.id, body_md=body)
        db.add(c)
        await db.flush()
        await log_event(db, ticket=t, actor_id=me.id, kind="COMMENT_ADD",
                        payload={"comment_id": c.id, "excerpt": body[:120]})
        await db.commit()   # <- stays in the adapter (D-08)
```
Search: move `_fts_escape` and the query out of `api/v1/search.py`. This removes the MCP → router import (CONCERNS: cross-layer coupling).

### `api/src/api/v1/users.py` (controller, rewrite)

**Analog:** itself. Keep the router shape (l.1-25):
```python
router = APIRouter()

@router.get("", response_model=list[UserResponse])
async def list_users(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
```
New handlers: call the `user_service.*(db, actor=current_user, ...)` function, then `await db.commit()`, then `await db.refresh(u)`, then return the `response_model`. The create and reset responses include `temporary_password` once. Add endpoints `POST /{id}/reset-password`, `POST /{id}/reactivate` and `PATCH /{id}/role`. Use `response_model` on all of them for codegen.

### `api/src/api/v1/auth.py` (controller, modified)

**Analog:** itself. Pattern: `limiter = Limiter(key_func=get_remote_address)` (l.26) and `@router.post("/login", response_model=LoginResponse)` + `@limiter.limit(settings.LOGIN_RATE_LIMIT)` (l.49-50). Reuse `_set_refresh_cookie` (l.28-38) in `POST /change-password` to return fresh tokens (D-12). A wrong current password returns **400** `invalid_current_password`, never 401 (UI-SPEC §4).

### `api/src/api/v1/csp_report.py` (new)
Copy the slowapi decorator from `auth.py` l.26 and l.49-50. Read `await request.body()` with a size cap. Use `include_in_schema=False`. No `get_current_user` (public, like `health.py`). Register it in `api/v1/__init__.py` with the same `router.include_router(...)` line style.

### `api/src/api/v1/attachments.py` download (file-I/O)

**Analog:** itself, l.68-80. Today:
```python
    return FileResponse(path, media_type=a.mime_type, filename=a.filename)
```
Replace with `media_type=safe_mime(a)` and pass explicit `headers={"Content-Disposition": ..., "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'"}`. A passed header wins over FileResponse's `setdefault` (RESEARCH Pattern 6). `_to_response` must use `safe_mime` as well.

### `api/src/mcp_server/` package (adapter, split)

**Analog:** `api/src/mcp_server.py` sections:
- `auth.py`: `ApiTokenVerifier` (l.62-80), `_token_user_id` (l.83-92), `_actor` (l.95-100). Add the tv-independent checks: active, `must_change_password`, throttled `last_used_at`.
```python
async def _actor(db) -> User:
    uid = _token_user_id()
    user = await db.get(User, uid) if uid is not None else None
    if user is None or not user.is_active:
        raise ToolError("Not authenticated: use a valid personal API token (Settings → API tokens).")
    return user
```
- `serializers.py`: l.106-140 (`_url`, `_user`, `_ticket_brief`, `_ticket_full`, `_validation_message`).
- `tools/tickets.py`: l.203-465. `tools/users.py`: new `set_user_active`, `set_user_role`, following the `@mcp.tool()` + `async with SessionLocal() as db: me = await _actor(db) ... await db.commit()` shape (l.430-446).
- `__init__.py` re-exports `mcp`, `build_mcp_app` (l.467), `ToolError` and all tool functions. Tests patch `src.mcp_server.auth._token_user_id` (Pitfall 7).

### `api/src/cli.py` (CLI, modified)

**Analog:** itself, l.29-58:
```python
async def _reset_password(username: str, password: str) -> User:
    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if not user:
            raise typer.BadParameter(f"No user with username {username}")
        ...
        await db.commit()

@app.command("reset-password")
def reset_password(username: str = typer.Option(..., "--username", "-u"), ...) -> None:
    user = asyncio.run(_reset_password(username, password))
    typer.echo(f"Password reset for #{user.id}: {user.username}")
```
For `set-role`, copy this pair and call `user_service` with a system bypass. In `seed`, check `settings.ENVIRONMENT == "production"` first and refuse with `typer.Exit(1)`. Replace every `User.username ==` lookup with the CI helper. There are four of them: l.18, 31, 72 and others.

### `api/src/models/user.py` (model)

**Analog:** itself, l.21:
```python
    avatar_color: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)
```
Add `role` (String, default "member", CheckConstraint in `__table_args__`), `must_change_password` (Boolean) and `token_version` (Integer, default 0). Drop `unique=True, index=True` from `username` (l.15) in favour of the `lower(username)` index (RESEARCH Pattern 3).

### `api/alembic/versions/0006_*.py` (migration)

**Analog:** `0005_user_avatar_color.py`, full file:
```python
revision: str = "0005"
down_revision: Union[str, None] = "0004"
...
def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_color", sa.String(length=7), nullable=True))

def downgrade() -> None:
    op.drop_column("users", "avatar_color")
```
Use plain `op.add_column` on `users`, not `batch_alter_table` on tickets/comments (D-29). Copy the FTS trigger DDL from `0002_tickets_and_friends.py` (the same DDL appears in `tests/conftest.py` `_FTS_DDL`). For backfill style, see `0003_username_multi_assignee.py`. The full prototype is in RESEARCH Pattern 3.

### Tests

**Analog:** `api/src/tests/conftest.py` (env set before `src.*` imports, shared in-memory DB, `_FTS_DDL`, `_truncate` list), plus `test_auth.py` for REST and `test_mcp.py` for the `m._token_user_id` monkeypatch. Add the new users columns to fixtures. The D-09 parametrized 403/ToolError test uses both clients. `test_migrations.py` runs `alembic upgrade head` in a subprocess against a temp file DB.

### `ui/nginx.conf` (config)

**Analog:** itself, l.26-52. `add_header` does not inherit into `location` blocks, so add the CSP / Referrer-Policy line in **every** block (l.29-32, 38-43, 48-52). Change `Referrer-Policy "no-referrer"` only if D-25 is followed literally (current `no-referrer` is stricter, so keeping it is fine). Start with `Content-Security-Policy-Report-Only` (D-24).

### `ui/src/entities/User/*` (entity)

**Analog:** `api/userApi.ts`. It uses `rtkApi.injectEndpoints` with `providesTags: [{ type: 'User', id: 'LIST' }]` and invalidation on `{type:'User', id}`, `LIST` and `ME`. Delete the hand-written user/auth endpoints and re-export the generated hooks from `index.ts` (Pitfall 8). Keep the `index.ts` barrel shape (export types, reducer and actions, selectors, hooks). Add to `model/selectors.ts`:
```ts
export const selectUser = (s: RootState) => s.auth.user
```
and `selectIsLead = (s) => s.auth.user?.role === 'lead'`. This is the only role comparison in the UI.

### `ui/src/shared/ui/OneTimeSecret/` (component)

**Analog:** `ui/src/features/ApiTokens/IssueModal.tsx` (reveal and copy):
```tsx
const { message } = App.useApp()
const copy = async () => {
  if (!token) return
  await navigator.clipboard.writeText(token)
  message.success('Copied to clipboard')
}
```
Use the folder shape of `shared/ui/UserAvatar/` (`OneTimeSecret.tsx` + `index.ts`). Import nothing from entities. Use the AntD 6 prop `Alert title` (UI-SPEC).

### `ui/src/features/UserForm`, `features/UserAdminActions`, `features/ChangePassword`

**Analogs:** `IssueModal.tsx` for the two-step modal (`footer` switches on the revealed state, `closable={!token}`, `maskClosable={!token}`) and `features/AuthByCredentials` for the form. Each slice has an `index.ts` barrel and there are no feature→feature imports.

### `ui/src/app/providers/router/RequireLead.tsx` + AuthGuard

**Analog:** `AuthGuard.tsx`:
```tsx
interface Props { children: ReactNode }
export const AuthGuard = ({ children }: Props) => {
  const isAuthenticated = useSelector(selectIsAuthenticated)
  ...
  if (!isAuthenticated) {
    return <Navigate to={getRouteLogin()} state={{ from: location }} replace />
  }
  return <>{children}</>
}
```
`RequireLead` uses `useSelector(selectIsLead)` and renders the 403 `<Result>` in place, with no redirect. In AuthGuard, after authentication, if `user.must_change_password` is set and the path is not `/change-password`, redirect with `<Navigate>` to it. Add the route helper in `shared/const/router.ts` (`getRoute<Name>()` + `RoutePaths`).

### `ui/src/shared/api/rtkApi.ts`

**Analog:** itself, l.67-80:
```ts
const isAuthEndpoint = url.includes('/auth/')
...
if (result.error && result.error.status === 401 && !isAuthEndpoint) {
  ...
  apiCtx.dispatch({ type: 'auth/sessionExpired' })
```
Keep the `/auth/` exemption, which protects change-password. Add `payload.reason` derived from the refresh response `code`.

## Shared Patterns

### Adapters commit, services flush (D-08)
**Source:** `services/ticket_service.py` (flush only) and `api/v1/tickets.py` (l.158, 184, ... `await db.commit()`).
**Apply to:** user_service, comment_service, auth_service. Routers, MCP tools and CLI each own the `commit()`.

### Error mapping
**Source:** new `core/errors.py`. Register the REST handler in `main.py` beside `rate_limit_handler` (l.102). For MCP, use one wrapper that converts to `ToolError`. Response body is `{detail, code}`. The UI reads `code` through `shared/api/getErrorCode`.

### Case-insensitive username lookup
**Apply to:** `services/auth_service.authenticate_user`, `user_service`, `cli.py` (all `User.username ==`), `mcp_server` `_resolve_usernames` (l.152), and the ticket assignee filters. Find them with `grep -rn "User.username ==" api/src`.

### Module conventions
Every Python module has a docstring plus `from __future__ import annotations`, relative imports (`from ...core.db import get_db`), and `response_model=` on routes. TS uses no semicolons, single quotes, `@/` cross-slice imports through `index.ts`, `import type`, and named `export const` components with local `interface Props`.

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `api/src/services/authz.py` | service | No permission layer exists |
| `api/src/core/types.py` (UTCDateTime) | utility | No TypeDecorators in repo; follow SQLAlchemy docs |
| `.github/workflows/ci.yml` | CI config | No CI in repo; use RESEARCH §CI skeleton |
| `ui/eslint.config.js` | config | No ESLint config; use RESEARCH §ESLint flat config |
| `ui/openapi-config.mjs` + generated client | config | Use RESEARCH §Codegen config |
| `api/src/export_openapi.py` | utility | Only loosely like `cli.py` |
| `docs/adr/*.md` | docs | No ADRs exist yet |
| `api/uv.lock` | lockfile | No API lockfile today |

## Metadata

**Analog search scope:** `api/src/{core,services,api/v1,models,schemas,tests}`, `api/alembic`, `ui/src/{app,pages,features,entities/User,shared}`, `ui/nginx.conf`
**Files scanned:** ~30
**Pattern extraction date:** 2026-11-06
