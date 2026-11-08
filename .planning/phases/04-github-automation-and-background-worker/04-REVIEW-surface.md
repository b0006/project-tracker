---
phase: 04-github-automation-and-background-worker
lane: surface
reviewed: 2026-11-08T08:03:38Z
depth: standard
files_reviewed: 41
files_reviewed_list:
  - api/pyproject.toml
  - api/src/api/v1/__init__.py
  - api/src/api/v1/github.py
  - api/src/api/v1/github_webhook.py
  - api/src/api/v1/notifications.py
  - api/src/api/v1/reports.py
  - api/src/api/v1/ticket_responses.py
  - api/src/api/v1/tickets.py
  - api/src/api/v1/users.py
  - api/src/cli.py
  - api/src/main.py
  - api/src/mcp_server/__init__.py
  - api/src/mcp_server/auth.py
  - api/src/mcp_server/serializers.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/tools/__init__.py
  - api/src/mcp_server/tools/github.py
  - api/src/mcp_server/tools/reports.py
  - api/src/mcp_server/tools/team.py
  - api/src/mcp_server/tools/tickets.py
  - api/src/schemas/__init__.py
  - api/src/schemas/auth.py
  - api/src/schemas/event.py
  - api/src/schemas/github.py
  - api/src/schemas/report.py
  - api/src/schemas/team.py
  - api/src/schemas/ticket.py
  - api/src/schemas/user.py
  - api/src/services/auth_service.py
  - api/src/services/event_logger.py
  - api/src/services/mentions.py
  - api/src/services/report_service.py
  - api/src/services/team_query_service.py
  - api/src/services/ticket_service.py
  - api/src/services/user_service.py
  - .env.example
  - .github/workflows/ci.yml
  - deploy/README.md
  - deploy/compose.yml
  - deploy/scripts/remote-install.sh
  - docker-compose.dev.yml
findings:
  critical: 0
  warning: 6
  info: 9
  total: 15
status: issues_found
---

# Phase 4: Code Review Report (lane: surface)

**Reviewed:** 2026-11-08T08:03:38Z
**Depth:** standard (diff `9d1378d..HEAD` for pre-existing files; called functions in `github_service`, `worker/runners`, `integrations/github_client`, `core/github_keys`, `core/deps`, `core/db`, `ui/nginx.conf` read to trace behaviour)
**Files Reviewed:** 41
**Status:** issues_found

## Summary

The checks in the focus list mostly hold up when traced:

- **Authorization comes first in the services.** Every new lead route goes through a service that calls `require_lead` before any lookup: `status`, `job_states`, `recent_deliveries`, `list_unmapped`, `map_unmapped`, `dismiss_unmapped`, and `reconcile_scope` (called from `runners.reconcile`). `update_profile` gates `github_login` and `send_invite` as lead-only before the existence check.
- **Forced-change gate.** Every new route uses `get_current_user`. `test_forced_change.py` walks every route and lists the webhook as public.
- **Webhook.** It is public, fails closed (503 before the body is read) and checks HMAC over the raw bytes with `compare_digest`. The session starts lazily, so the first DB statement runs after the signature check. The app has no slowapi decorator or middleware for it, and it is hidden from the schema.
- **System user.** The `github` account is excluded by `is_system` in login, the JWT and API-token paths, MCP auth, `_actor`, the users list and detail, assignee validation, mentions, the team and report rosters, `whoami`, MCP username resolution and the bootstrap count.
- **`untrusted()` wrapping.** It covers PR title, head/base/default refs and author login in `ticket_dev_status`, `link_pr`, `team_status`, `my_work.reviews` and `github_hints`, plus GIT_LINK and GitHub-sourced history payloads.
- **SSRF.** `link_pr` validates the URL with an anchored `\Z` regex pinned to `GITHUB_ORG`. It builds the canonical URL server-side and fetches only through the client's checked API path, with no session open.
- **Secrets and ids.** No response model leaks a secret or `github_user_id` (`UserResponse` drops it and derives `github_linked`).

The defects found are in operational correctness of the deploy surface (secret preflight, stale `current` after post-`up` failures, nginx upstream caching after api-only recreation, the rollback command), one error-code contract problem in `link_pr`, and one robustness gap that can lose the one-time temporary password.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: A bad `GITHUB_WEBHOOK_SECRET` is only caught after the old stack is stopped, causing an outage

