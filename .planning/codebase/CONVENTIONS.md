---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# Coding Conventions

**Analysis Date:** 2026-11-06

## Naming Patterns

**Files:**
- Python modules: `snake_case.py` — e.g. `api/src/services/ticket_service.py`, `api/src/services/event_logger.py`, `api/src/core/security.py`
- Python tests: `test_<area>.py` inside `api/src/tests/` — e.g. `api/src/tests/test_auth.py`, `api/src/tests/test_mcp.py`
- React components: `PascalCase.tsx` matching the folder name — e.g. `ui/src/widgets/TicketList/TicketList.tsx`, `ui/src/pages/BoardPage/BoardPage.tsx`
- Non-component TS modules: `camelCase.ts` — e.g. `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/tokenManager.ts`, `ui/src/entities/Ticket/api/ticketApi.ts`
- Type-only modules: always `model/types.ts` inside an entity slice — e.g. `ui/src/entities/Ticket/model/types.ts`
- Slice barrel files: always `index.ts` — e.g. `ui/src/widgets/TicketList/index.ts` (contains `export { TicketList } from './TicketList'`)
- Frontend tests: co-located `*.test.ts(x)` next to the unit — e.g. `ui/src/shared/lib/hooks/useTheme.test.ts`, `ui/src/features/ThemeSwitcher/ui/ThemeSwitcher.test.tsx`
- Test setup: `ui/src/test/setup.ts`

**Functions (Python):**
- `snake_case` for functions and async handlers — e.g. `log_event`, `create_ticket`, `_validate_assignees`
- Private helpers are prefixed with a single underscore — e.g. `_parse_csv`, `_ticket_to_response`, `_recipients_for` in `api/src/services/event_logger.py`
- Pydantic validators are named `_<field>` and decorated with `@field_validator` — e.g. `_area`, `_status`, `_priority` in `api/src/schemas/ticket.py`

**Functions (TypeScript):**
- `camelCase` for functions and hooks; hooks always start with `use` — e.g. `useUsersById` in `ui/src/shared/lib/tickets/useUsersById.ts`, `useTheme` in `ui/src/shared/lib/hooks/useTheme.ts`
- Component definitions are arrow functions assigned to a `const` with a named export — e.g. `export const TicketList = ({ ... }: Props) => { ... }` in `ui/src/widgets/TicketList/TicketList.tsx`, `export const BoardPage = () => {` in `ui/src/pages/BoardPage/BoardPage.tsx`
- Route helpers are `getRoute<Name>()` functions plus a `RoutePaths` constant — `ui/src/shared/const/router.ts`
- RTK Query endpoint names are `list<Thing>`, `get<Thing>`, `create<Thing>`, `patch<Thing>`, `delete<Thing>` and generated hooks are `use<Name>Query` / `use<Name>Mutation` — `ui/src/entities/Ticket/api/ticketApi.ts`
- Redux actions are plain verbs — `setUser`, `clear` in `ui/src/entities/User/model/authSlice.ts`

**Variables:**
- Python: `snake_case`; module-level constants `UPPER_SNAKE_CASE` — e.g. `AREAS`, `STATUSES`, `VIEWS`, `CLOSED_STATUSES` in `api/src/core/enums.py`
- TypeScript: `camelCase` for locals; module-level constant objects `UPPER_SNAKE_CASE` — e.g. `STORAGE_KEYS` in `ui/src/shared/const/storageKeys.ts`, `PRIORITY_COLOR` in `ui/src/shared/lib/tickets/display.ts`
- Booleans read as predicates: `isAuthenticated`, `isInitializing`, `isDarkMode`, `isTokenExpiringSoon`

**Types (TypeScript):**
- `PascalCase` interfaces and type aliases; union literals are used for enums — `ui/src/entities/Ticket/model/types.ts` (`export type TicketStatus = 'IDEA' | 'BACKLOG' | ...`)
- Props are declared as a local `interface Props { ... }` in the component file (not exported) — e.g. `ui/src/widgets/TicketList/TicketList.tsx`
- Wire-format field names are kept `snake_case` in types (`reporter_id`, `body_md`, `created_at`) to mirror the API; do not camelCase them

