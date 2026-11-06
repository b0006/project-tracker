# Backend, database, architecture and infra pattern library

**Audience:** the new Ulbi TV team (2 backend devs, Junior + Middle; ~6 frontend devs) and its team lead.
**Status:** opinionated draft (Nov 2026). Final once the tech spec lands next week, then re-check §1 and the ADR list.
**Source:** a read-only survey of the team lead's own projects. Stack table per project: [`../research_notes/backend_stack_inventory.md`](../research_notes/backend_stack_inventory.md).
All paths below are relative to `~/Library/Mobile Documents/com~apple~CloudDocs/Developer/`.

> **Rule of thumb for this team: copy the boring parts that worked.** royalCRM / apple-tree give the app skeleton. kopkocrm gives the hardened prod compose, backups and monitoring. royalCRM gives the Contabo deploy. Affini gives the CI/CD and migration-safety rules. Leave Affini's *scale of process* behind (see §12).

---

## 1. Recommended backend stack

| Concern | Choice | Version to pin (seen in his locks, Nov 2026) | Why |
|---|---|---|---|
| Language | Python | **3.13** (`python:3.13-slim`, digest-pinned) | Every recent project is on it (`teensformigrants/api/.python-version`). 3.14 has no ecosystem reason to adopt yet |
| Web framework | FastAPI + uvicorn | fastapi **0.162.x**, uvicorn[standard] **0.54.x** | The OpenAPI spec is the free FE/BE contract (§6). Async. Six projects already use it |
| Validation / settings | Pydantic v2 + pydantic-settings | pydantic **2.14.x**, pydantic-settings **2.16.x** | Request/response DTOs, plus env config that fails fast at boot |
| ORM | SQLAlchemy 2 async (typed `Mapped[]`) | sqlalchemy[asyncio] **2.1.x** + **greenlet 3.5.x named explicitly** | 2.1 dropped the implicit greenlet: skutickr's rebuild crashed every `/api` call on import (`Affini/skutickr/api/pyproject.toml` comment). tfm/kopkocrm pin it in their locks |
| DB driver | asyncpg (app), psycopg 3 (sync tools/jobs if needed) | asyncpg **0.32.x** | Fastest PG driver. Alembic also runs on it through async `env.py` |
| Database | PostgreSQL | **17** (`postgres:17.11-alpine`, used by tfm/kopkocrm) | JSONB, partial indexes, `SKIP LOCKED` queues, INET. One DB for data, queue and audit |
| Migrations | Alembic | **1.20.x** | §4.3 |
| Auth | PyJWT + argon2-cffi | PyJWT **2.15.x**, argon2-cffi **25.1.x** | Replaces python-jose + passlib, which royalCRM and apple-tree still use. Both are poorly maintained, and passlib's bcrypt shim breaks on bcrypt 4+ (`royalCRM/api/src/core/security.py` works around it) |
| Rate limiting | slowapi | **0.1.10** | Already in 5 projects |
| HTTP client | httpx | **0.28.x** | Also the test client |
| Cache / sessions (optional) | Redis | 7/8 | Only if we need instant session revocation (kopkocrm pattern, §5.1) or caching. Do not use it as a job queue (§7.1) |
| Tests | pytest + pytest-asyncio + testcontainers + factory-boy (+ hypothesis where valuable) | pytest **9.2**, pytest-asyncio **1.4**, testcontainers **4.15** | Real Postgres in tests (§8) |
| Lint / format | ruff | **0.17.x** | Already everywhere |
| Types | **mypy (pydantic plugin) or pyright** | pin at adoption | **New for us.** None of his projects type-check. With a junior on the team this is cheap insurance |
| Supply chain | pip-tools `--generate-hashes` (or `uv lock`) + pip-audit + Dependabot | pip-tools 7.5.3, pip-audit 2.10.1 | From Affini (`backend/requirements.in` → hash-locked `requirements.txt`, installed with `--require-hashes`) |
| Reverse proxy | Caddy 2 | `caddy:2.11.x-alpine` | Automatic TLS, a 30-line config, already proven on 5 projects |

**Topology:** **one modular-monolith FastAPI service + one worker process from the same image + Postgres** (+ optional Redis). This is the conclusion of three projects:
- royalCRM ADR 0001 (`royalCRM/_documentation/architecture/decisions/0001-single-fastapi-service.md`) and Affini invariant #4 both settled on it.
- kopkocrm *removed* artancrm's 7-microservice SKUWare spine (`kopko_polishing/kopkocrm/PORTING-MANIFEST.md`) and ended up with "one API, one worker, one database schema".

### If the team prefers JS/TS: NestJS alternative

Keep it short and keep the same shape:
- current **NestJS** major
- **Prisma** or **Drizzle** on the same Postgres 17
- `class-validator` or **zod** DTOs
- `@nestjs/swagger` for the OpenAPI contract
- **BullMQ** only if Redis is already present; otherwise a `SKIP LOCKED` table worker, which is the same pattern as §7.1
- Vitest or Jest + testcontainers

Modules map 1:1 onto §2: `controller` = router, `service`, `repository` (Prisma/Drizzle), `dto` = schemas. Everything in §§9–11 (compose, Caddy, deploy, backups) is language-agnostic and stays unchanged.

The trade-off: one language across 8 devs and shared zod types, versus losing the team lead's existing Python library (§4.4). Decide it in ADR-001 (§11).

---

## 2. Project / directory layout

Use **module-first** layering, the royalCRM / apple-tree family, with **an explicit repository file per module**. kopkocrm is the only project with a repository layer, but it is *layer-first* (`src/repositories/*`, `src/services/*`, `src/api/v1/*`), which spreads one feature over 4 folders. Module-first keeps a feature in one place. That suits 2 backend devs working in parallel.

**Real tree**, trimmed: `royalCRM/api/` (the best-kept example; apple-tree is a port of it):

```
api/
├── Dockerfile / Dockerfile.dev / pyproject.toml / requirements.txt / alembic.ini
├── alembic/
│   ├── env.py                         # async, imports every modules/*/models
│   └── versions/20261101_0070_packet_flu_step.py   # YYYYMMDD_NNNN_slug
├── src/
│   ├── main.py                        # app factory: middleware, handlers, include_router
│   ├── core/                          # cross-cutting kernel, imports NO feature module
│   │   ├── config.py                  # pydantic-settings + prod boot guard
│   │   ├── database.py                # engine, AsyncSessionLocal, get_session
│   │   ├── dependencies.py            # SessionDep, get_current_user, require_role*
│   │   ├── exceptions.py              # AppError hierarchy + handler
│   │   ├── security.py                # JWT, password hashing
│   │   ├── audit.py  email.py  storage.py  rate_limit.py  middleware.py
│   ├── modules/
│   │   ├── auth/      {models,router,schemas,service}.py
│   │   ├── users/     {models,router,schemas,service}.py
│   │   ├── audit/     {models,router,schemas,service}.py
│   │   ├── api_tokens/ notifications/ documents/ files/ …
│   │   └── health.py
│   └── scripts/seed_admin.py  seed_staging.py
└── tests/  conftest.py  factories.py  modules/…
```

