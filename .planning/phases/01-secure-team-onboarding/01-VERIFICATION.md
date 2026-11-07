---
phase: 01-secure-team-onboarding
verified: 2026-11-07T05:20:00Z
status: human_needed
score: 4/5 roadmap success criteria verified (SC4 partial, CSP enforcement pending); 112/119 plan truths verified (7 backstop truths insufficient_spec); 3/3 test-tier prohibitions enforced
covered_files:
  - ".github/workflows/ci.yml"
  - ".planning/phases/01-secure-team-onboarding/01-01-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-01-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-02-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-02-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-03-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-03-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-04-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-04-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-05-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-05-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-06-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-06-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-07-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-07-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-08-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-08-SUMMARY.md"
  - ".planning/phases/01-secure-team-onboarding/01-09-PLAN.md"
  - ".planning/phases/01-secure-team-onboarding/01-09-SUMMARY.md"
  - "CLAUDE.md"
  - "api/alembic/versions/0006_roles_and_account_security.py"
  - "api/alembic/versions/0007_revoked_refresh_tokens.py"
  - "api/openapi.json"
  - "api/src/api/v1/attachments.py"
  - "api/src/api/v1/auth.py"
  - "api/src/api/v1/csp_report.py"
  - "api/src/api/v1/users.py"
  - "api/src/cli.py"
  - "api/src/core/config.py"
  - "api/src/core/deps.py"
  - "api/src/core/security.py"
  - "api/src/mcp_server/auth.py"
  - "api/src/mcp_server/server.py"
  - "api/src/mcp_server/tools/tickets.py"
  - "api/src/mcp_server/tools/users.py"
  - "api/src/services/attachment_service.py"
  - "api/src/services/auth_service.py"
  - "api/src/services/authz.py"
  - "api/src/services/user_service.py"
  - "deploy/compose.yml"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0001-layer-first-backend-layout.md"
  - "docs/adr/README.md"
  - "ui/nginx.conf"
  - "ui/src/app/providers/router/AuthGuard.tsx"
  - "ui/src/app/providers/router/RequireLead.tsx"
  - "ui/src/features/UserAdminActions/UserAdminActions.tsx"
  - "ui/src/features/UserForm/UserForm.tsx"
  - "ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx"
  - "ui/src/pages/UsersPage/UsersPage.tsx"
  - "ui/src/shared/api/rtkApi.ts"