**Types (Python):**
- `PascalCase` classes; Pydantic request/response models are suffixed by role: `TicketCreate`, `TicketPatch`, `TicketResponse`, `TicketListResponse`, `BulkPatchRequest` — `api/src/schemas/ticket.py`, `api/src/api/v1/tickets.py`
- SQLAlchemy ORM classes are singular nouns: `Ticket`, `User`, `Comment`, `ActivityEvent`, `Watcher` — `api/src/models/`
- Exceptions end in `Error`: `AuthError` (`api/src/core/deps.py`), `ToolError` (`api/src/mcp_server.py`)

**Enum values:**
- Stored as uppercase strings (`TODO`, `IN_PROGRESS`, `FRONTEND`) — defined once in Python (`api/src/core/enums.py`) and mirrored by hand in TypeScript (`ui/src/entities/Ticket/model/types.ts`). Keep both in sync when adding values.

## Code Style

**Python formatting:**
- No formatter config is committed (no `[tool.black]`, `[tool.ruff.format]`, or `ruff.toml` in `api/pyproject.toml`). Follow the existing style: 4-space indent, double quotes, roughly 100–120 character lines (long kwargs lists are wrapped one per line in routers, but test call sites are often single-line).
- Every module starts with a docstring and `from __future__ import annotations` (checked across `api/src/`).

**Python linting:**
- `ruff>=0.8.0` is a dev dependency (`api/pyproject.toml` under `[project.optional-dependencies] dev`) and `.ruff_cache/` exists under `api/`, but there is **no ruff rule configuration** — ruff runs with defaults. Run as `ruff check api/src`.

**TypeScript formatting:**
- No Prettier config is committed. Observed style: no semicolons, single quotes, 2-space indent (e.g. `ui/src/shared/api/rtkApi.ts`, `ui/src/entities/Ticket/api/ticketApi.ts`). Trailing commas in multi-line objects and arguments.
- Some legacy files use semicolons (e.g. `ui/src/pages/BoardPage/BoardPage.tsx` uses `;` in places); new code should follow the no-semicolon majority.

**TypeScript linting / compiler strictness:**
- `ui/package.json` declares `"lint": "eslint ."`, but **no ESLint dependency and no ESLint config file exist** in `ui/`. Treat `npm run lint` as non-functional; do not rely on it.
- Strictness is enforced by the TypeScript compiler through `ui/tsconfig.app.json`: `"strict": true`, `"noUnusedLocals": true`, `"noUnusedParameters": true`, `"verbatimModuleSyntax": true`, `"erasableSyntaxOnly": true`, `"noUncheckedSideEffectImports": true`.
- Use `import type { ... }` for type-only imports (required by `verbatimModuleSyntax`) — e.g. `import type { SorterResult } from 'antd/es/table/interface'` in `ui/src/widgets/TicketList/TicketList.tsx`.
- Run type checks with `npm run build` (runs `tsc -b && vite build`) in `ui/`.

## Import Organization

**Python order (observed):**
1. `from __future__ import annotations`
2. Standard library (`import os`, `from pathlib import Path`, `from typing import Optional`)
3. Third-party (`from fastapi import ...`, `from sqlalchemy import ...`, `from pydantic import ...`)
4. Relative imports from the app package (`from ...core.db import get_db`, `from ...models import ...`)

Relative imports are used throughout the app; absolute `src.` imports appear only in tests and `main.py` entry points, e.g. `from src.core.db import SessionLocal` in `api/src/tests/conftest.py`.

**TypeScript order (observed):**
1. React and third-party packages (`react`, `antd`, `react-router-dom`, `@reduxjs/toolkit/query/react`)
2. Path-aliased app imports (`@/entities/...`, `@/shared/...`, `@/widgets/...`)
3. Relative imports within the same slice (`./TicketList`, `../model/types`)

**Path Aliases:**
- `@/` → `ui/src/` (configured in `ui/vite.config.ts`, `ui/vitest.config.ts`, and `ui/tsconfig.app.json`). Use `@/` for every cross-slice import.
- Relative imports (`../`) are only used inside one slice, e.g. `ui/src/app/providers/ThemeProvider/ui/ThemeProvider.tsx` importing `../lib/ThemeContext`.

