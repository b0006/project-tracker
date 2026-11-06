---
last_mapped_commit: d3db4a8801477ccb98fca4f9a64a96c478a28531
last_mapped_at: 2026-11-06
---
# Codebase Concerns

**Analysis Date:** 2026-11-06

## Tech Debt

**Attachment storage is not reconciled with the database:**
- Issue: Deleting a ticket or comment cascades the `attachments` rows via `ON DELETE CASCADE`, but the files under `ATTACHMENTS_DIR` are never removed. Only the explicit `DELETE /api/v1/attachments/{id}` path unlinks the file.
- Files: `api/src/api/v1/tickets.py` (`delete_ticket`), `api/src/api/v1/comments.py` (`delete_comment`), `api/src/api/v1/attachments.py` (`delete_attachment`), `api/src/models/attachment.py`
- Impact: Orphaned binaries accumulate on `/data/attachments` (up to 25 MB each) with no DB row pointing at them. Backups grow with them.
- Fix approach: Collect `stored_path` for attachments of a ticket/comment before deleting the parent, then unlink after commit. Add a periodic sweep that compares files on disk against `attachments.stored_path`.

**Status enum and migration 0004 disagree about BACKLOG:**
- Issue: Migration `0004_collapse_backlog_to_todo` says BACKLOG was collapsed into TODO and the two are "the same bucket", but `BACKLOG` is still in `STATUSES`, still in the `backlog` view (`IDEA`/`BACKLOG`), still used by the seed data and the MCP instructions.
- Files: `api/alembic/versions/0004_collapse_backlog_to_todo.py`, `api/src/core/enums.py`, `api/src/mcp_server.py` (`list_tickets` view mapping), `api/src/cli.py` (`_seed`)
- Impact: New tickets created as BACKLOG land in the "Unscheduled" view while the migration history says that status no longer exists. Contributors cannot tell which status is intended.
- Fix approach: Decide whether BACKLOG is live. If not, remove it from `STATUSES`, `VIEWS["backlog"]`, the seed, and the MCP instructions, and add a validation migration. If yes, document why the 0004 rationale no longer holds.

**Enum mirror between API and UI is manual:**
- Issue: `AREAS` in `api/src/core/enums.py` must be mirrored by hand in `ui/src/entities/Ticket/model/types.ts`. Status, priority and type lists are duplicated in the same way across `api/src/schemas/ticket.py`, `api/src/mcp_server.py` and the UI.
- Files: `api/src/core/enums.py`, `ui/src/entities/Ticket/model/types.ts`, `api/src/schemas/ticket.py`
- Impact: Drift is silent. A new area accepted by the API may not render or filter in the UI.
- Fix approach: Expose enums from `GET /api/v1/...` (the MCP `whoami` already returns them) and consume that in the UI, or generate `types.ts` from the Python source in CI.

**Documentation drift on tests, token lifetime and CLI usage:**
- Issue: `CLAUDE.md` says "25 tests" and "vitest scaffolded, no tests yet". The repo has 42 pytest functions across 4 files and 3 UI test files. `remote-install.sh` sets `JWT_REFRESH_TOKEN_EXPIRE_DAYS=14`, while `CLAUDE.md` and `api/src/core/config.py` document 7 days. The first-admin banner in `api/src/main.py` tells operators to use `create-user --email`, but the CLI option is `--username`.
- Files: `CLAUDE.md`, `deploy/scripts/remote-install.sh`, `api/src/core/config.py`, `api/src/main.py` (`lifespan`), `api/src/cli.py`
- Impact: Operators copy a command that fails. Future work is planned against wrong numbers.
- Fix approach: Correct the banner to `--username`, pick one refresh lifetime and make the docs and the default agree, and refresh the test counts in `CLAUDE.md`.

**Duplicate-looking `datetime` import inside a hot path:**
- Issue: `_resolve_user` imports `datetime` inside the function body on every API-token request.
- Files: `api/src/core/deps.py`
- Impact: Minor cost and style inconsistency only.
- Fix approach: Move the import to module level.

