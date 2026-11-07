---
id: 0001
title: Keep the layer-first backend layout
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §2 asks for a module-first layout (`modules/<feature>/{router,service,repository,models,schemas}.py`) with import-linter contracts.
- The tracker is a brownfield SkuTickr fork, live in production, laid out layer-first: `api/src/{core,models,schemas,services,api/v1,mcp_server}`.
- It is small (one maintainer plus Claude, about a dozen resources) and the services are already shared by REST, MCP and the CLI.
- Phase 1 had to add roles, revocation and the MCP split without a big-bang move that would rewrite every import and every test (D-30).

## Options considered
1. **Move to module-first now:** matches the library; touches every file in `api/src`, churns blame and the test suite, adds no behaviour.
2. **Keep layer-first, enforce the important rules another way:** no churn; features stay spread over 3–4 folders.
3. **Hybrid (new features module-first):** two layouts side by side, which is worse for newcomers than either one.

## Decision
We keep the layer-first layout. The rules the library protects with import-linter are kept by convention and by `api/src/tests/test_layering.py`: routers and MCP tools call services, MCP tools never import from `src.api`, services raise `AppError` and only flush, and there is no repository layer (services query SQLAlchemy directly).

## Consequences
**Easier:** no migration cost; every existing path, doc and test stays valid.
**Harder:** one feature spans `models/`, `schemas/`, `services/` and `api/v1/`; there is no automated import contract beyond the layering test.
**Revisit when:** the backend passes ~15 services, a second backend developer works in it daily, or a service file exceeds ~600 lines.

## Follow-ups
- [ ] Extend `test_layering.py` if a new cross-layer rule is added (owner: whoever adds it).
