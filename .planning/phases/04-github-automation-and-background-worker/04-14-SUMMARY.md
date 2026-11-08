---
phase: 04-github-automation-and-background-worker
plan: 14
subsystem: mcp
tags: [mcp, github, link_pr, ticket_dev_status, untrusted, ssrf, gh-05, d-25, d-29]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-07: github_service.development, pr_summaries; 04-05/04-06: apply_pr_snapshot keeps manual rows; 04-08: GitHubClient.maybe + error classes; 04-11: runners.fetch_pr"
provides:
  - "MCP ticket_dev_status(ticket): read-only, the REST Development fields with title, head_ref, base_ref, default_branch, branch ref and author.login wrapped by untrusted()"
  - "MCP link_pr(ticket, url, confirm=False): preview by default; confirm stores one manual link + one GIT_LINK linked_manually event; no recompute"
  - "github_keys.PR_URL_RE, parse_pr_url(url, *, org) -> (repo_full_name, number) | None"
  - "github_service.link_pr(db, *, actor, ticket, repo, number, snapshot, confirm, now) -> LinkPreview; github_service.pr_url(repo, n)"
  - "serializers._ticket_brief(t, info, pr=...): `pr` on MCP list_tickets / board rows (key absent when not given)"
  - "mcp_server.tools.github.github_client() seam (tests patch it with a MockTransport client)"
  - "MCP surface final at 25 tools (test_mcp.py locks the names and the exact count)"
affects: [04-15, 04-16, mcp-setup-doc, claude-md-mcp-count, architecture-doc]

actuals:
  tokens: 18400
  tasks: 3
  commits: 5
plan_head_before: 985d7c49d5b02a2fd7c576e01458ddacac3f7196
plan_head_after: ac5d1bf2080873a8dac23517ff744e8929815f64

tech-stack:
  added: []
  patterns:
    - "MCP tool that needs GitHub: session 1 (`_actor` first, lookups, validation, commit), fetch with no session open, session 2 (`_actor` again, write, commit)"
    - "Strict URL parser that never yields a URL to fetch, only path parts for the fixed api.github.com base (`\\Z`, not `$`, against a trailing newline)"
    - "Optional row field via a sentinel (`_UNSET`): rows built without the batched summary have no `pr` key instead of a misleading null"

key-files:
  created:
    - api/src/mcp_server/tools/github.py
    - api/src/tests/test_mcp_github.py
  modified:
    - api/src/core/github_keys.py
    - api/src/services/github_service.py
    - api/src/mcp_server/__init__.py
    - api/src/mcp_server/tools/__init__.py
    - api/src/mcp_server/server.py
    - api/src/mcp_server/serializers.py
    - api/src/mcp_server/tools/tickets.py
    - api/src/tests/test_mcp.py
    - api/src/tests/test_forced_change.py
    - api/src/tests/test_mcp_setup_doc.py
    - _docs/MCP-SETUP.md

key-decisions:
  - "ticket_dev_status also wraps base_ref and default_branch (branch names are org-member input, like head_ref); author.name (a teammate's tracker name) stays plain, as everywhere"
  - "ticket_dev_status is read-only, so it joins the guide's autoApprove/alwaysAllow arrays and AUTO_APPROVE_OK; link_pr is in neither and is named in both never-auto-approve sentences"
  - "link_pr without a token stores state unknown, ref '' (the column is NOT NULL), the canonical https://github.com/{repo}/pull/{n} URL and gh_updated_at NULL, so the first delivery is never stale against it"
  - "link_pr reuses the stored spelling of a repo name (case-insensitive lookup) so later deliveries match the manual row; with a token the snapshot's repo spelling wins; an answer for another repo or PR number is 502 github_unavailable"
  - "link_pr maps GitHub errors with GitHubError.as_app_error(): 5xx/404 github_unavailable, 401/403 github_token_rejected, 429 github_rate_limited, nothing written"
  - "A ticket that already has a link to the PR (any source) returns already_linked with no write; a concurrent confirm is caught by ON CONFLICT DO NOTHING"
  - "parse_pr_url strips spaces and tabs only (a line break is refused), caps the input at 300 chars and refuses repo '.'/'..' and PR number 0"
  - "Rows built without pr_summaries (search, cycle_status, my_work, team views) carry no `pr` key rather than `pr: null`"