**Team target**, the same thing plus a repository file and a worker entrypoint:

```
src/
  main.py            worker.py            cli.py          # api / worker / break-glass+seed (Typer)
  core/              config, db, deps, exceptions, security, pagination, storage, email, logging
  modules/<feature>/
      router.py      # HTTP only: parse, auth dependency, call service, map to schema. No SQL.
      service.py     # business rules + transaction boundary. Raises AppError subclasses.
      repository.py  # all SQLAlchemy queries for this feature. Returns ORM objects.
      models.py      # ORM tables
      schemas.py     # Pydantic In/Out/Patch DTOs (the public contract)
      tasks.py       # job handlers for the worker (optional)
  tests/<feature>/
```

**Rules, enforced by `import-linter` the way Affini does (`Affini/backend/.importlinter`):**
- `router → service → repository → models`. Never upward.
- `core` never imports `modules`.
- Module A calls module B only through `B.service` public functions. Never `B.repository`, never `_private` names.
- Affini's `modules/_shared/authz.py` is the place for genuinely shared guards.

**Keep files small.** royalCRM's `forms/service.py` is 9,392 lines and `forms/router.py` 4,082. Affini's `core/deps.py` is 1,289. Set a soft cap of ~600 lines and split by sub-feature (`forms/templates_service.py`, `forms/signing_service.py`).

---

## 3. Request lifecycle essentials (from royalCRM)

Session per request: auto-commit on success, rollback on error. `expire_on_commit=False`.

