---
id: 0007
title: Generate the client with @rtk-query/codegen-openapi
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §5.4 makes codegen mandatory and names `@rtk-query/codegen-openapi` or orval.
- The UI is RTK Query + FSD with one `rtkApi` and endpoints injected per entity. orval's RTK output does not inject into an existing `createApi`.
- PLAT-02 needs a committed contract and a CI drift check (D-33).

## Options considered
1. **orval:** strong TanStack Query support; would introduce a second API layer next to `rtkApi`.
2. **`@rtk-query/codegen-openapi`:** injects endpoints into the existing `rtkApi`, hooks named after operation ids.
3. **`openapi-typescript` types only:** minimal; endpoints stay hand-written.

## Decision
`api/src/export_openapi.py` writes a deterministic `api/openapi.json` (operation id = FastAPI handler name via `generate_unique_id_function`). `@rtk-query/codegen-openapi` 2.2.0, configured in `ui/openapi-config.mjs` (`.mjs`, so no ts runner is needed), generates `ui/src/shared/api/generated/trackerApi.ts`. The CI `contract` job re-exports, regenerates and fails on `git diff`. Cache-tag adjustments live in `ui/src/entities/User/api/cacheTags.ts`, never in the generated file.

## Consequences
**Easier:** one RTK Query store and cache; the client cannot drift from the API unnoticed.
**Harder:** renaming a handler renames its hook; every route change needs export + codegen committed together. Only auth and users are generated so far.
**Revisit when:** the UI moves off RTK Query, or the generated file becomes too large to review.

## Follow-ups
- [ ] Move the hand-written ticket/comment/attachment endpoints to the generated client as they are touched (later phases).