covered_digest: "v3:sha256:2e5771434055eaee0f82f7d4214a57addaea2594da966b830906e63c261a9211"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "SEC-04 / SC4 CSP enforcement flip. After a clean production bake with Report-Only (no unexpected 'csp violation' log lines from the api while the team uses the app), rename the header in ui/nginx.conf from Content-Security-Policy-Report-Only to Content-Security-Policy on both lines (location / and location /assets/), redeploy, then confirm with curl -sI https://ulbi.soadap.com/ that the enforced header is present and the app still loads (login, board, ticket page, attachment preview, theme switch)."
    expected: "Enforced Content-Security-Policy header on / and /assets/, none on /api/; no console CSP errors in normal use; an injected inline <script> is blocked."
    why_human: "The repo deliberately ships Report-Only (D-24); the enforced half of 'report-only first, then enforced' can only happen after a production bake. Until then SEC-04 is NOT met. REQUIREMENTS.md marks SEC-04 [x] Complete prematurely; set it back to pending (or 'Report-Only shipped, enforcement pending') until the flip lands."
  - test: "End-to-end invite in a real browser: lead signs in, opens Users, clicks Create account (username, display name, role), sees the one-time reveal, uses Copy password / Copy login message, closes only via 'I've saved the password'. In a second browser, the teammate signs in with the temporary password (try different letter case in the username), is held on /change-password (Back cannot escape, typing /board redirects back), sets a password, and lands on the original page or the dashboard."
    expected: "Reveal shown once; secret absent from URL, localStorage and Redux DevTools; teammate can do nothing before the change and works normally after it."
    why_human: "Full UI flow across two sessions; component tests mock the network and the router."
  - test: "Two-browser mid-session revocation (01-07 backstop truth). With the teammate signed in in browser B, the lead in browser A (1) resets their password, (2) on another run deactivates them. Then browser B makes any request."
    expected: "Within one request browser B lands on Login with 'You've been logged out.' (reset) or 'Your account is deactivated.' (deactivation). Reactivation lets them sign in again."
    why_human: "Backstop truth (non-inferable); needs two live sessions and the real refresh cookie."
  - test: "Mid-session demotion (CR-UI-02, flagged 'requires human verification' in 01-REVIEW-FIX.md). Lead B is signed in; lead A makes B a member. B clicks anything that hits a lead-only endpoint or reloads data."
    expected: "B's sidebar drops the Users item and /users shows the 403 'Leads only' Result without a page reload."
    why_human: "Session-state handling in a real browser; the vitest test stubs fetch."
  - test: "Visual checks on the Users page (01-08 backstop truths): reveal modal at 375px viewport with a long username and the 16-char password; header trigger with a long display name; confirm dialogs (Reset, Make lead/member, Deactivate) show OK-button loading and the mapped error; default AntD rendering of the remaining states."
    expected: "Password and username wrap inside the 520px modal box, nothing overflows; header name ellipsizes at 160px and only the avatar shows below sm; confirm OK shows loading while the mutation runs."
    why_human: "Layout and visual behavior; jsdom cannot measure layout (backstop truths)."
  - test: "MCP over the real HTTP transport from an AI client: (a) a pending user's skut_ token calls whoami; (b) a member's token calls set_user_role / set_user_active; (c) after the lead resets that member, the old token is used again; (d) list tools."
    expected: "(a) ToolError 'Password change required … (code: password_change_required)'; (b) ToolError with '(code: forbidden)'; (c) the token is refused by the verifier (401 at the transport); (d) exactly 12 tools, none that create users or reset passwords."
    why_human: "Backend tests call tools directly and monkeypatch src.mcp_server.auth._token_user_id; the streamable-HTTP auth path through nginx and the shared Caddy edge is only exercised in a live deploy."
  - test: "Production hardening on the box after deploy: attachments and headers through Cloudflare + Caddy + nginx. Upload an SVG containing <script> and an HTML file, open their URLs; upload a PNG renamed .txt. curl -sI an attachment URL. Check that the api container started with ENVIRONMENT=production and that 'docker compose exec api python -m src.cli seed' exits 1."
    expected: "SVG/HTML download as application/octet-stream with Content-Disposition: attachment; PNG renders inline; every attachment response carries X-Content-Type-Options: nosniff and the sandbox CSP (not stripped by the edge); seed refuses."
    why_human: "Header behavior through the real edge chain and the production env can only be observed after deploy."
  - test: "Goal outcome: the lead creates accounts for all 8 teammates in production and each teammate completes the forced password change."
    expected: "9 active users (1+ lead), none left with the 'temp password' tag after onboarding."
    why_human: "Real-world onboarding action; not observable in the repo."
  - test: "Accept or re-test the remaining backstop truths that only executor-written tests cover: ROLE-02 ordering (REST and MCP report forbidden before validation for members; see test_authz_matrix.py test_invalid_role_is_forbidden_for_a_member_and_400_for_a_lead and test_mcp_invalid_role_is_forbidden_for_a_member_and_role_invalid_for_a_lead) and SEC-03 ordering (attachment list order unchanged; tickets.py list_ticket_attachments orders by created_at asc, safe_mime only maps per item)."
    expected: "Human accepts the existing evidence or runs one REST and one MCP call as a member with an invalid role and confirms both say forbidden."
    why_human: "Backstop truths are non-inferable: presence and implementer-written tests do not qualify as evidence on their own."
  - test: "Decision: a lead who creates or resets an account sees the temporary password and could sign in as that teammate before they do, then set a permanent password of the lead's choosing. Confirm this is accepted for a trusted 9-person team (the teammate would be locked out and notice), or add a mitigation (e.g. an activity event or a notice to the teammate on first sign-in by someone else)."
    expected: "Explicit acceptance recorded (e.g. in 01-SECURITY.md Accepted Risks) or a follow-up ticket."
    why_human: "Inherent to admin-generated temporary passwords; the SEC-01 prohibition ('MUST NOT let a lead choose or learn a teammate's permanent password') holds for the reset API but this path is not in the threat register."
