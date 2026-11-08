---
phase: 05-team-docs-and-architecture-space
status: resolved
scope: git diff d97b537..HEAD (source only; generated client, openapi.json, uv.lock and the anchor fixture as context)
lanes: [api-core, mcp-deploy, ui-shared, ui-docs]
rounds: 3
critical: 2
warning: 26
info: 33
critical_open: 0
warning_open: 1
---

# Phase 5 code review (index)

The round-1 review ran four parallel `gsd-code-reviewer` lanes at standard depth over the phase's git diff. Round 2 re-reviewed the round-1 fixes in two lanes (api, ui). Round 3 checked the round-2 fixes in one final lane.

| Round | Lane | Files | Critical | Warning | Info | Report |
|-------|------|-------|----------|---------|------|--------|
| R1 | api-core (migration, models, docs_service, doc_outline, REST, team read model, worker job, CLI) | 18 | 1 | 5 | 9 | [05-REVIEW-api-core.md](05-REVIEW-api-core.md) |
| R1 | mcp-deploy (MCP docs tools, serializers, MCP-SETUP, ADR 0019, Dockerfile, .dockerignore, compose, deploy.sh) | 16 | 0 | 4 | 8 | [05-REVIEW-mcp-deploy.md](05-REVIEW-mcp-deploy.md) |
| R1 | ui-shared (Markdown, rehypeHeadingIds, docAnchor, entities/Doc, router, ticket Docs card, Specs panel) | 26 | 1 | 9 | 7 | [05-REVIEW-ui-shared.md](05-REVIEW-ui-shared.md) |
| R1 | ui-docs (DocsPage, DocView, DocsTree, EditDoc, DocHistory, DocComments) | 22 | 0 | 8 | 9 | [05-REVIEW-ui-docs.md](05-REVIEW-ui-docs.md) |
| R2 | api re-review of the R1 fixes | — | 0 | 5 | 2 | [05-REVIEW-R2-api.md](05-REVIEW-R2-api.md) |
| R2 | ui re-review of the R1 fixes | — | 0 | 3 | 7 | [05-REVIEW-R2-ui.md](05-REVIEW-R2-ui.md) |
| R3 | final re-review of the R2 fixes | — | 0 | 1 | 5 | [05-REVIEW-R3.md](05-REVIEW-R3.md) |

The R1 totals are 2 critical, 26 warnings and 33 info. Both criticals and all 26 R1 warnings are fixed, and so are all 8 R2 warnings. One R3 warning (Medium, UX) stays open and is deferred; the reason is in 05-REVIEW-DISPOSITION.md.
