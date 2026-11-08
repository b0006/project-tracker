---
phase: 04-github-automation-and-background-worker
plan: 07
subsystem: github-automation
tags: [github, rest, development, pr-summary, contract, codegen, gh-05, d-25]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-06: TicketGitLink snapshots kept current by every handled event (PR, branch, CI, review), resolve_actor identity rules"
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: ticket_git_links, users.github_login / github_user_id / is_system"
provides:
  - "GET /api/v1/tickets/{ticket_ref}/development (handler get_ticket_development, tag github), any signed-in user"
  - "api/v1/github.py: the router the later /github/* lead routes join"
  - "schemas/github.py: GitAuthor, DevPullRequest, DevBranch, DevelopmentResponse, PrSummary (+ PrState, ReviewState, CiState, LinkSource literals)"
  - "github_service: development, DevelopmentView, pr_summaries, branch_url, merged_into_default"
  - "TicketResponse.pr: PrSummary | None on every REST ticket row (list, board, detail, create, patch, dashboard, cycle detail, unassigned, take)"
  - "Generated client: tag github, useGetTicketDevelopmentQuery, types DevelopmentResponse, DevPullRequest, DevBranch, GitAuthor, PrSummary"
affects: [04-13, 04-14, 04-15, development-panel, pr-badge, mcp-ticket-dev-status]

actuals:
  tokens: 14000
  tasks: 2
  commits: 3
plan_head_before: e9238e4ed765687671cbfd59f3be371e6a6ae0f2
plan_head_after: 424fe9169016553c15f1f2150d36a9e4d32d9d71

tech-stack:
  added: []
  patterns:
    - "Read-side GitHub functions build pydantic rows directly (DevelopmentView holds DevPullRequest/DevBranch), so REST now and MCP ticket_dev_status (04-14) share one ordering and one author mapping"
    - "Page-level batching: tickets_to_responses makes one ticket_cycle_info call and one pr_summaries query per list; single tickets go through the same path"
    - "SQL counter test: an engine.sync_engine before_cursor_execute listener counts statements touching a table"

key-files:
  created:
    - api/src/schemas/github.py
    - api/src/api/v1/github.py
    - api/src/tests/test_github_development.py
  modified:
    - api/src/schemas/__init__.py
    - api/src/schemas/ticket.py
    - api/src/api/v1/__init__.py
    - api/src/api/v1/ticket_responses.py
    - api/src/services/github_service.py
    - ui/openapi-config.mjs
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Development order (Edge 13): PRs by (not drives, ready open < draft < merged < closed < unknown, newest gh_updated_at first, PR number ascending, repo, row id); branches by (not drives, deleted after existing, ref, repo, row id). Branches sort by name, not newest first: the edge row wins over UI-SPEC U3 as the plan flags"
  - "A branch is hidden when any listed PR (driving or not, any state) has the same repo + head ref"
  - "Author mapping mirrors resolve_actor: a bound github_user_id wins; else a case-insensitive github_login match only for a user with no id bound (or a link with no id); the system user is never matched. Deactivated teammates still show their name (display, not credit)"
  - "merged_into_default uses exactly the desired_status test (state merged and base_ref == default_branch), so the Development row and the status rule can never disagree"
  - "PrSummary counts and ranks driving, non-revert PRs in a known state (open/closed/merged); unknown-state rows are ignored like desired_status ignores them. A merge into develop shows state merged on the badge (only the Development row says where it went)"
  - "Summary ties: newest update, then lower PR number, then repo"
  - "review_state / ci_state / review / ci are typed as Literals (the DB check-constraint values) instead of bare str, so the generated TS types are unions the 04-13/04-15 tags can switch on exhaustively"
  - "Branch url is built as https://github.com/{repo}/tree/{ref} with urllib quote(safe='/'), so '#', '?' or spaces in a ref can never leave the path (T-04-18); PR url is the snapshot's html_url"
  - "The development handler does not run cycle_service.ensure_current (the response carries no cycle data) but still commits, like every ticket read"
  - "Commits go straight to main as the orchestrator instructed (branching_strategy none, the project's established flow), although gsd-tools reports main as protected"

patterns-established:
  - "New REST ticket-row fields are added once in ticket_responses.tickets_to_responses with one batched query per page"

requirements-completed: []  # GH-05 spans 04-13/04-14/04-15; the orchestrator ticks it at phase close
requirements-advanced: [GH-05]