---

# Phase 1: Secure Team Onboarding Verification Report

**Phase Goal:** As a team lead, I want to invite all 8 teammates into a hardened tracker with their own accounts and lead/member roles, so that the team can start working in it without anyone being able to take over another account.
**Mode:** mvp (user-story format validated: `user-story.validate` = true)
**Verified:** 2026-11-07T05:20:00Z
**Status:** human_needed
**Re-verification:** No, initial verification

## Automated evidence collected by the verifier (own process, not SUMMARY claims)

| Check | Command | Result |
| ----- | ------- | ------ |
| Backend suite | `cd api && .venv/bin/python -m pytest -q` | **399 passed**, 2 warnings (SQLite cannot reflect the expression index; expected) |
| UI tests | `cd ui && npm test` | **120 passed** (21 files) |
| UI lint | `npm run lint` | 0 errors, 1 pre-existing warning (`TicketList.tsx:125`, logged in deferred-items.md) |
| UI build | `npm run build` (`tsc -b` + vite) | pass (chunk-size warning only) |
| Contract drift | export_openapi + codegen + `git status --porcelain api/openapi.json ui/src/shared/api/generated` | **empty** (no drift) |
| CI | `gh run list --repo ulbi-project-group-12/project-tracker --limit 3` | HEAD `ba590ed` run 42341255691: **success**; jobs api, ui, contract all green; previous 2 runs green |
| Alembic heads | `.venv/bin/alembic heads` | single head `0007` |
| Route gate introspection | walked every APIRoute's dependency tree | 36 routes gated by `get_current_user`; only `/auth/me` and `/auth/change-password` use `allow_pending`; PUBLIC = health, login, refresh, logout, csp-report, exactly the documented set |
| MCP gate | grep of `@mcp.tool` + `_actor(` | 12 tools, every one calls `_actor` (forced-change + active check) and is wrapped by `mcp_adapter` |
| Production secret guard | `ENVIRONMENT=production JWT_SECRET=short python -c "import src.core.config"` | `ValueError: JWT_SECRET must be a random value of at least 32 characters` |
| Seed refusal | `ENVIRONMENT=production ... python -m src.cli seed` (DB path unreachable) | message + **exit 1**, no DB touched |
| Debt markers | TBD/FIXME/XXX over the 178 files changed since phase start | none (TODO hits are the ticket status enum value) |
| Plan artifacts / key links | `verify.artifacts` / `verify.key-links` for all 9 plans | artifacts 37/37; links 24/25 (see Key Links) |

## User Flow Coverage (MVP mode)

| Step of the user story | Expected | Evidence in codebase | Status |
| ---------------------- | -------- | -------------------- | ------ |
| Lead invites a teammate | Lead-only account creation, server-generated one-time temp password | `user_service.create_user` (`require_lead`, `generate_temp_password`, Argon2 hash, `must_change_password=True`); `POST /users`; `features/UserForm` reveal via `OneTimeSecret`; CLI `create-user --role`; `test_tracer_create_forced_change_then_work` | VERIFIED (code + tests); live UI flow -> human |
| Teammate gets their own account | Cannot act until they set their own password, on every surface | `get_current_user` gate (all 36 routes), `_actor` gate (all 12 tools), `test_pending_jwt/api_token_is_refused_everywhere` (route matrix built from the app), `test_pending_user_is_refused_by_every_mcp_tool`; UI `AuthGuard` + base-query 403 handling | VERIFIED |
| Lead/member roles | Exactly two roles, lead-only management, identical on UI/REST/MCP | `ck_users_role`, `authz.require_lead` inside services, `test_authz_matrix.py` (REST + MCP + CLI), `RequireLead`, Sidebar gating | VERIFIED |
| Nobody can take over another account | No editing others' profiles/passwords; sessions die on change/reset/deactivate; case-variant usernames impossible; unsafe uploads and defaults refused | `UserPatchRequest extra=forbid`, `update_profile` self-or-lead, `change_password` needs current password, `token_version`/`tv` checks in `check_session`, refresh denylist (0007), `uq_users_username_lower`, attachment sniffing + sandbox, prod guard | VERIFIED in code; CSP **enforcement pending** (Report-Only) |
| Team can start working | CI green, docs current, deploy-safe | CI green on HEAD; ARCHITECTURE.md, ADRs 0001..0012, CLAUDE.md rewritten | VERIFIED; production onboarding of 8 people -> human |

