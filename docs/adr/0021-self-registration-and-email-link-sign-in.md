---
id: 0021
title: Self-registration at /group12 and email-link sign-in
status: accepted
date: 2026-11-08
deciders: Andrew (lead), Claude
---

## Context
- Phase 1 ruled out self-signup (ACCT-01, the account notes of ADR 0010): a lead made every account by hand and handed over a temporary password. For eight teammates that is a chore, and a forgotten password needed the lead.
- The tracker had no email at all, so it could neither send a sign-in link nor confirm an address.
- Every teammate is in the private GitHub organization `ulbi-project-group-12`, and the server already holds an org-scoped `GITHUB_TOKEN` (ADR 0017).
- The lead asked for one fixed registration link and no invite tokens to manage (D-27).

## Options considered
1. **Keep lead-made accounts only:** no new risk, but onboarding and password recovery stay manual.
2. **Secret invite links (`/join/<token>`) with expiry, use caps and revoke:** a credential to rotate and leak, and a page of admin UI. Planned first, then dropped by the lead (D-27).
3. **GitHub OAuth:** proves ownership of the GitHub account, but needs an OAuth app, a callback and its secret. Considered and rejected by the lead for simplicity (D-31).
4. **A fixed public link `/group12` gated by org membership, plus email-link sign-in:** chosen.

## Decision
Option 4 (D-23 as amended by D-27..D-32, D-31, A13). It reverses Phase 1's no-self-signup rule.

**Registration.** `POST /api/v1/auth/register` (`registration_service`): validate the body, Argon2-hash the password, then, with no DB session open, `GET /users/{login}` for the numeric id and canonical login and `GET /orgs/{GITHUB_ORG}/members/{login}`, where only 204 counts. A 404 is 403 `not_org_member`. No token or org, a 302, 401, 403, 429, 5xx, a timeout, a canonical login that differs from the typed one other than in case, or an id below 1 is 503 `registration_unavailable` (fail closed). One BEGIN IMMEDIATE transaction then refuses a GitHub id or login bound to any account (active, deactivated or the system one) with 409 `github_account_taken`, creates an active `member` with no forced change and `self_registered_at` set, queues the confirmation mail, puts a `member_joined` bell notice in front of every active lead and logs `self-registration user=… github_user_id=…`. The role is never in the body (`extra: forbid`).

**Accepted risk: the gate proves org membership, not ownership** of the GitHub account. Someone who knows a member's login could register as them first, and so claim any org member's handle that is still free (A13). Mitigations: the lead's bell notice per registration naming the GitHub login; the unique `github_user_id` binding, so the real member's later attempt is refused with `github_account_taken` and they go to the lead; deactivation from the Users page; a small, private org; rate limits per IP (5/hour), for all clients (30/hour, 100/day) and per GitHub login (5/hour after validation, before Argon2 and GitHub; T-05.1-72 mitigated). The per-login count lives in memory and resets on an api restart (T-05.1-73, accepted).

**Accepted risk: registration's 409 codes reveal registered values** (code review WR-02). After D-27 removed the invite, `username_taken`, `email_taken` and `telegram_taken` can tell anyone who knows the login of an org member who has not registered yet whether a username, email or Telegram handle already belongs to an account. Accepted for a 9-person private org: the answer comes only after the GitHub gate and behind the three rate limits above.

**Email as a second identifier.** `users.email` (unique case-insensitively, private to its owner and leads; `telegram_handle` is visible to the team). Login takes a username or an email in the same `username` field, with the same dummy-Argon2 path and `invalid_credentials` for an unknown one. A self email change needs the current password or a fresh link session, and cancels the user's unused `login` and `verify_email` links (A3). `user_service.update_profile` itself refuses a self email change without the `EmailChangeProof` that `check_email_change_proof` returns, so the rule holds for every adapter. It sends at most 3 confirmation mails an hour and 6 a day (`VERIFY_RESEND_PER_USER_HOUR`, `VERIFY_EMAIL_DAILY_CAP`), together with resends; above that the change is 429 `rate_limited` and nothing is saved. An email equal to another account's username (a legacy, email-shaped one) is `email_taken`, because login looks an `@` identifier up by email first.

