---
status: partial
phase: 12-pr-digest
source: [12-VERIFICATION.md, 12-uat-runbook.md]
started: 2026-11-26T04:05:12Z
updated: 2026-11-26T04:05:12Z
---

## Current Test

number: 2
name: The real dev-bot DM (12-07 Task 3)
awaiting: the lead's yes and a dev bot (batched with Phase 10's 10-07)

## Tests

### 1. The /github Scheduled jobs "PR digest" row — desktop and 320 px, on and turned off
result: pass
evidence: run by Claude in the desktop app's built-in browser on 2026-11-26 against a throwaway local stack (its own SQLite migrated to 0024, a local lead, no tokens, `DB_SCHEMA_REPO` empty). On: the row reads "PR digest — hourly outside the quiet hours: new PRs and PRs waiting for review, to leads on Telegram", tag **Done**, period `h:2026-11-26T07` (a quiet-hours hour: the run held). Desktop 1280 px: the row sits after Docs sync; 320 px: the copy wraps inside the card, document scroll width 320 = viewport (no sideways scroll). Turned off (`PR_DIGEST_ENABLED=false`, api restarted): tag **Off**, "Turned off in the server settings.", still no overflow at 320 px.

### 2. The real dev-bot DM
result: [pending]
note: deployed to production on 2026-11-26 (release 20261125-221208-00078b24) with the lead's yes; the first real digest arrives once a new or newly waiting PR appears after the deploy baseline (outside the 22-09 MSK quiet hours). Originally: only with the lead's yes; dev bot only (never @ulbi12_bot); `PR_DIGEST_REAL_YES=yes bash .planning/phases/12-pr-digest/12-uat-smoke.sh --real` per 12-uat-runbook.md "Human checks" 2.

## Summary

total: 2
passed: 1
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps

None.