## Goal Achievement

### Observable Truths (Roadmap Success Criteria, the contract)

| # | Truth | Status | Evidence |
| - | ----- | ------ | -------- |
| 1 | Lead creates an account on the Users page and sees a one-time temp password; teammate can do nothing until they set their own password, enforced the same way in UI, REST, API-token creation and MCP | VERIFIED | `api/src/api/v1/users.py` create -> `user_service.create_user`; `core/deps.py:get_current_user` raises `password_change_required`; route introspection: `POST /api/v1/auth/api-tokens` is GATED and API-token requests pass through the same gate; `mcp_server/auth.py:_actor`; UI `AuthGuard.tsx` + `rtkApi.ts:103`; `UserForm.tsx:67` clears the RTK mutation (CR-UI-01). Tests: test_accounts tracer, test_forced_change matrices, UserForm.test / UserAdminActions.store.test (secret absent from store) |
| 2 | Member changes only own password with current one; change/reset/deactivation logs the user out everywhere (access, refresh, sessions); lead deactivates and reactivates | VERIFIED | `auth.py:change_password` uses the caller only; `user_service.change_password` verifies current, bumps `token_version`; `reset_password` bumps tv and revokes API tokens; `deactivate_user` bumps tv, `_resolve_api_token`/`ApiTokenVerifier` refuse inactive owners; `spend_refresh_token` calls `check_session`. Tests: `test_tracer_reset_revokes_access_refresh_and_api_tokens`, `test_self_change_kills_other_sessions_but_keeps_api_tokens`, `test_deactivate_blocks_jwt_and_api_token_then_reactivate_restores`, test_refresh_denylist.py |
| 3 | Member gets forbidden on lead-only actions from UI, REST and MCP; last lead cannot be demoted or deactivated; CLI can grant lead back | VERIFIED | `require_lead` in every lead-only service fn before existence; MCP `set_user_role`/`set_user_active` call `require_lead` before `_target`; `_ensure_not_last_active_lead` under BEGIN IMMEDIATE; CLI `set-role` uses SYSTEM. Tests: `test_member_is_forbidden_on_rest`/`_on_mcp` (parametrized), `test_last_lead_cannot_demote_themselves_on_rest`/`_on_mcp`, `test_two_leads_deactivate_one_then_the_second_is_409`, `test_cli_refuses_to_demote_the_last_lead`, `test_cli_set_role_lead_promotes_a_member`; UI `RequireLead.tsx` + Sidebar `isLead` |
| 4 | Unsafe inputs/defaults refused: HTML/SVG download, only allowlisted images inline; CSP blocks injected scripts (report-only first, then enforced); `Andrey`/`andrey` cannot coexist and login works in any case; prod refuses default JWT secret and seed | **PARTIAL (pending human)** | Attachments: `attachment_service.sniff_mime/safe_mime`, `INLINE_ALLOWLIST` (no SVG), `attachments.py:91-104` (octet-stream + attachment, nosniff, sandbox CSP, rollback before FileResponse); test_attachments_security.py. Usernames: `uq_users_username_lower`, `get_user_by_username_ci` (SQLite lower on both sides) used by login, CLI, MCP; test_usernames.py. Prod guard + seed: spot-checked above. **CSP: `ui/nginx.conf` ships `Content-Security-Policy-Report-Only` only.** Report-Only blocks nothing, so "CSP blocks injected scripts ... then enforced" is NOT met yet. By design (D-24) the enforced flip is a post-deploy orchestrator step, so this is routed to human verification. **REQUIREMENTS.md marks SEC-04 Complete prematurely.** |
| 5 | CI on every push/PR: lint, type checks, backend + UI tests, build, migration checks, OpenAPI drift check; ARCHITECTURE.md covers components, data model, request flows, deploy topology; CLAUDE.md not Skuware-era; ADR for layer-first layout | VERIFIED | `.github/workflows/ci.yml`: `push: [main]` + `pull_request`, no path filters, no `needs:`; api (uv sync --locked, ruff check + format, upgrade head on empty DB, alembic check, single-head assertion, pytest), ui (eslint, vitest, `tsc -b` + vite build), contract (export + codegen + `git add -N` + diff + porcelain). Latest run green. Type checks = `tsc -b` for the UI only; no Python type checker, consistent with D-32's job definition (noted, not a gap). `docs/ARCHITECTURE.md` has all four sections and every cited path exists; CLAUDE.md has no skutickr.soadap.com / aaPanel / "everyone is admin"; `docs/adr/0001-layer-first-backend-layout.md` present, index lists 0001..0012 |

