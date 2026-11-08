---
phase: 04-github-automation-and-background-worker
plan: 08
subsystem: github-automation
tags: [github, rest, httpx, integrations, reconcile, gh-06, d-22, d-24]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-05/04-06: github_parser PrSnapshot, ReviewFact, CiFact, ActorRef, parse_pull_request/parse_review/parse_check_suite; tests/github_helpers.load_fixture and the real webhook fixtures"
provides:
  - "api/src/integrations/ (outbound clients; only adapters use them)"
  - "integrations.github_client.GitHubClient: maybe(settings), get_pull, list_reviews, check_suites, combined_status, branch_exists, aclose"
  - "Errors: GitHubError (base, .code, .status, .as_app_error()), GitHubUnavailable, GitHubTokenRejected, GitHubForbidden, GitHubRateLimited, GitHubNotFound; InvalidRepoError (ValueError) for a repo/number/sha/ref refused before any request"
  - "github_parser: pr_snapshot_from_rest, review_facts_from_rest(repo, n, reviews, *, pr), ci_facts_from_rest(repo, sha, suites, status)"
  - "Settings.GITHUB_TOKEN (optional, empty default); core.errors.BadGatewayError (502) with codes github_unavailable, github_token_rejected, github_rate_limited"
  - "httpx in the main dependency group"
affects: [04-11, 04-12, 04-14, 04-16, 04-18, reconcile, delivery-sweep, link-pr, org-invites]

actuals:
  tokens: 10700
  tasks: 2
  commits: 4
plan_head_before: 5baa14027453faa209b91fdb3b97da3c05022263
plan_head_after: 1928dc902eeb51a39681a77196ca0e20a53692d1

tech-stack:
  added: []
  patterns:
    - "Outbound client errors carry a stable code plus the HTTP status, never the response body or a header; GitHubError.as_app_error() gives adapters the 502 BadGatewayError in one call"
    - "Every path segment is validated (repo regex, positive int, hex sha) or fully quoted (ref, safe='') before the URL is built; bad input raises InvalidRepoError with zero requests made"
    - "REST → snapshot converters reuse the webhook pydantic models (a REST pull is the webhook pull_request shape), so reconcile feeds the same github_service.apply_* path"
    - "Tests build every client on httpx.MockTransport with a recording handler; none reach the network"

key-files:
  created:
    - api/src/integrations/__init__.py
    - api/src/integrations/github_client.py
    - api/src/tests/test_github_client.py
  modified:
    - api/pyproject.toml
    - api/uv.lock
    - api/src/core/config.py
    - api/src/core/errors.py
    - api/src/services/github_parser.py

key-decisions:
  - "pr_snapshot_from_rest sets sender=None (a REST read has no delivery actor); every other field equals parse_pull_request's snapshot. github_service already treats sender None as 'not a bot edit'"
  - "GitHubForbidden (non-rate-limit 403) maps to the 502 code github_token_rejected: the remedy is the token's permissions, and the plan's code list has no separate forbidden code"
  - "A 403 with a retry-after header counts as GitHubRateLimited too (GitHub's secondary rate limit), alongside 429 and x-ratelimit-remaining: 0"
  - "404/410 raise GitHubNotFound (code github_unavailable) so callers can tell 'gone' from 'down'; branch_exists turns 404 into False. Any other unmapped status, a redirect (follow_redirects=False) or a non-JSON body is GitHubUnavailable"
  - "check_suites returns None only for GitHubForbidden; a rate-limited 403 still raises, so reconcile never mistakes a rate limit for 'no check access'"
  - "ci_facts_from_rest skips suites that have not completed (the webhook path applies only check_suite completed), so a phantom queued suite never pins CI to pending; ties on updated_at go to the higher suite id"
  - "Combined-status facts are one per context from the response's statuses list (matching the per-context status deliveries); total_count == 0 yields none"
  - "review_facts_from_rest skips PENDING reviews (unsubmitted drafts) and reviews by deleted accounts (user null)"
  - "Exception class names follow the plan (no Error suffix) with noqa: N818, since 04-11 onwards import them by these names"

requirements-completed: []

duration: 8min
completed: 2026-11-07
---

# Phase 4 Plan 08: GitHub REST client and REST → snapshot converters Summary

**A read-only httpx GitHub client (token only in the Authorization header, typed errors that never echo the token or body, `maybe()` yielding None without `GITHUB_TOKEN`) plus converters that turn REST pulls, reviews and CI into exactly the snapshots and facts the webhooks produce.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-11-07
- **Completed:** 2026-11-07
- **Tasks:** 2 (each TDD: RED commit, then GREEN)
- **Files modified:** 8

## Accomplishments

