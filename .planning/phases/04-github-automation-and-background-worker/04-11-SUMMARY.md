---
phase: 04-github-automation-and-background-worker
plan: 11
subsystem: github-automation
tags: [github, reconcile, resync, worker, runners, gh-06, d-22, d-24, pitfall-8]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-08: GitHubClient (maybe, get_pull, list_reviews, check_suites None on 403, combined_status, branch_exists), error classes, BadGatewayError; github_parser.*_from_rest converters"
  - phase: 04-github-automation-and-background-worker
    provides: "04-05/04-06: apply_pr_snapshot, apply_branch_snapshot, apply_ci_fact, apply_review_fact, recompute, desired_status, resolve_actor"
provides:
  - "POST /api/v1/github/resync {ticket?} (lead only, handler resync_github) → ResyncResponse {mode, tickets_checked, tickets_moved, tickets_failed, incomplete, moved[{key, from_status, to_status}], held[{key, status}]}"
  - "api.v1.github.github_client(): the server client factory (tests swap it for a MockTransport client)"
  - "worker/runners.py: reconcile(session_factory, *, actor, ticket_ref, client, now, budget_seconds=40, concurrency=4) -> ReconcileResult; fetch_pr(client, repo, number) -> PrSnapshot"
  - "github_service: reconcile_scope (require_lead first) -> ReconcileScope{tickets, repos, single}; recompute_stored; apply_reconciled; TicketOutcome; FetchedTicket/FetchedPr/FetchedBranch; ScopeTicket/ScopePr/ScopeBranch; RECONCILE_EXTRA; unguarded_target (pure)"
  - "apply_pr_snapshot / apply_branch_snapshot gain source= (link source for new rows) and event_extra= (merged into STATUS_CHANGE payloads)"
  - "Generated hook useResyncGithubMutation; schemas ResyncRequest, ResyncMove, ResyncHeld, ResyncResponse"
affects: [04-12, 04-13, 04-14, resync-all, cli-github-reconcile, nightly-reconcile, link-pr, development-panel]

actuals:
  tokens: 17900
  tasks: 2
  commits: 3
plan_head_before: 431b669171a92d21899d13d34de526d80866cfa8
plan_head_after: 1a9aa718e273790edc9db612d3f69d8362482b6f

tech-stack:
  added: []
  patterns:
    - "Runner shape: scope in one short session (commit) → network with no session open (Semaphore-bounded, each PR/branch fetched once per run) → one fresh session + commit per ticket"
    - "REST adapters that reach GitHub commit their auth transaction first (await db.commit()) before awaiting the network"
    - "Reconcile reuses the webhook apply_* path; moves carry {source: github, via: reconcile} and are credited to the driving link's author, never the lead"
    - "Protected-ticket reporting uses the pure unguarded_target (desired_status rules 1-4 without guards)"

key-files:
  created:
    - api/src/worker/runners.py
    - api/src/tests/test_github_reconcile.py
  modified:
    - api/src/services/github_service.py
    - api/src/schemas/github.py
    - api/src/schemas/__init__.py
    - api/src/api/v1/github.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "04-11: the LEAD_ONLY_REST matrix entry is POST /github/resync with {} (resync all), not {ticket: UL-1}: the matrix DB has no tickets, so a named UL-1 is 404 and fails the lead case's < 400 check; {} recomputes nothing and is harmless"
  - "04-11: a named ticket is always checked whatever its status or links (a DONE ticket can still report held); resync all selects tickets with any link whose status is not DONE or WONTFIX"
  - "04-11: held = the status is protected (BLOCKED, WONTFIX, IDEA, DONE) and the unguarded target differs from it; forward-only refusals of unprotected tickets are not 'held'"
  - "04-11: recompute-only moves are credited to the author of the driving link that produces the target (merged-default PR for DONE; ready, then merged-other PR for IN_REVIEW; draft, closed PR, then branch for IN_PROGRESS; newest wins), resolved without capturing an unmapped account; unknown author → github system user"
  - "04-11: fetched mode fetches the whole scope before any write, so a rejected token (401) anywhere aborts resync-all with nothing changed; other GitHub errors count the ticket as failed; a one-ticket scope raises its first error (502), nothing written"
  - "04-11: a 404 PR is GitHubNotFound → 502 github_unavailable (04-08's mapping); a 403 that is not a rate limit (GitHubForbidden) → github_token_rejected, as 04-08 decided"
  - "04-11: refetched branches go through apply_branch_snapshot only when their existence differs from the stored state; the snapshot borrows the stored pusher, sha and flags, empty keys (no new links), updated_at = now"
  - "04-11: stored values the client refuses as paths (InvalidRepoError) skip that PR/branch and keep the stored state instead of failing the ticket"

