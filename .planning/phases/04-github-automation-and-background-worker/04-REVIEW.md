---
phase: 04-github-automation-and-background-worker
status: issues_found
scope: git diff 9d1378d..HEAD (source only; generated client, openapi.json, fixtures and tests as context)
lanes: [engine, surface, ui1, ui2]
critical: 0
warning: 21
info: 32
---

# Phase 4 code review (index)

Four parallel `gsd-code-reviewer` lanes at standard depth, scoped from the phase's git diff (the Phase 2 lesson: SUMMARY-based scoping missed files).

| Lane | Files | Critical | Warning | Info | Report |
|------|-------|----------|---------|------|--------|
| engine (migration, models, core, GitHub parser/service, client, worker) | 25 | 0 | 7 | 8 | [04-REVIEW-engine.md](04-REVIEW-engine.md) |
| surface (REST, MCP, schemas, touched services, CLI, deploy, CI) | 41 | 0 | 6 | 9 | [04-REVIEW-surface.md](04-REVIEW-surface.md) |
| ui1 (entities, shared, features, app) | 32 | 0 | 3 | 6 | [04-REVIEW-ui1.md](04-REVIEW-ui1.md) |
| ui2 (widgets, pages) | 26 | 0 | 5 | 9 | [04-REVIEW-ui2.md](04-REVIEW-ui2.md) |

All Critical + Warning findings are fixed with a regression test where possible; the disposition is in 04-REVIEW-DISPOSITION.md.