**Score:** 4/5 roadmap truths verified (SC4 partial: CSP enforcement pending the production flip).

### Plan must-have truths (119 across 9 plans)

| Plan | Truths | Verified | Not verified | Notes |
| ---- | ------ | -------- | ------------ | ----- |
| 01-01 platform baseline | 11 | 11 | 0 | ci.yml api job, uv.lock `exclude-newer = 2026-10-23`, BEGIN IMMEDIATE (`test_sqlite_txn.py`), migration 0006 (`test_migrations.py`), single head |
| 01-02 security hardening | 13 | 12 | 1 backstop | SEC-03 ordering is a backstop truth: insufficient_spec -> human item 9. The plan's CSP truth (Report-Only in `/` and `/assets/`, not server-level or `/api/`) is met (`test_nginx_csp.py`) |
| 01-03 forced first login | 12 | 12 | 0 | Key link `api/src/mcp_server.py` superseded by the 01-06 package; gate verified in `api/src/mcp_server/auth.py:_actor` |
| 01-04 sessions and lead controls | 13 | 13 | 0 | tv claim, refresh check, reset/deactivate/reactivate, last_lead, touch throttle, CI lookups, dummy-hash timing, CLI temp passwords |
| 01-05 contract and UI CI | 9 | 9 | 0 | three independent jobs, exact devDependency pins confirmed in ui/package.json, drift check re-run clean |
| 01-06 roles everywhere | 11 | 10 | 1 backstop | ROLE-02 ordering: executor tests exist but backstop rules require independent evidence -> human item 9 |
| 01-07 forced change UI | 13 | 12 | 1 backstop | two-browser mid-session check -> human item 3 |
| 01-08 Users page | 28 | 24 | 4 backstop | 375px reveal wrap, E3-E9 default rendering, E4 confirm loading, E7 header ellipsis -> human item 5. UI copy and states confirmed in source and in vitest files |
| 01-09 docs | 9 | 9 | 0 | PLAT-03 concurrency backstop verified by direct observation of the doc: ARCHITECTURE.md line 3 plus "Extended by: Phase N" markers per section. ADRs now 0001..0012 (0012 added by WR-02), still contiguous |

**Plan truths:** 112/119 verified; 7 backstop truths insufficient_spec (human). behavior_unverified: 0. Every behavior-dependent truth (revocation, last-lead race, forced-change gate, BEGIN IMMEDIATE concurrency, download-vs-write lock) has a named test in the 399-test suite that passed in this run.

### Prohibitions

| Plan | Prohibition | Tier | Disposition | Enforcement evidence |
| ---- | ----------- | ---- | ----------- | -------------------- |
| 01-03 | MUST NOT return/log/store/expose a temporary password beyond the single create/reset response | test | enforced | `test_tracer_create_forced_change_then_work` (caplog at DEBUG + every ActivityEvent payload), `test_tool_names_are_exactly_the_twelve_and_never_handle_passwords`, UserForm/UserAdminActions store tests (secret absent from Redux state and RTK mutation cache) |
| 01-04 | MUST NOT delete/anonymize/reassign a deactivated user's data | test | enforced | `test_deactivation_keeps_tickets_comments_watches_attachments_history` |
| 01-04 | MUST NOT let a lead choose or learn a teammate's permanent password | test | enforced (with a caveat for human decision) | `test_reset_takes_no_password_from_the_lead`, `test_reset_ignores_a_supplied_password`. Caveat: the lead sees the temporary password and could sign in first and set a permanent one. Inherent to the design, not in the threat register -> human item 10 |