**Excerpt:** `royalCRM/api/src/core/database.py`
```python
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    pool_pre_ping=True,
    echo=settings.DEBUG,
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency. Auto-commits on success, rolls back on exception."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

The `SessionDep = Annotated[AsyncSession, Depends(get_session)]` alias lives in `royalCRM/api/src/core/dependencies.py`.

**Lesson:** a request that does slow CPU work (PDF rendering) while holding its pooled connection drained the 15-slot pool. That caused 126 `QueuePool limit` failures in prod on 2026-11-06. The fix was `release_connection()`, a commit before the slow work, in the same file. Better still: push slow work to the worker (§7).

**Prod boot guard.** `royalCRM/api/src/core/config.py::_reject_misconfigured_prod` makes `Settings()` raise at import when `ENVIRONMENT=prod` still carries:
- a dev JWT secret
- `DEBUG=True`
- localhost CORS origins
- the dev DB password
- a localhost base URL
- a missing email provider

The container exits(1) before it binds a port. **Copy this.**

---

## 4. Database patterns

### 4.1 Schema conventions (team standard)

| Topic | Standard | Source / note |
|---|---|---|
| Table names | `snake_case`, **plural** (`users`, `audit_events`, `refresh_tokens`) | Consistent across royalCRM, kopkocrm, skutickr |
| Constraint names | Set `MetaData(naming_convention=…)` on `Base` (`ix_%(table_name)s_%(column_0_name)s`, `uq_…`, `ck_…`, `fk_…`, `pk_…`) | **None of his projects does this.** It produces names by hand (`ck_users_role_valid`, `uq_users_email_active`). Add it on day one so Alembic diffs and drops stay deterministic |
| Primary keys | `UUID` for every entity exposed via the API (`default=uuid.uuid4`, `UUID(as_uuid=True)`). `BIGINT GENERATED … IDENTITY` for internal, append-only, high-volume tables (audit, notifications, jobs) | royalCRM `users.id` UUID + `audit_events.id` int. Do **not** mix within an entity family: kopkocrm has `users.user_id INTEGER` but `roles.id UUID` (`kopkocrm/services/api/src/database/models/rbac.py`) |
| Timestamps | Always `TIMESTAMPTZ` (`DateTime(timezone=True)`). `created_at`/`updated_at` on every mutable table via a mixin, with `server_default=func.now()` | Mixin: `Affini/skutickr/api/src/models/base.py` (`TimestampMixin` + a `before_flush` hook that makes `created_at == updated_at` on insert). apple-tree rule: local-wall-clock events store local time + IANA zone + derived instant |
| Soft delete | `deleted_at TIMESTAMPTZ NULL` **only** where users need restore or history. Pair it with **partial unique indexes** `WHERE deleted_at IS NULL` | `royalCRM/api/src/modules/users/models.py` (`uq_users_email_active`). Everything else: hard delete + audit row |
| Deactivation vs delete | `is_active` / `deactivated_at` + `deactivated_by` for accounts | `kopkocrm/services/api/src/identity/models.py` |
| Money | **Integer minor units** (`amount_cents BIGINT`), never float/Numeric in Python floats | apple-tree non-negotiable (`apple-tree/CLAUDE.md`). kopkocrm `default_tax_rate_bps` |
| Enums | `String(n)` + `CheckConstraint("role IN (…)")` rather than native PG `ENUM`, which is painful to alter | royalCRM `ck_users_role_valid` |
| JSON | `JSONB` (not `JSON`) for payloads, with a GIN index if queried | kopkocrm `ix_audit_events_diff_gin` |
| IP addresses | `INET` | royalCRM `refresh_tokens.ip`, `audit_events.ip` |
| Schema | Single `public` schema (or one named app schema). **No schema-per-tenant** unless the spec demands multi-tenancy | artancrm's `org_<slug>` schemas forced `SET LOCAL search_path` gymnastics (`kopkocrm/services/api/src/repositories/base.py`) |
| Append-only tables | Enforce at DB level: the app role gets `INSERT, SELECT` only | `kopkocrm/deploy/postgres/app-role.sql` |

### 4.2 Least-privilege DB role (from kopkocrm)

The app connects as `<app>_app` with DML only. Migrations, backups and break-glass use the owner role. A one-shot compose service re-applies the grants after every migrate: `kopkocrm/deploy/postgres/app-role.sql` + the `dbroles` service in `kopkocrm/deploy/compose.yml`. If SQL injection happens, it cannot run `COPY … TO PROGRAM` or `DROP`.

### 4.3 Migrations workflow (Alembic)

1. **File naming:** `YYYYMMDD_NNNN_<slug>.py` (royalCRM, `api/alembic/versions/20261101_0070_packet_flu_step.py`). Set `file_template` in `alembic.ini`. This sorts chronologically and stays readable. Avoid Alembic's default hash names (food4sure).
2. **Async `env.py`** that imports every `modules/*/models` and sets `compare_type=True, compare_server_default=True` (`apple-tree/api/alembic/env.py`).
3. **Autogenerate, then hand-review.** Autogenerate misses CHECK constraints, partial indexes and data migrations. Every migration needs a working `downgrade()`.
4. **The test schema is built by `alembic upgrade head`, never `Base.metadata.create_all`** (`apple-tree/api/alembic/env.py` docstring, `apple-tree/api/tests/conftest.py::migrated_db`). This also tests every migration on every run.
5. **CI gates** (Affini `deploy/CICD.md` §9):
   - exactly one head
   - `alembic check` (models == migrations)
   - `upgrade head` on an empty DB
   - plus apple-tree's `downgrade base` at teardown
6. **Expand/contract only.** Additive changes ship with the code. Drops, renames and `NOT NULL` on populated tables ship one release later.
7. **Migrate before the container swap**, in a throwaway container of the *new* image. A failed migration then leaves the old app running (`royalCRM/deploy/deploy.sh::migrate`, kopkocrm `migrate` one-shot).
8. **`pg_dump` before every prod migration, fail-closed** (Affini `deploy.sh::predump_prod`; kopkocrm `backup.sh predeploy`).
9. Set `lock_timeout` / `statement_timeout` in migrations so a bad one fails fast instead of locking prod.
10. **Only the migrate step runs migrations.** Never the API at startup with N workers. Affini's image does `alembic upgrade head && gunicorn …` in CMD (`Affini/infra/backend/Dockerfile`); kopkocrm's worker explicitly "Runs NO migrations".

### 4.4 Seeding

- **Typer CLI inside the image, never hand SQL** (`kopkocrm/services/api/src/cli.py`):
  - `seed-dev`
  - `seed-demo [--purge]`: idempotent, with marker emails `@demo.example`
  - `grant-admin`
  - `reset-password --password-stdin`
  - `gen-secret`
  - `migrate`
- Bootstrap admin: `royalCRM/api/src/scripts/seed_admin.py`. Synthetic staging data: `seed_staging.py`.
- Staging from prod: `royalCRM/deploy/sync-prod-to-staging.sh`, with PII scrubbing. Use it only with an explicit scrub step.
- One-off data fixes go **in an Alembic data migration or a named, reviewed script**. royalCRM accumulated 20 `seed_*_fixes_0828.py` scripts in `src/scripts/`, which is an anti-pattern.

### 4.5 Database library: reusable tables he already has

| Pattern | Best implementation (copy from) | Also see | Notes |
|---|---|---|---|
| **Users** | `royalCRM/api/src/modules/users/models.py` (UUID, email partial-unique on active, role CHECK, locale, `deleted_at`) | `kopkocrm/services/api/src/identity/models.py` (`must_change_password`, `mfa_*`, `last_login_at`, `deactivated_by`, `preferences JSONB`) | Merge: royal's keys + kopko's lifecycle columns |
| **Refresh tokens / sessions** | `royalCRM/api/src/modules/auth/models.py::RefreshToken` (sha256 `token_hash`, `expires_at`, `revoked_at`, UA, INET ip) | Redis sessions per `jti`: `kopkocrm/services/api/src/identity/sessions.py` | Store hashes only |
| **Passwordless / magic links** | `royalCRM/api/src/modules/auth/models.py::SignInLink` | `Affini/backend/app/modules/auth/magic_link_service.py` | Single-use, `first_used_at`, TTL |
| **Personal API tokens** | `royalCRM/api/src/modules/api_tokens/models.py` (hashed, `last_used_at`, `revoked_at`) | `Affini/skutickr/api/src/models/api_token.py` | For CLI/integrations/MCP |
| **Roles: simple** | Hardcoded `ROLE_RANK` + `require_role` / `require_role_min` deps (`royalCRM/api/src/core/dependencies.py`) | apple-tree: `require_role_min` raises at import for unknown roles | Use this until the spec needs runtime-editable roles |
| **Roles + permissions: DB-backed RBAC** | `kopkocrm/services/api/src/database/models/rbac.py` (`roles`, `role_permissions(permission_code, data_scope)`, `user_roles(assigned_by, assigned_at)`, `teams`) + `src/core/rbac_catalog.json` + `rbac_seed.py` | `kopkocrm/services/api/src/services/row_scope.py` | Permission codes live in code/JSON, roles in DB |
| **Audit log: request-scoped** | `royalCRM/api/src/modules/audit/models.py` (`event_type`, actor, target user/resource, `impersonated_by`, payload, ip, UA) + `core/audit.py::emit_audit` (BackgroundTasks, survives error responses) | — | Simple, good default |
| **Audit log: tamper-evident** | `kopkocrm/services/api/src/database/models/audit.py` (`old_data`/`new_data`/`diff` JSONB + GIN, `request_id`, `actor_type`, `source`, `prev_hash`/`event_hash` chain) | — | Use if compliance matters |
| **Activity feed (user-visible)** | `Affini/skutickr/api/src/models/event.py` (`activity_events.kind` + `payload_json`) | kopkocrm `api/v1/activity.py` | Separate from audit: audience differs |
| **Files / attachments** | Polymorphic `kopkocrm/services/api/src/database/models/photo.py` (`entity_type`+`entity_id`, `storage_backend`, unique `storage_key`, `mime_type`, `byte_size`, `sha256`, `uploaded_by`) | FK-style `Affini/skutickr/api/src/models/attachment.py` (ticket_id OR comment_id + CHECK) | Prefer polymorphic + an `entity_types` registry table |
| **Comments / notes** | `kopkocrm/services/api/src/notes/models.py` (`note_threads(kind, subject_type, subject_id)` + append-only `notes`) + `mentions.py` | `Affini/skutickr/api/src/models/comment.py` (`body_md`) | Thread-per-subject scales to any entity |
| **Watchers / subscriptions** | `Affini/skutickr/api/src/models/watcher.py` (composite PK user+ticket) | — | Drives notification fan-out |
| **In-app notifications** | `kopkocrm/services/api/src/notifications/models.py` (`kind`, recipient, actor, `read_at`, `subject_type/id`, `deep_link`, `channels[]`, `outbox_id`) + `fanout.py` | `Affini/skutickr/api/src/models/notification.py` | |
| **Notification outbox (email/SMS)** | `apple-tree/api/src/modules/notifications/{models,outbox,worker}.py` (dedupe by unique index + `ON CONFLICT DO NOTHING`, `notification_attempts`, retry, "insert-before-send") | kopkocrm `notification_outbox` | §7.2 |
| **Background jobs table** | `kopkocrm/services/api/src/database/models/comms.py::background_jobs` + `src/comms/queue.py` | — | §7.1 |
| **Inbound webhook inbox** | `apple-tree/api/src/modules/payments/models.py::stripe_events` + `webhooks.py` | `kopkocrm/.../comms.py::webhook_events` + `comms/webhooks/{verify,inbox,process}.py` | Verify → store → ack 200 → process async, idempotent by provider event id |
| **App settings (singleton row)** | `kopkocrm/services/api/src/database/models/crm_settings.py` (one row: business profile, tax, timezone) | `Affini/backend/app/modules/config/models.py::platform_settings` | Typed columns beat a key/value table |
| **User preferences** | `preferences JSONB` on `users` (kopkocrm) | Affini ADR 0003 "BE-first user preferences" | |
| **Email log / suppression** | `royalCRM/api/src/core/email.py::_persist_sent_email` | `kopkocrm/.../comms.py::email_suppressions` | |
| **Translations** | `royalCRM` ADR 0003 `course_translations` table (`_documentation/architecture/decisions/0003-course-translations-table.md`) | ADR 0004 translatable text model | en/es/ru content |

---

## 5. API conventions

### 5.1 Auth pattern

Recommended. The best of royalCRM, Affini and kopkocrm:

- **Access token:** short-lived JWT (15 min), PyJWT HS256. Claims: `sub`, `role`, `iat`, `exp`, `type`, `jti`. Sent as `Authorization: Bearer`. Keep it **in memory on the frontend**, never in `localStorage`. royalCRM uses localStorage (CLAUDE.md "Token stored in localStorage"); do not copy that.
- **Refresh token:** random 48-byte, **sha256-hashed in DB** (`royalCRM/api/src/core/security.py::create_refresh_token`). Set as an **httpOnly, Secure, SameSite cookie** scoped to `/api/v1/auth` (`Affini/backend/app/modules/auth/routes.py:415`, `teensformigrants/api/src/routers/auth.py:189`). **Rotate on every refresh**, and treat reuse detection as revoke-all.
- **Passwords:** argon2id (`argon2-cffi`). Login throttled with slowapi + backoff (`Affini/backend/app/modules/auth/login_backoff.py`). Use the **identical error for "unknown user", "wrong password" and "deactivated"** (royalCRM `AccountDeactivated` docstring, `api/src/core/exceptions.py`).
- **Instant revocation (optional):** a Redis session per `jti`, checked on each request (`kopkocrm/services/api/src/identity/sessions.py`). Add it only if the spec needs "log out everywhere" or admin kill-switches.
- **Authorization:** FastAPI dependencies `require_role(...)` / `require_permission("jobs.write")`. Ownership checks live in the **service** layer and key on the token's `sub`, never on a client-supplied id (Affini `test_profile_idor.py` pins this).
- **Extras on demand:** TOTP (pyotp, kopkocrm `identity/mfa.py`), magic links, impersonation with an `imp` claim (royalCRM).

### 5.2 Error handling and response envelope

Pick **one** envelope. His projects use three (inventory §3, item 3). Standardise on royalCRM's:

**Excerpt:** `royalCRM/api/src/core/exceptions.py`
```python
class AppError(Exception):
    """Base for all expected, user-facing errors. Carries a stable code + HTTP status."""
    def __init__(self, code: str, message: str, status: int = 400,
                 context: dict[str, Any] | None = None):
        self.code = code
        self.message = message
        self.status = status
        self.context = context or {}
        super().__init__(message)

class NotFound(AppError):
    def __init__(self, resource: str, **ctx: Any):
        super().__init__(code=f"{resource}_not_found",
                         message=f"{resource.capitalize()} not found", status=404, context=ctx)

async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status,
        content={"error": {"code": exc.code, "message": exc.message, "context": exc.context}})
```

**Team rules:**
- Errors are `{"error": {"code", "message", "context"}}`. `code` is a stable `snake_case` key that the FE maps to i18n.
- Also register handlers for `RequestValidationError` (422) and the catch-all `Exception` (500 with `request_id` and no stack trace) so they return the **same** envelope.
- Success responses are **not wrapped**: return the resource or the page object directly, so OpenAPI types stay clean.
- Services raise `AppError` subclasses. Routers never build `HTTPException` by hand.
- Every response carries `X-Request-ID` (kopkocrm `shared/log/middleware.py::CorrelationMiddleware`).

### 5.3 Pagination

- **Admin tables (AntD `Table`):** offset pagination `?page=1&per_page=25` (`le=100`) returning `{items, total, page, per_page}` (`royalCRM/api/src/modules/users/schemas.py::UserListOut`). Make it a generic `Page[T]` in `core/pagination.py`.
- **Feeds / logs / infinite scroll:** opaque cursor `?cursor=…&limit=50` returning `{items, next_cursor}`. Fetch `limit + 1` and encode `(sort_key, id)` as base64 JSON (`Affini/backend/app/modules/admin/service.py::_encode_cursor/_decode_cursor`, `admin/schemas.py::SanitizationFailuresPage`).
- Always order by a unique tiebreaker (`created_at DESC, id DESC`).

### 5.4 OpenAPI → frontend types (FE/BE contract)

**Gap:** none of his projects generate types. royalCRM hand-mirrors `UserOut` → `entities/User/model/types.ts`. With 6 frontend devs, make codegen mandatory:

1. Name every route and schema well:
   - `response_model` on every route
   - `operation_id` = function name (custom `generate_unique_id_function` → `users_list`)
   - `tags` per module
   - separate `XIn` / `XOut` / `XPatch` schemas
2. CI exports the spec: `python -c "import json; from src.main import app; print(json.dumps(app.openapi()))" > openapi.json`. Commit it, and **fail the PR if it changed but the FE client wasn't regenerated**.
3. FE generation:
   - The team uses RTK Query + FSD (Ulbi style, like all his UIs), so use **`@rtk-query/codegen-openapi`** to generate injected endpoints into `shared/api/generated/`, or **orval** (RTK Query or TanStack Query hooks).
   - Plain `openapi-typescript` (types only) is the minimum.
   - Pin versions at adoption.
4. Breaking-change check: diff `openapi.json` in PRs (e.g. `oasdiff`). Prefer additive changes. `/api/v1` prefix (as in all his projects) and `/api/v2` only for real breaks.
5. Swagger `/docs` is open in dev and behind auth or disabled in prod (`food4sure/api/src/swagger.py` Basic-auth gate; Affini `core/swagger.py`).

---

## 6. Background jobs, file storage, email

### 6.1 Background jobs

**Decision ladder** (pick the lowest that works):

1. **FastAPI `BackgroundTasks`:** fire-and-forget, loss-tolerant, under 1 s (royalCRM audit writes). It dies with the process.
2. **Postgres job table + `FOR UPDATE SKIP LOCKED` worker** in a separate container from the same image. **This is the default.** No broker, transactional enqueue, backed up with the DB.
3. **Procrastinate** (PG-backed library; Affini) if you want retries, cron and admin tooling without writing them.
4. Redis/RabbitMQ brokers (arq, Celery, BullMQ) only for high throughput. artancrm carried RabbitMQ it never needed.

**Never run the worker inside the FastAPI lifespan.**
- Affini ADR 0009 (`Affini/docs/architecture/decisions/0009-background-execution-moves-to-a-dedicated-worker-container.md`): a lifespan-started worker was a one-shot drain for 43 phases, and `gunicorn -w 4` multiplied it.
- The worker gets its own compose service and command, and runs no migrations.

**Excerpt:** the claim query, `kopko_polishing/kopkocrm/services/api/src/comms/queue.py`
```python
stmt = text(
    "UPDATE background_jobs "
    f"SET status = 'running', locked_at = {now_sql}, locked_by = :worker_id, "
    "    attempts = attempts + 1 "
    "WHERE id IN ("
    "    SELECT id FROM background_jobs "
    f"    WHERE status = 'queued' AND run_at <= {now_sql} "
    "    ORDER BY (kind <> :priority_kind), run_at, id "
    "    LIMIT :limit "
    "    FOR UPDATE SKIP LOCKED"
    ") "
    "RETURNING id, kind, payload, attempts, max_attempts, run_at"
).columns(payload=JSONB)
```

**Worker essentials** (`kopkocrm/services/api/src/worker.py` docstring):
- claim in a short transaction, commit, then work
- one transaction per job
- retries with jitter, then `dead`
- `reclaim_stale` for jobs whose worker crashed
- graceful SIGTERM: finish the current job, release the rest
- Healthchecks heartbeat only while polls succeed
- `dedupe_key` + `ON CONFLICT DO NOTHING` for idempotent enqueue

### 6.2 Transactional outbox (email/SMS/webhooks out)

Write the "message owed" row **in the same transaction** as the state change. The worker sends after commit. Record the attempt *before* calling the provider so a crash never double-sends (`apple-tree/api/src/modules/notifications/outbox.py`, `worker.py`). Idempotency comes from a unique index, never from a "SELECT then INSERT".

### 6.3 File storage

- A `Storage` Protocol with `put/get/delete/exists/presign_get`. `LocalFsStorage` on a named Docker volume for v1, an S3-compatible backend later (`Affini/backend/app/core/storage/protocol.py`, `royalCRM/api/src/core/storage.py`). The path-traversal guard lives in the one `_resolve` method.
- DB row per file (§4.5): `storage_key` (server-generated, never the user filename), `mime_type` sniffed server-side, `byte_size`, `sha256`, owner, entity link.
- Validate and re-encode images with Pillow (+ pillow-heif for iPhone). Enforce body-size caps per route (kopkocrm: 16 MB photos, 2 MB default; `teensformigrants/api/src/body_limit.py`).
- Serve private files through an authorised endpoint or short-lived signed URLs, never a public static mount.
- **Back up the volume with the DB** (§10.4).

### 6.4 Email

Use one `EmailService` ABC with transports selected by `EMAIL_PROVIDER` (`royalCRM/api/src/core/email.py`):

| Transport | Used for |
|---|---|
| `SmtpEmailService` | dev (**Mailpit** container, UI on :8025) |
| `ResendEmailService` | prod (Resend, or any transactional provider; tfm uses Brevo) |
| `NullEmailService` | tests that don't need delivery |
| `FakeEmailService` | asserting sends in tests |

Rules:
- Log only `to` + `subject`, never bodies or headers.
- Prod refuses to boot without a configured provider.
- Bulk and notification mail goes through the outbox and worker (§6.2).
- `List-Unsubscribe` one-click is supported via an unforgeable token (royalCRM `security.py` unsubscribe token).
- **Check provider availability for RU-based recipients/senders** before choosing (`../research_notes/Dev tools availability in Russia/`).

---

## 7. Testing strategy, lint, type checks, pre-commit

### 7.1 Testing

- **Real Postgres, schema built by migrations.** `testcontainers` PG when there's no `TEST_DATABASE_URL`, otherwise a `<app>_test` DB in the dev compose. A **savepoint-rollback session per test** keeps tests isolated even when code commits.
- Affini's SQLite in-process tests needed a second Postgres CI leg for row-locking semantics (`Affini/.github/workflows/postgres-tests.yml`). **Avoid SQLite for tests of a Postgres app.**

**Excerpt:** `apple-tree/api/tests/conftest.py`
```python
@pytest.fixture(scope="session")
def db_url(request: pytest.FixtureRequest) -> str:
    external = os.getenv("TEST_DATABASE_URL")
    if external:
        url = external.replace("postgresql://", "postgresql+asyncpg://")
        ensure_database(url)
        return url
    pg = request.getfixturevalue("postgres_container")   # PostgresContainer("postgres:16-alpine")
    return pg.get_connection_url().replace("psycopg2", "asyncpg")

@pytest.fixture(scope="session")
def migrated_db(db_url: str) -> Iterator[str]:
    """Schema built by migrations, torn down by migrations."""
    upgrade_to_head(db_url)
    yield db_url
    downgrade_to_base(db_url)

@pytest.fixture
async def db_engine(migrated_db: str) -> AsyncIterator:
    engine = create_async_engine(migrated_db, echo=False)   # function-scoped: avoids
    yield engine                                             # "attached to a different loop"
    await engine.dispose()
```

**Test pyramid:**

| Layer | What it covers |
|---|---|
| Service tests | Business rules against real PG. The bulk of the suite |
| API tests | Thin. `httpx.AsyncClient(transport=ASGITransport(app))`: auth, status codes, the envelope, permission matrix per role |
| Property tests | **hypothesis** for parsers, money and date math (Affini uses it for the redactor) |
| Contract test | The `openapi.json` diff (§5.4) |
| E2E | Playwright on the FE side (apple-tree, Affini `e2e/`) |

**Must-have regression tests** (all from his projects):
- IDOR: user A cannot read user B (`Affini/backend/tests/test_profile_idor.py`)
- audit row written even on error (`apple-tree/api/tests/test_audit_rollback.py`)
- Alembic metadata == models (`apple-tree/api/tests/test_alembic_metadata.py`)
- DST duration math (`apple-tree/CLAUDE.md` lesson)

Factories: factory-boy + async-factory-boy (`apple-tree/api/tests/factories.py`). Time: freezegun. Coverage via pytest-cov with a floor (~80% on `services/`). Do not chase 100%.

Never pipe pytest to `tail`/`head` in CI: the pipe's exit code hides failures (`royalCRM/CLAUDE.md`).

### 7.2 Lint and types

- **ruff** config from apple-tree/royalCRM (`pyproject.toml`): `line-length = 100`, `target-version = "py313"`, `select = ["E","F","W","I","N","UP","B","SIM","RUF"]`, `ignore = ["E501","B008"]`. Plus `ruff format`.
- **mypy** (with `pydantic.mypy` plugin) or **pyright** in CI. Start with `check_untyped_defs`, go strict per module.
- **import-linter** contracts (§2) in CI.
- **pip-audit** + Dependabot, grouped monthly and security immediately (`royalCRM/.github/dependabot.yml`).
- **gitleaks** in pre-commit and CI (kopkocrm runs it in `deploy/scripts/deploy.sh` Gate 2).

### 7.3 Pre-commit

No `.pre-commit-config.yaml` exists in any of his projects; Affini has only a UI husky hook. Add one at the repo root:
- **Python hooks:** `ruff --fix`, `ruff format`, `gitleaks`, `check-added-large-files`, `end-of-file-fixer`
- **UI hooks:** the existing husky + lint-staged for ESLint/FSD boundaries

CI re-runs everything, because hooks are skippable.

---

## 8. Infra: Docker Compose (dev / prod)

### 8.1 Dev

One `docker-compose.dev.yml` with:
- `postgres` (healthcheck)
- `api` (`--reload`, source bind-mount)
- `worker`
- `ui`
- `mailpit`
- optional `redis`

Host ports bind to **`127.0.0.1:` only**, with project-unique host ports so several projects can run side by side (`apple-tree/CLAUDE.md` "Dev-stack host ports"; `apple-tree/docker-compose.dev.yml`). Commit `.env.example`; `.env` is gitignored.

### 8.2 Prod

**One image, several roles.** `api`, `worker` and `migrate` share the image and differ by `command:`. Harden every service.

**Excerpt:** `kopko_polishing/kopkocrm/deploy/compose.yml`
```yaml
x-logging: &logging
  driver: json-file
  options: { max-size: "10m", max-file: "5" }
x-hardening: &hardening
  security_opt: ["no-new-privileges:true"]
  cap_drop: [ALL]
services:
  api:
    <<: *hardening
    read_only: true
    tmpfs: [/tmp]
    image: "kopkocrm-prod-api:${RELEASE:-local}"
    env_file: [{ path: "/etc/kopkocrm/kopkocrm.env", required: true }]
    depends_on:
      migrate: { condition: service_completed_successfully }
      dbroles: { condition: service_completed_successfully }
    restart: unless-stopped
    logging: *logging
  worker:
    <<: *hardening
    image: "kopkocrm-prod-api:${RELEASE:-local}"
    command: ["python", "-m", "src.worker"]
    stop_grace_period: 60s
  migrate:
    image: "kopkocrm-prod-api:${RELEASE:-local}"
    command: ["python", "-m", "src.cli", "migrate"]
    restart: "no"
```

Also from royalCRM (`royalCRM/deploy/docker-compose.{infra,app,edge}.yml`):
- Split into `infra` (Postgres), `app` (api/ui) and `edge` (Caddy) files so you can redeploy the app without touching the DB.
- Name the project and volumes per env: `name: royal-${DEPLOY_ENV}`, `royal-${DEPLOY_ENV}-postgres-data`. That is how staging and prod share one box.
- Postgres is never published publicly: `127.0.0.1:${PORT}:5432` only.
- Healthchecks on every service. The API's `/api/v1/health` reports the git sha. Bake `GIT_SHA`, `IMAGE_VERSION` and `GIT_DATE` as build args (`Affini/infra/backend/Dockerfile`, `kopkocrm/deploy/api/Dockerfile`).

### 8.3 Dockerfile

Multi-stage:
1. A builder with a venv and `pip install --require-hashes`.
2. A slim runtime on a digest-pinned base, running as **non-root** (`useradd -u 10001 app; USER app`), with `PYTHONUNBUFFERED=1`.
3. `CMD` is gunicorn + uvicorn workers or plain uvicorn. No migrations in `CMD`.

**Good:** `Affini/infra/backend/Dockerfile`. **Fix:** royalCRM's runs as root with `pip install --user` (`royalCRM/api/Dockerfile`).

---

## 9. Reverse proxy and TLS (Caddy)

**For this team's Contabo box:** Caddy with **Let's Encrypt ACME** (kopkocrm dedicated mode) is the default, publishing 80/443. **Do not put Cloudflare in front if end users are in Russia.** Russian ISPs throttle Cloudflare-fronted sites (~16 KB stall); see `../research_notes/Dev tools availability in Russia/hosting_network_payments.md` (a). Let's Encrypt still issues to private, non-state Russian sites (same note, d).

Use royalCRM's Cloudflare-origin-cert mode (`royalCRM/deploy/caddy/Caddyfile`: `auto_https off`, CF IP ranges as `trusted_proxies`, port 443 firewalled to CF) only for a non-RU audience.

**Excerpt:** `kopko_polishing/kopkocrm/deploy/Caddyfile` (common snippet)
```caddy
{
	email {$ACME_EMAIL}
	servers {
		protocols h1 h2 h3
		trusted_proxies static {$EDGE_TRUSTED_PROXIES:255.255.255.255/32}
		client_ip_headers X-Forwarded-For
	}
}
(common) {
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options nosniff
		?Referrer-Policy strict-origin-when-cross-origin
		X-Frame-Options DENY
		-Server
	}
	log {
		output stdout
		format filter {
			request>uri regexp `\?.*$` "?REDACTED"
			request>headers>Authorization delete
			request>headers>Cookie delete
			resp_headers>Set-Cookie delete
			wrap json
		}
	}
}
```

**Real client IP.** `header_up X-Forwarded-For {client_ip}` *replaces* rather than appends, so a browser cannot spoof it. Uvicorn's `--forwarded-allow-ips` trusts only the proxy's subnet. The chain is explained step by step in the `(proxy_ui)` comment of `royalCRM/deploy/caddy/Caddyfile`.

**Several apps on one box.** Use the **shared edge**: one Caddy container on a Docker network `edge`, and each project drops one site file and joins with a unique alias (`teensformigrants/deploy/edge/compose.yaml`, `os-crm/deploy/edge/axis.caddy`, `kopkocrm/deploy/runbooks/SHARED-EDGE.md`). The app's own nginx/UI container serves the SPA and proxies `/api` → api.

---

## 10. Secrets, deploy to a single VPS, backups, monitoring

### 10.1 Env and secrets

- **Committed:** `deploy/env/*.env.example` with names and placeholders only (`royalCRM/deploy/env/`).
- **On the box:** `/srv/<app>/env/<env>/{compose.env,api.env}` or `/etc/<app>/<app>.env`, mode **0600**, owned by root or deploy, **outside** the rsync'd `deploy/` dir so `rsync --delete` can't remove them (`royalCRM/deploy/README.md` "Host layout").
- **CI secrets:** only `DEPLOY_HOST`, `DEPLOY_SSH_KEY` and the registry token (GitHub Environments with branch protection). The box pulls images with a read-only PAT.
- **Boot guard** refuses dev secrets in prod (§3). The deploy preflight checks env-file perms, JWT key length ≥ 43 chars, and a burned-key fingerprint list (`kopkocrm/deploy/scripts/deploy.sh` header, `deploy/burned-jwt-fingerprints.txt`).
- Rotation runbook: `kopkocrm/deploy/runbooks/ROTATION.md`.
- Vault (Affini `core/vault.py`) is overkill for this team.

### 10.2 Provisioning a fresh Contabo VPS

`royalCRM/deploy/provision.sh`, run once as root, is idempotent:
- a deploy user, keys-only SSH (it removes cloud-init `sshd_config.d` overrides that silently re-enable passwords)
- ufw
- unattended-upgrades
- a swap file with `vm.swappiness=10`
- Docker from the official repo
- the `/srv/<app>/{app,env,certs,backups}` layout

Also: `kopkocrm/deploy/scripts/bootstrap-vps.sh`.

> Gotcha (`royalCRM/deploy/provision.sh` header): **Docker-published ports bypass ufw.** Publish only Caddy's 80/443, and bind everything else to `127.0.0.1`.
> Caution: royalCRM grants the deploy user `NOPASSWD:ALL` (noted in `deploy-prod.yml`). Prefer a sudoers entry limited to `docker` and the deploy script.

### 10.3 Deploy pipeline: build once, promote the image

The model, from Affini `deploy/CICD.md` §1 and implemented in royalCRM:
1. PR → CI gates: ruff, mypy, import-linter, pytest on real PG, Alembic single-head/check, openapi diff, pip-audit, gitleaks, image build without push.
2. Merge to `main` → build `api` + `ui` images tagged **`sha-<commit>`** → push to GHCR → **auto-deploy staging** → health check.
3. Prod = **`workflow_dispatch` with an existing tag only**. It verifies the image exists in the registry and **never builds**, so prod runs byte-identical images to staging (`royalCRM/.github/workflows/deploy-prod.yml`). Validate the tag input via `env:` + regex. Never interpolate `${{ inputs.tag }}` into `run:`: that is the CR-01 shell injection noted in the same file.

**Excerpt:** staging job, `royalCRM/.github/workflows/build.yml`
```yaml
  deploy-staging:
    runs-on: ubuntu-latest
    needs: [build-api, build-ui]
    if: github.event_name != 'pull_request' && vars.DEPLOY_ENABLED == 'true'
    steps:
      - uses: actions/checkout@v7
      - name: Deploy over SSH (sync deploy/, pull sha-tagged images, roll stack)
        env:
          DEPLOY_HOST: ${{ secrets.DEPLOY_HOST }}
          DEPLOY_SSH_KEY: ${{ secrets.DEPLOY_SSH_KEY }}
        run: |
          mkdir -p ~/.ssh
          printf '%s\n' "$DEPLOY_SSH_KEY" > ~/.ssh/deploy_key
          chmod 600 ~/.ssh/deploy_key
          SSH="ssh -o StrictHostKeyChecking=accept-new -i $HOME/.ssh/deploy_key"
          rsync -az --delete -e "$SSH" deploy/ "deploy@${DEPLOY_HOST}:/www/royal/app/deploy/"
          $SSH "deploy@${DEPLOY_HOST}" \
            "/www/royal/app/deploy/deploy.sh staging update sha-${{ github.sha }}"
      - name: Staging health check
        run: |
          for i in $(seq 1 10); do
            curl -fsS --max-time 10 https://staging.royalhome.care/api/v1/health && exit 0
            sleep 6
          done; exit 1
```

**Excerpt:** the box side, `royalCRM/deploy/deploy.sh`
```bash
cmd_update() {
  [ -n "$ARG3" ] && set_tag "$ARG3"
  ensure_networks
  dc_infra up -d
  dc_app pull
  # migrate BEFORE the app swap, against the image `pull` just fetched,
  # via a throwaway `compose run` container, not the still-running old one.
  migrate            # = dc_app run --rm --no-deps api python -m alembic upgrade head
  dc_app up -d
  edge_up
  wait_api_healthy
  wait_ui_healthy
  echo "OK: ${ENV} deploy complete (TAG=$(cenv_get TAG))"
}
```

Add Affini's `predump_prod` (pg_dump before migrate, fail-closed) to the prod path.

**Rollback:** `deploy.sh prod update sha-<previous>`. This only works while migrations stay expand/contract (§4.3).

**Registry from Russia.** If GHCR or Docker Hub pulls are flaky for the box or the devs, `docker save | ssh docker load` is the fallback (`Affini/skutickr/deploy/from-artifact.sh`, `SKIP_PULL=1` in `remote-deploy.sh`).

### 10.4 Backups

**Minimum, day one.** Nightly cron: `pg_dump -Fc`, verified, plus the storage volume, the env files and checksums, with 7-day rotation.

**Excerpt:** `royalCRM/deploy/backup-nightly.sh`
```bash
set -euo pipefail
DEST="$ROOT/$(date -u +%F)"; mkdir -p "$DEST"
# 1. DB dump (transaction-consistent; app stays up)
docker exec "$PG" pg_dump -Fc -U royal royal > "$DEST/royal-db.dump"
# verify the dump is restorable-shaped before trusting it
docker cp "$DEST/royal-db.dump" "$PG:/tmp/nightly-verify.dump" >/dev/null
TOC=$(docker exec "$PG" pg_restore --list /tmp/nightly-verify.dump | wc -l)
docker exec "$PG" rm -f /tmp/nightly-verify.dump
[ "$TOC" -gt 100 ] || { echo "FAIL: dump TOC=$TOC looks wrong"; exit 1; }
# 2. Storage volume
docker run --rm -v "royal-${ENV}-storage:/data:ro" -v "$DEST:/backup" alpine \
  sh -c "tar czf /backup/royal-storage.tar.gz -C /data . && chown $(id -u):$(id -g) /backup/royal-storage.tar.gz"
# 3. Env (owner-readable secrets)
tar czf "$DEST/env.tar.gz" -C /www/royal/env "$ENV"
chmod 700 "$ROOT" "$DEST"; chmod 600 "$DEST"/*
( cd "$DEST" && sha256sum royal-db.dump royal-storage.tar.gz env.tar.gz > SHA256SUMS )
# 4. Rotate: keep newest KEEP_DAYS day-dirs
ls -1d "$ROOT"/????-??-?? | sort | head -n "-$KEEP_DAYS" | xargs -r rm -rf
```

**Target, before real users.** Use kopkocrm's model (`kopkocrm/deploy/backup/backup.sh`, `deploy/systemd/*.timer`):
- **restic** to **off-host** object storage (B2 or any S3), encrypted
- nightly + `predeploy` + weekly `forget --prune` + `check --read-data-subset`
- **systemd timers** with `Persistent=true` instead of cron
- record row counts and the Alembic head in each snapshot
- a scripted **restore drill** (`deploy/scripts/restore-drill.sh`, `runbooks/RESTORE.md`)

A backup that has never been restored doesn't count.

### 10.5 Monitoring and observability

| Item | What | Source |
|---|---|---|
| Logs | JSON on stdout (structlog), `request_id` on every line, secrets redacted, container log rotation (`max-size 10m`) | `kopkocrm/services/api/shared/log/{core,middleware,redact}.py`, Affini `core/safe_log.py` |
| Heartbeats | **Healthchecks.io** for the backup job, worker loop, disk ≥80% and TLS expiry <14 days. A check alerts when pings stop | `kopkocrm/deploy/runbooks/MONITORING.md`, `deploy/scripts/check-{disk,tls}.sh` |
| Uptime | External HTTP monitor on `/api/v1/health` (returns the git sha + DB `SELECT 1`) | royalCRM `modules/health.py` |
| Errors | **Add Sentry** (or self-hosted GlitchTip if SaaS is blocked for the team). **None of his projects has error tracking** | gap |
| Metrics | Skip Prometheus/Grafana for one VPS. artancrm inherited it unused (`artancrm/deployment/prometheus/`) | — |
| Auto-updates | **No Watchtower** (artancrm). Images change only through the deploy pipeline | — |

---

## 11. Architecture Decision Records

ADRs live in `docs/architecture/decisions/NNNN-short-slug.md`. Keep the **title under 10 words** and the **body to one page**. Affini's ADR titles run to a full sentence (`0034-a-frame-that-gains-a-declared-key-strands-every-live-row-…`), and ADR 0009 is 303 lines. Don't do that.

Template (royalCRM `_documentation/architecture/decisions/0001-single-fastapi-service.md` format):

```markdown
---
id: 0001
title: One FastAPI modular monolith
status: proposed | accepted | superseded by 00NN
date: 2026-11-DD
deciders: <names>
---

## Context
What forces are at play (spec requirement, team skills, constraints). 3–8 bullets.

## Options considered
1. Option A — pros / cons
2. Option B — pros / cons

## Decision
We will … (one paragraph, active voice).

## Consequences
**Easier:** …
**Harder:** …
**Revisit when:** a measurable trigger (e.g. ">3 teams", "p95 > 300 ms", "spec adds multi-tenancy").

## Follow-ups
- [ ] concrete task, owner
```

**Recommended first ADRs for the new team:**
1. **Backend language and framework:** FastAPI vs NestJS (§1). Weigh the team's skills against the existing library.
2. **Topology:** modular monolith + one worker; no microservices (royalCRM 0001, kopkocrm flatten).
3. **Module layout and boundaries:** router/service/repository/schemas, import-linter contracts.
4. **Primary keys and DB conventions:** UUID vs bigint, naming convention, timestamps, soft delete, money.
5. **Tenancy:** single-tenant vs `tenant_id` column vs schema-per-tenant (royalCRM 0002; artancrm/kopkocrm history).
6. **Auth model:** JWT + rotating refresh cookie vs server sessions; RBAC shape.
7. **API contract:** error envelope, pagination, versioning, OpenAPI codegen tool for the FE.
8. **Background jobs:** PG `SKIP LOCKED` table vs Procrastinate vs a broker.
9. **File storage:** local volume now, S3-compatible later; access model.
10. **Hosting and network for RU users:** Contabo direct + Let's Encrypt vs a RU-hosted edge; **no Cloudflare for RU audiences** (research note).
11. **CI/CD and environments:** build once and promote, staging on the same box, who can dispatch prod.
12. **Backups and RPO/RTO:** restic off-host, retention, restore-drill cadence.
13. **Migrations policy:** expand/contract, pre-migrate dump, review checklist.

---

## 12. Anti-patterns observed (avoid)

1. **Over-documentation and process bloat.** Affini has a 1,112-line CLAUDE.md, 15 workflows with 40-path triggers, 4-sentence package comments in `requirements.in`, and stub docs never filled (`Affini/docs/architecture/backend/migrations.md`, `job-queue.md`). For a team: short READMEs, short ADRs, a living CONTRIBUTING.
2. **God files.**
   - `royalCRM/api/src/modules/forms/service.py` (9,392 lines) and `forms/router.py` (4,082)
   - `Affini/backend/app/core/deps.py` (1,289), `core/inert_paths.py` (2,294)
3. **Three error envelopes and mixed id types across, and within, projects** (inventory §3).
4. **Frontend types hand-mirrored from Pydantic.** No codegen means silent drift.
5. **Tokens in `localStorage`** (royalCRM). Use the httpOnly refresh cookie + in-memory access token.
6. **Unmaintained auth libs** (python-jose, passlib) in royalCRM and apple-tree. Use PyJWT + argon2.
7. **Tests on SQLite for a Postgres app** (Affini needed a second PG leg) and **`create_all` test schemas** (apple-tree explicitly bans it).
8. **No tests in the deploy CI** (royalCRM `build.yml` only builds), and **no CI at all** in apple-tree, kopkocrm and food4sure.
9. **Background workers inside the web process lifespan** (Affini ADR 0009), and migrations in the container `CMD` with N workers.
10. **Container running as root** (royalCRM `api/Dockerfile`), and a deploy user with `NOPASSWD:ALL`.
11. **Hardcoded credentials in source.** `wms/ebay-inventory-manager/config.js` contains eBay production app/cert/dev IDs. Rotate them and move them to env. Also seen: default `swagger_password = "admin"` (`food4sure/api/src/config.py`). (A `client_secret_*.json` sits in the yt-sync root, but it is correctly gitignored.)
12. **Inherited infrastructure nobody uses.** RabbitMQ, Prometheus/Grafana and Watchtower in artancrm, copied from SKUWare. Kopkocrm spent its Phase 1 deleting them.
13. **Repo in iCloud Drive.** It produces `file 2.py` conflict copies that end up committed (`kopkocrm/services/api/src/services/*\ 2.py`, `src/core/config 2.py`, `Affini/.gitignore 2`, `royalCRM` CLAUDE.md notes 87 committed duplicates). **The team repo lives in git hosting + local clones outside iCloud.**
14. **Pinning by floor only** (`fastapi>=0.109.0` in artancrm/kopkocrm `requirements.txt`) without a lock. Use hash-locked lockfiles + Dependabot.
15. **One-off fix scripts accumulating** in `src/scripts/` (royalCRM: 20 `seed_*_fixes_*.py`). Use data migrations or a reviewed, deleted-after-run script.
16. **Health check with no schema awareness.** royalCRM's `/health` is a bare `SELECT 1`, so new code served traffic against the old schema until migrate-before-swap was introduced (`royalCRM/deploy/deploy.sh::migrate` comment). Migrate first, and optionally expose the Alembic head in `/health`.
