---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# Testing Patterns

**Analysis Date:** 2026-11-06

## Test Framework

**Backend (`api/`):**
- Runner: pytest (`pytest>=8.3.0`), with `pytest-asyncio>=0.24.0`
- Config: `api/pyproject.toml` under `[tool.pytest.ini_options]` — `asyncio_mode = "auto"`, `testpaths = ["src/tests"]`
- HTTP client: `httpx.AsyncClient` with `ASGITransport` (`httpx>=0.28.0`)
- Assertion library: plain `assert` statements (pytest rewriting); `pytest.raises` for exceptions
- Coverage tooling: none configured (no `pytest-cov` in dev deps)

**Frontend (`ui/`):**
- Runner: Vitest (`vitest ^4.0.18`), config in `ui/vitest.config.ts`
- Environment: jsdom (`jsdom ^28.1.0`), `globals: true`, `css: false`
- Component testing: `@testing-library/react ^16.3.2`, with `@testing-library/jest-dom` matchers loaded in setup
- Setup file: `ui/src/test/setup.ts` (imports `@testing-library/jest-dom/vitest` and polyfills `window.matchMedia`, which AntD needs and jsdom lacks)
- Node flag: `execArgv: ['--no-experimental-webstorage']` in `ui/vitest.config.ts` — required so Node 25+'s built-in `localStorage` does not shadow jsdom's. Do not remove.

**Run Commands:**

```bash

# Backend (from api/ or inside the skutickr-api container)

pytest                                  # Run all tests (src/tests)
pytest src/tests/test_auth.py           # Single file
pytest src/tests/test_auth.py::test_login_success   # Single test
pytest -k avatar                        # Filter by name

# Frontend (from ui/ or inside the skutickr-ui container)

npm test                                # vitest run (single pass)
npm run test:watch                      # vitest (watch mode)
npx vitest run src/shared/lib/hooks/useTheme.test.ts   # Single file

# Type check (not a test, but gates the UI build)

npm run build                           # tsc -b && vite build
```

**Current counts (verified 2026-11-06):**
- Backend: 42 test functions across `api/src/tests/test_auth.py`, `test_phase2.py`, `test_enums_views.py`, `test_mcp.py`
- Frontend: 3 test files — `ui/src/shared/lib/hooks/useTheme.test.ts`, `ui/src/features/ThemeSwitcher/ui/ThemeSwitcher.test.tsx`, `ui/src/app/providers/ThemeProvider/config/themeConfig.test.ts`
- **Note:** `CLAUDE.md` still says "25 tests" and "vitest scaffolded, no tests yet". Both are stale; trust the counts above.

## Test File Organization

**Location:**
- Backend: all tests live in one package, `api/src/tests/`, separate from the code they exercise. `api/src/tests/__init__.py` makes it a package so `from .conftest import _mk_user` works.
- Frontend: co-located with the unit under test, next to the `.ts`/`.tsx` file. Shared setup is in `ui/src/test/`.

**Naming:**
- Backend: `test_<area>.py` (`test_auth.py`, `test_mcp.py`); test functions `test_<behaviour>` in snake_case, phrased as the behaviour — e.g. `test_login_wrong_password`, `test_avatar_color_rejects_invalid_hex`.
- Frontend: `<unitName>.test.ts` / `<Component>.test.tsx`.

**Structure:**

```
api/src/tests/
├── __init__.py
├── conftest.py            # shared fixtures, DB setup, truncation, login helpers
├── test_auth.py           # login, refresh, me, avatar color, 401s
├── test_phase2.py         # tickets CRUD/filters/bulk, comments, attachments, notifications, search, tokens
├── test_enums_views.py    # enum values and view buckets (active/backlog/archive)
└── test_mcp.py            # MCP tools called directly + HTTP auth gate on /mcp

ui/src/
├── test/setup.ts                                    # global jest-dom + matchMedia polyfill
├── shared/lib/hooks/useTheme.test.ts
├── features/ThemeSwitcher/ui/ThemeSwitcher.test.tsx
└── app/providers/ThemeProvider/config/themeConfig.test.ts
```

## Test Structure

**Backend suite organization:**
- Tests are flat module-level `async def test_...` functions. Classes are not used.
- `test_phase2.py` groups by banner comments (`# ---- Tickets — CRUD, filters, bulk ----`), not by classes.
- Module docstrings describe what the file covers and reference the release where behaviour changed (`test_enums_views.py`).

**Typical backend test shape** (from `api/src/tests/test_auth.py`):

```python
async def test_login_wrong_password(client: AsyncClient, alice):
    r = await client.post("/api/v1/auth/login", json={"username": alice.username, "password": "nope"})
    assert r.status_code == 401
```

**Typical backend test with auth and side effects** (from `api/src/tests/test_phase2.py`):

