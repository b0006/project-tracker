---
id: 0010
title: Two fixed roles, no permission catalog
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library: `require_role(...)` / `require_permission("jobs.write")` dependencies on the backend and a generated permission catalog on the frontend.
- ROLE-01 asks for exactly two roles, `lead` and `member`, with no configuration surface (the anti-Jira rule). Lead-only actions in Phase 1 are user management only (D-05).
- MCP bypasses FastAPI dependencies, so authorization has to live in services (D-06).

## Options considered
1. **Permission catalog + generated FE constants:** flexible; a configuration surface and a codegen step for two roles.
2. **`users.role` (`lead`/`member`, CHECK constraint) + `require_lead` in services + one UI selector:** minimal; adding a third role means touching each check.

## Decision
`users.role` is `lead` or `member`. Services call `require_lead(actor)` (`api/src/services/authz.py`), shared by REST, MCP and the CLI (`SYSTEM` passes). The UI uses one selector, `selectIsLead` (`ui/src/entities/User/model/selectors.ts`), for nav and route gating (`RequireLead`); the server stays the authority. The last active lead can never be removed (`last_lead`).

## Consequences
**Easier:** one check to grep for; identical behaviour across REST and MCP, proven by `api/src/tests/test_authz_matrix.py`.
**Harder:** finer rules (e.g. "authors may delete their own comments") need explicit service checks, not a permission name.
**Revisit when:** a third role is needed, or more than ~10 distinct lead-only operations exist.

## Follow-ups
- [ ] Decide author/lead rules for ticket and comment deletion (known gap D-36).
