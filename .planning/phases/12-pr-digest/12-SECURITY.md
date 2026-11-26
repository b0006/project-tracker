---
phase: "12"
slug: "pr-digest"
status: secured
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
threats_total: 30
threats_closed: 30
accepted: 0
open_non_blocking: 0
asvs_level: 1
block_on: high
created: "2026-11-25"
---

# Phase 12 — Security

> Per-phase security contract. The register was written at plan time: T-12-01..T-12-29 plus the T-12-SC supply-chain row each of the seven plans carries. The gsd-security-auditor checked every mitigation in the code on `feat/pr-digest` (diff base d2e51d00), after the review fixes WR-01..WR-04 and IN-03..IN-07 (12-REVIEW-FIX.md). Verdict: **SECURED**, 30/30 closed, 0 open. T-12-26..T-12-28 (the real dev-bot check of plan 12-07) are closed by the plan's blocking human checkpoint and the driver's double guard (`--real` plus `PR_DIGEST_REAL_YES=yes`, and a refusal of `@ulbi12_bot`); that check has not run.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| GitHub webhook / reconcile → PR store | Org PR snapshots and reviews, people-written | Titles, logins, repo names, states, review decisions (no body) |
| PR store → digest renderer → Telegram DM | Only active, non-system, linked leads with DMs on | Escaped, `safe`-neutralised rows; links built only for org repos |
| Topic → subscription → destination | Generic publication path; only `user_dm` reachable today | Per-subscription state (watermarks, in-flight key); no chat ids except a future `channel` row |

## Threat Register (summary; per-row file:line evidence in the auditor's report)

| Threat ID | Category | Severity | Disposition | Mitigation (short) | Status |
|-----------|----------|----------|-------------|--------------------|--------|
| T-12-01 | Tampering | high | mitigate | 0024 rebuilds only `outbound_telegram`; every row/id/index/FK kept both ways (test_migrations) | closed |
| T-12-02 | DoS | medium | mitigate | new columns nullable, CHECK only wider; 0023 column list still works; downgrade drops only topic/pub rows | closed |
| T-12-03 | Info disclosure | medium | mitigate | chat id only on `channel` rows (CHECK); no REST/MCP reads the new tables | closed |
| T-12-04 | EoP | medium | mitigate | migration writes no row; `queue_publication` refuses chat destinations; layering locks | closed |
| T-12-05 | Info disclosure | high | mitigate | recipients = active non-system leads; `may_get_dms` at queue and at claim | closed |
| T-12-06 | Tampering | high | mitigate | `cut_words` → `safe` → `esc` on every people-written string | closed |
| T-12-07 | Spoofing | high | mitigate | links only from `org_pr_url` (org owner, charset, int number); stored URL never rendered; previews off | closed |
| T-12-08 | EoP | medium | mitigate | `queue_publication` refuses unknown topics, non-`user_dm`, foreign destinations | closed |
| T-12-09 | DoS | medium | mitigate | new subscriptions baselined at the store (no deploy flood); topic rows claimed alone | closed |
| T-12-10 | Tampering | medium | mitigate | `record_pr_snapshot` first in `apply_pr_snapshot`, own stale guard, one delivery per transaction | closed |
| T-12-11 | Tampering | high | mitigate | stale guard; newest review per reviewer, dismissal wins ties; replay tests | closed |
| T-12-12 | DoS | medium | mitigate | prune only closed/merged rows older than 30 days; never subscriptions/destinations/pending rows | closed |
| T-12-13 | Info disclosure | low | mitigate | no PR body stored | closed |
| T-12-14 | Repudiation | low | mitigate | discovery stores no-ticket PRs before its early return | closed |
| T-12-15 | Tampering | high | mitigate | as T-12-06/07; overflow line plain text | closed |
| T-12-16 | DoS | low | mitigate | rows added only within the UTF-16 budget | closed |
| T-12-17 | DoS | medium | mitigate | bots excluded from both sections (`INCLUDE_BOTS = False`) | closed |
| T-12-18 | DoS | high | mitigate | quiet-hours hold, one in flight, hourly dedupe key, undeliverable leads advance | closed |
| T-12-19 | Info disclosure | medium | mitigate | sync turns off ineligible subscriptions; claim re-checks `TOPIC_RECIPIENTS` and `may_get_dms` | closed |
| T-12-20 | Info disclosure | medium | mitigate | three log calls, counts/classes only; DEBUG caplog sweep | closed |
| T-12-21 | EoP | medium | mitigate | layering rule over every app module: no chat destination, no `pub` row | closed |
| T-12-22 | Tampering | low | mitigate | one-writer rules for the three new tables; import bans | closed |
| T-12-23 | Info disclosure | medium | mitigate | docs name keys only | closed |
| T-12-24 | Repudiation | low | mitigate | ADR 0030, ARCHITECTURE rule 38 and deviation, MIGRATIONS note, ADR 0023 amendment | closed |
| T-12-25 | EoP | low | mitigate | runbook "No channel yet"; ADR follow-ups: channel bind flow + per-destination privacy rule | closed |
| T-12-26 | Spoofing | high | mitigate | blocking human checkpoint; driver refuses `--real` without `PR_DIGEST_REAL_YES=yes` | closed (by gate; not run) |
| T-12-27 | DoS | high | mitigate | dev bot only; driver refuses `@ulbi12_bot` via `getMe` | closed (by gate; not run) |
| T-12-28 | Info disclosure | high | mitigate | driver prints statuses only; nothing committed | closed (by gate; not run) |
| T-12-29 | Tampering | low | mitigate | smoke on a `mktemp -d` DB with its own env | closed |
| T-12-SC ×7 | Tampering | high | mitigate | no package added or upgraded | closed |

## Accepted risks (correctness trade-offs, recorded in ADR 0030 and 12-REVIEW-FIX.md; not threat rows)

- IN-01 equal-second out-of-order snapshots; IN-02 `ready_at` for first-seen-ready PRs (within the 6 h window); IN-04 a pruned in-flight row counts as sent (only after the job was off > 7 days); WR-02 edge cases of `REVIEW_KNOWN_WINDOW`; a code rollback with 0024 applied merges a waiting digest into a bell digest (harmless).

## Unregistered flags

1. **WARNING (addressed after the audit):** rule 38 says only `queue_publication` queues a publication, but no layering test locked an `OutboundTelegram` write carrying `topic=`/`destination_id=`; a one-writer AST rule is added in `test_layering.py` (`test_only_the_outbox_service_queues_a_publication`, with catch/pass/sees-the-writer cases).
2. Info: no test with a stored PR URL that differs from the org URL (rendering it is impossible by structure; `PrRow` has no `url`).
3. Info: the 12-07 driver prints a single-use 30-minute deep link to the lead's terminal in real mode (accepted by the plan).
4. Info: the runbook's turn-off command names the droplet IP, already in `deploy/README.md` and not in the in-app docs bundle.

## Audit Trail

| Date | Event | By |
|------|-------|----|
| 2026-11-25 | Register authored at plan time (12-01..12-07) | gsd-planner |
| 2026-11-25 | Review fixes WR-01..WR-04, IN-03..IN-07 | gsd-code-fixer |
| 2026-11-25 | Mitigations verified: SECURED, 30/30 closed, 0 open | gsd-security-auditor |
| 2026-11-25 | Flag 1 closed: the publication-queue one-writer rule in test_layering.py | orchestrator |