**Mail through a worker outbox and Resend.** Services queue `outbound_emails` rows inside the request transaction; the worker sends them (lease claim, then Resend over httpx with no session open, then the result), not FastAPI `BackgroundTasks` and not the Resend SDK (ADR 0016, the no-network-in-a-transaction rule). The drain takes `login_link` rows before any other kind, then the oldest due, so confirmation mail never delays a 15-minute sign-in link. Bodies are nulled after a send or a final failure. Expired pending rows are failed (bodies nulled) at the start of every drain, whatever the backend. A setup fault is a **hold**, not a message failure: Resend's 401 and 403 (a missing, revoked or restricted key, a sender domain not verified yet) and `invalid_from_address` return the claim's attempt, keep the bodies and wait 5 minutes, and the drain stops for the tick with one WARNING, so held rows wait until the setup is fixed or they expire. Only `sent` and `permanent` go on to the next row: a retry (5xx, timeout, transport), Resend's rate limit (429 `rate_limit_exceeded`, attempt returned, 10 s wait) and the quota end the tick. A drain claims no row after 20 s in all (`OUTBOX_STEP_DEADLINE_SECONDS`), and each send is cut off after 10 s as a whole. Caps: 3 links per address per 15 minutes and 10 per day, 3 confirmation mails per user per hour and 6 per day, 50 queued mails per hour and 90 per day, and a worker budget of 95 sends per rolling 24 h (Resend's free tier is 100 a day), whose last 20 (`EMAIL_LOGIN_LINK_RESERVE`) go to sign-in links only. Sender `noreply@ulbi.soadap.com`. No `_dmarc.ulbi` record: the apex `p=quarantine` policy covers the subdomain, and DKIM is verified before the first send (A7).

**Magic links.** One email holds a link (`/signin/link#<token>`, the token in the fragment) and a 6-digit code. Opening the page does nothing; a POST button spends it (`/auth/email-link/consume`), or the code (`/auth/email-link/code`, dead after 5 wrong tries). Links are hashed (sha256; the code as an HMAC bound to the link id), single use, purpose-bound (`login`, `lead_login`, `verify_email`), superseded by the next one of the same purpose, and live 15 minutes (confirmation links 48 hours). `POST /auth/email-link` always answers the same 202, and no faster than `EMAIL_LINK_MIN_RESPONSE_SECONDS` (0.3 s): a known address costs a few extra statements in the same transaction, and the floor hides that gap (code review WR-03; this replaces the earlier "accepted without padding", RESEARCH Pitfall 12). Refusals are one code, 400 `invalid_link`. Wrong codes kill only the code, never the token. A user's links take at most `LINK_CODE_MAX_WRONG_PER_DAY` (15) wrong codes in a rolling 24 h; above that the code path answers `invalid_link` without comparing the code and logs a WARNING with the user id, while the emailed token still works. The token and the code routes share one per-client and one global spend bucket.

**Accepted risk: denial of email sign-in by address** (code review WR-04). Anyone who knows an address can spend its per-address caps (3 per 15 minutes, 10 a day, counted from every client), so its owner gets no link for up to a day, and each request supersedes the owner's live link. The answer stays the same 202, so it reveals nothing. Accepted for a 9-person team: password sign-in and the lead's one-time link still work, and the wrong-code path can no longer kill the token.

**Forgot password = sign in by link, then set a password.** A link sign-in's access JWT carries `amr: "link"` (a string, not RFC 8176's array; internal) and `auth_time` (RESEARCH Pattern 3). For 15 minutes `POST /auth/change-password` needs no current password. Refreshed tokens never carry `amr`, and the change closes the window and cancels unused `login` and `lead_login` links (A3). A stolen link session can therefore change the password within those 15 minutes (T-05.1-24, accepted).

**The lead's one-time sign-in link.** `POST /users/{id}/login-link` (lead only) and `python -m src.cli login-link --username <u>` return a 24-hour single-use `lead_login` link, shown once; never over MCP, like temporary passwords. A lead can thus sign in as any active member (gate answer 5, T-05.1-41, accepted); the only trace is the log line `lead sign-in link created actor=… target=… link=…` on the `tracker.signin` logger. A lead may create one for themselves. A `lead_login` link never marks an email verified (A2). A lead reset cancels the user's unused `login` and `lead_login` links, and a deactivation cancels every unused link, so neither a leaked link nor a reactivation undoes the lockdown (code review CR-01).

## Consequences
**Easier:**
- A teammate in the org joins alone, and nobody needs the lead to recover a password.
- Sessions, `token_version`, the refresh denylist and `skut_` tokens are unchanged (D-24); MCP stays at 29 tools.

**Harder:**
- Two more public surfaces (registration and the email-link routes), each rate-limited and listed in CLAUDE.md "Public routes" and the route matrices.
- Mail deliverability now matters: the Resend key and the DNS records are part of the deploy (`deploy/README.md` "Email"). `deploy/scripts/dns.sh` record mode takes only plain DNS names, and never overwrites a TXT record of another kind (not the same `v=spf1`, DKIM or `v=DMARC1` tag) unless `--replace` is passed.
- ACCT-01 and the account notes of ADR 0010 are superseded in part: leads still create accounts and stay the only role managers, but an account no longer needs a lead.

**Revisit when:** the org stops being small and private, a registration is ever disputed, or Phase 6 adds Telegram sign-in.

## Follow-ups
- Notify the old address when an email changes, and Resend bounce webhooks (deferred).
