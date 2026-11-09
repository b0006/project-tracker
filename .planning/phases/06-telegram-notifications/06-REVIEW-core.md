---
phase: 06-telegram-notifications
lane: core
reviewed: 2026-11-09T12:00:00Z
depth: deep
diff_base: 840f6a0
files_reviewed: 23
files_reviewed_list:
  - api/alembic/versions/0016_telegram.py
  - api/src/models/telegram.py
  - api/src/models/user.py
  - api/src/models/notification.py
  - api/src/core/config.py
  - api/src/integrations/telegram_client.py
  - api/src/services/telegram_service.py
  - api/src/services/user_service.py
  - api/src/worker/telegram.py
  - api/src/worker/loop.py
  - api/src/worker/jobs.py
  - api/src/api/v1/telegram.py
  - api/src/schemas/telegram.py
  - api/src/schemas/auth.py
  - api/src/cli.py
  - api/src/tests/test_telegram_poll.py
  - api/src/tests/test_telegram_link.py
  - api/src/tests/test_telegram_team.py
  - api/src/tests/test_telegram_client.py
  - api/src/tests/test_migrations.py
  - api/src/tests/test_settings_guard.py
  - api/src/tests/test_authz_matrix.py
  - api/src/tests/telegram_helpers.py
findings:
  critical: 0
  high: 1
  warning: 3
  info: 7
  total: 11
  necessity: 0
status: issues_found
---

# Phase 6: Code Review Report (lane core)

**Reviewed:** 2026-11-09
**Depth:** deep
**Files Reviewed:** 23
**Status:** issues_found

## Summary

I reviewed the Telegram core at deep depth: the 0016 schema and the `notifications` rebuild, linking and binding (`telegram_service`), the Bot API client and the redaction backstop, the worker poll step, the REST adapters, the deactivation hook and the settings guard. I traced the call chains into `telegram_outbox_service` and `worker/telegram_outbox.py` wherever the core contracts reach them (the 403 unlink, how the send path handles exceptions from `client.call`). The five Telegram test modules in scope pass locally (127 passed).

Things I checked and found sound:
- The bind checks. A `user_link` bind needs a private chat whose id equals `from.id`, a live, unspent, unsuperseded token of the right purpose, and an active non-system owner. A team-chat bind needs a group or supergroup, a non-bot sender, a live `team_chat` token whose owner is an active non-system lead, and `User.telegram_chat_id == from.id`. So a token copied out of a group message cannot be replayed by anyone else, an anonymous admin (`GroupAnonymousBot`, `is_bot`) fails, and a forwarded command fails because the forwarder is the sender. Purpose confusion fails both ways (a `user_link` token in a group, a `team_chat` token in `/start`).
- Offset handling. The bindings and the new offset commit in one transaction. A cancel or crash before the commit refetches the batch, because Telegram confirms updates only through a later, higher offset. A 409 leaves the state alone and re-arms `deleteWebhook`. Unparsable updates still move the offset.
- Poll vs REST unlink, deactivation and role changes. Every transaction is BEGIN IMMEDIATE, so these interleavings serialize. Deactivation supersedes both token purposes, and a demoted or deactivated lead fails the role and active checks at bind time. The sender's 403 unlink only fires when the chat id still matches.
- Migration 0016. It keeps every row and id, keeps the CHECK name and text and the FKs, and the 0016 tests cover AUTOINCREMENT, the downgrade and the round trip back up. It is safe with the previous release's code: the NOT NULL column has a server default and the new index starts all-NULL.
- Secrets in the API. No chat id reaches any schema: `UserResponse` turns `telegram_chat_id` into `telegram_linked`, and the token dataclasses override `repr`. `hide_input_in_errors=True` keeps the token out of settings validation errors. `require_lead` runs first in every team-chat service. Both token routes are rate-limited in the DB.