**Slice boundary rule (Feature-Sliced Design):**
- Import direction in `ui/` is strictly `app → pages → widgets → features → entities → shared`. Never import upward.
- Import other slices only through their `index.ts` barrel. Do not deep-import, e.g. write `import { useListTicketsQuery } from '@/entities/Ticket'`, never `@/entities/Ticket/api/ticketApi`.
- Shared primitives (`ui/src/shared/`) have no dependencies on higher layers.

## Error Handling

**Backend (FastAPI):**
- Domain/validation failures raise `fastapi.HTTPException` with an explicit status and a human-readable `detail` string. Example from `api/src/api/v1/tickets.py`:
  ```python
  async def _validate_assignees(db: AsyncSession, user_ids: list[int]) -> None:
      ...
      if missing:
          raise HTTPException(status_code=400, detail=f"Invalid or inactive assignees: {sorted(missing)}")
  ```
- Authentication failures use the `AuthError` subclass in `api/src/core/deps.py` (401, default detail `"Not authenticated"`). Raise `AuthError("...")` rather than constructing `HTTPException` for 401s.
- Input validation is delegated to Pydantic. Field validators raise `ValueError` with the allowed set, which FastAPI converts to 422 — see `api/src/schemas/ticket.py` (`_area`, `_status`, `_priority`, `_type`).
- Use `status.HTTP_*` constants when the code is non-obvious (`status.HTTP_401_UNAUTHORIZED` in `api/src/core/deps.py`), but literal ints (`status_code=400`) are common in routers.
- Business-logic routines in `api/src/services/` raise exceptions up to the router; they do not return error tuples.

