---
status: partial
phase: 01-secure-team-onboarding
source: [01-01-SUMMARY.md, 01-02-SUMMARY.md, 01-03-SUMMARY.md, 01-04-SUMMARY.md, 01-05-SUMMARY.md, 01-06-SUMMARY.md, 01-07-SUMMARY.md, 01-08-SUMMARY.md, 01-09-SUMMARY.md, 01-VERIFICATION.md]
started: 2026-11-07T05:25:00Z
updated: 2026-11-07T05:55:00Z
tester: orchestrator (YOLO mode, the user asked Claude to verify by running the app instead of waiting)
---

## Current Test

[testing paused — production items outstanding until the deploy]

## Method

- **Automated coverage (#1602):** 52 of 63 SUMMARY coverage entries auto-pass on the 399 backend and 120 UI tests, which are all green. The phase verifier (`01-VERIFICATION.md`) confirmed 112 of 119 plan truths in the codebase. Those entries are not repeated here.
- **Hands-on local UAT:** a fresh scratch SQLite DB was taken from empty to 0007 with real Alembic, and the first lead was created with the real CLI. The API was run with uvicorn, and the **production build** of the UI was served with `vite preview`, so the dev server's hot reload could not interfere. The flows were driven in Chrome with two isolated browser contexts, `lead` and `member`. REST and MCP were also called over real HTTP with real tokens. Test credentials lived only in the scratchpad.
- **Production:** the checks below marked `pending` run after `deploy/scripts/deploy.sh` and are recorded here.

## Tests

### 0. Cold start: migrations from empty and first lead via CLI
expected: `alembic upgrade head` runs 0001→0007 on an empty DB; `cli create-user --role lead` prints a one-time temporary password (no --password flag); the API boots and /health answers.
result: pass

### 1. CI api, ui and contract jobs (01-01, 01-05)
expected: three independent jobs (no `needs:`), green on push to main.
result: pass
evidence: GitHub Actions run 42341255691 on ba590ed was green for api, ui and contract. Earlier runs were 42329123321 (api only), 42333002115, 42336447634 and 42340461864, all success. ci.yml has jobs api/ui/contract and no `needs:`.

### 2. Lead first login is case-insensitive and forced onto "Set your password" (ACCT-02, SEC-06)
expected: `ANDREW` + temporary password logs in and lands on /change-password; a direct /users (with a reload through the refresh cookie) still lands there.
result: pass

### 3. Wrong temporary password on the forced page (D-12/D24)
expected: field error "That password is incorrect.", session stays (no logout).
result: pass
note: The first run against the Vite dev server ended on a permanent spinner. The cause was a dev-only hot-module reload: the verifier's codegen rewrote the generated client and Vite re-executed the store module mid-session. It did not happen on the production build, so it is not a product bug. A re-run on the production build passed.

### 4. Setting the password continues into the app with the lead nav
expected: success toast "Password set. Welcome to Project Tracker!", dashboard, sidebar shows Users.
result: pass

### 5. Case-duplicate username refused (SEC-06)
expected: creating `Andrew` while `andrew` exists shows "Username already taken, regardless of letter case." under the field.
result: pass

### 6. Create account → one-time temporary password (ACCT-01)
expected: reveal with the 16-char password, "shown only once" warning, copy buttons; Esc cannot dismiss; nothing in localStorage/sessionStorage/URL; after "I've saved the password" the secret is gone from the DOM.
result: pass

### 7. Teammate: mixed-case login, forced change, member nav, /users → 403 (ACCT-02, ROLE-01/02)
expected: `Ivan.Test` is held on /change-password; after setting a password, sidebar has 7 items (no Users); /users shows "Leads only" inside the app shell.
result: pass

### 8. Member refused identically over REST and MCP (ROLE-02, success criterion 3)
expected: 403 `forbidden` on create user, set role, reset password, deactivate, edit another's profile; PATCH with a password field → 422; MCP `set_user_role`/`set_user_active` → ToolError "(code: forbidden)"; exactly 12 MCP tools, none for passwords.
result: pass
evidence: All of the above held over real HTTP. The member's own `skut_` token worked with MCP `whoami`.

### 9. Lead reset kills every session and API token (SEC-02, ACCT-03)
expected: the reset confirm and reveal both say that sessions and API tokens end; the teammate's open tab goes to Login with "You've been logged out. Your password was changed or reset…" on its next request; the old password returns 401; all of their API tokens are revoked; must_change_password is set.
result: pass
evidence: The second context showed the banner. DB check: api_tokens 2 of 2 revoked, token_version went from 1 to 2.

### 10. Last-lead guard, recovery CLI, production guards (ROLE-03, SEC-05)
expected: the only lead's own row offers only a disabled "Make member" and no Deactivate; `cli set-role --username ANDREW --role member` is refused with `last_lead`; `seed` refuses when ENVIRONMENT=production; Settings refuses the dev JWT secret in production.
result: pass

### 11. Deactivate and reactivate (ACCT-03)
expected: the deactivate confirm says history stays; the row turns "deactivated" with a toast; the OK button shows loading; login with the correct password → `account_deactivated`, while wrong or unknown credentials → `invalid_credentials`; reactivate → 200.
result: pass

### 12. Demotion mid-session updates the nav without a reload (CR-UI-02)
expected: after a lead demotes a signed-in lead, that user's next lead action gets "Only a lead can do that." and the Users nav item and page switch to "Leads only" without a reload.
result: pass

### 13. MCP-SETUP.md (Russian) matches the tools (01-06)
expected: lists set_user_role and set_user_active as lead-only, 12 tools, accounts and resets web-only.
result: pass
note: Line 5 said "change your password in Settings after the first login". It now says the tracker asks for your own password at the first sign-in, and that the UI, API and MCP are blocked until you set it.

### 14. Docs read accurately for a newcomer (01-09)
expected: CLAUDE.md, ARCHITECTURE.md and README.md describe the tracker as built.
result: pass
note: The security audit found the root README still Skuware-era. It was rewritten (43ebec3), and CLAUDE.md now points at migration 0007, with 0008 as the next one.

### 15. deploy.sh first-lead bootstrap (only on an empty DB) (01-04)
expected: on an empty DB it creates a lead and saves the printed temporary password to the 0600 access file without printing it.
result: skipped
reason: This branch only runs when the production DB has no users; it has one, andrew. Exercising it would mean wiping production. Checked instead by reading the code and with `bash -n`; the CLI behaviour it wraps is covered by test_cli.py.

### 16. Production: migration on real data, andrew becomes lead, existing API tokens keep working
expected: the deploy snapshot runs before migrating; alembic goes 0005→0007; `users` holds andrew id 1 with role=lead; andrew's 2 `skut_` tokens still work; the old browser session is logged out once.
result: [pending]

### 17. Production headers through Cloudflare → Caddy → nginx (SEC-03/04/05)
expected: `Content-Security-Policy-Report-Only` on / and /assets/ only; attachments get nosniff and the sandbox CSP; ENVIRONMENT=production; seed refuses on the box.
result: [pending]

### 18. Visual check in production: 375px reveal, 320px Login banner, dark theme, header role label
expected: the password and long usernames wrap inside the modal at 375px; the Login banner wraps at 320px; dark theme is readable; the header menu shows name · @username · role tag.
result: [pending]

### 19. CSP enforcement flip after the Report-Only bake (SEC-04, success criterion 4)
expected: no violations from the app's own flows during the bake; then `Content-Security-Policy` (enforced) on / and /assets/, and the app still works.
result: [pending]

## Summary

total: 20
passed: 15
issues: 0
pending: 4
skipped: 1
blocked: 0

## Gaps

<!-- none found in local UAT -->

## Observations (non-blocking)

- After a teammate sets their own password, the lead's Users list still shows the teammate's "temp password" tag until the list refetches (reload or any users mutation). It is cosmetic and goes to the backlog.
- The login rate limit (5/min per IP) tripped during UAT, because scripted curl checks and the browser shared one IP. That is correct behaviour.
