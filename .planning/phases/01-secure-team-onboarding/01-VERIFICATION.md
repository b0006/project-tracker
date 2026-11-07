---
phase: 01-secure-team-onboarding
verified: 2026-11-07T06:10:09Z
status: passed
score: 5/5 roadmap success criteria verified; 118/119 plan truths verified (1 backstop truth insufficient_spec: E7 header ellipsis at desktop width); 3/3 test-tier prohibitions enforced
covered_files:
  - ".env.example"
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
  - "_docs/MCP-SETUP.md"
  - "api/alembic/versions/0006_roles_and_account_security.py"
  - "api/alembic/versions/0007_revoked_refresh_tokens.py"
  - "api/alembic/versions/0008_refresh_successor_jti.py"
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
  - "api/src/models/revoked_refresh_token.py"
  - "api/src/services/attachment_service.py"
  - "api/src/services/auth_service.py"
  - "api/src/services/authz.py"
  - "api/src/services/user_service.py"
  - "api/src/tests/test_nginx_csp.py"
  - "api/src/tests/test_refresh_denylist.py"
  - "deploy/compose.yml"
  - "deploy/edge/ulbi.caddy"
  - "docs/ARCHITECTURE.md"
  - "docs/adr/0001-layer-first-backend-layout.md"
  - "docs/adr/0004-stateless-jwt-with-token-version.md"
  - "docs/adr/0012-refresh-jwt-denylist.md"
  - "docs/adr/README.md"
  - "ui/nginx.conf"
  - "ui/src/app/providers/router/AuthGuard.tsx"
  - "ui/src/app/providers/router/RequireLead.tsx"
  - "ui/src/features/Logout/useLogout.ts"
  - "ui/src/features/UserAdminActions/UserAdminActions.tsx"
  - "ui/src/features/UserForm/UserForm.tsx"
  - "ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx"
  - "ui/src/pages/SettingsPage/SettingsPage.tsx"
  - "ui/src/pages/UsersPage/UsersPage.tsx"
  - "ui/src/shared/api/rtkApi.ts"
  - "ui/src/shared/api/tokenManager.ts"
  - "ui/src/widgets/Header/Header.tsx"
covered_digest: "v3:sha256:58eee6469652b8ffd0bc57224926da519dbdb0d761e93996470540f77908f268"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: "4/5 roadmap success criteria (SC4 partial, CSP enforcement pending); 112/119 plan truths"
  gaps_closed:
    - "SC4 / SEC-04: the SPA CSP is now ENFORCED (`Content-Security-Policy` in `location /` and `location /assets/` of ui/nginx.conf, commit a593f6d), pinned by api/src/tests/test_nginx_csp.py, and served in production (UAT test 19)"
    - "Previous human items 2-7 and 10 are evidenced: UAT tests 2, 4, 6, 7 (invite flow), 9 and 11 (mid-session reset, deactivate/reactivate), 12 (demotion), 18 (375px reveal, 320px banner), 8 (MCP over real HTTP), 16-17 (production migration, headers, guards), and 01-SECURITY.md AR-03 (lead sees the temp password: accepted risk)"
    - "Backstop truths SEC-03 ordering and ROLE-02 ordering: verified by a verifier-written held-out test run (7 passed), see Behavioral Spot-Checks"
  gaps_remaining: []
  regressions: []
human_verification:
  - test: "E7 header trigger with a long display name at desktop width (01-08 backstop truth). Sign in as a user whose display name is 40+ characters (or temporarily rename yourself in Settings) and look at the header at a window width of 1024px or more; then narrow the window below 576px."
    expected: "At >= 576px the name is cut with an ellipsis at about 160px and the header layout does not break or wrap; the full name shows as a tooltip. Below 576px only the avatar shows."
    why_human: "Backstop (non-inferable) layout truth. Header.tsx has the right CSS (inline-block, maxWidth 160, overflow hidden, ellipsis, nowrap) and UAT 18 observed the below-sm half (avatar only at 375px), but no run anywhere observed a long name at desktop width, and the trigger was rebuilt as an AntD Button in UI-AUDIT-1 after the UAT visual pass. jsdom cannot measure layout."