```python
async def test_create_ticket_invalid_area(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "nope", "area": "NOT_A_REAL_AREA"},
        headers=alice_auth,
    )
    assert r.status_code == 422
```

**Patterns:**
- Setup: request fixtures (`alice`, `alice_auth`, `client`) build state. Create additional state inline with `client.post(...)` rather than hand-building ORM rows, unless the test is about the model itself.
- Assertions: check the status code first, then the body. Use `assert r.status_code == 201, r.text` so a failure prints the server's error body.
- Teardown: none per test. The autouse `_truncate` fixture wipes tables before each test (see Fixtures below).
- Keep one behaviour per test. Multi-step flows (create → assign → notify) are acceptable when they are the behaviour under test.

**Async:**
- `asyncio_mode = "auto"` means `async def test_...` needs no marker. Do **not** add `@pytest.mark.asyncio`.
- Async fixtures are plain `async def` with `@pytest.fixture` (also auto-handled).
- `conftest.py` defines a session-scoped `event_loop` fixture. Keep it; the shared-cache in-memory DB depends on a single loop.

**Frontend suite organization:**
- Top-level `describe(<Unit>)` with `it('<behaviour in plain English>')` — see `ui/src/features/ThemeSwitcher/ui/ThemeSwitcher.test.tsx`.
- `beforeEach(() => localStorage.clear())` to isolate state; `afterEach(() => vi.restoreAllMocks())` when spies are used (`useTheme.test.ts`).
- Imports `describe`, `it`, `expect`, `vi` explicitly from `vitest` even though `globals: true` is set. Follow this.

## Mocking

**Backend — monkeypatch, not `unittest.mock`:**
- Only `pytest`'s `monkeypatch` is used in the codebase (`api/src/tests/test_mcp.py`). No `unittest.mock`, no `MagicMock`.
- Pattern for swapping the authenticated identity inside the MCP layer:
  ```python
  @pytest.fixture
  def as_user(monkeypatch):
      """Act as the given user for subsequent tool calls."""
      def _set(user):
          monkeypatch.setattr(m, "_token_user_id", lambda: user.id if user else None)
      return _set

  async def test_no_identity_is_refused(as_user):
      as_user(None)
      with pytest.raises(m.ToolError, match="Not authenticated"):
          await m.whoami()
  ```
- Do not mock the database. The suite runs against a real in-memory SQLite (see below).

**Frontend — real providers, not mocks:**
- No `vi.mock(...)` or `vi.fn(...)` calls exist in `ui/src`. Components are rendered inside the real `ThemeProvider` (`ThemeSwitcher.test.tsx`) and hooks are run with `renderHook` (`useTheme.test.ts`).
- `vi.restoreAllMocks()` is in place for `vi.spyOn` if it is ever needed.
- The `window.matchMedia` polyfill lives in `ui/src/test/setup.ts`. Add environment shims there, not in individual tests.

**What to Mock:**
- Backend: only process-level state that the test cannot reach directly (identity resolution in MCP via `_token_user_id`).
- Frontend: browser APIs jsdom lacks (add to `ui/src/test/setup.ts`).

**What NOT to Mock:**
- Database access, the FastAPI app, SQLAlchemy sessions, FTS5 triggers, and `log_event`. Tests run the real stack through `httpx.ASGITransport`.
- Auth: tests log in through `/api/v1/auth/login` to obtain a real JWT (`_login` helper), so the auth dependency is exercised.
- RTK Query hooks in components. If a component test needs data, the stronger pattern is to set up the store, not stub the hook.

## Fixtures and Factories

**Backend — `api/src/tests/conftest.py`:**

Environment is set **before** importing `src.*` (order matters):

```python
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///file::memory:?cache=shared&uri=true"
os.environ["ATTACHMENTS_DIR"] = str(Path.cwd() / "_test_attachments")
os.environ["JWT_SECRET"] = "test-secret-please-ignore-and-it-is-long-enough-32bytes"
os.environ["MAX_UPLOAD_SIZE_BYTES"] = "26214400"
os.environ["LOGIN_RATE_LIMIT"] = "1000/minute"
```

Use assignment (`=`), not `setdefault` — the docker-compose env file pre-populates these values inside the container.

Key fixtures:
- `_init_db` (session, autouse): creates the schema with `Base.metadata.create_all` plus FTS5 virtual tables and triggers (`_FTS_DDL`).
- `_truncate` (function, autouse): deletes rows from every table in a fixed order, then resets the FTS mirrors. **If you add a table, add it to this list** (the docstring says so).
- `client`: `httpx.AsyncClient` bound to the app via `ASGITransport`, base URL `http://test`.
- `alice`, `bob`, `carol`: users created through `_mk_user(username, name, password)`. Password is `pw-12345678`.
- `alice_auth`, `bob_auth`, `carol_auth`: `{"Authorization": "Bearer <jwt>"}` headers, obtained by logging in.
- `mk_user`, `login`: exposed as fixtures for ad-hoc users inside a single test.