### Required Artifacts

All 37 declared artifacts across the 9 plans pass `verify.artifacts` (exist, substantive). Wiring confirmed manually for the load-bearing ones:

| Artifact | Status | Details |
| -------- | ------ | ------- |
| `api/src/core/deps.py` | VERIFIED, WIRED | used by every router (introspection) and by `auth_service` (`check_session`) |
| `api/src/services/user_service.py` | VERIFIED, WIRED | called from REST users/auth, MCP users tools, CLI |
| `api/src/services/authz.py` | VERIFIED, WIRED | `require_lead` in user_service and the MCP user tools |
| `api/src/mcp_server/auth.py` | VERIFIED, WIRED | `_actor` in all 12 tools; `ApiTokenVerifier` set as `token_verifier` in server.py |
| `api/src/services/attachment_service.py` | VERIFIED, WIRED | `safe_mime` in download and in every `AttachmentResponse` |
| `api/alembic/versions/0006_*.py`, `0007_*.py` | VERIFIED | single head 0007; upgrade/downgrade tests pass |
| `ui/nginx.conf` | VERIFIED (Report-Only) | policy in `/` and `/assets/`, absent from `/api/` and `/mcp` |
| `ui/src/app/providers/router/AuthGuard.tsx`, `RequireLead.tsx` | VERIFIED, WIRED | AppRouter wraps `/users` in RequireLead; forced redirect to /change-password |
| `ui/src/features/UserForm`, `UserAdminActions`, `shared/ui/OneTimeSecret` | VERIFIED, WIRED | generated hooks from `entities/User`; `req.reset()` after unwrap |
| `.github/workflows/ci.yml` | VERIFIED | green on HEAD |
| `docs/ARCHITECTURE.md`, `docs/adr/*`, `CLAUDE.md` | VERIFIED | content checks above |

### Key Link Verification

| From | To | Status | Details |
| ---- | -- | ------ | ------- |
| 24 declared links (plans 01, 02, 04-09) | various | WIRED | `verify.key-links` all verified |
| 01-03: `api/src/mcp_server.py` | `api/src/models/user.py` (must_change_password check) | WIRED (superseded path) | Tool reports "source file not yet created": plan 01-06 split the module into the `api/src/mcp_server/` package. The link holds in `api/src/mcp_server/auth.py:_actor` (`if user.must_change_password: raise PasswordChangeRequiredError`) |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
| -------- | ---- | ------ | --------- | ------ |
| UsersPage table | users list | generated `useListUsersQuery` -> `GET /api/v1/users` -> `select(User).order_by(...)` | yes | FLOWING |
| One-time reveal | `temporary_password` | `create_user`/`reset_password` mutation response, held in component state only | yes | FLOWING |
| Header role tag / Sidebar Users item | `user.role` | `/auth/me` (kept subscribed by AuthGuard `useMeQuery`) -> DB row | yes | FLOWING |
| Login banners | logout reason | base query refresh failure code -> `sessionExpired({reason})` | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Prod refuses short JWT secret | `ENVIRONMENT=production JWT_SECRET=short python -c "import src.core.config"` | ValueError naming the rule, no secret echoed | PASS |
| Prod refuses seed | `ENVIRONMENT=production ... python -m src.cli seed` | refusal message, exit 1 | PASS |
| Only documented routes are public | route dependency introspection | 5 public, 2 pending-allowed, 36 gated | PASS |
| Contract has no drift | export + codegen + porcelain | empty | PASS |
| Single Alembic head | `alembic heads` | `0007 (head)` | PASS |

### Probe Execution

No `scripts/*/tests/probe-*.sh` exist and no plan declares a probe. Step 7c: not applicable.

### Requirements Coverage

