---
status: deferred
phase: 11-db-schema-view
source: [11-VERIFICATION.md, 11-uat-runbook.md]
started: 2026-11-15T00:23:12Z
updated: 2026-11-15T00:23:12Z
deferred_by: the lead, 2026-11-14 ("test will do later") — batched with Phase 10's 10-UAT.md
---

## Current Test

number: 1
name: The generated page at 320 px and desktop, light and dark
expected: |
  See 11-uat-runbook.md "Checks" 1.
awaiting: the lead (end-of-phase UAT)

## Tests

Each check is written out step by step, with its expected result, in `11-uat-runbook.md` (set up Steps A-F first; run checks 1, 2, 3, 6, then 4 and 5).

### 1. The generated page at 320 px and desktop, light and dark
result: [pending]

### 2. The draft-style team page `product/db-schema` and mermaid in comments and tickets (DBV-05)
result: [pending]

### 3. The fallbacks and the XSS probes (no CSP violation, no `elk` request)
result: [pending]

### 4. The `/github` DB schema line and Resync schema (needs the lead's yes for the networked variant; a no-network variant is in the runbook)
result: [pending]

### 5. One real anonymous check against planktonic (only with the lead's yes; empty state expected)
result: [pending]

### 6. The generated page over MCP (`get_doc`, `list_docs`, `save_doc` refused)
result: [pending]

## Summary

total: 6
passed: 0
issues: 0
pending: 6
skipped: 0
blocked: 0

## Gaps

None found by automated verification (11-VERIFICATION.md: human_needed, 4/6, 0 failed). Resume with `/gsd-verify-work 11`.
