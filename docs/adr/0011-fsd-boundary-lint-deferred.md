---
id: 0011
title: Defer FSD boundary lint
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library (frontend): ESLint with `eslint-plugin-boundaries` for FSD layers, plus `steiger` (advisory), and `lint:fsd` in CI.
- Phase 1 added the first working ESLint flat config (`ui/eslint.config.js`: typescript-eslint, react-hooks, react-refresh) and the CI `ui` job.
- Existing violations predate the phase, e.g. `ui/src/shared/lib/tickets/useUsersById.ts` imports `@/entities/User` (shared → entities, upward).
- The repo lives in iCloud Drive, where steiger's scanner sees 0 files and reports "No problems found!" (pattern library frontend.md).

## Options considered
1. **Add boundaries + steiger now, blocking:** fixes every violation in a security phase; steiger gives false greens here.
2. **Add boundaries as warnings only:** noise nobody acts on.
3. **Defer, keep the FSD direction as a documented invariant:** no tool cost now; violations can creep in.

## Decision
We defer `eslint-plugin-boundaries` and steiger. The import direction `app → pages → widgets → features → entities → shared` and the `index.ts`-only rule stay hard invariants in `CLAUDE.md` and are checked in review. Known violations are listed in the phase's deferred items.

## Consequences
**Easier:** CI lint is green and meaningful today.
**Harder:** upward imports are not caught automatically.
**Revisit when:** the 6 frontend developers start committing UI code, or the repo moves out of iCloud Drive (then steiger works).

## Follow-ups
- [ ] Fix `useUsersById.ts` (move it to `entities/User` or pass users in), then enable `boundaries` with the resolver setting.