**File:** `deploy/scripts/remote-install.sh:52-68, 104, 141-146`
**Issue:** The script only checks that the key line exists (`grep -q '^GITHUB_WEBHOOK_SECRET='`) and keeps an existing value "even empty, byte for byte". It never checks the value before `compose up`:
- **Empty value** (the "off" state that `.env.example` documents: "Empty refuses every delivery (503)"). `up` replaces api, worker and ui. Then the new webhook smoke check gets 503 and dies (line 144), so every deploy fails *after* the stack was replaced. A lead can never deploy with the webhook deliberately off.
- **Non-empty value under 32 characters** (a hand edit or a rotation typo). The production guard in `config.py` makes `migrate` or `api` refuse to start. Compose has already stopped the old containers, so the tracker is down until someone edits the env file.

**Fix:** Validate the value in the preflight, before build or snapshot or `up`, without printing it:
```bash
secret_len="$(sed -n 's/^GITHUB_WEBHOOK_SECRET=//p' "$ENV_FILE" | tail -n1 | tr -d '\r\n' | wc -c)"
if [ "$secret_len" -eq 0 ]; then
  die "GITHUB_WEBHOOK_SECRET is empty in $ENV_FILE; set it (openssl rand -hex 32) or remove the line to have one generated"
elif [ "$secret_len" -lt 32 ]; then
  die "GITHUB_WEBHOOK_SECRET in $ENV_FILE is shorter than 32 characters; the api would refuse to start"
fi
```
Alternatively, if "off" is meant to be a supported state, make the smoke check accept 503 when the value is empty, with a log line. Either way, fix the comment at line 47 and `.env.example` so they agree with what the deploy accepts.

### WR-02: Failures after `up` leave `current` and `release.env` pointing at the previous release while the new one runs

**File:** `deploy/scripts/remote-install.sh:114-148` vs `154-155`
**Issue:** Phase 4 adds two more `die` points after `compose up` has already replaced the containers: the worker health wait (129) and the webhook smoke (141-146). They join the existing api-health and MCP checks. Every one of them exits before `ln -sfn "$RDIR" "$BASE/current"` and before `release.env` is rewritten. The box then runs release N (schema already migrated to N), but `current` and `RELEASE` name N-1. The day-to-day `$DC` recipes added in this phase are built on `current` + `release.env`: rotate the secret with `$DC up -d --force-recreate api`, add a token with `--force-recreate api worker`, `$DC restart worker`. Run in that state, they silently recreate api and worker from **N-1's image against N's schema**. That is a wrong-schema start the README never warns about.
**Fix:** Record the running release as soon as `up` succeeded and `migrate` exited 0, before the health and smoke checks. Keep the checks as gates on the edge install and the release pruning only:
```bash
log "migrate exited 0"
[ "$up_rc" = 0 ] || die "compose up failed (exit $up_rc) after a successful migration"
ln -sfn "$RDIR" "$BASE/current"          # the stack now runs $REL, whatever the checks say
echo "RELEASE=$REL" >"$ENV_DIR/release.env"
```
Or have each post-`up` `die` print `running release: $REL; current still points at <old>`, and document it in "Rollback".

### WR-03: README recipes that recreate only `api` break `/api` and `/mcp` until the ui is restarted

**File:** `deploy/README.md:74`, `deploy/README.md:93` (with `ui/nginx.conf:75,88`)
**Issue:** nginx in the ui container proxies with a static `proxy_pass http://api:8100;` and no `resolver`. It resolves `api` once, at startup. The new README steps run `$DC up -d --force-recreate api` (secret rotation) and `$DC up -d --force-recreate api worker` (adding `GITHUB_TOKEN`, the hook id or the scope). Both recreate the api container, which can come back with a different IP on the project network, since Docker IPAM does not hand a released address straight back. The ui is not a recreated service (it depends on api, not the other way round), so nginx keeps sending traffic to the dead IP. Result: 502 for every REST and MCP call until someone restarts the ui. `remote-install.sh` avoids this only because a full deploy recreates the ui as well.
**Fix:** Recreate the ui in the same step, or restart it right after:
```bash
$DC up -d --force-recreate api worker && $DC restart ui
```
Or make nginx re-resolve: `resolver 127.0.0.11 valid=10s;` plus `set $api http://api:8100; proxy_pass $api;` (then keep the `/api/` prefix semantics in mind).

