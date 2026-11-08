---
phase: 04-github-automation-and-background-worker
critical_total: 1
warning_total: 27
critical_fixed: 1
warning_fixed: 27
open: 0
---

# Phase 4 review disposition

Two review iterations over the phase's source diff, every Critical and Warning fixed with a regression test where testable.

## R1 — 4 lanes over `git diff 9d1378d..HEAD` (0 critical, 21 warning, 32 info)

| Lane | Findings | Disposition | Fix report |
|------|----------|-------------|------------|
| engine | WR-01..WR-07 | fixed (CI backfill from stored deliveries, `none` until CI for a new head, leading-zero key guard, sweep stops on permanent refusals + cap, repo_visible on branch 404, SIGTERM cancels network jobs, real finish time) | [04-REVIEW-FIX-engine.md](04-REVIEW-FIX-engine.md) |
| engine | IN-03, IN-05 | fixed (sanitised job errors, report key crash) | same |
| surface | WR-01..WR-06 | fixed (secret preflight, release recorded after migrate, nginx/ui restart rule, rollback recipe, `pr_not_found` 404, invite catch-all) + orchestrator addition: **migrate runs as its own step before `up`** | [04-REVIEW-FIX-surface.md](04-REVIEW-FIX-surface.md) |
| surface | IN-02, IN-03, IN-04, IN-07 | fixed | same |
| ui1 | WR-01..WR-03, IN-01, IN-05 | fixed (resync/map/handle cache tags, visually-hidden tag text, guarded tags, single confirm) | [04-REVIEW-FIX-ui.md](04-REVIEW-FIX-ui.md) |
| ui2 | WR-01..WR-05, IN-01, IN-02, IN-04 | fixed (incomplete resync warning, last_tick_ok, live region, refetch on focus, branch ellipsis, test moved to app/, bell link regex, auth refetch) | same |

## R2 — re-review of the fix diff `b956f49..HEAD` (1 critical, 6 warning, 13 info)

| Lane | Findings | Disposition | Fix report |
|------|----------|-------------|------------|
| ui | CR-01 (state tag overlapped long titles — regression from ui2 WR-05), WR-01..WR-03, IN-01, IN-04 | fixed (fixed tag slot measured in Chrome, single screen-reader reading, cancel-during-run guard, Status refetchOnFocus, UI-SPEC updated) | [04-REVIEW-FIX-R2-ui.md](04-REVIEW-FIX-R2-ui.md) |
| api | WR-01..WR-03, IN-02, IN-03, IN-05, IN-07 | fixed (CI event baseline order-independent + shuffle test compares events/notifications, `replace_ci` newest-wins, rollback chained, per-call 404s keep the PR, safe traceback logging, compose-like secret parsing) | [04-REVIEW-FIX-R2-api.md](04-REVIEW-FIX-R2-api.md) |

No R3: the R2 fix diff is small and every change carries a test that fails on the pre-fix code.

## Behaviour decisions made by the fixers (recorded in 04-CONTEXT.md)

- A new PR head shows no CI state until a result arrives (GitHub Actions on a repo hook only sends completed suites), instead of "CI pending".
- `replace_ci` (resync) keeps stored CI newer than the fetch; stored CI facts older than GitHub's complete answer are not re-applied.
- `link_pr` answers 404 `pr_not_found` for a PR GitHub reports missing (with a token).
- Deploy: the migration runs before the stack is replaced; `current`/`release.env` switch right after a successful migration; a short gap remains while `up` swaps containers. Every migration must be compatible with the previous release's code.

## Deferred Info (not fixed, by design)

engine IN-01, IN-02, IN-04, IN-06, IN-07, IN-08 · surface IN-01, IN-05, IN-06, IN-08, IN-09 · ui1 IN-02, IN-03, IN-04, IN-06 · ui2 IN-03, IN-05, IN-06, IN-07, IN-08, IN-09 · R2 ui IN-02, IN-03, IN-05 · R2 api IN-01 (needs migration 0013), IN-04, IN-06, IN-08 (old release briefly shows the `github` user during the 0012 deploy window — accepted, seconds). Each is described in its lane's review file.