---

# Phase 1: Secure Team Onboarding Verification Report

**Phase Goal:** As a team lead, I want to invite all 8 teammates into a hardened tracker with their own accounts and lead/member roles, so that the team can start working in it without anyone being able to take over another account.
**Mode:** mvp (user-story format: "As a team lead, I want to ..., so that ...")
**Verified:** 2026-11-07T06:10:09Z
**Status:** human_needed (one cosmetic layout check; no code gaps)
**Re-verification:** Yes. This regenerates the stale 2026-11-07T05:20:00Z report after the CSP enforcement flip, review iteration 2 (WR-30..33, migration 0008) and the UI audit fixes changed covered files.

## Automated evidence collected by the verifier (own process, not SUMMARY claims)

| Check | Command | Result |
| ----- | ------- | ------ |
| Backend suite | `cd api && .venv/bin/python -m pytest -q` | **416 passed**, 2 warnings (SQLite cannot reflect the expression index `uq_users_username_lower`; expected) |
| UI tests | `cd ui && npm test` | **126 passed** (22 files) |
| UI lint | `npm run lint` | 0 errors, 1 pre-existing warning (`TicketList.tsx:125` exhaustive-deps, logged in deferred-items.md) |
| UI build | `npm run build` (`tsc -b` + vite) | pass (chunk-size warning only) |
| Contract drift | `python -m src.export_openapi openapi.json` + `npm --prefix ui run codegen` + `git status --porcelain api/openapi.json ui/src/shared/api/generated` | **empty** (no drift) |
| Alembic heads | `.venv/bin/alembic heads` | single head **`0008 (head)`** |
| CI | `gh run list --repo ulbi-project-group-12/project-tracker --limit 3` | run 42345209897 on `6ef425d` (last code commit): **success**, jobs api, ui, contract all success; 42342896882 success; 42342745405 (a593f6d) cancelled, superseded by the later green runs. Local HEAD `45f1063` is one commit ahead of origin and changes only `01-UAT.md` |
| Plan artifacts | `verify.artifacts` on all 9 plans | 36/37; the one miss is 01-02's `contains: Content-Security-Policy-Report-Only` on `ui/nginx.conf`, superseded by the planned enforcement flip (see Required Artifacts) |
| Plan key links | `verify.key-links` on all 9 plans | 24/25; the miss is 01-03's link from `api/src/mcp_server.py`, superseded by the 01-06 package split; the gate holds in `api/src/mcp_server/auth.py:_actor` |
| Production secret guard | `ENVIRONMENT=production JWT_SECRET=short python -c "import src.core.config"` | `Value error, JWT_SECRET must be a random value of at least 32 characters when ENVIRONMENT=production` |
| Seed refusal | `ENVIRONMENT=production ... python -m src.cli seed` | refusal message, **exit 1** |
| Held-out backstop checks | verifier-written test run from the scratchpad against the repo's fixtures (not committed) | **7 passed** (see Behavioral Spot-Checks) |
| Debt markers | TBD/FIXME/XXX over the 175 implementation files changed since the phase base `dc2e29e` | none |

## User Flow Coverage (MVP mode)