Use `_mk_user` and `_login` directly (importable from `.conftest`) when a test module needs its own fixture shape, as `test_mcp.py` does.

**Shared in-memory DB:** `cache=shared` is required. Without it, each aiosqlite connection gets its own empty `:memory:` database and fixtures and request handlers would not see the same data.

**Frontend:**
- No factory library. Build test data inline as literal objects typed with the entity types from `@/entities/...` (e.g. `Ticket` from `ui/src/entities/Ticket/model/types.ts`).
- Storage keys are imported from `@/shared/const/storageKeys` rather than hard-coded strings.

**Location:**
- Backend fixtures: `api/src/tests/conftest.py` only.
- Frontend global setup: `ui/src/test/setup.ts`.
- Attachment files written during tests go to `api/_test_attachments/` (configured by `ATTACHMENTS_DIR`). This directory is a test artifact, not source. Do not commit new files there.

## Coverage

**Requirements:** None enforced. No coverage threshold in `api/pyproject.toml` or `ui/vitest.config.ts`.

**View Coverage:**
- Backend: not configured. To measure ad hoc, install `pytest-cov` and run `pytest --cov=src`.
- Frontend: not configured. To measure ad hoc, run `npx vitest run --coverage` after installing `@vitest/coverage-v8`.

## Test Types

**Unit Tests:**
- Backend: pure functions and tool handlers, e.g. `whoami` and `create_ticket` in `api/src/tests/test_mcp.py`, and enum/view mapping in `test_enums_views.py`.
- Frontend: small pure modules (`themeConfig.test.ts`) and hooks (`useTheme.test.ts`).

**Integration Tests:**
- Backend: the majority of the suite. Each test drives the real FastAPI app through HTTP and checks database side effects (activity events, notifications) through `SessionLocal`. See `test_mcp.py` for the pattern of asserting on `ActivityEvent` and `Notification` rows after a mutation.
- Frontend: component tests with Testing Library against real providers (`ThemeSwitcher.test.tsx`).

**E2E Tests:**
- Not used. No Playwright, Cypress, or similar is configured.

**HTTP-level auth gate tests:**
- `test_mcp.py` also checks the `/mcp` endpoint through ASGI, asserting that requests without a valid `skut_` token are refused.

## Common Patterns

**Async backend testing:**

```python
async def test_create_ticket_attributed_and_assigned_by_username(as_user, alice, bob):
    as_user(alice)
    t = await m.create_ticket(title="Login form", area="FRONTEND", assignees=["bob", "me"],
                              labels=["auth"], body_md="Build it")
    assert t["reporter"] == "alice"
    async with SessionLocal() as db:
        kinds = (await db.execute(select(ActivityEvent.kind).where(ActivityEvent.ticket_id == t["id"]))).scalars().all()
        assert "CREATE" in kinds
```

**Error testing (backend):**
- HTTP: assert the status code, e.g. `assert r.status_code == 422` for Pydantic validation and `401` for auth.
- Direct calls: `with pytest.raises(m.ToolError, match="Not authenticated"):`.

**Error testing (frontend):**
- Not established in the current suite. Follow the component pattern: render, act on the UI, and assert on visible text or DOM state with `screen` and `expect(...).toBeInTheDocument()`.

**State change testing (frontend):**

```typescript
it('setTheme persists to localStorage and updates state', () => {
  const { result } = renderHook(() => useTheme())
  act(() => result.current.setTheme('dark'))
  expect(localStorage.getItem(STORAGE_KEYS.theme)).toBe('dark')
})
```

Wrap state updates in `act(...)` from `@testing-library/react`.

## Adding a New Test

- **Backend endpoint:** add to the matching `test_<area>.py` (or `test_phase2.py` for ticket/comment/attachment/notification surface). Use `alice_auth` for authenticated calls. If the endpoint writes activity, assert the `ActivityEvent` and `Notification` rows.
- **New backend table:** add its name to the `_truncate` tuple in `api/src/tests/conftest.py`.
- **New frontend unit:** co-locate `<name>.test.ts(x)` beside it and import through `@/` aliases.
- **New global browser shim:** add to `ui/src/test/setup.ts`.

## Known Gaps

- No frontend tests for the ticket pages, board, backlog, or forms (`ui/src/pages/`, `ui/src/widgets/`, `ui/src/features/`). Only theme code is covered on the UI side.
- No tests for `api/src/services/attachment_service.py` size limits beyond what `test_phase2.py` exercises.
- No automated lint or type check runs as part of tests. `npm run build` is the only UI type gate, and `ruff` is not wired into CI.

---

*Testing analysis: 2026-11-06*