| Requirement | Source Plan(s) | Status | Evidence |
| ----------- | -------------- | ------ | -------- |
| SEC-01 | 01-03, 01-04, 01-07 | SATISFIED | change-password requires current password, caller-only; reset lead-only; `UserPatchRequest` forbids password fields |
| SEC-02 | 01-04, 01-07 | SATISFIED | `token_version` bump on change/reset/deactivate; `check_session` on access + refresh; refresh denylist; API tokens revoked on reset, blocked on deactivation |
| SEC-03 | 01-02 | SATISFIED | magic-byte sniffing, inline allowlist without SVG, octet-stream + attachment, nosniff, sandbox CSP, re-sniff of old rows, UI preview gating (prod edge check -> human item 7) |
| SEC-04 | 01-02 | **PENDING (not met)** | Report-Only CSP + `/api/v1/csp-report` sink shipped; enforcement flip pending the production bake. REQUIREMENTS.md `[x]` / "Complete" is premature and should be reverted to pending until the flip |
| SEC-05 | 01-02 | SATISFIED | Settings `_production_guard`; seed exits 1; compose `ENVIRONMENT: production` |
| SEC-06 | 01-01, 01-03, 01-04, 01-07, 01-08 | SATISFIED | `uq_users_username_lower`; `get_user_by_username_ci` in login, CLI, MCP, create, rename; no case-sensitive username lookups remain |
| ACCT-01 | 01-03, 01-04, 01-08 | SATISFIED | REST/CLI create with generated 16-char temp password, UI one-time reveal |
| ACCT-02 | 01-03, 01-06, 01-07 | SATISFIED | server-side gate on all REST routes, API-token requests, token creation and MCP; UI redirect |
| ACCT-03 | 01-04, 01-08 | SATISFIED | reset, deactivate, reactivate on REST, MCP (`set_user_active`), UI row menu, CLI reset |
| ROLE-01 | 01-01, 01-06, 01-08 | SATISFIED | `ck_users_role` lead/member, default member; ADR 0010 (no permission catalog) |
| ROLE-02 | 01-03, 01-06, 01-08 | SATISFIED | parametrized REST + MCP forbidden matrix; authorization before existence |
| ROLE-03 | 01-04, 01-06, 01-08 | SATISFIED | `last_lead` on REST, MCP, CLI; `cli set-role --role lead` recovery |
| PLAT-01 | 01-01, 01-05 | SATISFIED | ci.yml three jobs, green on HEAD. "Type checks" = `tsc -b` (UI); backend has none, per D-32 |
| PLAT-02 | 01-05, 01-06 | SATISFIED | generated `trackerApi.ts`; contract job; drift re-run clean |
| PLAT-03 | 01-09 | SATISFIED | ARCHITECTURE.md sections + per-section "Extended by" markers; CLAUDE.md rewritten |
| PLAT-04 | 01-09 | SATISFIED | ADRs 0001..0012, template sections, index in order |

All 16 phase requirement IDs appear in at least one plan's `requirements` field. REQUIREMENTS.md maps no additional IDs to Phase 1, so no orphaned requirements.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| `.planning/REQUIREMENTS.md` | 25, traceability table | SEC-04 marked `[x]` Complete while only Report-Only ships | Warning | Overstates completion; revert to pending until the enforced flip |
| `ui/nginx.conf` | `location /`, `location /assets/` | `Content-Security-Policy-Report-Only` (enforcement pending) | Warning (by design, D-24) | Injected scripts are reported, not blocked, until the flip |
| `api/src/main.py` | 94 | FastAPI title "SkuTickr API" / no-roles description | Info | Already in deferred-items.md and ARCHITECTURE known gaps; leaks into openapi.json |
| `api/src/api/v1/users.py` | `get_user` | `HTTPException(404)` without an AppError code | Info | `{detail}` only; UI falls back to generic copy. Not a security issue |
| `api/src/main.py` | app init | `/docs`, `/redoc`, `/openapi.json` public | Info | Schema is in the repo anyway; no secrets |
| `ui/src/widgets/TicketList/TicketList.tsx` | 125 | exhaustive-deps warning | Info | Pre-existing, logged |
| (phase files) | - | TBD/FIXME/XXX | none found | - |

### Human Verification Required