| Step of the user story | Expected | Evidence in codebase | Status |
| ---------------------- | -------- | -------------------- | ------ |
| Lead invites a teammate | Lead-only creation, server-generated one-time temporary password | `user_service.create_user` (`require_lead`, generated password, Argon2 hash, `must_change_password=True`), `POST /users`, `features/UserForm` + `OneTimeSecret`, CLI `create-user --role`; UAT 0, 5, 6 | VERIFIED |
| Teammate gets their own account | Can do nothing until they set their own password, on every surface | `get_current_user` gate on every non-public route, `_actor` gate in all 12 MCP tools, `test_pending_jwt_is_refused_everywhere`, `test_pending_api_token_is_refused_everywhere`, `test_pending_user_is_refused_by_every_mcp_tool`; UAT 2, 4, 7 | VERIFIED |
| Lead/member roles | Exactly two roles, lead-only management, identical on UI/REST/MCP | `ck_users_role`, `authz.require_lead` in services and MCP tools before `_target`, `test_authz_matrix.py`, held-out ordering test; UAT 7, 8, 10, 12 | VERIFIED |
| Nobody can take over another account | Own-password-only changes, sessions die on change/reset/deactivate, case-variant usernames impossible, unsafe uploads/defaults refused, CSP enforced | `prepare_password_change`/`apply_password_change` (current password required, compare-and-set, tv bump), `token_version` checks, refresh denylist with successor tracking (0007/0008, ADR 0012), `uq_users_username_lower`, attachment sniffing + sandbox CSP, production guard, **enforced** SPA CSP; UAT 9, 11, 16, 17, 19 and addendum | VERIFIED |
| Team can start working | CI green, docs current, deployed | CI green on the last code commit; ARCHITECTURE.md, ADRs 0001..0012, CLAUDE.md current (points at 0008, next 0009); production at 0008 (UAT addendum) | VERIFIED |

The `[outcome]` clause ("the team can start working in it without anyone being able to take over another account") is observably true: the capability is built, deployed, and exercised end to end with real accounts in UAT. Production currently holds only the lead (`andrew`, UAT 16); creating the 8 real accounts is the lead's operational use of the shipped feature, not a code deliverable. It is noted under Operational follow-up and is not counted as a verification item.

## Goal Achievement

### Observable Truths (Roadmap Success Criteria, the contract)

| # | Truth | Status | Evidence |
| - | ----- | ------ | -------- |
| 1 | Lead creates an account on the Users page and sees a one-time temp password; teammate can do nothing until they set their own password, enforced the same way in UI, REST, API-token creation and MCP | VERIFIED | `users.py` create -> `user_service.create_user`; `core/deps.py:get_current_user` raises `password_change_required`; `POST /api/v1/auth/api-tokens` is gated; `mcp_server/auth.py:_actor`; UI `AuthGuard.tsx`, `rtkApi.ts`. Tests: forced-change matrices built from the app's route table, MCP every-tool test. UAT 2, 6, 7 (real browser, two contexts) |
| 2 | Member changes only own password with the current one; change/reset/deactivation logs the user out everywhere; lead deactivates and reactivates | VERIFIED | `auth.py:change_password` acts on the caller only; WR-32 moved the Argon2 work outside the write lock but `prepare_password_change` still verifies the current password and `apply_password_change` does a compare-and-set on `password_hash` + `token_version` and bumps tv. `reset_password` bumps tv and revokes API tokens; deactivation blocks via `is_active` in `deps` and `ApiTokenVerifier`. Tests: `test_tracer_reset_revokes_access_refresh_and_api_tokens`, `test_self_change_kills_other_sessions_but_keeps_api_tokens`, `test_deactivate_blocks_jwt_and_api_token_then_reactivate_restores`, 16 tests in `test_refresh_denylist.py` (including WR-31 `test_lost_refresh_response_ends_only_this_browser`, `test_reuse_after_the_grace_window_with_a_used_successor_is_theft`, WR-33 `test_logout_racing_a_refresh_also_revokes_the_rotated_cookie`). UAT 9, 11, addendum |
| 3 | Member gets forbidden on lead-only actions from UI, REST and MCP; last lead cannot be demoted or deactivated; CLI can grant lead back | VERIFIED | `require_lead` before existence in services and in `set_user_role`/`set_user_active`; `_ensure_not_last_active_lead`; CLI `set-role` with SYSTEM. Tests: `test_member_is_forbidden_on_rest`/`_on_mcp`, `test_two_leads_deactivate_one_then_the_second_is_409`, `test_cli_refuses_to_demote_the_last_lead`, `test_cli_set_role_lead_promotes_a_member`; held-out ordering test. UAT 7, 8, 10, 12 |
| 4 | Unsafe inputs/defaults refused: HTML/SVG download, allowlisted images inline; CSP blocks injected scripts (report-only first, then enforced); `Andrey`/`andrey` cannot coexist, login in any case; production refuses the default JWT secret and seed | VERIFIED | Attachments: `sniff_mime`/`safe_mime`, `INLINE_ALLOWLIST` without SVG, octet-stream + attachment + nosniff + sandbox CSP; `test_attachments_security.py`; UAT 17. CSP: **Report-Only first** (commit 8dfce75, shipped in release c3110f6; `git show c3110f6:ui/nginx.conf` has the Report-Only header twice; production bake recorded in UAT 19), **then enforced**: `ui/nginx.conf:57` and `:67` send `Content-Security-Policy` in `location /` and `location /assets/` only, not at server level, `/api/` or `/mcp`; `test_nginx_csp.py` pins the enforced name (a revert to Report-Only fails `test_one_header_name_in_exactly_the_two_spa_locations`) and the exact value; production serves it on /, /login and /assets/ (UAT 19, addendum). The `https://static.cloudflareinsights.com` script source is documented in docs/ARCHITECTURE.md:130. Usernames: `uq_users_username_lower`, `get_user_by_username_ci`; `test_usernames.py`; UAT 2, 5, 7. Guards: re-run above, UAT 10, 17 |
| 5 | CI on every push/PR (lint, type checks, backend + UI tests, build, migration checks, OpenAPI drift); ARCHITECTURE.md covers components, data model, request flows, deploy topology; CLAUDE.md not Skuware-era; ADR for the layer-first layout | VERIFIED | `.github/workflows/ci.yml`: three independent jobs api/ui/contract, green on the last code commit; drift re-run here is empty; single head 0008. Type checks are `tsc -b` for the UI only, per D-32 (noted, not a gap). `docs/ARCHITECTURE.md` sections plus "Extended by" markers; CLAUDE.md current; `docs/adr/0001-layer-first-backend-layout.md`, index 0001..0012 |