### WR-04: The rollback command does not remove the Phase 4 `migrate`/`worker` containers, despite what the text says

**File:** `deploy/README.md:111`, `deploy/README.md:122`
**Issue:** Line 122 says a pre-Phase-4 release's "`up -d --remove-orphans` removes both". The documented "Previous release" command on line 111 is `... up -d --build`, without `--remove-orphans`. Rolling back to a pre-Phase-4 release therefore leaves `ulbi-tracker-worker-1` from the newer release in place as an orphan. It is stopped on the snapshot-restore path, but on the plain path it keeps running new-release code against the old api and schema. It also stays visible to `docker ps` and to the health tooling.
**Fix:** Change line 111 to `... up -d --build --remove-orphans`, and say explicitly that a rollback across Phase 4 must stop the worker first (`$DC stop worker`).

### WR-05: `link_pr` reports a missing or invisible PR as 502 `github_unavailable` ("try again later")

**File:** `api/src/mcp_server/tools/github.py:141-146` (with `api/src/integrations/github_client.py:107-110, 227-228`)
**Issue:** With `GITHUB_TOKEN` set, `runners.fetch_pr` → `client.get_pull` raises `GitHubNotFound` for a 404 or 410. That happens for a typo'd PR number, and for a repo the fine-grained token was not granted. `GitHubNotFound` inherits `code = "github_unavailable"`, so the tool answers `github_unavailable` with a 502, a code that tells the model to retry. There are two consequences:
- The error codes break their contract: a client-side mistake looks like a GitHub outage.
- With a token that does not cover a repo, `link_pr` is impossible for that repo, although the same call without a token stores a minimal link. Adding the token makes the feature worse.

**Fix:** Handle not-found explicitly in the tool:
```python
except GitHubNotFound:
    raise UnprocessableError(
        "invalid_pr_url",
        "GitHub has no such pull request (or the server token cannot see that repository).",
    ) from None
except GitHubError as exc:
    raise exc.as_app_error() from None
```
Or fall back to `snapshot = None` (a minimal link with state `unknown`), the same as the no-token path, and give `GitHubNotFound` its own `code` so it never shows up as `github_unavailable` anywhere.

### WR-06: Any unexpected exception in the org invite loses the one-time temporary password

**File:** `api/src/api/v1/users.py:94-98` (with `api/src/worker/runners.py:543-565`, `api/src/integrations/github_client.py:282-287`)
**Issue:** `create_user` commits the account, then awaits `_invite(...)`, and only then returns `TemporaryPasswordResponse`. `invite_to_org` catches only the `GitHubError` family and `InvalidRepoError`, and `_send` converts only `httpx.TransportError`. Any other exception turns the request into a 500 after the commit. Examples are `httpx.DecodingError` (a `RequestError`, not a `TransportError`, raised on a bad `Content-Encoding`), `httpx.InvalidURL`, or a bug in the runner. The account then exists with `must_change_password` and an Argon2 hash of a password nobody will ever see. The lead must notice and reset it. The docstring promises "Never raises for GitHub", and the temporary password is "shown once" (invariant D-10).
**Fix:** Make the adapter's invite step total:
```python
async def _invite(db: AsyncSession, login: str | None) -> InviteResult:
    await db.commit()
    try:
        async with github_client() as client:
            ...
    except Exception:  # never lose the temp password over the optional invite
        log.exception("org invite crashed")
        return InviteResult(status="failed", reason="other")
    return InviteResult(status=outcome.status, reason=outcome.reason)
```
Also widen `_send` / `invite` to catch `httpx.HTTPError` (map it to `GitHubUnavailable`).

## Info

