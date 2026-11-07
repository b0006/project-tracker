---
id: 0003
title: Error envelope is {detail, code}
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §5.2 standardises on `{"error": {"code", "message", "context"}}` for every error, including 422 and 500.
- FastAPI's own errors (`HTTPException`, `RequestValidationError`) already return `{"detail": …}`, and the existing UI and MCP clients read `detail`.
- Phase 1 needed stable machine codes so the UI can map copy and MCP can report reasons (D-07), without rewriting every existing router at once.

## Options considered
1. **Library envelope:** consistent with other team projects; breaks every current client and every `HTTPException` in the routers, and needs custom 422/500 handlers in the same change.
2. **`{detail, code}`:** additive (old clients keep reading `detail`), matches FastAPI's shape; differs from the library.

## Decision
`AppError` subclasses in `api/src/core/errors.py` carry `status_code`, `code` and `detail`. REST renders them once in `app_error_handler` (`api/src/main.py`) as `{"detail": …, "code": …}`; MCP renders them once in `mcp_adapter` as `ToolError("<detail> (code: <code>)")`. The code strings are a contract and are never renamed.

## Consequences
**Easier:** additive for existing clients; one mapping per adapter; the UI maps codes in `getErrorCode`/`errorMessage`.
**Harder:** older routers still raise plain `HTTPException` without a `code`, and 422s keep FastAPI's list-shaped `detail`; the UI folds the known ones into codes.
**Revisit when:** most routers are on services that raise `AppError`, or a public client needs one uniform envelope for 422/500 too.

## Follow-ups
- [ ] Move remaining `HTTPException` sites to `AppError` as their routers get services (later phases).