coverage:
  - id: D1
    description: "Edge 13: server-defined, reload-stable order of PRs (driving ready/draft/merged/closed, newest first, ties by number, then linked-only) and branches (driving, existing, name); a PR head branch is not repeated"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_the_development_order_is_server_defined_and_stable"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every PR field; Edge 11 merged into main vs develop (merged_into_default false with base_ref develop); revert is linked-only"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_a_pr_row_carries_every_field"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_one_driving_and_one_linked_only_pr_list_driving_first"
        status: pass
    human_judgment: false
  - id: D3
    description: "Edge 12: no links → empty lists; a bare PR has review none and CI none; no driving PR → pr null on rows"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_a_ticket_without_links_is_empty_and_a_bare_pr_has_no_review_or_ci"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_every_rest_ticket_route_carries_the_pr_summary"
        status: pass
    human_judgment: false
  - id: D4
    description: "Authors mapped by bound id (survives a rename), then by an unbound case-insensitive login; a login held by a user bound to another id is not mapped"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_authors_are_mapped_by_bound_id_then_unbound_login"
        status: pass
    human_judgment: false
  - id: D5
    description: "Ref forms UL-n, ul-n, n, #n; malformed 422 invalid_ticket_key; missing 404 not_found; unauthenticated 401; branch url escaping"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_every_ticket_ref_form_works"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_a_malformed_ref_is_422_and_a_missing_ticket_404"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_a_branch_row_links_to_github_with_an_escaped_ref"
        status: pass
    human_judgment: false
  - id: D6
    description: "PR summary ranking matrix (merged+open → merged count 2; ready+draft → open; draft; closed; develop merge → merged; linked-only/revert/unknown/none → absent) and tie-breaks"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_the_summary_is_the_most_advanced_driving_pr"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_ties_go_to_the_newest_update_then_the_lower_number"
        status: pass
    human_judgment: false
  - id: D7
    description: "pr on GET /tickets, the board (view=active&cycle=current), GET/PATCH /tickets/{ref}, dashboard, cycle detail, unassigned and take; one ticket_git_links query for a 20-ticket page (T-04-21)"
    requirement: GH-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_every_rest_ticket_route_carries_the_pr_summary"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_github_development.py#test_a_page_of_twenty_tickets_reads_the_links_once"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-11-08
---

# Phase 4 Plan 07: Development Data and PR Summaries over REST Summary

**Any signed-in teammate can now ask a ticket for its branches and pull requests: `GET /tickets/{ref}/development` returns them from the stored GitHub snapshots, in one server-defined order that does not change between reloads. Every REST ticket row also carries `pr = {count, state, review, ci}`, the most advanced driving PR, at the cost of one extra query per page. The `github` tag is code-generated, so the UI has `useGetTicketDevelopmentQuery` and the `PrSummary` type.**

## Performance

- **Duration:** about 8 min (03:37 to 03:45 UTC)
- **Tasks:** 2 of 2
- **Files:** 11 changed (3 new, 8 modified, counting the export and the generated client)

## Accomplishments

- **Route.** `GET /api/v1/tickets/{ticket_ref}/development` (`get_ticket_development`, tag `github`). It uses `get_current_user`, resolves the ref through `ticket_service.get_ticket_by_ref` (`UL-42`, `ul-42`, `42`, `#42`; 422 `invalid_ticket_key`, 404 `not_found`), calls `github_service.development` and commits. It is registered without a prefix in `api/v1/__init__.py`; the later `/github/*` lead routes join the same router.
- **Order (Edge 13).**
  - PRs: driving ones first, then linked-only. Within each group: ready open, then draft, merged, closed (and `unknown` last), newest GitHub update first, then by PR number.
  - Branches: driving before linked-only, existing before deleted, then by name.
  - A branch that is the head of a listed PR is not repeated.
- **Rows.**
  - Each PR row has: `id, repo, repo_name, number, title, url, state, draft, head_ref, base_ref, default_branch, merged_into_default, review_state, ci_state, is_revert, drives, source, author, updated_at`.
  - Each branch row has: `id, repo, repo_name, ref, url, exists, drives, author, updated_at`.
  - `author` is `{login, user_id, name}`. Authors are mapped to teammates in one users query.
  - A branch's `url` is built and escaped on the server. A PR's `url` is GitHub's `html_url`.
- **Summary.** `github_service.pr_summaries(db, ids)` makes one query over the driving, non-revert PR rows of the whole page and picks merged > open ready > draft > closed, taking review and CI from the chosen PR. `TicketResponse.pr` is filled by `tickets_to_responses` next to `ticket_cycle_info`, so the list, board, detail, create, patch, dashboard, cycle detail, unassigned and take responses all carry it.
- **Contract.** `'github'` is added to `filterEndpoints` in `ui/openapi-config.mjs`, with the collision note. The generated `addTagTypes` gained `"github"` on its own. The export and codegen are committed, and re-running them gives no diff.

## Task Commits