requirements-completed: []

duration: 11min
completed: 2026-11-07
---

# Phase 4 Plan 11: Resync one ticket (recompute-only and fetched) Summary

**A lead's `POST /github/resync` recomputes a ticket from stored snapshots, or with a server token refetches its PRs, reviews, CI and branches with no database session open, applies them through the webhook `apply_*` path one short transaction per ticket, and reports `moved` / `held` with stable 502 codes for GitHub failures.**

## Performance

- **Duration:** ~11 min
- **Started:** 2026-11-07
- **Completed:** 2026-11-07
- **Tasks:** 2 (Task 1 tracer; Task 2 TDD RED → GREEN)
- **Files modified:** 9

## Accomplishments

- `POST /api/v1/github/resync {ticket?}`. The handler calls `await db.commit()` first, which ends the auth transaction (Pitfall 8). It then runs `runners.reconcile(SessionLocal, …)` inside `github_client()` (= `GitHubClient.maybe(settings)`). `require_lead` runs first in `github_service.reconcile_scope`, so a member gets 403 for a missing or malformed ticket too. A lead gets 422 `invalid_ticket_key` for a malformed key and 404 `not_found` for a missing ticket. A `ticket` over 32 characters is a 422 request error.
- **Recompute-only (no `GITHUB_TOKEN`):** `recompute_stored` recomputes from stored links. The move goes through `recompute` → `ticket_service.update_ticket` with `{source: "github", via: "reconcile"}`, credited to the driving PR's author. Protected tickets are reported as `held`. A second run moves nothing.
- **Fetched (token):** each PR gets `get_pull`, `list_reviews`, `check_suites` and `combined_status` for the head sha. Each branch gets `branch_exists`. All of this happens with no session open, under `asyncio.Semaphore(concurrency)`, and each PR or branch is fetched once per run. `apply_reconciled` then applies the snapshots through `apply_pr_snapshot` (credited to the author, new links `source: reconcile`), `apply_review_fact` (credited to the reviewer), `apply_ci_fact` and `apply_branch_snapshot`. Finally it settles the ticket.
- Closed unmerged: the stored-vs-fetched open → closed transition sets `closed_unmerged_now` inside `apply_pr_snapshot`, so IN_REVIEW → IN_PROGRESS happens in this unit.
- When check suites return 403, `ci_facts_from_rest` gets `suites=None`. The stored `by_app` entries stay and the CI state is kept (RESEARCH A3).
- Error mapping in the route: `GitHubError.as_app_error()` raised `from None`. 401 → `github_token_rejected`; 429 or 403 rate limit → `github_rate_limited`; 5xx, timeout or transport error → `github_unavailable`. The detail text is fixed; tests assert that neither the token nor GitHub's body appears in the response.
- `desired_status` is split into the pure `unguarded_target` plus guards. Behaviour is unchanged: all 1657 tests pass, including `test_github_recompute.py`.

## Task Commits

1. **Task 1 (tracer): lead resyncs one ticket from stored data.** `b1d6a03` feat(04-11): a lead resyncs one ticket and the tracker brings it in line with the GitHub data it already has
   - Tracer gate (interactive, end-of-phase, automated-only verify): re-ran the `<verify>` commands (the three listed test files, the full suite, ruff, export, codegen, build) and they passed before expansion.
2. **Task 2 (TDD): refetch from GitHub without holding the database.**
   - RED `2e7bc18` test(04-11): with a server token the resync must refetch PRs, reviews, CI and branches without holding the database (RED)
   - GREEN `1a9aa71` feat(04-11): with a server token the resync refetches the ticket's PRs, reviews, CI and branches from GitHub without holding the database

## TDD Gate Compliance

Task 2 went RED → GREEN. In the RED commit, 14 of 24 tests failed for the intended reasons: `mode` stayed `recompute_only`, there was no 502, `runners.fetch_pr` did not exist, and the slow-GitHub task finished at once because nothing fetched. The 10 Task 1 tests passed. After GREEN all 24 pass. One RED expectation was wrong: `fetch_pr` on a 404 raises `GitHubNotFound`, not `GitHubUnavailable`. I fixed it in the GREEN commit to match 04-08's error classes; the code is still `github_unavailable`. No refactor commit.