**Latent FK inconsistency on `tickets.reporter_id`:**
- Issue: `Ticket.reporter_id` is `nullable=False` but declares `ondelete="SET NULL"`. Deleting a user row that reported tickets would fail on `NOT NULL` rather than nulling the column. Users are only deactivated today, so this has not fired.
- Files: `api/src/models/ticket.py`, `api/src/api/v1/users.py`
- Impact: Any future hard-delete of a user is a runtime error.
- Fix approach: Either make `reporter_id` nullable (with a migration) or keep users non-deletable and remove the `SET NULL` to make the intent explicit.

## Known Bugs

**Username uniqueness is case-sensitive but MCP lookup is not:**
- Symptoms: `Andrew` and `andrew` can both be created (the unique index and the duplicate check in `POST /users` are exact-match). MCP `_resolve_usernames` uses `func.lower(User.username) == name.lower()` with `scalar_one_or_none()`, which raises on two matches and returns an unhandled 500 to the model.
- Files: `api/src/api/v1/users.py` (`create_user`, `patch_user`), `api/src/models/user.py`, `api/src/mcp_server.py` (`_resolve_usernames`)
- Trigger: Create two users whose usernames differ only by case, then assign a ticket to that name through MCP.
- Workaround: Do not create case-variant usernames.

**Login timing reveals whether a username exists:**
- Symptoms: `authenticate_user` returns before running Argon2 when the user row is missing, so unknown usernames answer far faster than wrong passwords.
- Files: `api/src/services/auth_service.py`
- Trigger: Measure response times for known and unknown usernames against `POST /api/v1/auth/login`.
- Workaround: None. Rate limiting (below) slows enumeration but does not remove the signal.

**Seed command creates users with hard-coded passwords on any environment:**
- Symptoms: `python -m src.cli seed` creates `admin`, `claude` and `qa` with fixed, published passwords if those usernames do not already exist. The command is described as "dev-only" but is not guarded in code, and the production image contains the CLI.
- Files: `api/src/cli.py` (`_seed`), `api/Dockerfile`, `CLAUDE.md`
- Trigger: Running the seed command against the production container while the database is empty or missing those usernames.
- Workaround: Operators must remember not to run it. Add a guard (for example an `ENV != production` check or a required `--i-know` flag).

**Bulk patch is not atomic across validation failures:**
- Symptoms: `PATCH /api/v1/tickets/bulk` loops over items and calls `update_ticket`. A `400` from `_validate_assignees` on item N raises after items 1..N-1 were flushed in the same session. Whether they are committed depends on the exception path in `get_db`, which closes the session without an explicit rollback.
- Files: `api/src/api/v1/tickets.py` (`bulk_patch`), `api/src/core/db.py` (`get_db`)
- Trigger: Send a bulk patch where a later item references an inactive user id.
- Workaround: Validate assignees for every item before the loop.

**`order` query parameter is passed to `getattr` on the model unchecked:**
- Symptoms: `GET /api/v1/tickets?order=-<attr>` resolves any attribute of `Ticket`, including SQLAlchemy internals. Non-column attributes raise a 500.
- Files: `api/src/api/v1/tickets.py` (`list_tickets`)
- Trigger: `GET /api/v1/tickets?order=-metadata`
- Workaround: Only use `order` values that are columns.

**Ticket title sort is alphabetical for priority and status:**
- Symptoms: Sorting by priority or status orders text values (`HIGH < LOW < MEDIUM < URGENT`), not by severity. This is acknowledged in `CHANGELOG.md` as a "known limit".
- Files: `api/src/api/v1/tickets.py`, `CHANGELOG.md`
- Trigger: Sort the backlog by priority.
- Workaround: None in-app. A `CASE` expression or a numeric rank column would fix it.