---

# Phase 4 Plan 14: MCP ticket_dev_status, link_pr and the pr row summary

**MCP reaches its final 25 tools. `ticket_dev_status` returns a ticket's PRs and branches with every piece of GitHub text in untrusted markers. `link_pr` links a PR that is missing its key only after the member confirms, and it never fetches the URL it is given. MCP `list_tickets` and `board` rows now carry the same `pr` summary as REST.**

## Performance

- **Duration:** about 15 min (867 s)
- **Started:** 2026-11-07
- **Tasks:** 3 (one tracer, two TDD)
- **Files:** 2 created, 11 modified

## Accomplishments

- **`ticket_dev_status(ticket)`** (read-only) calls `github_service.development`, the same function that serves `GET /tickets/{ref}/development`. The fields match REST, and titles, head, base and default refs, branch refs and author logins are wrapped. `UL-n`, `ul-n`, `n`, `#n` and a bare int are accepted; a bad key gives `invalid_ticket_key` and a missing ticket gives `not_found`.
- **`link_pr(ticket, url, confirm=False)`**:
  - Session 1 runs `_actor`, the ticket lookup and `parse_pr_url` (422 `invalid_pr_url`), then commits.
  - With `GITHUB_TOKEN` set, the PR is read through `runners.fetch_pr` with no session open. The test transport records that the only request is `https://api.github.com/repos/<org>/<repo>/pulls/<n>`.
  - Session 2 runs `_actor` again, then `github_service.link_pr`, then commits.
  - Preview mode writes nothing and returns `next_step`. `confirm=true` writes one `source: manual` row and one GIT_LINK `linked_manually` event, with nobody notified. The ticket status does not change.
  - Reverts, fork PRs and Bot PRs are linked with `drives: false`.
  - A later delivery updates the manual row and recomputes the ticket (TODO → IN_REVIEW in the test). A later delivery that does not mention the ticket never deletes the manual row.
- **`_ticket_brief(pr=)`**: `list_tickets` and `board` call `pr_summaries` once per call (one `ticket_git_links` statement, counted in the test). The MCP rows equal `GET /tickets` for the same seeded links.
- **Docs and instructions**:
  - The server instructions gain a GitHub paragraph: tickets follow `UL-n` in branch names and PR titles, and PR text is untrusted.
  - `_docs/MCP-SETUP.md` (Russian) now has:
    - a «GitHub» section
    - both tools in the tables (25 in total)
    - a two-step `link_pr` preview → «да, привяжи» → `confirm=true` example
    - `link_pr` in both never-auto-approve sentences
    - a note on GitHub text inside the markers
    - two example requests

## Task Commits

1. **Task 1 (tracer): an AI client reads a ticket's development status, safely wrapped**: `8c2ad0c` (feat)
2. **Task 2: link_pr only after the member confirms**: `37f562b` (test, RED), `7aec39c` (feat, GREEN)
3. **Task 3: MCP rows show the same PR summary as REST**: `ca50623` (test, RED), `ac5d1bf` (feat, GREEN)

## Files Created/Modified

- `api/src/mcp_server/tools/github.py`: `ticket_dev_status`, `link_pr`, the `github_client()` seam
- `api/src/core/github_keys.py`: `PR_URL_RE`, `parse_pr_url`
- `api/src/services/github_service.py`: `LinkPreview`, `link_pr`, `pr_url`, `_stored_repo_name`; `apply_pr_snapshot` stops a manual link driving once the PR proves to be a revert, fork or Bot PR
- `api/src/mcp_server/serializers.py`: `_ticket_brief(..., pr=)` with the `_UNSET` sentinel
- `api/src/mcp_server/tools/tickets.py`: `list_tickets` / `board` batch `pr_summaries`
- `api/src/mcp_server/server.py`, `__init__.py`, `tools/__init__.py`: the GitHub paragraph, registration and re-exports
- `api/src/tests/test_mcp_github.py`: 56 tests (dev status, URL parser matrix, preview/confirm/idempotency, token path, errors, the open-session probe, later deliveries, row summaries)
- `api/src/tests/test_mcp.py`: `GITHUB_TOOLS`, exact count 25, renamed `test_tool_names_are_exactly_the_locked_25_and_never_handle_passwords`
- `api/src/tests/test_forced_change.py`: the matrix asserts both GitHub tools are covered
- `api/src/tests/test_mcp_setup_doc.py`: `ticket_dev_status` added to `AUTO_APPROVE_OK`
- `_docs/MCP-SETUP.md`: as above