### IN-01: The webhook answers 400 to unauthenticated callers before the signature check
**File:** `api/src/api/v1/github_webhook.py:62-67`
**Issue:** A non-integer `Content-Length` raises `InvalidDeliveryError` (400) before HMAC verification. The module docstring (lines 10-12) says an unauthenticated caller only ever sees 503, 413 or 401. It is harmless, but the contract is stated wrongly.
**Fix:** Treat an unparsable Content-Length as "unknown" and rely on the streaming cap, or update the docstring.

### IN-02: The CI load-test step has no timeout
**File:** `.github/workflows/ci.yml:55-58`
**Issue:** The step starts a real worker subprocess. A hang (a deadlocked SQLite writer, a worker that ignores SIGTERM) runs until GitHub's 6-hour job limit.
**Fix:** Add `timeout-minutes: 5` to the step, or to the `api` job.

### IN-03: A failed `up` does not print the api logs
**File:** `deploy/scripts/remote-install.sh:104, 112`
**Issue:** When the new api never becomes healthy, `ui`'s `depends_on: service_healthy` makes `up` fail. The script dies with "compose up failed … after a successful migration" and does not print the api logs. The log-printing health loop on lines 114-120 never runs.
**Fix:** Before that `die`, run `$DC logs --tail 60 api worker >&2 || true`.

### IN-04: The migrate exit check can read a stale container
**File:** `deploy/scripts/remote-install.sh:106-111`
**Issue:** If `up` fails before it recreates `migrate` (a network or create error), `docker inspect ulbi-tracker-migrate-1` reads the previous release's container (`exited 0`). The script then logs "migrate exited 0" for a migration that never ran.
**Fix:** Compare the container's `.Config.Image` (or its `.Created` time) with `ulbi-tracker-api:$REL` before trusting the exit code.

### IN-05: The `migrate` one-shot receives `GITHUB_TOKEN`
**File:** `deploy/compose.yml:16-18, 34-39`
**Issue:** The `x-api-base` anchor gives `migrate` the full env file, including `GITHUB_TOKEN` and the webhook secret. Alembic needs neither (least privilege).
**Fix:** This is acceptable as-is. If tightened, give `migrate` its own `environment:` override that blanks `GITHUB_TOKEN` (and the secret, if the guard allows it).

### IN-06: Any member can spend the server token's quota through `link_pr` previews
**File:** `api/src/mcp_server/tools/github.py:140-146`
**Issue:** Every call, preview or not, does `GET /pulls/{n}` with the shared token, and nothing throttles it. A looping client can use up the 5000/h budget that the nightly reconcile, the sweep and resync need.
**Fix:** Fetch only on `confirm=true`, or add a small per-user limiter for the tool.

### IN-07: `assert` used for a runtime check
**File:** `api/src/mcp_server/tools/github.py:156-157`
**Issue:** `assert actor is not None` disappears under `python -O`. `_actor` already guarantees it, so `actor` could be taken from `_actor(db)`'s return value directly.
**Fix:** `actor = await _actor(db)`, then drop the `db.get` and the `assert`.

### IN-08: The resync body gives a different error code than other ticket refs
**File:** `api/src/schemas/github.py:117`, `api/src/main.py:136-143`
**Issue:** `ResyncRequest.ticket` is `str`, so a JSON `42` fails validation with code `invalid_input`. A malformed string ref gets `invalid_ticket_key`. `ticket` is not in `_VALIDATION_FIELD_CODES`, and the docstring says `42` is accepted.
**Fix:** Use `TicketRefInput`, or add `"ticket": "invalid_ticket_key"` to `_VALIDATION_FIELD_CODES`.

### IN-09: Resync-all can outlive nginx's 60 s proxy timeout
**File:** `api/src/api/v1/github.py:75-109` (with `ui/nginx.conf:74-82`)
**Issue:** The fetch phase has a 40 s budget, but the apply phase and `_apply_discovered` run "even past the budget". `location /api/` keeps nginx's default 60 s `proxy_read_timeout`, so a large resync can return 504 while the work carries on and commits. The planner accepted this as assumption U32; it is recorded here so it is not forgotten.
**Fix:** Bound the apply phase too, or give `/api/v1/github/resync` its own `proxy_read_timeout 120s` location.

---

_Reviewed: 2026-11-08T08:03:38Z_
_Reviewer: Claude (gsd-code-reviewer, lane: surface)_
_Depth: standard_