### 1. CSP enforcement flip (SEC-04 / SC4)
**Test:** After a clean Report-Only bake in production, rename the header to `Content-Security-Policy` on both lines in `ui/nginx.conf`, redeploy, `curl -sI https://ulbi.soadap.com/` and use the app.
**Expected:** Enforced header on `/` and `/assets/` only; app works with no CSP console errors; injected inline script blocked. Then revert REQUIREMENTS.md SEC-04 to pending until this is done, or mark it complete once it is.
**Why human:** A production-time step by design (D-24); the repo cannot prove it.

### 2. End-to-end invite in a real browser
**Test:** Lead creates an account, sees the reveal, copies, closes via "I've saved the password". Teammate (second browser, mixed-case username) signs in with the temp password, is held on /change-password, sets a password, continues.
**Expected:** As described in frontmatter item 2.
**Why human:** Multi-session UI flow.

### 3. Two-browser mid-session reset and deactivation
**Test:** Reset, then on another run deactivate, a signed-in teammate from the lead's browser.
**Expected:** Next request in the teammate's browser lands on Login with the matching banner.
**Why human:** Backstop truth; live cookies.

### 4. Mid-session demotion updates the nav (CR-UI-02)
**Test:** Demote a signed-in lead from another lead's session.
**Expected:** Users item disappears and /users shows "Leads only" without a reload.
**Why human:** Flagged in 01-REVIEW-FIX.md as needing a real browser.

### 5. Users page visual checks (01-08 backstops)
**Test:** 375px reveal modal, long names in header/table, confirm-dialog loading and errors.
**Expected:** No overflow, ellipsis at 160px, loading OK buttons, mapped errors.
**Why human:** Layout.

### 6. MCP over the real transport
**Test:** Pending, member and reset tokens against whoami / set_user_role / set_user_active from an AI client; list tools.
**Expected:** password_change_required, forbidden, refused token, 12 tools.
**Why human:** Tests monkeypatch the token identity.

### 7. Production hardening through the edge
**Test:** SVG/HTML/PNG uploads and `curl -sI` on attachment URLs; ENVIRONMENT and seed refusal on the box.
**Expected:** Download vs inline as specified, nosniff and sandbox CSP present.
**Why human:** Real Cloudflare -> Caddy -> nginx chain.

### 8. Invite all 8 teammates
**Test:** Create the accounts in production; each completes the forced change.
**Expected:** 9 active users, no pending temp-password tags.
**Why human:** Real-world outcome of the user story.

### 9. Remaining backstop truths (ROLE-02 ordering, SEC-03 ordering)
**Test:** Accept the executor tests named in frontmatter, or make one member call with an invalid role on REST and on MCP.
**Expected:** Both report forbidden.
**Why human:** Backstop truths need independent evidence.

### 10. Decision: lead can use a temp password before the teammate does
**Test:** Decide whether this is an accepted risk for the team.
**Expected:** Recorded acceptance in 01-SECURITY.md or a follow-up ticket.
**Why human:** Policy decision, not code.

### Gaps Summary

No blocking gaps in the codebase. Every REST route except the documented public and pending-allowed ones goes through the forced-change gate, and so does every MCP tool. Lead-only actions are authorized inside services on REST, MCP and CLI, with the last-lead guard. Sessions die on password change, reset and deactivation through `token_version`, and refresh tokens are single-use. Usernames are case-insensitive end to end, attachments cannot render script, and production refuses the default secret and the seed. CI is green on HEAD and the contract has no drift. Re-running everything here gave 399 backend tests and 120 UI tests passing.

The one roadmap shortfall is SEC-04: the CSP is Report-Only, so it does not block injected scripts yet. That is by design (report first, enforce after a production bake), so it is routed to human verification as the post-deploy flip, not filed as a code gap. REQUIREMENTS.md should not show SEC-04 as Complete until the flip lands. The rest of the human items are live-browser, live-MCP and production checks that the orchestrator's UAT and deploy will cover, plus one policy decision about a lead knowing a teammate's temporary password.

---

_Verified: 2026-11-07T05:20:00Z_
_Verifier: Claude (gsd-verifier)_
