# Phase 6 — Code review round 1: orchestrator disposition

Reviews: `06-REVIEW-core.md` (0C/1H/3W/7I), `06-REVIEW-outbox.md` (0C/2H/8W/8I), `06-REVIEW-ui.md` (0C/2H/5W/7I), `06-REVIEW-deploy-docs.md` (0C/1H/10W/9I). Goal: 0 Critical, 0 High, and every Warning fixed or explicitly deferred here.

Context: `origin/main` already carries Lane B (Phase 5.2): migration `0016_roadmap`, ADR `0022-mcp-tool-budget-36`, MCP 32 tools / cap 36. At merge this lane renumbers to **migration 0017**, **ADR 0023**, **MCP 33**. Do NOT renumber now (merge-time step); do not edit tool counts or caps now.

Migration 0016 is unreleased (prod is at 0015 + Lane B's), so it may be **amended in place** on this branch.

## Fixer A — backend (api/, alembic, tests). Owns every file under `api/` and `ui/src/shared/api/generated/` + `api/openapi.json` (contract export + codegen).

Fix:
- **core HI-01:** `user_service.reset_password` (and any lead reset path, CLI included) calls `telegram_service.supersede_tokens` + `unlink_user(reason="reset")`; tests (lead and member; team-chat bind refused afterwards with the old link).
- **core WR-01:** redaction filter formats the full message first (`record.getMessage()`), then redacts; pattern covers `bot<id>:<secret>` and the bare `<id>:<secret>` token shape; installed so it also sees httpx/httpcore records even if someone raises them to DEBUG.
- **core WR-02:** any remaining `httpx.HTTPError` (incl. `DecodingError`) after the request was sent → `ambiguous`; `call` never raises.
- **core WR-03:** per-update savepoint (`begin_nested`); a failing update is logged by update_id + exception class and skipped; offset advances.
- **core IN-04:** `DELETE /telegram/link` also supersedes unused `user_link` tokens. **IN-02:** keep D-15 (re-link turns DMs on) — fix the docstring. IN-01/IN-03/IN-05/IN-07: fixer's judgment (prefer small fixes + tests). **IN-06 deferred** (api holds the token via the shared env file; accepted, record in ADR follow-ups).
- **outbox HI-01:** no hard `asyncio.timeout` around sends: the step checks its deadline itself, claims only when a full send timeout still fits before the deadline, and the record transaction is shielded/always completes; a real-timeout test (not only a fake clock).
- **outbox HI-02 + ui HI-02 (backend):** add `telegram_state.team_binding_gen` (int, +1 on every bind, rebind and unbind; a supergroup migrate keeps it) and `outbound_telegram.binding_gen`. At claim, a team part whose gen ≠ current fails `chat_changed`. Unbind/rebind/bot-removed (broken) fail pending/sending-not-yet team parts immediately. Confirm while the chat is broken → 409 `team_chat_broken` (new code; UI already disables Post on broken). Dedupe key becomes `r:<gen>:<cycle>:<sha256>[:K]`; `already_posted` and the preview's `posted` only for the current gen; a re-post after a chat change sends every part. `posted` carries the chat title the earlier post went to. Replace `test_the_chat_is_read_at_claim_time` with the new behaviour.
- **outbox WR-01** (overall send timeout → `ambiguous`), **WR-02** (one posting at a time per chat: do not start parts of a newer posting while an older one has pending/retrying parts), **WR-03** (a notice that fails to render is logged and skipped, never rolls back the batch/watermark), **WR-04** (a re-post re-queues using the stored split of the original posting, not a re-split), **WR-05 + ui WR-03** (confirm takes `text_sha256` from the preview; mismatch → 409 `report_changed`; MCP `post_team_report` gains the same `text_sha256` argument, required with `confirm=true` like `save_doc`'s `revision`), **WR-06** (`sent_at` = real send time), **WR-07** (Telegram budget + mail outbox budget stay below the 60 s heartbeat: assert in config/test; cap the Telegram step so the sum ≤ 40 s), **WR-08** (re-post resends only parts known not to have arrived; ambiguous parts stay failed with `unknown_outcome` and are listed — fix the MCP docstring/response to say so).
- **outbox infos:** fixer's judgment; at least: repeated `migrate_to_chat_id` answers are bounded (max 2 hops then `failed`); a DM 400 "chat not found" unlinks like a 403.
- **deploy WR-03:** turning Telegram back on sends nothing old: at claim, DM rows older than `TELEGRAM_DM_MAX_AGE` fail `expired`; team parts older than 24 h fail `expired`.
- **deploy WR-05 + IN-09:** an empty string for any optional `TELEGRAM_*` tuning key means "default" (validators), so a blank line in the env file never stops the stack; tests.
- **deploy WR-07 (backend part):** a refused team-chat bind logs one INFO line with the reason code and chat type only (no ids, no token, no text); the group still gets no reply.
- **deploy WR-09:** `telegram-test` output says the message may wait until quiet hours end (`quiet_hours.label`), and tests cover quiet hours.
- **deploy WR-10:** the secrets test drives real httpx logging (raise httpx/httpcore to DEBUG inside the test after the client is built, run link + DM + post flows over MockTransport) and asserts the token never appears in captured output.
- **deploy IN-03:** layering test also forbids transitive imports of `integrations.telegram_client` from api modules. **IN-05:** error copy says "Settings → Telegram".
- Re-export OpenAPI + codegen and commit both. Full api suite, ruff, alembic check (one head), load test must pass. Write a short hand-off section at the end of this file ("Fixer A notes") listing every behaviour/code/setting change for the docs fixer and every contract change for the UI fixer.

## Fixer B — UI (ui/src except generated). Owns `ui/src/**` except `ui/src/shared/api/generated/`.

Now (no API dependency): **ui HI-01** (quiet_hours null → no quiet-hours sentence; update the tests that locked the wrong copy), **WR-01** (copy: "Messages that arrive between 22:00 and 09:00 Moscow time wait until the quiet hours end" — build from `quiet_hours.start/end/tz`/label so it reads correctly), **WR-02** (confirm sends `preview.cycle_key`), **WR-04** (Settings "Still not connected" and the team-chat modal stop offering an expired link after `expires_at`; offer a fresh one), **WR-05** (`SECRET_KEYS` in `app/providers/StoreProvider/devTools.ts` gains `url`, `startgroup_url`, `command`), infos IN-01, IN-02, IN-04, IN-06, IN-07 (judgment), **IN-03** fine as is.
After Fixer A lands the contract (wait for its commit that regenerates `ui/src/shared/api/generated/`): **ui HI-02 (UI part)** — `already_posted`/Posted line shows the chat the earlier post went to (from the API), never the current chat's title; handle 409 `team_chat_broken` and `report_changed` (copy: "The report changed since the preview. Review it again." → re-fetch preview); **ui WR-03** — send `text_sha256` from the preview with the confirm. Add error copy for the new codes.
ui IN-05 / deploy IN-08 (Cloudflare beacon still injected → CSP reports): not code — the lead turns off Web Analytics for ulbi.soadap.com in Cloudflare; docs fixer records it.

## Fixer C — deploy + docs (after A). Owns deploy/, .env.example, CLAUDE.md, CHANGELOG.md, docs/, _docs/, docAnchor cases, and test_deploy_worker/test_compose_worker for recipes.

- **deploy HI-01:** every runbook recipe that runs compose `up`/`run`/`exec` on the box exports `RELEASE` from `release.env` first and fails if it is empty (`: "${RELEASE:?}"`), incl. the older GitHub-token recipe. Add a test that scans `deploy/README.md` code blocks: every block that calls `docker compose … up|run` also sets RELEASE before it. Only add `${RELEASE:?…}` interpolation to `deploy/compose.yml` if **every** caller (remote-install.sh, deploy.sh, backup.sh and its cron, every README recipe) sets RELEASE — otherwise do not (backups must keep working).
- **WR-01** (check RELEASE before editing the env file), **WR-02** (newline guard before appending a key, like remote-install), **WR-03** (doc matches Fixer A's expiry behaviour), **WR-04** (leak check: count occurrences of the real token in worker AND api logs without printing it, e.g. `grep -cF -f <token file>` run on the box from a root-only temp copy, or `docker compose logs | grep -cF "$(cat …)"` piped without echo — pick a recipe that never prints the token), **WR-06** (`.env.example`/docs: the api container receives the token through the shared env file; accepted, IN-06 deferred), **WR-07** (runbook branch for a channel: binding refuses channels; posting to a channel is deferred; what the lead sees), **WR-08** (do nothing to counts now; note in the 06-15 checklist that main has 0016/0022/MCP 32/cap 36, so this lane becomes 0017/0023/33 and `git grep` checks must exclude Lane B's legitimate references), **WR-09** (runbook mentions quiet hours for telegram-test), **WR-10** (docs no longer overstate coverage once Fixer A's test lands).
- Infos: IN-01 (runbook `chmod 600` + check), IN-02 (warn against `bash -x` with the env file), IN-04 (ADR title quoting; `docs/adr/README.md` "next number"), IN-06 (CHANGELOG wording), IN-07 (A11 probe procedure in the runbook), IN-08 (record: lead turns off Cloudflare Web Analytics for the host).
- Document all of Fixer A's changes (from "Fixer A notes") in ARCHITECTURE, ADR 0022, CLAUDE.md, CHANGELOG, MIGRATIONS, MCP-SETUP (Russian: `text_sha256` on `post_team_report`).

## Fixer A notes

Backend fixes landed on `lane-a/6-telegram` (worktree `~/worktrees/ulbi-tracker-lane-a6`). Migration 0016 was amended in place (still nominal 0016, one head); no renumbering, no MCP count change (still 30 tools). The trailing tool-call artifact that ended this file was removed.

### Findings → status → commit

| Finding | Status | Commit |
|---|---|---|
| core HI-01 (reset leaves Telegram alive) | fixed | 5984b38 |
| core WR-01 (redaction of non-str args, bare token) | fixed | 2659cb0 |
| core WR-02 (`call` raises `DecodingError`) | fixed | 5643025 |
| core WR-03 (one bad update wedges the poll) | fixed | 1fb7aa6 |
| core IN-01 (reply ranking / cap) | fixed | 1fb7aa6 |
| core IN-02 (re-link turns DMs on) | fixed (docstring; D-15 kept) | 5984b38 |
| core IN-03 (idle clock from update `date`) | fixed | 1fb7aa6 |
| core IN-04 (Disconnect kills the unused link) | fixed | 5984b38 |
| core IN-05 (replies starve the step) | fixed (3 s reply budget) | b877df8 |
| core IN-06 (api holds the token) | **deferred** (accepted; ADR follow-up, Fixer C) | — |
| core IN-07 (bind-check test gaps) | fixed (anonymous admin, sender_chat, reset, Disconnect) | 9d740d0, 5984b38 |
| outbox HI-01 (hard deadline cuts sends) | fixed | b877df8 |
| outbox HI-02 + ui HI-02 backend (binding generation) | fixed | f3c7f74 |
| outbox WR-01 (whole-send cut is ambiguous) | fixed | 5643025 |
| outbox WR-02 (one posting at a time) | fixed | f3c7f74, 21c9847 |
| outbox WR-03 (one bad notice stops DMs) | fixed | 0067ef2 |
| outbox WR-04 (re-post uses the stored split) | fixed | f3c7f74 |
| outbox WR-05 + ui WR-03 backend (`text_sha256`) | fixed | f3c7f74 |
| outbox WR-06 (`sent_at` real time) | fixed | b877df8 |
| outbox WR-07 (budgets under the heartbeat) | fixed | b877df8 |
| outbox WR-08 (unknown parts never resent, listed) | fixed | f3c7f74 |
| outbox IN-01 (403 after a re-link) | fixed | f3c7f74 |
| outbox IN-02 (N review notices per PR) | **deferred** (bell behaviour; digest dedupe is a product call) | — |
| outbox IN-03 (same-second snapshot re-notify) | **deferred** (GitHub snapshot ordering, outside Telegram; low risk) | — |
| outbox IN-04 (unbounded migrations) | fixed (max 2 moves) | f3c7f74 |
| outbox IN-05 (ambiguous DM retried 5 times) | fixed (one retry) | f3c7f74 |
| outbox IN-06 (CI `blocked_on_you` on own push) | **deferred** (D-07 product decision) | — |
| outbox IN-07 (`queued` overstated) | fixed (real row counts) | f3c7f74 |
| outbox IN-08 (400 chat not found) | fixed (unlinks like 403) | f3c7f74 |
| deploy WR-03 (Telegram back on sends old rows) | fixed | 452ef71 |
| deploy WR-05 + IN-09 (blank key stops the stack) | fixed | 9456abb |
| deploy WR-07 backend (refused bind log line) | fixed | 9d740d0 |
| deploy WR-09 (`telegram-test` and quiet hours) | fixed | d2b2769 |
| deploy WR-10 (secrets test drives httpx logging) | fixed | 2659cb0 |
| deploy IN-03 (transitive client import) | fixed | ba18917 |
| deploy IN-05 ("Settings → Telegram" copy) | fixed | d2b2769 |
| contract export + codegen | done | 792d5b8 |

### Behaviour, code, setting and log changes (for Fixer C's docs)

**Accounts and linking**
- A lead password reset (REST `POST /users/{id}/reset-password` and CLI `reset-password`, both `user_service.reset_password`) now also supersedes the user's unused Telegram tokens (`user_link` and `team_chat`) and unlinks the bound chat (`unlink_user` reason `reset`). The user connects again from Settings. CLAUDE.md "A lead reset revokes them" should mention the Telegram binding too.
- `DELETE /telegram/link` (new `telegram_service.disconnect`) also supersedes the unused `user_link` token.
- D-15 kept: a new bind turns DMs on again (`unlink_user` no longer claims `telegram_notify` "is kept" across a re-link).
- `unlink_user` reason codes now: `settings`, `stop`, `blocked`, `reset`, `chat_not_found`.

**Bot API client and logs (token hygiene)**
- `TokenRedactingFilter` formats the whole message first (`record.getMessage()`), then redacts and stores it with `args = None`; it covers `bot<id>:<secret>` and the bare `<id>:<secret>` (5+ digits, 30+ char secret, written `[redacted]`). It is installed on the worker's root handlers and on the `httpx`, `httpcore`, `httpcore.connection|http11|http2|proxy|socks` loggers (by the client on every build and by `configure_logging`), so httpx's own request lines are redacted even if those loggers are raised to DEBUG and a handler without the filter is added. New helpers: `install_redaction`, `HTTP_LOGGERS`.
- `test_telegram_secrets.py` now runs the link + DM and the post flows twice: pinned, and with the WARNING pin undone after every client build (real `HTTP Request: POST …/bot[redacted]/…` lines are captured and checked). ARCHITECTURE/ADR wording about this test can now say that (WR-10).
- `TelegramClient.call` never raises: any other `httpx.HTTPError` (e.g. `DecodingError`) is `ambiguous` `decode`, any other exception `ambiguous` `client`.
- `classify`: a 400 whose description says "chat not found" is `forbidden` with error `chat_not_found` (the description itself never travels).
- The sender's whole-call 10 s cut is now `ambiguous` `timeout` (was `retry`); any exception around the call is `ambiguous` `client` with one WARNING `telegram: sendMessage raised <Class>`.

**Worker step timing (HI-01, WR-06, WR-07, core IN-05)**
- No hard `asyncio.timeout` around a Telegram sub-step any more. The budget is cooperative: a sub-step that starts after the deadline is skipped; the poll cuts only its own network calls (`deleteWebhook`, `getMe`, `getUpdates`, replies; no session open) at the deadline; the fan-out is one short transaction; the sender claims a unit only while a whole send (`SEND_TIMEOUT_SECONDS`, 10 s) still fits before the deadline, and its record runs under `asyncio.shield`, so a claimed row is never left `sending`. Log line changed: `telegram: step deadline reached; messages wait for the next tick` (was "DMs wait").
- The poll's replies have their own budget `REPLY_BUDGET_SECONDS` = 3 s.
- Claims, records, leases, backoffs and `sent_at` use the real time (`max(tick now, wall clock)`), so the one-DM-a-minute interval and `TEAM_PART_GAP` are real.
- Settings: `TELEGRAM_STEP_DEADLINE_SECONDS` range is now **12..28** (was >0..40; a send needs 10 s left), and a new model rule refuses `OUTBOX_STEP_DEADLINE_SECONDS + TELEGRAM_STEP_DEADLINE_SECONDS > 40` (`STEP_BUDGETS_MAX_SECONDS`), message "OUTBOX_STEP_DEADLINE_SECONDS plus TELEGRAM_STEP_DEADLINE_SECONDS must be at most 40 (the worker heartbeat goes stale after 60 s)". Defaults 20 + 15 = 35.
- Settings (WR-05/IN-09): a blank `TELEGRAM_API_BASE`, `TELEGRAM_DM_MIN_INTERVAL_SECONDS`, `TELEGRAM_DM_MAX_AGE`, `TELEGRAM_SENDS_PER_TICK`, `TELEGRAM_STEP_DEADLINE_SECONDS` or `TELEGRAM_TEXT_BUDGET` takes its default. A blank `TELEGRAM_QUIET_HOURS` still means quiet hours **off** (deliberate: that is its documented meaning), a blank `TELEGRAM_BOT_TOKEN` still means Telegram off. Malformed values are still refused at start (the runbook pre-check stays useful).

**Poll (core WR-03, IN-01, IN-03; deploy WR-07)**
- Each update is applied in its own savepoint: a failing one is rolled back alone, logged as `telegram: update <update_id> skipped: <Class>` (WARNING) and skipped; the offset still moves past it.
- Replies are ranked: a bind confirmation (`Connected…`, `This chat will receive…`) and `/stop`'s reply rank above the expired reply, which ranks above the help text. A help text never replaces a confirmation for the same chat; the 5-reply cap drops help texts first.
- `telegram_state.last_update_at` is the newest update's own `date` (capped at now), else now.
- A refused team-chat bind logs one INFO line: `telegram: team-chat bind refused: <reason> (<chat type>)`, reason `not_a_group` | `anonymous_sender` | `dead_token` | `not_lead` | `sender_mismatch`; no id, token or text; the group still gets no reply. A message with `sender_chat` (anonymous admin, sent on behalf of a channel) is refused `anonymous_sender` even when `from` names the lead. A bind command seen in a channel logs `not_a_group (channel)`; channels still never bind (posting to a channel stays deferred).

**DM outbox**
- Fan-out: each notice is turned into its row in its own savepoint; a failing one logs `telegram: notice <id> not fanned out: <Class>` (WARNING) and is skipped; the watermark moves past it.
- Expiry at claim (deploy WR-03): a `dm` row that has been **due** for longer than `TELEGRAM_DM_MAX_AGE` (6 h) fails `expired` (body nulled). A row held for the night is due at the window's end, so the hold never expires it. So "turning it on again sends nothing old" is now true (up to 6 h for DMs, 24 h for team parts).
- 400 "chat not found" on a DM: rows `skipped` (`chat_not_found`) and the user unlinked (reason `chat_not_found`), like a 403.
- A 403 after the user re-linked another chat: rows go back to `pending` for the new chat, attempt returned.
- `ambiguous` (read timeout, whole-send cut, decode, client) is retried once; a second ambiguous answer in a row fails the digest `unknown_outcome`.

**Team report posting (HI-02, WR-02, WR-04, WR-05, WR-08)**
- Schema (0016 amended): `telegram_state.team_binding_gen` INTEGER NOT NULL DEFAULT 0; `outbound_telegram.binding_gen` INTEGER NULL and `outbound_telegram.chat_title` VARCHAR(255) NULL. MIGRATIONS.md/ARCHITECTURE data model should list them.
- `team_binding_gen` is +1 on every bind (also a rebind of the same chat) and every unbind; a supergroup migration keeps it. Each team part records the gen and chat title it was confirmed for.
- An unbind or a (re)bind fails every `pending` team part `chat_changed` at once; the bot being removed fails them `bot_removed`; a 403 / chat-not-found on a part fails the others with `http_403` / `chat_not_found` (and the binding is broken with that `team_last_error`). New public helper `telegram_service.fail_pending_team_parts`; log line `telegram: <n> team report parts failed: <code>` (INFO). At claim, any part of another generation fails `chat_changed`.
- Posting key is now `r:<binding gen>:<cycle>:<sha256>` (dedupe `…:<K>`), so `posted` / `already_posted` are per binding, and after a rebind the same text is a new posting that sends **every** part to the new chat. CLAUDE.md's `r:<cycle>:<sha256>:<K>` and "to the chat bound at claim time" must change: parts go only to the binding they were confirmed for.
- Confirm while the binding is broken: 409 `team_chat_broken` (nothing written). The preview still works.
- Confirm needs the preview's `text_sha256` (sha256 of `team_text`): 422 `text_sha256_required` without it, 409 `report_changed` (extra `text_sha256` = current) when the report changed since the preview.
- One posting at a time: only the oldest posting with a `pending`/`sending` part is served; a newer posting waits until it is done (no interleaving).
- Team parts keep their body until sent; a re-post on the same binding re-sends the stored bodies (the original split, even if `TELEGRAM_TEXT_BUDGET` changed).
- A re-post resends only parts that surely did not arrive (every failure except `unknown_outcome`). `unknown_outcome` parts stay failed, are listed in `unknown_parts`, never resent, and do not block the later parts; when only unknown parts remain the posting counts as posted (`already_posted`).
- Team parts due for more than 24 h (`TEAM_PART_MAX_AGE`) fail `expired` with the rest; the lead may post again.
- A part answered with `migrate_to_chat_id` more than twice (or pointing at the same id) fails `too_many_migrations`; `last_error` shows `migrated:<n>` while moving.
- A part with no body is failed `empty` so it never blocks later postings.
- `queued` counts the rows really inserted/requeued.
- New `last_error` codes on `outbound_telegram`: `chat_changed`, `bot_removed`, `chat_not_found`, `expired`, `too_many_migrations`, `migrated:<n>`, `empty`, plus `unknown_outcome` on DMs. New `team_last_error` value: `chat_not_found`.

**CLI**
- `telegram-test` output: "Queued a Telegram test message for <u>. The worker sends it within a few seconds." only when due now; inside the quiet hours "… Quiet hours are on (<quiet_hours.label>): the message waits until they end and goes out at HH:MM."; within a minute of the last DM "… At most one message a minute: it goes out at HH:MM." (TEAM_TZ). ARCHITECTURE's known-gap bullet about this can go.
- `telegram_not_linked` copy now says "(Settings → Telegram)".

**Tests worth naming in docs**
- Real-time deadline test (`test_the_step_deadline_never_cuts_a_send_in_real_time`, an async MockTransport that really sleeps), the transitive layering subprocess test (`test_the_api_processes_never_load_the_telegram_client_even_transitively`), the unpinned secrets runs, `test_a_rebind_fails_the_queued_parts_and_sends_nothing_to_either_chat` (replaces `test_the_chat_is_read_at_claim_time`).

### Contract changes (for Fixer B; in 792d5b8)

- `POST /reports/team/telegram` request (`TeamTelegramPostRequest`): new optional `text_sha256: string | null` (max 64). Required with `confirm: true`; send the preview's `text_sha256` and `cycle: preview.cycle_key`.
- Response (`TeamTelegramPostResponse`): new required `text_sha256: string`; new `unknown_parts?: number[]` (1-based parts that may or may not have arrived; never resent; the UI may say "part k may already be in the chat").
- `PostedInfo`: new `chat_title?: string | null`, the chat the earlier post went to (always the current binding's chat now, since `posted` is per binding). Use it for "already in …" and the Posted line, never `preview.chat_title`.
- New error codes on confirm: 409 `team_chat_broken`; 409 `report_changed` (extra `text_sha256`, the current fingerprint: re-fetch the preview); 422 `text_sha256_required`. `already_posted` extras gain `chat_title`.
- MCP `post_team_report(cycle, confirm, text_sha256)`: `text_sha256` required with `confirm=true` (422 `text_sha256_required`, 409 `report_changed`, 409 `team_chat_broken`); the preview returns `text_sha256` and `unknown_parts`; `posted` carries `chat` (wrapped by `untrusted()`). MCP-SETUP (Russian) needs the new argument. Tool count unchanged (30).

### Verification (run in this worktree, the main checkout untouched)

- Full api suite: **3210 passed, 3 deselected** (baseline 3172; +38 new tests), 5 min 20 s.
- `uvx ruff@0.17.2 check .` clean; `format --check .` clean (242 files).
- Alembic on a temp DB (scratchpad): `upgrade head` 0001→0016, `alembic check` "No new upgrade operations detected", `heads` = `0016 (head)` (one head).
- Load test `pytest -m load -q src/tests/load`: 3 passed (28 s).
- `npm --prefix ui run build` (tsc -b + vite) passed against the regenerated client, with Fixer B's in-flight `PostTeamReport` edits present in the tree.

## Fixer B notes

UI lane (`ui/src/**` except the generated client). One commit per finding; every fix has tests. Final: `npm --prefix ui test -- --run` 109 files / **1757 passed** (baseline 1728, +29), `npm --prefix ui run lint` clean, `npm --prefix ui run build` passed (against Fixer A's 792d5b8 client).

### Findings

| Finding | Status | Commit |
|---|---|---|
| ui HI-01 quiet_hours null → no quiet-hours sentence | fixed (the two tests that locked the fallback now assert it is gone) | 6964335 |
| ui HI-02 (UI part) already posted / Posted line name the earlier post's chat | fixed (`posted.chat_title`, 409 `chat_title` extra; "the team chat" fallback) | 4cfa520 |
| ui WR-01 "between X and Y … until the quiet hours end" | fixed (built from `start`/`end`/`tz`; daytime window tested) | 8926a9b |
| ui WR-02 confirm names `preview.cycle_key` | fixed (modal lost its `cycleKey` prop) | 19cdf20 |
| ui WR-03 confirm sends the preview's `text_sha256` | fixed | 46fff2d |
| 409 `team_chat_broken` / `report_changed` handling + copy | fixed (broken: close, toast, refetch the line; changed: modal stays open, warning toast, fresh preview of the same week) | a3496ec |
| ui WR-04 expired one-time links | fixed in Settings and the team-chat modal (`shared/lib/linkExpiry.ts`: server `expires_at` if plausible, else 30 min from receipt; timer + click check; expired state with **Get a new link**) | 8e871e8 |
| ui WR-05 DevTools `SECRET_KEYS` += `url`, `startgroup_url`, `command` | fixed | 0db6937 |
| ui IN-01 reopen inside the close motion stuck on the skeleton | fixed (motion-on test reproduces it) | 45c1be5 |
| ui IN-02 stale "connected" live regions | fixed (team-chat modal gets a `chatConnected` prop from the line) | 3500124 |
| ui IN-03 Users `linked` tag staleness | fine as is (disposition) | — |
| ui IN-04 modal trusts a cached `me` | fixed (`refetchOnMountOrArgChange` + only a `me` fetched since the opening counts; the line passes `openedAt`) | 2edb842 |
| ui IN-05 Cloudflare beacon / CSP reports | not code (Fixer C records the lead's Cloudflare step) | — |
| ui IN-06 barrels | fixed (only `TeamChatLine`, `TeamChatQuery`, `PostTeamReportButton`) | 8bfaea5 |
| ui IN-07 onOk comment, `n === 0` | fixed (empty preview shows the `nothing_to_post` copy, OK "Post report" disabled) | 5d2223c |
| outbox WR-08 (UI side, optional) `unknown_parts` | added: one secondary line in the post modal | 1db7b32 |

### Copy changes vs 06-UI-SPEC (the spec was amended in the same commits)

- Settings not-linked body: "Messages that arrive between {start} and {end} {zone} time wait until the quiet hours end." (was "between {label} wait until morning", with a 22:00/09:00 fallback). Linked helper: "Quiet from {start} to {end} {zone} time." Both sentences are left out when `quiet_hours` is null; no literal fallback any more.
- New Settings state **The link expired.** / "Links work for 30 minutes. Get a new one, then press **Start** in Telegram." / **Get a new link** · **Cancel**; live region "The link expired".
- New team-chat modal state: "The link and the command have expired. Get a new pair to connect the chat." / **Get a new link**; live region "The link expired".
- Already-posted Alert and Posted line: `{posted.chat_title}` (the earlier post's chat), "the team chat" when the server sends none.
- Post modal: an empty preview shows "Nobody has submitted a report for this week yet, so there's nothing to post." with a disabled **Post report**; new note "Message {k} may already be in the chat from an earlier try, so it isn't sent again." (plural: "Messages 1, 2 and 4 … they aren't sent again.").
- Error map additions: `team_chat_broken` "The bot can't post to the team chat anymore. Connect the team chat again first."; `report_changed` "The report changed since the preview. Review it again." (disposition copy, shown as a warning toast); `text_sha256_required` "Preview the report first, then post it."

### For Fixer C (docs)

- The UI now always sends `text_sha256` with the post confirm and re-fetches the preview on `report_changed`.
- Settings and the team-chat modal drop a one-time link after its 30 minutes and offer **Get a new link**.
- Development Redux DevTools also redact `url`, `startgroup_url` and `command`.

## Fixer C notes

Deploy + docs lane (deploy/, .env.example, CLAUDE.md, CHANGELOG.md, docs/, _docs/, the 06-15 checklist, `api/src/tests/test_deploy_worker.py`). One commit per finding; nothing renumbered, no tool count or cap changed (still 30 here; 33 under 36 after the merge). No `ui/src/**` file touched; `docAnchor.cases.json` needed no change (no heading added or renamed in a bundled doc).

### Findings

| Finding | Status | Commit |
|---|---|---|
| deploy HI-01 GitHub token recipe without RELEASE | fixed (every README block that runs compose `up`/`run` exports RELEASE and checks `${RELEASE:?}` first; `$DC` is defined only on the checked line, so a bare `$DC up` without a release is "command not found"; the GitHub, Resend and Telegram pipes and a new self-contained "Off" recipe check RELEASE before touching the env file; rollback refuses an empty `OLD`) | e9cb10f |
| HI-01 compose `${RELEASE:?}` guard | **not added**, per the rule: `backup.sh` (cron) and remote-install's own `$DC logs`/`$DC exec` run without RELEASE and would break; documented in the runbook | e9cb10f |
| deploy WR-01 RELEASE checked after the env-file edit | fixed (same commit) | e9cb10f |
| deploy WR-02 newline glue | fixed (remote-install's `tail -c 1` guard before every append) | 41f38a3 |
| deploy WR-03 "Off … sends nothing old" | fixed (runbook states Fixer A's expiry: DMs due > 6 h, team parts due > 24 h fail `expired`; the night hold never expires a DM) | 6458931 |
| deploy WR-04 leak check | fixed (the secret part goes from the env file into a `mktemp` file and `grep -cF -f` counts it in worker, api and migrate logs, never on argv or screen; `bot[redacted]` counted separately as "the backstop fired, find the log line", not "rotate") | e954375 |
| deploy WR-05 malformed key stops the stack | fixed, docs side (the key-change recipes run `migrate python -c "import src.core.config" &&` before the recreate; table and `.env.example` state blank = default, quiet hours blank = off, the ranges and `22-08` format) | 4836217 |
| deploy WR-06 api holds the token | fixed, docs side (`.env.example`, runbook key row, ARCHITECTURE security bullet; ADR 0022 accepted risk + follow-up; core IN-06 deferred) | 0e41197 |
| deploy WR-07 channel branch | fixed (runbook: check the chat type first, channels never bind, bind the discussion group; the refused-bind INFO line with a table of the five reasons; what no line means) | f1492b8, 9c294e0 |
| deploy WR-08 main took 0016/0022/the cap | fixed (06-15 checklist: this lane becomes 0017 / ADR 0023 / MCP 33 under 36; Lane B's legitimate references listed and protected; the "must print nothing" grep replaced by a per-hit review; MCP step rewritten against main's ADR 0022 incl. running main's `test_mcp_setup_doc.py`; round 1 additions; UAT steps 4, 6, 7 updated) | 89f9105, a970dfc |
| deploy WR-09 telegram-test and quiet hours | fixed, docs side (runbook quotes the CLI's three answers; ARCHITECTURE known gap removed) | 7b877ba, cf13137 |
| deploy WR-10 docs overstate the secrets test | fixed (ARCHITECTURE, ADR 0022, CLAUDE.md describe the filter on root handlers and httpx/httpcore loggers and the pinned + unpinned runs) | ad949c8 |
| deploy IN-01 token shape, key file mode | fixed (`[0-9]{5,}:[A-Za-z0-9_-]{30,}` on the box; `stat -f %Lp` = 600 on the Mac, if/else so a paste never closes the terminal) | 94f0233 |
| deploy IN-02 `bash -x` traces secrets | fixed (xtrace off over the env-file checks, restored after; header warning) | 83e61b2 |
| deploy IN-03 transitive client import | docs (rule 26, CLAUDE.md invariant); test was Fixer A's | 5943897 |
| deploy IN-04 ADR title YAML, index "next number" | fixed (inner colon dropped, not quoted: `strip_front_matter` keeps quotes; 8 words; index says "one above the last row") | 19d4ad6 |
| deploy IN-05 "Settings → Telegram" copy | Fixer A (d2b2769); ARCHITECTURE quotes it | cf13137 |
| deploy IN-06 CHANGELOG `linked` wording | fixed | dff7f63 |
| deploy IN-07 A11 probe procedure | fixed (runbook "The A11 probe": dev token, three `sendMessage` probes that print only Telegram's answers, how to read them) | 1c10b99 |
| deploy IN-08 / ui IN-05 Cloudflare beacon | recorded as an open lead step (turn off Web Analytics automatic setup for `ulbi.soadap.com` only, then check no `csp violation` line) | a9fbe7c |
| deploy IN-09 two unused tuning keys | kept as settings with Fixer A's blank-is-default handling; documented with ranges | 4836217 |
| Fixer A behaviour, setting, log, code and contract changes | documented: ARCHITECTURE (components, data model, flows 20-22, security, known gaps), ADR 0022, CLAUDE.md, CHANGELOG, MIGRATIONS (0016 columns; the stale "next: `0016`" in Naming now `0017`), MCP-SETUP (Russian: `text_sha256` on `post_team_report`, required with `confirm=true`, `report_changed`, `team_chat_broken`, `text_sha256_required`, `unknown_parts`), runbook (posting behaviour and the new log lines) | cf13137, 45c98e5, 4435527, baa3505, 5c4615b, 8c47beb, cbdf469 |
| Fixer B UI changes (Get a new link, `posted.chat_title`, `unknown_parts` note, `report_changed` toast) | documented in ARCHITECTURE flow 22, CHANGELOG and the runbook | cf13137, baa3505, cbdf469 |

### Tests added (`api/src/tests/test_deploy_worker.py`: 57 → 93 collected cases, +36)

- README scan: every fenced block that runs compose `up`/`run` sets and checks RELEASE first (fails on the pre-fix README: 15 failures); `$DC=` only on a line that checked RELEASE; the GitHub recipe checks RELEASE before `sed -i`.
- The box shell's two lines run for real, as a script and pasted into an interactive bash: without a release `$DC` stays unset.
- The four env-editing pipe recipes run for real (stub `docker`, temp env and release files, a GNU `sed -i` shim on BSD): no release → nothing changed, no docker call; with one → the line replaced, `up --no-build --force-recreate api worker` and `restart ui` with that RELEASE; no final newline → no glued line; six refused token shapes; the key file mode check.
- The leak check runs on stub logs: counts `worker: 2, api: 0, migrate: 0, redacted: 1`, the secret never printed, the temp file removed.
- The key-change recipes load the settings before the recreate.
- remote-install.sh: xtrace off over the env-file checks (static) and a `bash -x` run of that region that traces none of the three secrets (fails without the guard).

### Verification (this worktree)

- Full api suite: **3246 passed, 3 deselected** (baseline 3210; +36, all in `test_deploy_worker.py`), 5 min 2 s; includes `test_doc_outline` (links and anchors of every bundled doc) and `test_mcp_setup_doc`.
- `uvx ruff@0.17.2 check .` clean; `format --check .` clean (242 files).
- `bash -n deploy/scripts/remote-install.sh` ok; every changed README bash block passes `bash -n` (the only failures are the pre-existing `<placeholder>` lines).
- `npm --prefix ui test -- --run src/shared/lib/docAnchor`: 1 file, 73 passed.

## Round 2 disposition (orchestrator)

R2 reviews: `06-REVIEW-R2-backend.md` (0C/0H/3W/9I), `06-REVIEW-R2-ui-docs.md` (0C/0H/3W/7I). No Critical/High remain. Fix the six warnings and the cheap infos:

**Fixer A2 (backend, owns api/** + contract):** R2-WR-01 — the preview fingerprint covers the binding: the confirm is refused with 409 **`team_chat_changed`** (new code) when the team binding generation differs from the preview's (keep `text_sha256` for text; add the generation to the preview response as `binding_gen` and require it on the confirm together with `text_sha256`, REST and MCP; or fold it into the fingerprint — either way the distinct code `team_chat_changed` is what the UI handles). R2-WR-02 — postings are served strictly in confirm order (a re-post of an older posting never jumps into a newer posting being sent; order by posting creation, not min row id). R2-WR-03 — `already_posted` detail/MCP error carries no raw chat title (title only in REST extras; MCP wraps it in `untrusted()` if shown). Infos: IN-01 (record compares binding gen), IN-02 (`OUTBOX_STEP_DEADLINE_SECONDS` bound matches the sum rule), IN-04 (drop the dead shield or keep with a comment — judgment), IN-05 (de-flake the real-time test), IN-06 (wording when only unknown-outcome parts remain), IN-07 (digest built inside the send guard), IN-08 (lead reset also marks a team chat bound through that lead as needing re-bind? judgment: at least document; prefer: leave the chat bound, note in ADR), IN-09 (telegram-test reason). IN-03: note only. Re-export contract + codegen in a commit "chore(06): contract for review round 2".
**Fixer C2 (ui + deploy + docs, owns ui/src/** except generated, deploy/, docs, CLAUDE.md, CHANGELOG, _docs, 06-15-SUMMARY):** R2 ui WR-01 (leak check: `logs` not gated on RELEASE; a failed `logs` prints "LOGS FAILED (not a pass)"; test), WR-02 (link expiry measured as 30 min from receipt minus a small margin), WR-03 (checklist filter on Lane B's exact phrases / positive Telegram check). Handle 409 `team_chat_changed` in the post modal like `report_changed` (copy: "The team chat changed since the preview. Review it again."), send `binding_gen` with the confirm once Fixer A2's contract commit lands. Infos: IN-01 (CLAUDE.md confirm body), IN-02 (runbook 401-hold/rotate wording vs expiry), IN-03 (BSD-sed detection uses the recipe PATH), IN-04 (disable OK while the new preview loads), IN-05 (button counts parts that will be sent), IN-07 (settings pre-check for GitHub key edits). Document Fixer A2's changes.

## Fixer A2 notes

Backend fixes for review round 2 landed on `lane-a/6-telegram` (worktree `~/worktrees/ulbi-tracker-lane-a6`). No migration change (0016 untouched, one head), no renumbering, no MCP tool count change (still 30; `post_team_report` gains one argument).

### Findings → status → commit

| Finding | Status | Commit |
|---|---|---|
| R2-WR-01 (confirm not bound to the previewed chat) | fixed: design "`binding_gen` echoed with `text_sha256`" | 95a1147 |
| R2-WR-02 (re-post of an older posting jumps in) | fixed: confirm order | b80e7ca |
| R2-WR-03 (raw chat title in the `already_posted` MCP error) | fixed | f48cbfb |
| R2-IN-01 (record compares chat id only) | fixed | faf6de5 |
| R2-IN-02 (`OUTBOX_STEP_DEADLINE_SECONDS` le=55 vs the sum rule) | fixed (`le=28`) | 151f376 |
| R2-IN-03 (`not_a_group` unreachable) | note only (no change; the runbook already says most channel attempts leave no line) | — |
| R2-IN-04 (shield guards nothing today) | kept as defense in depth; docstrings now credit the cooperative deadline and lease recovery | 7abe645 |
| R2-IN-05 (real-time test depends on timing) | fixed | 5269a10 |
| R2-IN-06 (unknown-only posting stated as "already in") | fixed | 84c49f3 |
| R2-IN-07 (digest built outside the send guard) | fixed | 8f1482c |
| R2-IN-08 (reset leaves a team chat bound through that lead) | decision: the chat stays bound (comment at `reset_password`); ADR note is Fixer C2's | 7225f02 |
| R2-IN-09 (`telegram-test` reason when the interval pushes into quiet hours) | fixed | 227a934 |
| contract export + codegen | done | 19f1da6 |

### Contract changes (in 19f1da6; Fixer C2 wires the UI)

- **Design for R2-WR-01: the preview carries `binding_gen`, and the confirm echoes it together with `text_sha256`.** `text_sha256` stays "sha256 of `team_text`" (unchanged meaning).
- `TeamTelegramPostResponse`: new required `binding_gen: number`, the generation of the team chat binding the preview shows (`chat_title`). It changes on every bind (also a rebind of the same chat, or a new topic) and every unbind; a supergroup migration keeps it.
- `TeamTelegramPostRequest`: new optional `binding_gen: number | null` (`ge=0`). With `confirm: true` send `binding_gen: preview.binding_gen`, `text_sha256: preview.text_sha256` and `cycle: preview.cycle_key`.
- Confirm checks, in this order, all before anything is written: 422 `text_sha256_required` (missing or empty), 422 **`binding_gen_required`** (missing/null; 0 is a valid generation), 409 `team_chat_broken`, 409 **`team_chat_changed`** (extra `binding_gen`, the current one; detail "The team chat changed since the preview. Review it again."; never the chat title), 409 `report_changed` (extra `text_sha256`), then 409 `already_posted`. On `team_chat_changed` re-fetch the preview (it names the new chat) like `report_changed`.
- MCP `post_team_report(cycle, confirm, text_sha256, binding_gen)`: `binding_gen` required with `confirm=true` (same codes: `binding_gen_required`, `team_chat_changed`); the preview returns `binding_gen`; `next_step` now says "this cycle, this text_sha256 and this binding_gen". MCP-SETUP (Russian) needs the new argument.
- `already_posted` extras gain `unknown_parts` (list of part numbers, `[]` when none).

### Behaviour changes (for Fixer C2's docs)

- **R2-WR-01:** a rebind (or unbind and bind) between the preview and the confirm no longer sends the report to the new chat: the confirm is 409 `team_chat_changed`. Test: `test_a_confirm_needs_the_previews_binding_and_refuses_a_chat_bound_since` (REST), `test_post_team_report_refuses_a_chat_bound_after_the_preview` (MCP).
- **R2-WR-02:** postings are served strictly in confirm order. A re-post sets `created_at = now` on the rows it puts back to `pending`, and the claim serves the posting whose waiting parts were queued first (`ORDER BY min(created_at), min(id)` over `pending`/`sending` rows). So a team part's `created_at` now means "when it was last queued" (the first confirm, or the re-post that put it back). Side effect: when a re-post puts back part 1, `posted.posted_at` (part 1's `created_at`) shows the re-post time; when part 1 had been sent it keeps the first confirm's time. Test: `test_a_repost_of_an_older_posting_waits_for_a_newer_one_in_flight`. CLAUDE.md / ARCHITECTURE "one posting at a time: the oldest posting" should say "in confirm order (a re-post queues its parts again now)".
- **R2-WR-03:** the `already_posted` detail no longer names the chat: "This exact report is already in the team chat (posted YYYY-MM-DD HH:MM UTC by <name>)." The chat title stays in the REST extras (`chat_title`); MCP shows it only wrapped, in the preview's `posted.chat`. The MCP docstring now says the error names "when and by whom". The poster's display name stays in the detail (people's names come without markers by the MCP convention).
- **R2-IN-06:** when the only missing parts have an unknown outcome, the `already_posted` detail reads "This exact report may already be in the team chat (posted … by …): part 2 may not have arrived and is never sent again. Check the chat; to post the whole report again, connect the team chat again first." (part numbers joined with ", "). Rebinding (a new generation) is the documented way to force a full re-send.
- **R2-IN-01:** `record_team_part` treats the answer as about the current binding only when both the chat id and the generation match the claim. A stale 403 / chat-not-found or supergroup move for a part of the old generation no longer breaks or moves a same-chat rebind (the stale moved part is failed `chat_changed` at the next claim).
- **R2-IN-02:** `OUTBOX_STEP_DEADLINE_SECONDS` range is now **>0..28** (was ..55): above 28 the error names the field's own bound; the 40 s sum rule is unchanged (and still applies with Telegram off). Docs that give the mail deadline a range should say 0..28.
- **R2-IN-04:** no behaviour change. The record keeps `asyncio.shield`, described as defense in depth; what really keeps a claimed row from staying `sending` is the whole-send-fits claim rule and lease recovery. CLAUDE.md's "then recorded under `asyncio.shield`" is still true.
- **R2-IN-07:** a DM digest that fails to render fails that user's rows `failed` `render` (bodies nulled), logs `telegram: DM to user <id> not rendered: <Class>` (WARNING), and the step goes on to the next chat. New `last_error` code: `render`.
- **R2-IN-08:** decision, no code change: a lead reset leaves a team chat that account bound in place (the team's chat, its title is on every lead's Team chat line, and a post needs a confirm naming it, now pinned to the binding). Fixer C2: add that sentence to ADR 0022 (reset section) if you want it recorded there.
- **R2-IN-09:** `telegram-test` names the quiet hours whenever the send time is the end of the quiet window (also when the one-a-minute interval pushed it there, e.g. a test at 21:59:30 after a DM at 21:59 now says "Quiet hours are on (22:00–09:00 Moscow time): … goes out at 09:00.").
- **R2-IN-05:** test only: `test_the_step_deadline_never_cuts_a_send_in_real_time` now calls `send_step` directly with a 1.5 s budget and checks row states and that no send starts past the deadline (no wall-clock bound).

### Verification (run in this worktree; the main checkout untouched)

- Full api suite: **3263 passed, 3 deselected** (baseline 3246; +17 new test cases), 6 min 14 s.
- `uvx ruff@0.17.2 check .` clean; `format --check .` clean (242 files).
- Alembic on a temp DB (scratchpad, no `.env`): `upgrade head` 0001→0016, `alembic check` "No new upgrade operations detected", `heads` = `0016 (head)`.
- Load test `pytest -m load -q src/tests/load`: 3 passed (28 s).
- Contract: re-export + codegen after the last backend commit leaves no diff.
- `npm --prefix ui run build` (tsc -b + vite) passed, twice: after 7225f02 and again at c38161d, with Fixer C2's UI commits (fe9cbb5 sends `binding_gen` and handles `team_chat_changed`) in the tree.

## Fixer C2 notes

Fixes for `06-REVIEW-R2-ui-docs.md` and the docs for every Fixer A2 change. They landed on `lane-a/6-telegram` in the shared worktree `~/worktrees/ulbi-tracker-lane-a6`, with explicit-path commits only. No generated client, `api/**` (other than `test_deploy_worker.py`) or `api/openapi.json` was touched.

### R2 ui/docs findings → status → commit

| Finding | Status | Commit |
|---|---|---|
| R2-WR-01 (leak check reads a failed `logs` as a pass) | fixed. The block no longer reads `release.env` and uses its own `DCL`. Each count is taken only when `docker compose logs` itself exits 0 (`exit "${PIPESTATUS[0]}"` inside the substitution); otherwise it prints `<c>: LOGS FAILED (not a pass)`. Tests run it with a failing and a missing docker, as a script and pasted into interactive bash. All four fail against the old recipe | 7277e92 |
| R2-WR-02 (`linkDeadline` trusts a skewed server clock) | fixed. The deadline is TTL − 30 s from receipt; the server value is used only when it lies within [TTL − 30 s, TTL]. Added a test with the browser 25 min fast. CHANGELOG wording follows | 2a299ee |
| R2-WR-03 (checklist leftover filter hides Telegram lines) | fixed. The filter now blanks Lane B's five exact phrases one occurrence at a time, then greps for any "ADR 0022" left, plus a positive Telegram check. Verified: it prints nothing on `origin/main` (cd4455f) and all 15 Telegram lines on this branch | 8d9c1ef |
| R2-IN-01 (CLAUDE.md confirm body) | fixed (`{cycle, confirm, text_sha256}`, then `binding_gen` in 8385b33) | 445a83f |
| R2-IN-02 (401 hold / rotate wording vs expiry) | fixed. Both lines now say a DM due for more than 6 h, or a team part due for more than 24 h, fails `expired` when sending resumes | a786138 |
| R2-IN-03 (BSD-sed detection uses the runner's PATH) | fixed. The probe and the shim's target use `RECIPE_PATH` (`/usr/bin:/bin`). Checked with a fake GNU `sed` first on PATH: the old file fails 7 pipe tests, the new one passes | b0cf3b6 |
| R2-IN-04 (stale modal's OK live during the refresh) | fixed. `refreshing` state: OK stays disabled from the 409 until the re-keyed modal mounts. The test fails without the fix | b6964a0 |
| R2-IN-05 (button counts every part on a re-post) | **deferred (cross-lane)**. The UI cannot know which parts a re-post resends: the preview has no `resend_parts`/`sent_parts`, and Fixer A2's round 2 scope did not add one. Follow-up: the API adds `resend_parts` to the preview when an earlier posting exists. The UI then says "Messages 2 and 3 didn't arrive last time; only they are sent again." and labels OK "Post 2 messages". Today the chat still ends up complete; only the copy overstates | — |
| R2-IN-06 (rebind between preview and confirm) | covered by Fixer A2's R2-WR-01 and the UI below | — |
| R2-IN-07 (GitHub key hand edits without the settings pre-check) | fixed. The last line of the box shell is now the checked env-edit line (`migrate python -c "import src.core.config" && … up -d --no-build --force-recreate api worker && … restart ui`). The webhook secret, hook id, token and sweep-key sentences point at it. Tests: no unchecked recreate is left in the prose, and the ui-restart test now also matches `--no-build` recreates | 64a5ac1 |

### Fixer A2's contract wired into the UI

- **fe9cbb5:** the confirm sends `binding_gen: preview.binding_gen` with `text_sha256` and `cycle`. A 409 `team_chat_changed` is handled like `report_changed`: the modal stays open, a warning toast reads "The team chat changed since the preview. Review it again.", the same week's preview is fetched again (so the title names the new chat), the Team chat line refetches (`onTeamChatChanged`), and OK stays off until the new preview is in. Copy was added for `team_chat_changed` and `binding_gen_required` ("Preview the report first, then post it."), and the UI-SPEC rows were amended.
- **c38161d** (mirrors A2's IN-06): when the only missing parts have an unknown outcome (the preview's `unknown_parts` or the 409's new `unknown_parts` extra), the Already posted Alert reads "This exact report may already be in {chat}." and adds "To post it in full again, connect the team chat again first." UI-SPEC row amended.

### Docs for Fixer A2's changes (ARCHITECTURE, ADR 0022, CLAUDE.md, CHANGELOG, MCP-SETUP, runbook, `.env.example`)

| A2 change | Commit |
|---|---|
| WR-01 `binding_gen` / `team_chat_changed` / `binding_gen_required` (REST body, MCP argument, the check order, the modal's handling; MCP-SETUP table row and the lead's walkthrough in Russian) | 8385b33 |
| WR-02 confirm order (`min(created_at), min(id)`, a re-post re-stamps `created_at`), and the `posted_at` side effect | 2faf837, 570a698 |
| WR-03 the `already_posted` detail never names the chat (MCP-SETUP: the title is only in `posted.chat`, marked untrusted) | 1ede660 |
| IN-02 `OUTBOX_STEP_DEADLINE_SECONDS` is 0..28 | 8034ee0 |
| IN-04 the shield is defense in depth; the cooperative deadline and lease recovery keep rows from staying `sending` | e1dadc9 |
| IN-06 "may already be in", the `unknown_parts` extra, a new binding posts in full | d3f3660 |
| IN-07 `render` failure code and the `telegram: DM to user <id> not rendered: <Class>` log line; IN-01 the record acts only for the same chat and generation (one docs commit for both) | b7605db |
| IN-08 a password reset leaves the team chat bound (ADR decision sentence) | a84be51 |
| IN-09 `telegram-test` names the quiet hours when the interval pushes the send into them (runbook) | e9638e4 |

A2's IN-03 (note only) and IN-05 (test only) needed no doc change. The renumbering checklist's line lists were not refreshed: they are stale by design, and the WR-03 check works from the grep output.

### Verification (run in this worktree, after Fixer A2's last commit 010ceae)

- `npm --prefix ui test -- --run`: **109 files, 1764 passed** (baseline 1757, +7). In the first full run, one unrelated 5 s timeout appeared in `DocsPage.test.tsx` (outline drawer). That file passed alone (56/56), and the final full run was clean.
- `npm --prefix ui run lint`: clean. `npm --prefix ui run build` (tsc -b + vite): built.
- `pytest -q src/tests/test_deploy_worker.py src/tests/test_doc_outline.py src/tests/test_mcp_setup_doc.py`: 209 passed. `ruff check` / `format --check` on `test_deploy_worker.py`: clean.
- Full api suite: **3263 passed, 3 deselected** (5 min 49 s).
