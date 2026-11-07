---
phase: "1"
slug: "secure-team-onboarding"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-11-07"
---

# Phase 1 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail. Evidence (file:line, tests) per threat is in the gsd-security-auditor verdict summarised below; the register text is copied from the nine PLAN.md `<threat_model>` blocks.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| package registries → CI/dev | uv/npm/PyPI downloads become code that runs in CI and the image | see plan threat model |
| migration → production DB | 0006 rewrites the users table that auth depends on | see plan threat model |
| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan | see plan threat model |
| uploader → attachment store → other users' browsers | uploaded bytes are attacker-controlled | see plan threat model |
| internet → /api/v1/csp-report | unauthenticated POSTs | see plan threat model |
| env/compose → Settings | production configuration | see plan threat model |
| browser/API client → REST | bearer JWT or `skut_` token; request bodies untrusted | see plan threat model |
| AI client → MCP tools | API-token identity; arguments untrusted | see plan threat model |
| browser → /auth/refresh | the long-lived refresh cookie | see plan threat model |
| AI client → MCP verifier | long-lived `skut_` tokens | see plan threat model |
| operator shell → CLI | box access, trusted but auditable | see plan threat model |
| npm registry → ui devDependencies | build-time code | see plan threat model |
| CI runner → repo | workflow runs on every PR | see plan threat model |
| AI client → MCP user tools | the token owner's identity; arguments untrusted | see plan threat model |
| operator shell → CLI set-role | recovery path | see plan threat model |
| server responses → SPA state | codes drive routing; the server stays authoritative | see plan threat model |
| access token memory store | fresh token swapped in after change-password | see plan threat model |
| server → browser (temporary password) | the one place a temporary password is rendered | see plan threat model |
| repo docs → readers and AI assistants | docs are read by people and by Claude | see plan threat model |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-01-01 | Tampering | migration 0006 on prod users | high | mitigate | Duplicate abort before DDL; transactional DDL (a failure leaves 0005); explicit andrew backfill; 0005-state upgrade test; tested downgrade; deploy-script backup | closed |
| T-01-02 | Denial of service | lost updates / lock errors under concurrent writes | medium | mitigate | BEGIN IMMEDIATE + busy_timeout=5000 in `make_engine`; concurrency test asserts count 5 | closed |
| T-01-03 | Spoofing | case-variant username impersonation (`Andrew`/`andrew`) | high | mitigate | `uq_users_username_lower` unique index (race-free); constraint test | closed |
| T-01-04 | Elevation of privilege | stored XSS via SVG/HTML attachment | high | mitigate | Magic-byte sniffing, inline allowlist, octet-stream + attachment, nosniff, sandbox CSP, UI gating on server type (Task 1) | closed |
| T-01-05 | Tampering | injected script in the SPA | high | mitigate | CSP `script-src 'self'`, no unsafe-eval; Report-Only now, enforced after the bake (Task 2 + flip) — Report-Only CSP + /api/v1/csp-report sink in place (D-24); orchestrator flips to enforced after the production bake — see Audit trail | closed |
| T-01-06 | Denial of service | csp-report flood / log fill | medium | mitigate | 8 KB cap, 60/min limit, truncated three-field logging, no DB writes | closed |
| T-01-07 | Denial of service | slow download holds the write lock | medium | mitigate | `db.rollback()` before `FileResponse`; concurrency test | closed |
| T-01-08 | Spoofing | forged JWT with the default secret | high | mitigate | `_production_guard` in Settings; compose ENVIRONMENT marker | closed |
| T-01-09 | Spoofing | seeded demo users with known passwords | high | mitigate | `seed` exits 1 in production before DB access | closed |
| T-01-10 | Elevation of privilege | `PATCH /users/{id}` password/profile of others (exists today) | critical | mitigate | Schema `extra=forbid` without password; `update_profile` requires self or lead; tests | closed |
| T-01-11 | Elevation of privilege | pending user using REST, API tokens or MCP | high | mitigate | `get_current_user` is the safe default; `_actor` gate; route + tool matrix test | closed |
| T-01-12 | Information disclosure | temporary password leaking via logs/LLM | high | mitigate | Returned once in the 201 body only; never logged (caplog test); no MCP create tool (D-15) | closed |
| T-01-13 | Elevation of privilege | member creating accounts | high | mitigate | `require_lead` inside `user_service.create_user` (D-06), so REST and future MCP share it | closed |
| T-01-14 | Spoofing | guessing the current password with a stolen access token | medium | mitigate | slowapi `LOGIN_RATE_LIMIT` on `/auth/change-password`; 400 without detail leakage | closed |
| T-01-15 | Spoofing | stolen refresh cookie survives a reset | high | mitigate | `tv` claim required and checked by `check_session` in deps and refresh (Task 1) | closed |
| T-01-16 | Spoofing | compromised API token after a reset | high | mitigate | `reset_password` revokes all of the user's API tokens (D-11) | closed |
| T-01-17 | Denial of service | last lead deactivated, nobody can manage users | medium | mitigate | `_ensure_not_last_active_lead` under BEGIN IMMEDIATE; CLI recovery in 01-06 | closed |
| T-01-18 | Information disclosure | login timing reveals usernames | low | mitigate | dummy Argon2 verify for unknown users; one error code for unknown/wrong | closed |
| T-01-19 | Spoofing | `Andrey`/`andrey` lookalike accounts | high | mitigate | `get_user_by_username_ci` at every lookup plus the DB index from 01-01 | closed |
| T-01-20 | Information disclosure | temp password in shell history | medium | mitigate | the CLI generates the password and has no `--password` option | closed |
| T-01-21 | Tampering | workflow token abuse from PRs | medium | mitigate | `permissions: contents: read`; no secrets used; actions pinned to exact tags | closed |
| T-01-22 | Tampering | drifted client calling removed or changed endpoints | low | mitigate | contract job runs `git diff --exit-code` on schema + client | closed |
| T-01-23 | Information disclosure | csp-report sink advertised in the public schema | low | mitigate | `include_in_schema=False` (01-02); acceptance check that `openapi.json` lacks it | closed |
| T-01-24 | Elevation of privilege | member calls set_user_role/set_user_active over MCP | high | mitigate | `require_lead` in `user_service`; `mcp_adapter`; D-09 matrix test | closed |
| T-01-25 | Denial of service | last lead demoted, nobody can manage users | medium | mitigate | `_ensure_not_last_active_lead` on demotion; `cli set-role --role lead` recovery | closed |
| T-01-26 | Information disclosure | temporary password via an LLM provider | high | mitigate | No create/reset MCP tools; tool-name assertion test (D-15) | closed |
| T-01-27 | Information disclosure | raw exceptions leaking internals to the model | low | mitigate | One adapter maps AppError to `ToolError(detail + code)`; other exceptions stay masked by the SDK | closed |
| T-01-28 | Information disclosure | `/mcp/t/<token>/` paths in logs after the split | medium | mitigate | `main.py` `_DropTokenPaths` and `_TokenInPath` unchanged; the split keeps the `build_mcp_app` import | closed |
| T-01-29 | Elevation of privilege | client-only gating bypassed | low | accept | UI gating is UX only; the server enforces D-14 (01-03 matrix). Documented in UI-SPEC §1 — accepted (UI gating is UX only; server 403 is the boundary, verified under T-01-11/T-01-24) | closed |
| T-01-30 | Spoofing | spoofed logout banner via URL | low | mitigate | `logoutReason` lives in the Redux slice, never in the query string (UI-SPEC D17) | closed |
| T-01-31 | Information disclosure | raw server detail shown to users | low | mitigate | `getErrorCode`/`errorMessage` map codes to fixed copy; unknown codes give the generic copy — closed after audit: legacy ticket forms now use errorMessage(getErrorCode()) — commit 177dcd0 | closed |
| T-01-32 | Information disclosure | temporary password persisting in client state/cache | medium | mitigate | Component state only, cleared on close; `destroyOnHidden`; mutation result read once; never in Redux, URL or storage | closed |
| T-01-33 | Elevation of privilege | member reaching user management through the UI | low | accept | UI gating is UX; the server 403 on every lead-only mutation is the boundary (01-03/01-06 matrices) — accepted (same as T-01-29) | closed |
| T-01-34 | Denial of service | lead removes the last lead through the UI | low | mitigate | Client disables the items when `activeLeadCount === 1`; the server `last_lead` guard is authoritative | closed |
| T-01-35 | Information disclosure | secrets or tokens copied into docs | medium | mitigate | Executor rule: never copy `.env`, token or secret values; examples use placeholders such as `$TOKEN` | closed |
| T-01-36 | Tampering | stale docs misleading future changes (e.g. "everyone is admin") | low | mitigate | Negative grep on Skuware-era phrases; path-existence check on ARCHITECTURE.md — closed after audit: root README.md rewritten — commit 43ebec3 | closed |
| T-01-SC | Tampering | uv / PyPI installs | high | mitigate | Per D-39 (user decision; the protocol's blocking checkpoint is replaced): exact uv 0.13.5, ruff==0.17.2, setup-uv v10.3.2, lock resolved with exclude-newer 2026-10-23, so nothing younger than 14 days is installed; `uv sync --locked` in CI. No new runtime dependency | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-01 | T-01-29 | Client-side forced-change routing is UX only; every REST route and MCP tool refuses a pending user server-side (T-01-11). | plan 01-07 threat model (YOLO, orchestrator) | 2026-11-07 |
| AR-03 | (verifier note, ACCT-01) | The lead sees each one-time temporary password and could sign in as the teammate before they do (and choose the password). Inherent to lead-issued accounts without email/invite links (deferred in CONTEXT). Detectable: the teammate's temp password then fails, and the activity history shows the change; the lead is the trust root of this 9-person team. | orchestrator (YOLO), after verifier | 2026-11-07 |
| AR-02 | T-01-33 | Client-side lead gating (RequireLead/Sidebar) is UX only; lead-only mutations are refused in services for REST, MCP and CLI (T-01-24, D-09 matrix). | plan 01-08 threat model (YOLO, orchestrator) | 2026-11-07 |

*Accepted risks do not resurface in future audit runs.*

### Known gaps outside the register (documented, not blocking)

- Any member can delete any ticket or comment (D-36) — `docs/ARCHITECTURE.md` known gaps; gate in a later phase.
- 23 Info findings from the code review are deferred (`01-REVIEW-DISPOSITION.md`), incl. `--forwarded-allow-ips='*'` (per-IP limits rely on the shared edge forwarding only Cloudflare client IPs), dev extras + root user in the API image, Actions/base images pinned by tag not digest.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-07 | 37 | 35 | 2 (low, non-blocking: T-01-31, T-01-36) | gsd-security-auditor (ASVS L1, block_on high) |
| 2026-11-07 | 37 | 37 | 0 | orchestrator — T-01-31 fixed (177dcd0), T-01-36 fixed (43ebec3) |

**CSP enforcement (T-01-05):** shipped as `Content-Security-Policy-Report-Only` per D-24. The enforced flip (`Content-Security-Policy` in `ui/nginx.conf`, two lines) happens after the production bake and is recorded in the phase VERIFICATION/UAT evidence.

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-07 (YOLO mode; gsd-security-auditor verdict + orchestrator follow-up fixes)