Key concerns:
1. A lead password reset neither unlinks Telegram nor kills the unused Telegram link tokens, so whoever compromised the account keeps receiving its DMs (HI-01).
2. The token-redaction backstop only redacts `str` arguments (WR-01).
3. `TelegramClient.call` can raise even though its contract says it never does (WR-02).
4. One exception while applying a batch wedges the poll until Telegram drops the update (WR-03).

Necessity was assessed using `necessity-review.md`. No finding qualified: the candidate guards I looked at (`chat_id == from.id`, the `isinstance` checks in `apply_updates`) sit on the Telegram trust boundary or are deliberate defense in depth.

## Narrative Findings (AI reviewer)

## High

### HI-01: A lead password reset leaves the Telegram binding and the unused link tokens alive, so an evicted attacker keeps receiving the victim's DMs

**File:** `api/src/services/user_service.py:341-372` (`reset_password`); related: `api/src/services/telegram_service.py:418-423` (`supersede_tokens`, called only from deactivation at `user_service.py:413`)

**Issue:** `reset_password` says "Every session dies at once". It bumps `token_version`, revokes API tokens and cancels `login`/`lead_login` links (CR-01: "a leaked link would otherwise undo the reset"). It does not touch:
- `users.telegram_chat_id`, a standing delivery channel for the account's DM digests (ticket titles, mentions, review requests, blocked-on-you);
- unused `user_link` tokens in `telegram_link_tokens`, which keep binding for 30 minutes after the reset.

**Failure scenario:**
1. An attacker briefly holds a teammate's session: a stolen JWT, an unlocked laptop, or a leaked skut token used against REST.
2. They `POST /telegram/link` and open the link in their own Telegram. The victim's `telegram_chat_id` is now the attacker's chat. Or they keep the URL unused.
3. The victim notices and asks the lead to reset. The reset kills every session and API token.
4. The attacker's Telegram is still bound, and the fan-out keeps sending the victim's DMs to it with no time limit. If the attacker kept the token unused, they can still bind for up to 30 minutes after the reset.

The only signal is the "linked as @x" line and the mismatch hint in the victim's Settings. For a lead account, this binding is also what the team-chat bind checks (`User.telegram_chat_id == sender.id`, `telegram_service.py:673`). So an attacker who bound their Telegram to a lead account during the compromise keeps a lead-grade Telegram identity after the reset, and it can bind the team chat as soon as any lead session issues a team-chat token.

**Fix:** Treat the binding like the other credentials in `reset_password`:
```python
    await auth_link_service.cancel_links(
        db, user_id=target.id, purposes=("login", "lead_login"), now=now
    )
    # A reset evicts whoever had the account: no Telegram channel or pending bind survives it.
    await telegram_service.supersede_tokens(db, user_id=target.id, now=now)
    await telegram_service.unlink_user(db, user_id=target.id, now=now, reason="reset")
    await db.flush()
```
Add a test in `test_telegram_link.py`: link, then reset as the lead, then assert `telegram_chat_id is None` and that the pre-reset token answers EXPIRED. Update the CLAUDE.md line "A lead reset revokes them" to cover the Telegram binding too.

## Warnings

### WR-01: `TokenRedactingFilter` misses the token in any non-`str` log argument and any bare token

**File:** `api/src/integrations/telegram_client.py:97-113`

**Issue:** The filter redacts `record.msg` and only the `str` items of `record.args` (line 101: `redact(a) if isinstance(a, str) else a`). An `httpx.URL`, an `httpx.Request`, or an exception object passed as an argument is turned into a string later, by the handler's `getMessage()`, after the filter has run. So it is written unredacted. I confirmed this with a probe:
```
log.info("url %s", httpx.URL(".../bot123456:AAH.../getMe"))
  -> url https://api.telegram.org/bot123456:AAH.../getMe   (not redacted)
log.info("exc %s", httpx.ConnectError("... /bot123456:AAH.../getMe"))
  -> not redacted
log.info("%s", "123456:AAH...")
  -> not redacted (the regex needs the `bot` prefix)
```
The `log.warning("... %s", exc)` pattern is exactly the mistake this backstop exists to catch (CLAUDE.md: "`TokenRedactingFilter` ... is a backstop"). Today no call site does this, so it is a WARNING and not a leak.