**Attachment image preview fetches during render and never revokes object URLs:**
- Symptoms: `AuthedImage` calls `fetch` directly in the component body, so every re-render before `setUrl` runs can start another request. Object URLs created with `URL.createObjectURL` are never revoked, so memory grows with each mounted image.
- Files: `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx`
- Trigger: Open a ticket with several images, then navigate between tickets repeatedly.
- Workaround: Reload the page.

## Security Considerations

**Any authenticated user can take over any other account:**
- Risk: `PATCH /api/v1/users/{id}` accepts `password` for any user with no current-password check and no admin distinction. `is_active` can also be set. A single stolen API token or session therefore grants control of every teammate's account, including impersonation through the MCP token flow.
- Files: `api/src/api/v1/users.py` (`patch_user`), `api/src/schemas/user.py`
- Current mitigation: Single access level is an intentional product decision (`CLAUDE.md`). Only authenticated users can call the endpoint.
- Recommendations: Require the current password when a user changes another user's password, or restrict password reset to the CLI, and record a `USER_PASSWORD_CHANGE` audit event.

**Unrestricted delete and edit across all tickets and comments:**
- Risk: Any user can delete any ticket (`DELETE /api/v1/tickets/{id}`) and any comment (`DELETE /api/v1/comments/{id}`). Only comment edits are limited to the author. Deletion is not in the activity log for tickets (the row and its events cascade away).
- Files: `api/src/api/v1/tickets.py` (`delete_ticket`), `api/src/api/v1/comments.py` (`delete_comment`, `patch_comment`)
- Current mitigation: The MCP server exposes no delete tools. Comment deletion writes a `COMMENT_DELETE` event, ticket deletion does not.
- Recommendations: Make ticket deletion soft (status or a `deleted_at` column) or restrict it to the reporter. Make comment deletion author-only, matching the edit rule.

