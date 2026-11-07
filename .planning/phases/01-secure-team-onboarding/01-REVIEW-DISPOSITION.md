---
phase: 01
review: 01-REVIEW.md
titles: json
findings:
  - id: CR-UI-01
    severity: critical
    disposition: fixed
    title: "Temporary password persists in the RTK Query mutation cache (stale `reset` closure)"
  - id: CR-UI-02
    severity: critical
    disposition: fixed
    title: "Demotion is never detected for sessions started on the Login page (the 403 `forbidden` invalidation refetches nothing)"
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "API-token touch commit splits the request into two transactions; authz then runs on stale data"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "Logout and refresh \"rotation\" never invalidate the old refresh token"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Case-insensitive lookup folds Unicode in Python but ASCII-only in SQLite"
  - id: WR-04
    severity: warning
    disposition: fixed
    title: "`me` is an allowed new username but a reserved word in MCP"
  - id: WR-05
    severity: warning
    disposition: fixed
    title: "Deleting an attachment unlinks the file before the DB commit"
  - id: WR-06
    severity: warning
    disposition: fixed
    title: "An upload can carry a `ticket_id` and a `comment_id` that belong to different tickets"
  - id: WR-07
    severity: warning
    disposition: fixed
    title: "The public CSP sink amplifies each request into 10 log lines and can rotate real logs away"
  - id: WR-08
    severity: warning
    disposition: fixed
    title: "`GET /tickets?order=` reads arbitrary model attributes and crashes with a 500"
  - id: WR-09
    severity: warning
    disposition: fixed
    title: "Argon2 runs on the event loop inside the write-lock transaction on public endpoints"
  - id: WR-10
    severity: warning
    disposition: fixed
    title: "`render_as_batch=True` makes autogenerate default to the batch mode that killed the FTS triggers"
  - id: WR-11
    severity: warning
    disposition: fixed
    title: "The CI contract job misses new untracked generated files"
  - id: WR-12
    severity: warning
    disposition: fixed
    title: "The migration runs on container start with no pre-deploy DB snapshot"
  - id: WR-13
    severity: warning
    disposition: fixed
    title: "Services roll back the adapter's transaction"
  - id: WR-UI-01
    severity: warning
    disposition: fixed
    title: "Manual logout leaves the whole RTK cache in place (cross-account data in the same tab)"
  - id: WR-UI-02
    severity: warning
    disposition: fixed
    title: "On a reload, a revoked or deactivated session gets no Login banner (AuthGuard's own refresh drops the reason)"
  - id: WR-UI-03
    severity: warning
    disposition: fixed
    title: "The reset-password reveal is destroyed if the users list refetch fails"
  - id: WR-UI-04
    severity: warning
    disposition: fixed
    title: "Closing \"Create account\" while the request is in flight loses the temporary password"
  - id: WR-UI-05
    severity: warning
    disposition: fixed
    title: "Passwords, the temporary password and access tokens are recorded by Redux DevTools in production"
  - id: WR-UI-06
    severity: warning
    disposition: fixed
    title: "The `/auth/` exemption also skips the proactive refresh, so an expired token makes Settings \u2192 Change password fail with a generic error"
  - id: WR-UI-07
    severity: warning
    disposition: fixed
    title: "AttachmentsPanel download and delete have no error handling (corrupt download, unhandled rejections)"
  - id: WR-UI-08
    severity: warning
    disposition: fixed
    title: "Settings profile form wipes unsaved edits whenever the `me` object changes"
  - id: IN-01
    severity: info
    disposition: deferred
    title: "`deploy.sh` header is stale, and remote-shell interpolation is unquoted"
  - id: IN-02
    severity: info
    disposition: deferred
    title: "Some phase routes return `HTTPException` without the `code` contract"
  - id: IN-03
    severity: info
    disposition: deferred
    title: "Request-schema validation runs before the lead check (ROLE-02 precedence)"
  - id: IN-04
    severity: info
    disposition: deferred
    title: "The stored file suffix comes from the client's filename, unsanitised"
  - id: IN-05
    severity: info
    disposition: deferred
    title: "The production guard covers only `JWT_SECRET`"
  - id: IN-06
    severity: info
    disposition: deferred
    title: "The production image ships dev tools and runs as root"
  - id: IN-07
    severity: info
    disposition: deferred
    title: "The OpenAPI description is stale (\"single access level, no roles\")"
  - id: IN-08
    severity: info
    disposition: deferred
    title: "Search snippets embed raw ticket text in HTML markup"
  - id: IN-09
    severity: info
    disposition: deferred
    title: "The dev seed creates no lead"
  - id: IN-10
    severity: info
    disposition: deferred
    title: "Dead code and a small robustness gap"
  - id: IN-11
    severity: info
    disposition: deferred
    title: "`SearchResponse.total` is capped and misleading"
  - id: IN-12
    severity: info
    disposition: deferred
    title: "The 429 response has no `code` and no `Retry-After`"
  - id: IN-13
    severity: info
    disposition: deferred
    title: "Migration 0006 edge cases to document"
  - id: IN-14
    severity: info
    disposition: deferred
    title: "`--forwarded-allow-ips='*'` trusts any peer that reaches nginx"
  - id: IN-UI-01
    severity: info
    disposition: deferred
    title: "FSD: `entities` imports from `app`, and AuthGuard has a duplicate import"
  - id: IN-UI-02
    severity: info
    disposition: deferred
    title: "The base query couples to the slice through string action types"
  - id: IN-UI-03
    severity: info
    disposition: deferred
    title: "The `url.includes('/auth/')` check is loose, and an undecodable token forces a refresh before every request"
  - id: IN-UI-04
    severity: info
    disposition: deferred
    title: "A refresh in flight during logout can bring the session back"
  - id: IN-UI-05
    severity: info
    disposition: deferred
    title: "nginx details: `/healthz` headers, no HSTS/Permissions-Policy, loose MCP regex"
  - id: IN-UI-06
    severity: info
    disposition: deferred
    title: "Sidebar comment does not match its behavior"
  - id: IN-UI-07
    severity: info
    disposition: deferred
    title: "`rate_limited` copy assumes every 429 is a login attempt"
  - id: IN-UI-08
    severity: info
    disposition: deferred
    title: "`maxLength={200}` silently truncates a pasted password"
  - id: IN-UI-09
    severity: info
    disposition: deferred
    title: "Token revoke `onOk` rejects without feedback"