1. **Task 1 (tracer): read a ticket's branches and PRs over REST, in a stable order.** `7c6ea79` (feat). Tracer gate: the task's `<verify>` (the listed suites, the full suite, ruff, export, codegen and build) was green before Task 2.
2. **Task 2 (tdd): every ticket row carries its PR summary.**
   - RED: `41cba48` (test). 2 of the new tests failed with `KeyError: 'pr'`.
   - GREEN: `424fe91` (feat).

## TDD Gate Compliance

- **RED** `41cba48`: the route-matrix test and the SQL-counter test failed on the missing `pr` field.
- **GREEN** `424fe91`: all 16 tests in the module pass.
- The two `pr_summaries` ranking tests passed already at RED. The function was written in Task 1 together with `development` (see Deviation 1), so only the `TicketResponse.pr` behaviour had a real RED. No refactor commit was needed.

## Verification

- Backend: `pytest -q` **1499 passed** (4 warnings, all from before this plan). That includes `test_github_development.py` (16 tests), `test_forced_change.py` and `test_authz_matrix.py`; the forced-change matrix picks up the new route on its own. `test_phase2.py` and `test_cycles.py` also pass.
- `ruff@0.17.2 check` and `format --check` are clean (166 files).
- UI: vitest **636 passed**; ESLint is clean; `npm run build` passes (`tsc -b` and `vite build`).
- Contract: running the export and codegen again leaves `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/` clean.
- Acceptance greps all match:
  - `"/tickets/{ticket_ref}/development"` in `api/v1/github.py`;
  - `github.router` in `api/v1/__init__.py`;
  - `'github'` in `openapi-config.mjs`;
  - `"github"`, `useGetTicketDevelopmentQuery` and `PrSummary` in `trackerApi.ts`;
  - `pr_summaries` in `ticket_responses.py`;
  - `pr: PrSummary | None` in `schemas/ticket.py`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Plan detail] `pr_summaries` landed in Task 1**
- **Found during:** Task 1
- **Issue:** `development` and `pr_summaries` share the PR state ranking helpers, so both were written in the same service section and committed in `7c6ea79`. Task 2 only added the `TicketResponse.pr` wiring.
- **Impact:** for the summary ranking, the Task 2 RED commit has no failing evidence. It does have failing evidence for the row field and the query count.

**2. [Rule 2 - Security] Branch URLs are escaped**
- **Issue:** the plan writes `https://github.com/{repo}/tree/{ref}` literally. A ref containing `#`, `?` or a space would change where the link points.
- **Fix:** the repo and ref go through `quote(..., safe='/')`. A test covers it.
- **Commit:** 7c6ea79

**3. [Plan detail] Typed literals instead of `str`**
- `review_state`/`review` and `ci_state`/`ci` use the DB check-constraint values as `Literal`s, and `source` is a `Literal` too. The generated TypeScript types are therefore unions. Every value the database allows still validates.

**4. [Plan detail] `unknown`-state PRs**
- `DevPullRequest.state` allows `unknown`, which sorts last within its group. `PrSummary` ignores `unknown` rows, as `desired_status` does. A ticket whose only driving PR is `unknown` has `pr: null`.

**Total deviations:** 4 (1 security hardening, 3 plan details). **Impact:** the interfaces are as planned, plus the public helpers `branch_url` and `merged_into_default`.

## Known Stubs

None. The UI that consumes this data is in 04-13 (the panel) and 04-15 (the badges). The MCP tool `ticket_dev_status` is in 04-14 and reuses `github_service.development`.

## Threat Flags

None new. The new route reads stored text only and is covered by T-04-18: text out, the server builds or escapes the URLs, and the UI applies `safeGithubUrl` from 04-13 on. T-04-21 (N+1 queries) is mitigated and tested with the SQL counter. No packages were added (T-04-SC).

## Next Phase Readiness

- **04-13 (Development panel):** use `useGetTicketDevelopmentQuery({ticketRef})`. The server already orders the rows, so render them as returned. Use `merged_into_default === false && state === 'merged'` for the "Merged into {base_ref}" tag. `author.user_id` null means unmapped, so show `@login`. Add `'github'` / `TicketDevelopment` to `rtkApi.tagTypes` as the plan says.
- **04-14 (MCP):** `ticket_dev_status` can serialize `github_service.development(db, ticket)` and wrap `title`, `head_ref`, `ref` and `author.login` with `untrusted()`.
- **04-15 (badges):** `ticket.pr` is either missing/null (render nothing) or `{count, state: open|draft|merged|closed, review, ci}`. The hand-written `Ticket` type in `entities/Ticket/model/types.ts` needs a `pr` field, which this plan did not add (no UI code).

## Self-Check: PASSED

- All 11 files listed in key-files exist.
- Commits 7c6ea79, 41cba48 and 424fe91 are in HEAD's history.
