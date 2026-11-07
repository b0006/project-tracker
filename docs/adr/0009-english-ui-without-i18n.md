---
id: 0009
title: English UI strings without i18n
status: accepted
date: 2026-11-06
deciders: Andrew (lead), Claude
---

## Context
- Pattern library (frontend) uses i18next with namespaced JSON in `public/locales`, and error `code`s that the frontend maps to i18n keys.
- PROJECT.md puts i18n out of scope; the tracker is an internal tool for one team, and the existing UI is English literals in JSX (UI-SPEC D20).
- Phase 1 added a lot of new copy (Users page, one-time reveal, forced change, error messages).

## Options considered
1. **Introduce i18next now:** library-standard; converts every existing string and doubles the work on every new screen, for one language.
2. **English literals, with error copy centralised:** no framework; switching later means extracting strings.

## Decision
UI strings stay English literals in JSX. All user-facing error copy comes from one map, `errorMessage(getErrorCode(e))` in `ui/src/shared/api/getErrorCode.ts`, so server `detail` text is never rendered and a later i18n move has one place to start. Team-facing setup docs may be in Russian (`_docs/MCP-SETUP.md`).

## Consequences
**Easier:** no i18n plumbing; tests assert visible text directly.
**Harder:** a second language later needs string extraction across the UI.
**Revisit when:** the team asks for a Russian UI, or the tracker is offered to another team.

## Follow-ups
- None.
