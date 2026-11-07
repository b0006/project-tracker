---
id: 0002
title: ADRs live in docs/adr
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library §11 puts ADRs in `docs/architecture/decisions/NNNN-short-slug.md`.
- This repo keeps its architecture overview in `docs/ARCHITECTURE.md` and the library itself in `docs/pattern-library/`; `docs/` has no `architecture/` folder.
- The phase plans, research and the roadmap already refer to `docs/adr/0001-…` (D-30, PLAT-04).

## Options considered
1. **`docs/architecture/decisions/`:** matches the library; a deeper path that nothing in this repo uses yet.
2. **`docs/adr/`:** short, next to `docs/ARCHITECTURE.md`, already named in the planning docs.

## Decision
We store ADRs in `docs/adr/NNNN-short-slug.md`, indexed by `docs/adr/README.md`. Format, title length (under 10 words) and the one-page limit follow pattern library §11 unchanged.

## Consequences
**Easier:** one obvious place, linked from `docs/ARCHITECTURE.md` and `CLAUDE.md`.
**Harder:** someone copying the library's path into a new repo may look in the wrong folder here.
**Revisit when:** the team adopts a shared template repo that fixes the path for every project.

## Follow-ups
- None.