open: 0
total: 46
---

# Phase 01: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-UI-01 | critical | fixed | 01-REVIEW-FIX.md |
| CR-UI-02 | critical | fixed | 01-REVIEW-FIX.md |
| WR-01 | warning | fixed | 01-REVIEW-FIX.md |
| WR-02 | warning | fixed | 01-REVIEW-FIX.md |
| WR-03 | warning | fixed | 01-REVIEW-FIX.md |
| WR-04 | warning | fixed | 01-REVIEW-FIX.md |
| WR-05 | warning | fixed | 01-REVIEW-FIX.md |
| WR-06 | warning | fixed | 01-REVIEW-FIX.md |
| WR-07 | warning | fixed | 01-REVIEW-FIX.md |
| WR-08 | warning | fixed | 01-REVIEW-FIX.md |
| WR-09 | warning | fixed | 01-REVIEW-FIX.md |
| WR-10 | warning | fixed | 01-REVIEW-FIX.md |
| WR-11 | warning | fixed | 01-REVIEW-FIX.md |
| WR-12 | warning | fixed | 01-REVIEW-FIX.md |
| WR-13 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-01 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-02 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-03 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-04 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-05 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-06 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-07 | warning | fixed | 01-REVIEW-FIX.md |
| WR-UI-08 | warning | fixed | 01-REVIEW-FIX.md |
| IN-01 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-02 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-03 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-04 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-05 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-06 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-07 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-08 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-09 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-10 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-11 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-12 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-13 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-14 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-01 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-02 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-03 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-04 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-05 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-06 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-07 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-08 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |
| IN-UI-09 | info | deferred | Info, outside the critical_warning fix scope; kept in 01-REVIEW.md for a later pass |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.

## Iteration 2 (review of the fix commits + CSP flip) and UI audit

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-30 | warning | fixed | iteration 2 — f6c4d68 |
| WR-31 | warning | fixed | iteration 2 — 5e0bb90 (migration 0008) |
| WR-32 | warning | fixed | iteration 2 — ec19033 |
| WR-33 | warning | fixed | iteration 2 — 64b47c1 |
| IN-32 | info | fixed | iteration 2 — folded into WR-31 (5e0bb90) |
| IN-33 | info | fixed | iteration 2 — docs only (d45fe8c) |
| IN-30 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-31 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-34 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-35 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-36 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-37 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-38 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| IN-39 | info | deferred | iteration 2 — reason in 01-REVIEW-FIX.md (Iteration 2 pass) |
| UI-AUDIT-1 | warning | fixed | 01-UI-REVIEW.md — f1f3a8d |
| UI-AUDIT-2 | warning | fixed | 01-UI-REVIEW.md — ba4a444 |
| UI-AUDIT-3 | warning | fixed | 01-UI-REVIEW.md — 99b81c4 |