**MCP tools:**
- Raise `ToolError` (defined in `api/src/mcp_server.py`, subclassing the SDK's `ToolError`) for user-facing tool failures. Plain exceptions are reported to the model as the generic "Error executing tool". This is required by `CLAUDE.md`.

**Frontend (RTK Query):**
- Errors surface through RTK Query's `error` and `isError` fields on hooks; components check them rather than wrapping calls in try/catch.
- Low-level network code in `ui/src/shared/api/rtkApi.ts` uses `try { ... } catch { ... } finally { ... }` and returns `null` on failure instead of throwing (see `refreshAccessToken`).
- Token refresh is de-duplicated through a shared promise (`getRefreshPromise` / `setRefreshPromise` in `ui/src/shared/api/tokenManager.ts`). Reuse this pattern for other single-flight work.

**Side-effect rule (critical):**
- Every ticket mutation must go through `log_event(...)` in `api/src/services/event_logger.py`. Never insert `ActivityEvent` rows directly — the function also fans out `Notification` rows to assignees, reporter, and watchers minus the actor.

## Logging

**Backend:**
- Uses the stdlib `logging` module only for configuration: `api/src/main.py` attaches a `logging.Filter` (`_DropTokenPaths`) to `uvicorn.access` so token-bearing MCP paths (`/mcp/t/<token>/`) are not written to the access log. Keep that filter in place when changing routes.
- Application code does not emit log lines. Operational output in `api/src/main.py` and `api/src/cli.py` uses `print(...)` (for example the first-run banner printed when no users exist).
- Never log request bodies, tokens, or password values. Never log the raw `skut_` API token — it is hashed before storage (`hash_api_token` in `api/src/core/security.py`).

**Frontend:**
- No logging framework. `console.*` calls are not used in `ui/src` production code.

## Comments

**When to comment:**
- Explain *why* rather than *what*. Examples: the explanation of `updated_at` synchronisation in `api/src/models/base.py`, the rationale for `--no-experimental-webstorage` in `ui/vitest.config.ts`, and the note on the `greenlet` pin in `api/pyproject.toml`.
- Put rules that protect invariants in the module docstring (e.g. "every ticket mutation must go through `log_event`" in `api/src/services/event_logger.py`).
- Inline comments mark intentional workarounds with a dated or versioned reason where useful (`"Forced by SQLAlchemy 2.1 ... (Affini fork, 2026-10-03)"`).

**Docstrings (Python):**
- Module-level docstrings are standard and describe the module's role and any invariants — e.g. `api/src/deps.py`-style: `"""FastAPI dependencies. Forked from Skuware ..."""`.
- Function docstrings are used sparingly, mostly on public helpers and test modules.

**JSDoc/TSDoc:**
- Used for component-level or hook-level intent, typically a short block comment above the function, e.g. the "Guards routes" block in `ui/src/app/providers/router/AuthGuard.tsx` and the `Canonical localStorage key names` block in `ui/src/shared/const/storageKeys.ts`.
- Do not add types in comments — TypeScript types are the source of truth.

## Function Design

**Size:** Routers are thin; they validate, call a service, and map to a response schema. Logic that touches more than one table lives in `api/src/services/`.

**Parameters:**
- Python: use keyword-only arguments for multi-field calls that have side effects — `log_event(db, *, ticket, actor_id, kind, payload)` in `api/src/services/event_logger.py`.
- FastAPI route params use `Query(...)` for query filters and `Depends(...)` for `db`, `current_user`. Filters for list endpoints are plain `Optional[str]` with explicit defaults of `None`.
- TypeScript: components take a single typed `Props` object destructured in the signature, with default values inline — `({ tickets, loading, page = 1, pageSize = 50, ... }: Props)`.

**Return Values:**
- Python services return ORM objects or Pydantic response models; routers return Pydantic models with `response_model=` declared on the decorator.
- Python: `async def` everywhere in the request path. Blocking I/O is not used.
- TypeScript hooks return named objects, not tuples — e.g. `{ users, byId, nameOf, colorOf }` from `ui/src/shared/lib/tickets/useUsersById.ts`.

## Module Design

**Python exports:**
- Modules expose functions and classes directly. Package `__init__.py` files re-export the public names — e.g. `api/src/models/__init__.py` exports `ActivityEvent`, `Ticket`, `User`, etc., which the routers import from `...models`.

**TypeScript exports:**
- Named exports only. Verified: no `export default` in `ui/src` `.tsx` components — 41 files use `export const`.
- Every slice has an `index.ts` barrel that re-exports the public surface, including types via `export type { ... }` — see `ui/src/entities/Ticket/index.ts`.
- Pages are one folder each (`ui/src/pages/<Name>Page/`) with `<Name>Page.tsx` and an `index.ts`.

**Barrel Files:**
- Required for every FSD slice (`entities/`, `features/`, `widgets/`, `pages/`, `shared/*`). Barrels are the only allowed cross-slice import path.
- Do not create barrel files inside `ui/src/shared/ui/` sub-components beyond the one `index.ts` per component folder that already exists (`ui/src/shared/ui/Markdown/index.ts`).

## Patterns to Follow When Adding Code

- **New backend endpoint:** add the router function in `api/src/api/v1/<area>.py`, register it in `api/src/api/v1/__init__.py`, define request/response models in `api/src/schemas/<area>.py`, and put multi-table logic in `api/src/services/`.
- **New ticket mutation:** route through `ticket_service` and call `log_event(...)`. Do not write `ActivityEvent` directly.
- **New enum value:** update `api/src/core/enums.py` **and** `ui/src/entities/Ticket/model/types.ts` in the same change.
- **New RTK endpoint:** add it inside `rtkApi.injectEndpoints` in the entity's `api/` folder (e.g. `ui/src/entities/Ticket/api/ticketApi.ts`), export the generated hook from the entity's `index.ts`, and set `providesTags` / `invalidatesTags` using the existing tag types (`Ticket`, `TicketList`, `Dashboard`, `Notification`).
- **New shared UI primitive:** place it in `ui/src/shared/ui/<Name>/` with an `index.ts`. Feature code imports it from `@/shared/ui/<Name>`.
- **Never add:** upward imports in `ui/` (e.g. `shared` importing `entities`), `ActivityEvent` rows written by hand, secrets or tokens in `localStorage` (only `STORAGE_KEYS` non-sensitive preferences belong there), or `.env` values in committed docs.

---

*Convention analysis: 2026-11-06*