**Attachments are served with a client-supplied MIME type on the application origin:**
- Risk: `upload_attachment` stores `upload.content_type` verbatim, and `download_attachment` returns it as `media_type`. The response is `Content-Disposition: attachment`, which limits browser rendering, but the same origin serves the SPA and holds the httpOnly refresh cookie. Any same-origin script execution would be full account compromise. Nothing in nginx sets a Content-Security-Policy.
- Files: `api/src/services/attachment_service.py` (`save_upload`), `api/src/api/v1/attachments.py` (`download_attachment`), `ui/nginx.conf`
- Current mitigation: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Content-Disposition: attachment` on downloads. The UI renders only `image/*` inline.
- Recommendations: Ignore the client MIME type and derive it from an allowlist or from the extension, serve everything as `application/octet-stream` with `attachment`, and add a restrictive CSP (`default-src 'self'`, `img-src 'self' blob: data:`, `script-src 'self'`) plus `Strict-Transport-Security` in the nginx/edge config.

**Refresh tokens are not revocable and survive password changes:**
- Risk: Refresh JWTs are stateless (`api/src/core/security.py`) and are not recorded server-side. Logout only clears the cookie. A password change or CLI `reset-password` does not invalidate existing refresh tokens, so a stolen cookie remains valid for 7 to 14 days. Access JWTs are only blocked by the `is_active` check on each request.
- Files: `api/src/core/security.py`, `api/src/api/v1/auth.py` (`refresh`, `logout`), `api/src/cli.py` (`_reset_password`), `api/src/api/v1/users.py` (`patch_user`)
- Current mitigation: Refresh cookie is `httponly`, `SameSite=lax`, and `Secure` in production (`deploy/scripts/remote-install.sh`). Access token is kept in memory in the UI (`ui/src/shared/api/tokenManager.ts`).
- Recommendations: Store refresh `jti` values in a table, rotate and revoke on use and on logout, and include a per-user token-version column that password changes bump.

**Default JWT secret is used when the environment is unset:**
- Risk: `JWT_SECRET` defaults to a published string in `api/src/core/config.py`. Any deployment that starts without an env file signs tokens with a known key, and anyone can mint an access token for any user id.
- Files: `api/src/core/config.py`, `docker-compose.yml` (`env_file: .env`)
- Current mitigation: Production env is generated on the box by `deploy/scripts/remote-install.sh`. Local `.env` is gitignored.
- Recommendations: Remove the default, fail startup when `JWT_SECRET` is unset or equals the placeholder, and add that check to the health endpoint or the lifespan hook.

**Local dev services are published on all interfaces with the dev Vite host allow-list open:**
- Risk: `docker-compose.yml` publishes `8100:8100`, and `docker-compose.dev.yml` publishes `5173:5173`. The Vite config sets `host: '0.0.0.0'` and `allowedHosts: true`, while its comment says the dev server is "bound to 127.0.0.1". Anyone on the same network can reach the dev API and dev server, and with the default JWT secret, forge tokens.
- Files: `docker-compose.yml`, `docker-compose.dev.yml`, `ui/vite.config.ts`
- Current mitigation: None in the repository. The comment in `ui/vite.config.ts` is incorrect.
- Recommendations: Bind published ports to `127.0.0.1:` in both compose files, correct the Vite comment, and keep `allowedHosts` to `localhost` in dev.

**Login rate limit may apply to the proxy address only:**
- Risk: `slowapi` keys on `get_remote_address`. Behind nginx this is only correct if uvicorn trusts `X-Forwarded-For`. Production uses `--proxy-headers --forwarded-allow-ips='*'`, which trusts any forwarded header from any peer. Any client that can reach the API port directly can send a fresh `X-Forwarded-For` value per request and bypass the 10/minute login limit. The limiter is in-process memory, so it resets on restart.
- Files: `api/src/api/v1/auth.py` (`limiter`, `login`), `deploy/compose.yml` (`command`), `deploy/edge/ulbi.caddy`, `ui/nginx.conf`
- Current mitigation: The API publishes no host port in `deploy/compose.yml` and is reachable only from nginx on the project network.
- Recommendations: Restrict `--forwarded-allow-ips` to the nginx container address, and move login throttling to a shared store if more than one replica is ever run.

**Long-lived bearer token in the MCP URL path:**
- Risk: The `/mcp/t/<token>/` form puts a permanent `skut_` token in the URL. It can be logged by any intermediary that logs paths (browser history, Cloudflare, client-side tooling), and the logging exclusions depend on three separate layers (`api/src/main.py` log filter, nginx `access_log off`, and the edge's "global log filter" mentioned in `deploy/edge/ulbi.caddy`) that are not tested together.
- Files: `api/src/main.py` (`_TokenInPath`, `_DropTokenPaths`), `ui/nginx.conf` (MCP location), `deploy/edge/ulbi.caddy`
- Current mitigation: Logs filtered in three places. Tokens are revocable in Settings.
- Recommendations: Prefer the header form in `_docs/MCP-SETUP.md`, document the URL form as a last resort, and add a test that asserts `/mcp/t/` paths never reach the access log.

**API tokens never expire and carry no scope:**
- Risk: `ApiToken` has `revoked_at` but no `expires_at`, and every token carries full user rights. `last_used_at` is written on every authenticated request.
- Files: `api/src/models/api_token.py`, `api/src/core/deps.py` (`_resolve_user`), `api/src/mcp_server.py` (`ApiTokenVerifier`)
- Current mitigation: Tokens are stored as SHA-256 hashes and shown once. Revocation is immediate.
- Recommendations: Add an optional expiry in the issue form, and consider a read-only scope for tokens used by automation.

**Admin credential handled in a plaintext file at deploy time:**
- Risk: `deploy/scripts/deploy.sh` writes the first admin password into a plaintext markdown file outside the repo (`../_secrets/`) on the developer machine, and deploys as `root` over SSH.
- Files: `deploy/scripts/deploy.sh`, `deploy/scripts/remote-install.sh`
- Current mitigation: File mode `600`, password passed on stdin, and the script notes that the user should rotate it after first login.
- Recommendations: Require rotation on first login (a `must_change_password` flag), and run the deploy as a non-root user with sudo limited to docker.

**No Content-Security-Policy or HSTS at the origin:**
- Risk: The app renders user-authored Markdown (`ui/src/shared/ui/Markdown/Markdown.tsx`, sanitised with `rehype-sanitize`) and attachments. Without CSP, a sanitiser bypass becomes script execution with access to the in-memory access token.
- Files: `ui/nginx.conf`, `deploy/edge/ulbi.caddy`
- Current mitigation: `rehype-sanitize` on Markdown; memory-only access token (`ui/src/shared/api/tokenManager.ts`).
- Recommendations: Add a CSP header in `ui/nginx.conf` and an HSTS header at the edge.

## Performance Bottlenecks

**Last-used timestamp is a write on every authenticated request:**
- Problem: `_resolve_user` and the MCP `ApiTokenVerifier` both update `api_tokens.last_used_at` and commit on each request.
- Files: `api/src/core/deps.py`, `api/src/mcp_server.py`
- Cause: SQLite allows one writer at a time. Every MCP tool call and every token-authenticated request takes a write lock. The code comment in `deps.py` already anticipates this.
- Improvement path: Update at most once per N minutes (compare before writing), or record usage in memory and flush periodically.

**Per-recipient queries in event fan-out and per-item queries in bulk patch:**
- Problem: `log_event` runs one `Watcher` query per event and inserts a `Notification` per recipient. `bulk_patch` calls `update_ticket` per item, which can emit several events per ticket. Each `_add_watcher` call runs its own `SELECT`.
- Files: `api/src/services/event_logger.py`, `api/src/services/ticket_service.py`, `api/src/api/v1/tickets.py` (`bulk_patch`)
- Cause: Per-row queries are used in loops rather than batched.
- Improvement path: Load watchers once per ticket in `bulk_patch` and reuse them; insert watchers and notifications with a single bulk statement.

**Unindexed substring search on tickets and comments:**
- Problem: `GET /api/v1/tickets?q=` uses `ILIKE` on `title` and `body_md`, and the label filter uses `instr(json(labels), ...)`. Both scan the table. `search` uses FTS5, but list filtering does not.
- Files: `api/src/api/v1/tickets.py` (`list_tickets`), `api/src/api/v1/search.py`
- Cause: The list endpoint does not reuse the FTS5 index.
- Improvement path: Route `q` on the list endpoint through `tickets_fts`. Acceptable at current size (about 9 users), but it will not scale.

**Single uvicorn worker with an in-memory rate limiter and SQLite:**
- Problem: Scaling beyond one process breaks the login limiter (state is per process), and SQLite serialises writers across the whole API.
- Files: `deploy/compose.yml` (`command`), `api/src/api/v1/auth.py` (`limiter`), `api/src/core/db.py`
- Cause: Deliberate simplicity for the team size.
- Improvement path: Keep one worker until load requires otherwise. If it does, move to Postgres and a shared rate-limit store.

**Unbounded growth of activity and notifications:**
- Problem: `activity_events` and `notifications` are never pruned. Each ticket change writes one event row per changed field plus one notification row per recipient.
- Files: `api/src/services/event_logger.py`, `api/src/models/event.py`, `api/src/models/notification.py`
- Cause: No retention policy.
- Improvement path: Add a retention job (for example, delete read notifications older than 90 days) and document it in `_docs/MIGRATIONS.md`.

## Fragile Areas

**MCP token-in-path and startup lifespan coupling:**
- Files: `api/src/main.py` (`lifespan`, `_TokenInPath`), `api/src/mcp_server.py`
- Why fragile: The MCP session manager must be entered in the FastAPI lifespan. Removing that `async with mcp.session_manager.run()` produces "Task group is not initialized" at request time, not at startup. The path rewrite assumes Starlette's `root_path` behaviour.
- Safe modification: Keep the lifespan block and the `_TokenInPath` wrapper together. Run `pytest src/tests/test_mcp.py` after any change to `main.py`.
- Test coverage: `test_mcp.py` covers tool behaviour, not the lifespan wiring or path rewrite under a real server.

**Ticket mutation has many entry points that must all call `log_event`:**
- Files: `api/src/services/ticket_service.py`, `api/src/api/v1/tickets.py`, `api/src/api/v1/comments.py`, `api/src/api/v1/attachments.py`, `api/src/mcp_server.py`
- Why fragile: `CLAUDE.md` says "never write `ActivityEvent` rows by hand". Nothing enforces this. `delete_ticket` does not log at all, and the MCP tools re-implement some paths.
- Safe modification: Route any new mutation through `ticket_service` or `log_event`. Add a test that every mutating route writes an event.
- Test coverage: Event kinds are exercised for create, update and comments. Ticket deletion and attachment cascades are not checked for events or file cleanup.

**Migration runs on every container start:**
- Files: `api/Dockerfile` (`CMD`), `deploy/compose.yml` (`command`), `docker-compose.dev.yml` (`command`)
- Why fragile: `alembic upgrade head` runs before `uvicorn` in every start. Two containers starting at once against the same SQLite file would race. The `_docs/MIGRATIONS.md` process assumes a single writer.
- Safe modification: Keep a single API replica. Run migrations as a separate one-shot step before rolling the API.
- Test coverage: No migration test runs the full chain on an empty database in CI.

**Frontend auth flow depends on in-memory state and pre-emptive refresh:**
- Files: `ui/src/shared/api/rtkApi.ts`, `ui/src/shared/api/tokenManager.ts`, `ui/src/app/providers/router/AuthGuard.tsx`
- Why fragile: Access token lives only in module memory. Refresh is deduplicated through `refreshPromise`, and a 401 triggers a refresh and a retry. Any change to the RTK base query can break silent refresh on first paint.
- Safe modification: Keep one refresh entry point. Test with an expired access token and a valid refresh cookie before shipping.
- Test coverage: No UI test covers `rtkApi.ts` or `AuthGuard.tsx`. The three existing UI test files cover theme only.

**Backup script assumes a fixed database path and a fixed host layout:**
- Files: `deploy/scripts/backup.sh`, `deploy/compose.yml` (`DATABASE_URL`), `api/src/core/config.py` (default `DATABASE_URL`)
- Why fragile: The script opens `/data/tracker.db`, which matches only the production `DATABASE_URL`. The code default is `/data/skutickr.db`. Any environment that sets a different path gets a backup that fails or backs up an empty file.
- Safe modification: Read the path from `DATABASE_URL` or fail loudly when the file is missing.
- Test coverage: No automated test of the backup or restore path.

## Scaling Limits

**SQLite as the only datastore:**
- Current capacity: Single file, WAL mode, one API process, around nine users.
- Limit: Write throughput is one writer at a time across all requests, and the database lives on one droplet's volume.
- Scaling path: Move to Postgres (SQLAlchemy models are already dialect-neutral apart from FTS5 and `json_each` in `api/src/api/v1/labels.py`, which would need replacing).

**Attachment storage on local disk:**
- Current capacity: 25 MB per file (`MAX_UPLOAD_SIZE_BYTES`), stored under `/data/attachments`.
- Limit: Bounded by the droplet's disk. Backups are tarballs written to the same volume.
- Scaling path: Object storage with signed or proxied reads. Keep the `stored_path` abstraction in `api/src/services/attachment_service.py` to make that swap local.

**Off-box backups are manual:**
- Current capacity: Nightly `backup.sh` keeps 14 days on the same droplet. `_docs` and `deploy/scripts/backup.sh` both say copies must be pulled manually.
- Limit: A droplet loss without the DigitalOcean snapshot means losing data written after the last manual copy.
- Scaling path: Upload the nightly files to off-site storage from the cron job.

## Dependencies at Risk

**`mcp` SDK pinned to a major range with a custom `ToolError` subclass:**
- Risk: `api/src/mcp_server.py` imports `mcp.server.mcpserver` and `mcp.server.auth.*`, which are newer SDK paths than most published examples. `api/pyproject.toml` allows `mcp>=2.3,<3`.
- Impact: A minor release that moves `MCPServer` or the `ToolError` location breaks the whole `/mcp` surface at import time, which also breaks API startup since `main.py` imports it.
- Migration plan: Pin an exact version in a lock file, and isolate the MCP import behind a guarded import so the REST API still starts if MCP fails.

**`sqlalchemy` capped below 2.1 with a manual `greenlet` requirement:**
- Risk: `api/pyproject.toml` already documents that SQLAlchemy 2.1 breaks the asyncio extension without `greenlet`. The cap and the explicit dependency are the only protection.
- Impact: Upgrading SQLAlchemy without reading the comment breaks startup.
- Migration plan: Track the 2.1 line and remove the cap once `greenlet` is handled. Keep an import smoke test in CI.

**No lock file for the API:**
- Risk: `api/pyproject.toml` lists ranges (`>=`) only. The API Dockerfile runs `pip install -e ".[dev]"` at build time with no lock, so builds are not reproducible.
- Impact: Two builds of the same commit can pull different `fastapi`, `pydantic` or `mcp` versions.
- Migration plan: Generate a lock file (for example `uv lock` or `pip-compile`) and install from it in the Dockerfile.

## Missing Critical Features

**No audit trail for account changes:**
- Problem: Password changes, user creation, deactivation and API token issue or revoke are not logged as activity. Only ticket-level events are recorded.
- Blocks: Answering "who changed this account and when" after a suspected compromise.

**No health check for the MCP surface:**
- Problem: `GET /api/v1/health` checks only the API process. The MCP lifespan dependency (see Fragile Areas) can fail while health still reports OK.
- Blocks: Automated detection of a broken `/mcp` deployment. The deploy script checks for a 401 on `/mcp/` as a partial substitute.

## Test Coverage Gaps

**Attachment file lifecycle:**
- What's not tested: File removal on ticket or comment delete, and the MIME type sanitisation (or lack of it).
- Files: `api/src/api/v1/attachments.py`, `api/src/services/attachment_service.py`, `api/src/tests/test_phase2.py`
- Risk: Orphaned files and the content-type issue above go unnoticed.
- Priority: High

**Authorization rules across endpoints:**
- What's not tested: That a non-author cannot edit a comment (covered only by inspection), that any user can change another user's password (the reverse is not asserted), and that `order` values are restricted.
- Files: `api/src/api/v1/comments.py`, `api/src/api/v1/users.py`, `api/src/api/v1/tickets.py`
- Risk: Permission regressions and the account-takeover path above are not caught.
- Priority: High

**Login timing and rate limiting:**
- What's not tested: The per-IP limit with `X-Forwarded-For` (including spoofing), and whether unknown and known usernames take comparable time.
- Files: `api/src/api/v1/auth.py`, `api/src/services/auth_service.py`
- Risk: Credential-stuffing protection can be bypassed without notice.
- Priority: Medium

**Frontend auth and attachment rendering:**
- What's not tested: `rtkApi.ts` refresh-and-retry, `AuthGuard.tsx` first-paint refresh, and `AttachmentsPanel.tsx` image loading.
- Files: `ui/src/shared/api/rtkApi.ts`, `ui/src/app/providers/router/AuthGuard.tsx`, `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx`
- Risk: Silent session loss or duplicate requests reach users without a failing test.
- Priority: Medium

**Migrations and backup/restore:**
- What's not tested: The full alembic chain on an empty database, and `deploy/scripts/backup.sh` output.
- Files: `api/alembic/versions/`, `deploy/scripts/backup.sh`
- Risk: A broken migration or a backup that silently produces an empty file is discovered only during an incident.
- Priority: Medium

---

*Concerns audit: 2026-11-06*