## Verification

- `test_github_reconcile.py`: **24 passed**, made up of:
  - recompute-only: missed move, idempotency, unmapped author, held, not-held DONE, no links, resync all scope, member 403, 422/404, 401 without a session;
  - fetched: draft → ready → IN_REVIEW credited to the author, then a second run with no new STATUS_CHANGE; closed unmerged → IN_PROGRESS; reviews and CI refetched; check suites 403 keeps CI; a deleted branch shows as deleted;
  - five error codes, each changing nothing;
  - resync all: a failed ticket is counted; a rejected token changes nothing;
  - `fetch_pr`;
  - the slow-transport test: on the two-engine `file_db`, a second session's write commits in under 1 s while the fake GitHub sleeps 3 s.
- With `test_github_client.py`: 114 passed. `test_authz_matrix.py` and `test_forced_change.py` pick up the new route; the forced-change matrix is derived from `app.routes`.
- Full backend suite: **1657 passed** (1643 after Task 1), 4 pre-existing warnings. `uvx ruff@0.17.2 check .` passes and `format --check` reports 173 files formatted.
- UI: vitest **652 passed** (71 files); ESLint clean; `npm --prefix ui run build` passes. Export and codegen are committed, and re-running them leaves `api/openapi.json` and `ui/src/shared/api/generated/` unchanged. `useResyncGithubMutation` is generated.
- Acceptance greps: no httpx import in `github_service.py` or `api/v1/github.py`. `Semaphore`, `async def fetch_pr`, `async def apply_reconciled`, the three error codes and the `require_lead` in `reconcile_scope` are all present.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The authz-matrix lead case uses `{}` rather than `{"ticket": "UL-1"}`**
- **Found during:** Task 1
- **Issue:** `test_lead_is_allowed_on_rest` requires a status below 400. The matrix DB has no tickets, so `UL-1` returns 404 and the case would fail.
- **Fix:** The entry is `("POST", "/api/v1/github/resync", {})`, which resyncs all open linked tickets: none exist, there is no token, so nothing is written. The member 403 for a missing or malformed ticket is covered in `test_github_reconcile.py`.
- **Commit:** b1d6a03

**2. [Rule 3 - Blocking] `apply_pr_snapshot` / `apply_branch_snapshot` gained `source=` and `event_extra=`**
- **Issue:** Both hard-coded `source="webhook"` and the webhook extra. The plan requires `source="reconcile"` and `via: reconcile` on reconcile moves.
- **Fix:** The new keyword parameters default to the old behaviour, so the webhook path is unchanged.
- **Commit:** b1d6a03

**3. [Rule 2 - Missing critical] Path-unsafe stored values and unreadable GitHub answers**
- **Issue:** The plan does not say what happens when the client refuses a stored repo, ref or sha (`InvalidRepoError`), or when GitHub returns a shape the parser rejects.
- **Fix:** An `InvalidRepoError` skips that PR or branch and keeps the stored state. A parser `ValueError` becomes `GitHubUnavailable`, which surfaces as 502 `github_unavailable`, raised `from None` so no body is echoed.
- **Commit:** 1a9aa71

## Threat Flags

None. The only new surface is the lead-only resync route and its outbound reads. T-04-24 (no transaction during network; slow-transport test), T-04-26 (`require_lead` first in the service plus the matrix entry) and T-04-SC (no package added) are implemented as planned.

## Known Stubs

None. `incomplete` and `tickets_failed` already work in the runner. 04-12 adds the open-PR discovery per repo, the CLI `github-reconcile` and the nightly job, and confirms the resync-all budget and counting.

## Next Phase Readiness

- 04-12: call `runners.reconcile(SessionLocal, actor=SYSTEM, ticket_ref=None, client=gh)` from the CLI and the nightly job. To discover PRs whose `opened` delivery was lost, extend `_Fetcher` with `list_open_pulls` per `scope.repos`.
- 04-13: the UI `ResyncTicketButton` / `ResyncAllButton` use `useResyncGithubMutation`. Toasts by outcome: `moved` non-empty → moved; `mode == recompute_only` → info; `held` non-empty → append the protected-status sentence; else "already up to date". `github_rate_limited` needs a line in the copy map, since the UI-SPEC lists only `github_unavailable` and `github_token_rejected`.
- 04-14: `link_pr` can use `runners.fetch_pr(client, repo, number)` after its auth session is closed.

## Self-Check: PASSED