**Fix:** Format first, then redact the whole message, and widen the pattern:
```python
_TOKEN_RE = re.compile(r"(?:bot)?[0-9]{5,}:[A-Za-z0-9_-]{30,}")

def filter(self, record):
    try:
        message = record.getMessage()
    except Exception:
        message = str(record.msg)
    record.msg, record.args = redact(message), None
    ...  # exc_text / stack_info as today
```
Add probe cases to `test_telegram_secrets.py` for an `httpx.URL` argument, an exception argument and a bare token.

### WR-02: `TelegramClient.call` raises `httpx.DecodingError` (and any other non-transport `RequestError`) despite its "never raises" contract; the sender then retries a message that was delivered

**File:** `api/src/integrations/telegram_client.py:214-225`; consumer: `api/src/worker/telegram_outbox.py:122-129`

**Issue:** `call` catches `ConnectError`/`ConnectTimeout`/`PoolTimeout`, the four read-phase errors and `httpx.TransportError`. `httpx.DecodingError` (a corrupt or mislabelled `Content-Encoding` on the answer) is a `RequestError` but not a `TransportError`, so it escapes. A probe with a `MockTransport` that answers 200 with `content-encoding: gzip` and a non-gzip body raises `DecodingError` out of `call("sendMessage", ...)`.

Telegram already processed the request in that case. In the send path, `worker/telegram_outbox.py:128` turns any exception into `retry`, so the DM or team-report part goes out a second time. That is precisely the duplicate that the `ambiguous` outcome (A7/A8) exists to prevent: team parts should fail as `unknown_outcome`, not resend. The module docstring and the "A call never raises for an HTTP answer" contract are also wrong as written.

**Fix:** After the existing handlers, classify every remaining `httpx.HTTPError` raised once the request has been sent as ambiguous:
```python
        except httpx.TransportError:
            return TgResult("retry", "transport")
        except httpx.HTTPError:
            # The request went out and an answer came back that could not be read
            # (e.g. DecodingError): the message may have been delivered.
            return TgResult("ambiguous", "decode")
```
Add a `test_telegram_client.py` case using the corrupt-gzip transport.

### WR-03: One exception while applying a batch rolls back the whole batch and wedges the poll for up to 24 hours

**File:** `api/src/services/telegram_service.py:773-800`; `api/src/worker/telegram.py:159-161`

**Issue:** `apply_updates` handles only `ValidationError` per update. Any other exception from `_apply_one` aborts the batch: an integrity error, an unexpected shape that passes the lenient models, a bug added in a later handler. The worker's single transaction then rolls back, the offset is not stored, and `_sub_step` logs only "telegram poll failed: <Class>". The next tick fetches the same batch from the same offset and fails the same way. Every `/start`, `/stop`, block and bind behind the poisonous update is stuck until Telegram drops the unconfirmed update after 24 hours. Nothing but an hourly-indistinguishable WARNING line says why. The design note relies on "a crash before the commit refetches the same batch", which is right for crashes but turns a deterministic failure into a loop.

**Failure scenario:** A future handler change, or a Telegram payload variant, makes `_bind_team_chat` raise for one specific update. From then on, nobody can connect or disconnect Telegram for a day, and the lead's team-chat bind silently does nothing.

**Fix:** Isolate each update in a savepoint and count it as consumed even if it failed:
```python
        try:
            async with db.begin_nested():
                reply = await _apply_one(db, parsed, now=now)
        except Exception as exc:  # one bad update never blocks the queue
            log.warning("telegram: update skipped: %s", type(exc).__name__)
            continue
```
The offset still advances past it. Test it with a monkeypatched `_on_message` that raises for one update id, then assert the offset moves and that the following update in the batch still binds.

## Info

### IN-01: Bind confirmations can be dropped: last reply per chat wins, and the 5-reply cap keeps insertion order

**File:** `api/src/services/telegram_service.py:792-794`; `api/src/worker/telegram.py:163`