- httpx moved from the dev extra to the main dependencies. `uv lock` resolved the same 72 packages: `grep -c '^\[\[package\]\]' api/uv.lock` was **72 before and 72 after**, and httpx is still `0.28.1` with unchanged hashes. The lock diff only moves the httpx entry between dependency groups. `uv lock --locked` passes.
- `GitHubClient` talks only to `https://api.github.com` with `Authorization: Bearer …`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28` and `User-Agent: ulbi-tracker`, a 10 s timeout and no redirects. Creating it sets the httpx logger to WARNING. Its `repr` shows no token.
- Reads for reconcile (D-22): `get_pull`, `list_reviews` (per_page 100), `check_suites` (None on a 403 per RESEARCH A3), `combined_status`, `branch_exists` (200 True, 404 False, ref sent as `feat%2FUL-1-x`). A test pins the public method set, so the client has no write-back methods (GH-06 prohibition).
- Error map: 401 → `GitHubTokenRejected`; 429, or 403 with `x-ratelimit-remaining: 0` or `retry-after` → `GitHubRateLimited`; any other 403 → `GitHubForbidden`; 404/410 → `GitHubNotFound`; 5xx, other statuses, redirects, non-JSON bodies, timeouts and transport errors → `GitHubUnavailable`. Transport errors are raised `from None`. Tests assert that no `str`/`repr`/`args` of an error contains the token or the body.
- Converters: `pr_snapshot_from_rest` equals `parse_pull_request` field for field across 6 real fixtures, except `sender`, which is None for a REST read. `review_facts_from_rest` lowercases the UPPERCASE states and equals `parse_review` for the same review. `ci_facts_from_rest` keeps the latest completed suite per `app.slug`, equals `parse_check_suite` for the same suite, and ignores a combined status with `total_count == 0`.

## Task Commits

1. **Task 1 (tracer): a server token reads a PR into the webhook snapshot**
   - RED `3713441` test(04-08): a server token must read a pull request into the webhook snapshot, never leaking (RED)
   - GREEN `2f74eb8` feat(04-08): with a server token the tracker reads a pull request into the webhook snapshot
   - Tracer gate: auto mode re-ran the full `<verify>` (lock, the three listed test files, full suite, ruff) and it passed before expansion.
2. **Task 2: reviews, CI, branch existence, fine-grained token limits**
   - RED `314e05d` test(04-08): the client must read reviews, CI and branch existence and cope with token limits (RED)
   - GREEN `1928dc9` feat(04-08): the client reads reviews, CI and branch existence and copes with fine-grained token limits

## TDD Gate Compliance

Both tasks went RED → GREEN. Each RED commit failed at collection with an ImportError for the not-yet-written symbols (`src.integrations.github_client` for Task 1; `ci_facts_from_rest` / `review_facts_from_rest` for Task 2). Each GREEN commit made every test pass. No refactor commit was needed.

## Verification

- `test_github_client.py`: **90 passed**. With `test_github_parser.py`: 210 passed. With `test_settings_guard.py` (Task 1 verify): 189 passed at that point.
- Full backend suite: **1591 passed** (1559 after Task 1), 4 pre-existing warnings.
- `uvx ruff@0.17.2 check .`: all checks passed. `format --check`: 169 files already formatted.
- `uv lock --locked`: passes, 72 packages.
- Acceptance greps: `X-GitHub-Api-Version` is present in `github_client.py`. No httpx import exists in `src/services`, `src/core` or `src/api`. The write-back method grep prints nothing. All four Task 2 client methods and both converters exist.
- No route or schema changed, so no OpenAPI export or codegen was needed. The UI was not touched.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `review_facts_from_rest` takes a keyword `pr=`**
- **Found during:** Task 2
- **Issue:** `ReviewFact.pr` is required: `apply_parsed` applies the embedded PR before the review so that a review arriving first still links. REST reviews embed no PR, so the plan's signature `(repo, n, reviews)` could not build a valid `ReviewFact`.
- **Fix:** The signature is `review_facts_from_rest(repo, n, reviews, *, pr)`. Reconcile always has the snapshot from `get_pull` + `pr_snapshot_from_rest`.
- **Files:** api/src/services/github_parser.py
- **Commit:** 1928dc9

**2. [Rule 2 - Missing critical] More path-safety checks and error cases**
- **Found during:** Tasks 1 and 2
- **Issue:** The plan's `_REPO_RE` accepts `owner/..` and `owner/.`. Shas and PR numbers had no validation. A secondary rate limit (403 + `retry-after`) would have been reported as `GitHubForbidden`.
- **Fix:** The client now rejects `.` and `..` repo names, requires positive int PR numbers (bools refused), 7–64 hex shas, and refs that are not `.`/`..`/empty, over 255 characters or contain control characters. Refs are fully quoted with `safe=""`. A 403 with `retry-after` is `GitHubRateLimited`. It also gained `GitHubNotFound` for 404/410 and `follow_redirects=False`.
- **Files:** api/src/integrations/github_client.py
- **Commits:** 2f74eb8, 1928dc9

**3. [Rule 3 - Blocking] ruff N818 on the plan's exception names**
- **Issue:** ruff's `N` rule set wants an `Error` suffix. Later plans import `GitHubTokenRejected` and the others by the names this plan fixed.
- **Fix:** Kept the names and added `# noqa: N818 (names fixed by the phase plan)` on the five classes.
- **Commit:** 2f74eb8

## Threat Flags

None. The only new surface is outbound calls to api.github.com, which T-04-22, T-04-28 and T-04-SC in the plan's threat model already cover. All three mitigations are implemented and tested.

## Known Stubs

None. Nothing calls the client yet: 04-11 (resync one), 04-12 (resync all, sweep), 04-14 (`link_pr`) and 04-16 (invites) are its first users, as planned.

## Next Phase Readiness

- 04-11/04-12 can open `async with GitHubClient.maybe(settings) as gh:`. With `gh is None` they recompute only. Otherwise they fetch outside any transaction and feed `pr_snapshot_from_rest` / `review_facts_from_rest(..., pr=snap)` / `ci_facts_from_rest` into the existing `apply_pr_snapshot` / `apply_review_fact` / `apply_ci_fact`. Errors become a 502 with `err.as_app_error()`.
- 04-12 adds `list_open_pulls`, hook deliveries and redelivery attempts. 04-16 adds the invite endpoints. Each must extend the pinned public-method set in `test_the_client_has_no_write_back_methods`.

## Self-Check: PASSED