**Score:** 5/5 roadmap truths verified.

### Plan must-have truths (119 across 9 plans)

| Plan | Truths | Verified | Not verified | Notes |
| ---- | ------ | -------- | ------------ | ----- |
| 01-01 platform baseline | 11 | 11 | 0 | ci.yml api job, uv.lock, BEGIN IMMEDIATE (`test_sqlite_txn.py`), 0006 (`test_migrations.py`), single head (now 0008) |
| 01-02 security hardening | 13 | 13 | 0 | The CSP truth named Report-Only; that stage shipped and baked (8dfce75, release c3110f6, UAT 19) and was then flipped to enforced as the plan itself scheduled (the plan's acceptance criterion accepts either header name). The plan truth is superseded by the stronger roadmap requirement, which is met. SEC-03 ordering backstop: verified by the held-out test (5 mixed-type uploads keep upload order) |
| 01-03 forced first login | 12 | 12 | 0 | Gate in `api/src/mcp_server/auth.py:_actor` (superseded path for the declared key link) |
| 01-04 sessions and lead controls | 13 | 13 | 0 | tv claim, refresh check, reset/deactivate/reactivate, last_lead, CI lookups, dummy-hash timing, CLI temp passwords |
| 01-05 contract and UI CI | 9 | 9 | 0 | Drift check re-run clean |
| 01-06 roles everywhere | 11 | 11 | 0 | ROLE-02 ordering backstop: held-out test with inputs the executor did not use (empty role, `superuser`, `LEAD `, `owner`, missing target) shows REST 403 `forbidden` = MCP `(code: forbidden)` for members, and `role_invalid` on both for a lead |
| 01-07 forced change UI | 13 | 13 | 0 | Mid-session backstop: observed directly in UAT 9 (reset; the second context landed on Login with the banner). The deactivation variant takes the same base-query path with code `account_deactivated`: backend `test_deactivate_blocks_jwt_and_api_token_then_reactivate_restores`, UI `rtkApi.test.ts:76` and `LoginPage.test.tsx:46`, and UAT 11 observed the deactivated refusal |
| 01-08 Users page | 28 | 27 | 1 backstop | 375px reveal wrap: UAT 18. E3-E9 default rendering: UAT 6, 11 and 01-UI-REVIEW. E4 confirm loading and mapped error: UAT 11 (loading), UAT 12 ("Only a lead can do that."), UI-AUDIT-2 added Reactivate loading. **E7 long-name ellipsis at 160px at desktop width: not observed anywhere** (UAT 18 observed only the below-sm avatar-only half, before UI-AUDIT-1 rebuilt the trigger as a Button) -> human item |
| 01-09 docs | 9 | 9 | 0 | PLAT-03 concurrency backstop: direct observation, `docs/ARCHITECTURE.md:26`, `:106`, `:133` "Extended by: Phase N" markers |

**Plan truths:** 118/119 verified; 1 backstop truth insufficient_spec (human). behavior_unverified: 0. Every behavior-dependent truth (revocation, refresh reuse and logout races, last-lead race, forced-change gate, BEGIN IMMEDIATE, the change-password compare-and-set) has a named test in the 416-test suite that passed in this run.

### Prohibitions

| Plan | Prohibition | Tier | Disposition | Enforcement evidence |
| ---- | ----------- | ---- | ----------- | -------------------- |
| 01-03 | MUST NOT return/log/store/expose a temporary password beyond the single create/reset response | test | enforced | `test_tracer_create_forced_change_then_work` (caplog + event payloads), `test_tool_names_are_exactly_the_twelve_and_never_handle_passwords`, UserForm/UserAdminActions store tests; UAT 6 (nothing in storage/URL, gone from the DOM after close) |
| 01-04 | MUST NOT delete/anonymize/reassign a deactivated user's data | test | enforced | `test_deactivation_keeps_tickets_comments_watches_attachments_history` |
| 01-04 | MUST NOT let a lead choose or learn a teammate's permanent password | test | enforced | `test_reset_takes_no_password_from_the_lead`, `test_reset_ignores_a_supplied_password`. The residual path (the lead could use the temporary password first) is recorded as accepted risk AR-03 in 01-SECURITY.md, which closes the previous report's decision item |

### Required Artifacts

| Artifact | Status | Details |
| -------- | ------ | ------- |
| `api/src/core/deps.py` | VERIFIED, WIRED | every router; `check_session` used by `auth_service` |
| `api/src/services/user_service.py` | VERIFIED, WIRED | REST users/auth, MCP user tools, CLI; WR-32 split into `prepare_password_change`/`apply_password_change` |
| `api/src/services/auth_service.py` + `api/src/models/revoked_refresh_token.py` | VERIFIED, WIRED | `spend_refresh_token`/`revoke_refresh_token` with `successor_jti`, used by `/auth/refresh` and `/auth/logout` |
| `api/src/services/authz.py` | VERIFIED, WIRED | `require_lead` in services and MCP user tools |
| `api/src/mcp_server/auth.py` | VERIFIED, WIRED | `_actor` in all 12 tools; `ApiTokenVerifier` refuses revoked tokens and inactive owners and re-reads after commit |
| `api/src/services/attachment_service.py` | VERIFIED, WIRED | `safe_mime` in download and every `AttachmentResponse` |
| `api/alembic/versions/0006`, `0007`, `0008` | VERIFIED | single head 0008; 0008 is a plain `op.add_column` on `revoked_refresh_tokens` (no batch mode, tickets/comments untouched); `test_0008_upgrade_from_0007_state_keeps_rows_and_triggers`, `test_0008_downgrade_drops_only_the_column` pass; production at 0008 (UAT addendum) |
| `ui/nginx.conf` | VERIFIED (enforced CSP) | `verify.artifacts` reports "Missing pattern: Content-Security-Policy-Report-Only": the 01-02 artifact pattern describes the pre-flip stage. Superseded by the scheduled enforcement (D-24), which the roadmap requires |
| `ui/src/app/providers/router/AuthGuard.tsx`, `RequireLead.tsx` | VERIFIED, WIRED | forced redirect, `/users` wrapped in RequireLead |
| `ui/src/features/UserForm`, `UserAdminActions`, `shared/ui/OneTimeSecret` | VERIFIED, WIRED | generated hooks; Reactivate now has a loading state and a double-submit guard (UI-AUDIT-2) |
| `ui/src/widgets/Header/Header.tsx` | VERIFIED, WIRED | trigger is a keyboard-reachable `Button` with `aria-label` (UI-AUDIT-1); ellipsis CSS present (visual check pending, human item) |
| `.github/workflows/ci.yml` | VERIFIED | green |
| `docs/ARCHITECTURE.md`, `docs/adr/*`, `CLAUDE.md` | VERIFIED | content checks above; ADR 0012 records the WR-31/IN-32/WR-33 refresh semantics |

### Key Link Verification

| From | To | Status | Details |
| ---- | -- | ------ | ------- |
| 24 declared links (plans 01, 02, 04-09) | various | WIRED | `verify.key-links` all verified |
| 01-03: `api/src/mcp_server.py` | `api/src/models/user.py` (must_change_password check) | WIRED (superseded path) | 01-06 split the module into the `api/src/mcp_server/` package; `_actor` raises on `must_change_password` |
| `/auth/refresh`, `/auth/logout` | `auth_service.spend_refresh_token` / `revoke_refresh_token` | WIRED | covered by `test_refresh_denylist.py` |
| nginx `/api/` location | API responses (attachment sandbox CSP) | WIRED | no `add_header` CSP and no `proxy_hide_header` in `/api/`; the Caddy edge (`deploy/edge/ulbi.caddy`) removes no response headers |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
| -------- | ---- | ------ | --------- | ------ |
| UsersPage table | users list | `useListUsersQuery` -> `GET /api/v1/users` -> DB select | yes | FLOWING |
| One-time reveal | `temporary_password` | create/reset mutation response, component state only | yes | FLOWING |
| Header role tag / Sidebar Users item | `user.role` | `/auth/me` -> DB row | yes | FLOWING |
| Login banners | logout reason | base-query refresh failure code -> `sessionExpired({reason})` | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| ROLE-02 ordering, member, 4 invalid roles, REST vs MCP (held-out) | scratch `test_member_forbidden_wins_over_invalid_role_on_rest_and_mcp[...]` | REST 403 `forbidden`, MCP `(code: forbidden)` for every input | PASS |
| ROLE-02 ordering, member, missing target + invalid role (held-out) | scratch `test_member_forbidden_wins_over_missing_target_and_invalid_role` | forbidden on both | PASS |
| ROLE-02 precedence for a lead (held-out) | scratch `test_lead_precedence_matches_between_rest_and_mcp` | `role_invalid` on both | PASS |
| SEC-03 ordering, 5 mixed uploads (held-out) | scratch `test_attachment_list_keeps_upload_order_with_mixed_types` | upload order kept; HTML/SVG -> octet-stream, PNG/GIF inline, mislabeled PNG -> image/png | PASS |
| Prod refuses short JWT secret | `ENVIRONMENT=production JWT_SECRET=short python -c "import src.core.config"` | ValueError naming the rule, no secret echoed | PASS |
| Prod refuses seed | `ENVIRONMENT=production ... python -m src.cli seed` | refusal, exit 1 | PASS |
| Contract has no drift | export + codegen + porcelain | empty | PASS |
| Single Alembic head | `alembic heads` | `0008 (head)` | PASS |

The held-out tests ran against the repo's own fixtures (`src.tests.conftest`) from the session scratchpad and were not added to the repo; `git status` stayed clean apart from the pre-existing untracked `.planning/milestone.lock`.

### Probe Execution

No `scripts/*/tests/probe-*.sh` exist and no plan declares a probe. Step 7c: not applicable.

### Requirements Coverage

| Requirement | Source Plan(s) | Status | Evidence |
| ----------- | -------------- | ------ | -------- |
| SEC-01 | 01-03, 01-04, 01-07 | SATISFIED | change-password requires the current password, caller only, compare-and-set; reset lead-only; `UserPatchRequest` forbids password fields; UAT 3, 8 |
| SEC-02 | 01-04, 01-07 | SATISFIED | tv bump on change/reset/deactivate; `check_session` on access and refresh; single-use refresh with successor tracking (0008); API tokens revoked on reset, blocked on deactivation; UAT 9, 11, addendum |
| SEC-03 | 01-02 | SATISFIED | sniffing, inline allowlist without SVG, octet-stream + attachment, nosniff, sandbox CSP; held-out ordering check; UAT 17 |
| SEC-04 | 01-02 | SATISFIED | Report-Only shipped and baked in production, then enforced (a593f6d); `test_nginx_csp.py` pins it; production serves the enforced header (UAT 19, addendum). REQUIREMENTS.md `[x]` / Complete is now accurate |
| SEC-05 | 01-02 | SATISFIED | Settings production guard; seed exits 1; compose `ENVIRONMENT: production`; UAT 10, 17 |
| SEC-06 | 01-01, 01-03, 01-04, 01-07, 01-08 | SATISFIED | `uq_users_username_lower`; case-insensitive lookups in login, CLI, MCP, create, rename; UAT 2, 5, 7 |
| ACCT-01 | 01-03, 01-04, 01-08 | SATISFIED | REST/CLI create with generated temp password, one-time UI reveal; UAT 0, 6 |
| ACCT-02 | 01-03, 01-06, 01-07 | SATISFIED | server-side gate on REST, API-token requests, token creation and MCP; UI redirect; UAT 2, 7 |
| ACCT-03 | 01-04, 01-08 | SATISFIED | reset, deactivate, reactivate on REST, MCP and UI; CLI reset; UAT 9, 11 |
| ROLE-01 | 01-01, 01-06, 01-08 | SATISFIED | `ck_users_role` lead/member; ADR 0010 |
| ROLE-02 | 01-03, 01-06, 01-08 | SATISFIED | REST + MCP forbidden matrix, authorization before existence, held-out ordering check; UAT 8 |
| ROLE-03 | 01-04, 01-06, 01-08 | SATISFIED | `last_lead` on REST, MCP, CLI; `cli set-role --role lead`; UAT 10 |
| PLAT-01 | 01-01, 01-05 | SATISFIED | ci.yml three jobs, green. Type checks = `tsc -b` (UI) only, per D-32 |
| PLAT-02 | 01-05, 01-06 | SATISFIED | generated client; contract job; drift re-run clean |
| PLAT-03 | 01-09 | SATISFIED | ARCHITECTURE.md sections + "Extended by" markers |
| PLAT-04 | 01-09 | SATISFIED | ADRs 0001..0012, index in order |

All 16 phase requirement IDs appear in at least one plan's `requirements` field and in REQUIREMENTS.md's traceability table as Phase 1. REQUIREMENTS.md maps no other IDs to Phase 1 (PLAT-05/06 are Phase 4), so there are no orphaned requirements.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| `api/src/tests/test_nginx_csp.py` | 1-7 (docstring) | Says "Either header name is accepted", but `CSP_NAMES` (line 24) now accepts only the enforced name | Info | Stale comment only; the assertions are correct and do fail on a revert to Report-Only |
| `.planning/phases/01-secure-team-onboarding/01-02-PLAN.md` | 37, 53-54 | Artifact `contains: Content-Security-Policy-Report-Only` no longer matches after the planned flip | Info | `verify.artifacts` flags it; superseded by design |
| `ui/src/widgets/TicketList/TicketList.tsx` | 125 | exhaustive-deps warning | Info | Pre-existing, logged |
| `api/src/main.py` | app init | FastAPI title "SkuTickr API"; `/docs`, `/openapi.json` public | Info | Already in deferred-items.md / ARCHITECTURE known gaps; no secrets |
| 01-REVIEW-FIX.md | iteration 2 | IN-30, IN-31, IN-34..IN-39 deferred | Info | Info-level only, reasons recorded; 0 critical, all 4 iteration-2 warnings fixed |
| (phase files) | - | TBD/FIXME/XXX | none found | - |

### Human Verification Required

### 1. Header trigger with a long display name (01-08 E7 backstop)

**Test:** Sign in as a user with a 40+ character display name (or rename yourself temporarily in Settings). Look at the header at 1024px or wider, then narrow the window below 576px.
**Expected:** At 576px and up, the name is cut with an ellipsis at about 160px inside the account-menu button, the header does not wrap or overflow, and hovering shows the full name. Below 576px only the avatar shows.
**Why human:** This is a layout truth that can't be inferred. The CSS is present in `Header.tsx`. UAT 18 saw only the narrow-screen half, and that was before UI-AUDIT-1 rebuilt the trigger as an AntD `Button`. jsdom cannot measure layout.

Previous items 1-10 are closed. The UAT evidence for each:
- CSP flip: UAT 19 and the addendum.
- Invite flow: UAT 2, 4, 6, 7.
- Mid-session reset and deactivate: UAT 9 and 11.
- Demotion: UAT 12.
- Visual checks: UAT 18 and 11, except the E7 half above.
- MCP over real HTTP: UAT 8. Verifier refusal is covered by `test_lead_controls.py` and `test_sessions.py`, which call `ApiTokenVerifier().verify_token` directly without monkeypatching.
- Production hardening: UAT 16 and 17.
- Backstop ordering truths: the held-out run in this report.
- Temporary-password decision: AR-03 in 01-SECURITY.md.

### Operational follow-up (not a verification item)

- Production has only the lead account so far (UAT 16). Creating the 8 teammate accounts and having each one complete the forced change is how the lead uses the shipped feature. Every step of that flow is verified above.
- UAT 17 checked the attachment response headers against the local stack, not through the production edge. The config does not strip them: the nginx `/api/` location adds no CSP and hides no headers, and the Caddy site file removes no response headers. SPA headers were confirmed through Cloudflare. Running `curl -sI` against a real production attachment URL during onboarding would make this a direct observation.

### Gaps Summary

There are no code gaps. All five roadmap success criteria hold in the codebase and in production:
- The forced-change gate covers every REST route, API-token request and MCP tool.
- Lead-only actions are authorized inside services on every surface, with the last-lead guard.
- Sessions die on password change, reset and deactivation. Refresh tokens are single-use, and the 0008 successor tracking separates theft from a lost response without letting a thief keep a chain.
- Usernames are case-insensitive end to end. Attachments cannot render script. Production refuses the weak secret and the seed.
- The SPA CSP is now enforced and pinned by a test. This closes the previous report's only roadmap shortfall (SEC-04).

Gates re-run here: 416 backend and 126 UI tests pass, lint has 0 errors, the build passes, the contract has no drift, Alembic has a single head (0008), and CI is green on the last code commit.

The status is `human_needed` for one reason: a cosmetic check of the header with a long display name at desktop width. No run anywhere has observed it.

---

_Verified: 2026-11-07T06:10:09Z_
_Verifier: Claude (gsd-verifier)_

## Human verification outcome (orchestrator, 2026-11-07)

The one `human_needed` item, the header with a long display name at desktop and narrow widths, was checked in a browser on the local production build and passed. Evidence is in 01-UAT.md, under the iteration-2 addendum, last bullet. There are no open human items.