**Issue:** If a user sends `/start TOKEN` and then any other text in the same batch, the HELP reply replaces "Connected …". Separately, `replies[:MAX_REPLIES_PER_TICK]` keeps insertion order, so five strangers spamming the bot in one batch push `CONNECTED_TEXT` and `TEAM_BOUND_TEXT` past the cap. The binding itself still happens.

**Fix:** Rank replies (bind confirmations and STOPPED above HELP), never let HELP replace a confirmation for the same chat, and take the top five by rank.

### IN-02: A new bind forces `telegram_notify = True`, contradicting "the DM switch is kept"

**File:** `api/src/services/telegram_service.py:607` vs `:295-297`

**Issue:** `unlink_user` documents that `telegram_notify` is kept, but `_bind_user_chat` resets it to True. A user who turned DMs off, disconnected and reconnected gets DMs again without asking for them.

**Fix:** Either leave `telegram_notify` alone on bind, or document that reconnecting turns DMs back on and drop "kept" from the unlink docstring.

### IN-03: The idle-offset clock uses the worker's tick time, not the update's own time

**File:** `api/src/services/telegram_service.py:797-798`, `:498-504`

**Issue:** `last_update_at = now` is when the batch was applied. Telegram's one-week restart of update ids counts from the last update it created. After a worker outage of about 24 hours (Telegram's retention), those two clocks are about 24 hours apart. The 6-day reset then fires at about 7 days after the last real update, which removes the 1-day margin. The window is narrow but real.

**Fix:** Store `max(message.date / my_chat_member.date)` of the batch when it is present, and fall back to `now`.

### IN-04: Disconnect (`DELETE /telegram/link`) leaves an unused `user_link` token alive

**File:** `api/src/api/v1/telegram.py:86-94`; `api/src/services/telegram_service.py:294-307`

**Issue:** A user who pressed Connect, did not finish, and then pressed Disconnect still has a live 30-minute token that binds. This is low risk, but Disconnect reads as "nothing connects this account".

**Fix:** Call `_supersede(db, user_id=..., purpose="user_link", now=now)` from the REST unlink path.

### IN-05: Poll replies can use up the shared 15 s Telegram budget and starve fan-out and send

**File:** `api/src/worker/telegram.py:163-166`, `:178-195`

**Issue:** Up to 5 `sendMessage` replies, each with a 10 s timeout, run inside the poll sub-step on top of `getUpdates` (read 11 s). When Telegram is slow, the poll alone can use the whole `TELEGRAM_STEP_DEADLINE_SECONDS`, and `fanout`/`send` are skipped with "deadline reached" every tick.

**Fix:** Give the replies their own sub-deadline (for example 3 s total), or move them into the send sub-step after DMs.

### IN-06: The api container gets `TELEGRAM_BOT_TOKEN` but only needs a boolean

**File:** `deploy/compose.yml:18` (shared `env_file`); `api/src/services/telegram_service.py:103-105`

**Issue:** The api never builds a client (layering rule). It reads the token only to compute `telegram_enabled`, and the api process has no `TokenRedactingFilter`. Having the secret in the internet-facing container widens its exposure for no functional reason.

**Fix:** Give the api a `TELEGRAM_ENABLED=1` flag, or derive "enabled" from `telegram_state.bot_username`/`bot_checked_at`, which the worker writes. Keep the token in the worker's env only.

### IN-07: Test gaps on the bind checks

**File:** `api/src/tests/test_telegram_team.py:249-290`; `api/src/tests/test_telegram_poll.py:144-177`

**Issue:** The failed-check matrix has no anonymous-admin case (`from.is_bot = True`, `GroupAnonymousBot`) and no case for a sender with a lead's `from.id` in a channel-backed `sender_chat` message. These cases are the core of the spoofing defense (Pitfall 16). There is also no test that a reset or a Disconnect kills a pending token (HI-01, IN-04).

**Fix:** Add `anonymous_admin` (is_bot sender) to the team matrix, and add reset and disconnect token tests.

---

_Reviewed: 2026-11-09_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