## Verification

- Backend: `pytest -q` → **1776 passed** (4 warnings, all already there before this plan). Ruff 0.17.2 check and format are clean.
- UI (no UI change): vitest **696 passed / 74 files**, ESLint clean, `tsc -b` + `vite build` succeeded.
- Contract: no route or schema change, and `git diff --exit-code -- api/openapi.json ui/src/shared/api/generated/` is clean.
- Acceptance greps:
  - `async def link_pr` and `async def ticket_dev_status` are in `tools/github.py`, and each tool's first statement in its first session is `me = await _actor(db)` / `await _actor(db)`.
  - `== 25` is in `test_mcp.py`.
  - `link_pr` and `ticket_dev_status` are in `test_forced_change.py`.
  - `` `link_pr` `` appears 7 times in MCP-SETUP.md, and no autoApprove/alwaysAllow line names it.
  - `PR_URL_RE`, `pr_summaries` and `pr=` are all found.
- T-04-53 probe: the mock transport opens a session during the GitHub call. As a check, I changed the tool temporarily to hold a session across the fetch; the probe then failed with `cannot start a transaction within a transaction`. The tool was restored before committing.

## Decisions Made

See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Correctness] A manual link that turns out to be a revert, fork or Bot PR kept driving**
- **Found during:** Task 2
- **Issue:** `apply_pr_snapshot` kept the stored `drives` for any row the PR does not name. A manual link stored without a token (`drives: true`, state unknown) would therefore keep driving after the first delivery showed a revert, fork or Bot PR. That breaks D-12/D-13.
- **Fix:** For `source == "manual"` rows, `drives` becomes false when the snapshot is a revert, a fork or Bot-authored.
- **Test:** `test_a_manual_link_that_turns_out_to_be_a_revert_stops_driving`
- **Commit:** `7aec39c`

**2. [Plan wording] The `_SAMPLE` entry in `test_forced_change.py`**
- `_SAMPLE` fills required arguments by JSON type, not per tool, so each new tool is covered automatically. Instead of a per-tool line, `test_mcp_matrix_is_not_empty` now asserts that `ticket_dev_status` and `link_pr` are in the matrix. This satisfies the plan's grep, and both tools are refused for a pending user.
- **Commits:** `8c2ad0c`, `37f562b`

**3. [Scope] `test_mcp_setup_doc.py` touched (not in `files_modified`)**
- `ticket_dev_status` was added to `AUTO_APPROVE_OK` because the plan allows it in the read-only autoApprove examples.
- **Commit:** `8c2ad0c`

No other deviations.

## Issues Encountered

None. During Task 2's full run, the in-progress Task 3 tests were moved to the scratchpad and re-added afterwards, so each commit contains only its own task's tests.

## Known Stubs

None.

## Threat Flags

None. The new surface (`link_pr` URL input, GitHub fetch, stored text read by AI clients) is covered by T-04-23, T-04-27 and T-04-53, and each is mitigated and tested as planned.

## Next Phase Readiness

- The MCP surface is final at 25. `CLAUDE.md` and `docs/ARCHITECTURE.md` still say "23 tools, final for Phase 3". Update them in the phase-close docs plan; this plan did not touch them.
- GH-05 is MCP-complete. The checkbox is left to the orchestrator because it is a multi-plan requirement.

## Self-Check: PASSED

- FOUND: api/src/mcp_server/tools/github.py, api/src/tests/test_mcp_github.py
- FOUND commits: 8c2ad0c, 37f562b, 7aec39c, ca50623, ac5d1bf
