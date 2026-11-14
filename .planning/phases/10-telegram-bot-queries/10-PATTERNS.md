# Phase 10: Telegram Bot Queries - Pattern Map

**Mapped:** 2026-11-13
**Files analyzed:** 18 (6 new source/test modules, 12 modified)
**Analogs found:** 18 / 18 (all paths git-tracked)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `api/src/core/bot_commands.py` (new) | utility (pure parser) | transform | `api/src/core/ticket_keys.py`, `api/src/core/phase_nums.py`; regex style of `telegram_service._GROUP_BIND_RE` (:97, :801-805) | exact |
| `api/src/integrations/telegram_cards.py` (new) | utility (pure renderer) | transform | `api/src/integrations/telegram_format.py` (`u16` :124, `cut_words` :134, `cut_line` :275-308) | exact |
| `api/src/services/telegram_query_service.py` (new) | service (read orchestration) | request-response (batch read) | `api/src/mcp_server/tools/meetings.py` + `tools/team.py` (read models → plain view), `team_query_service.py` | role-match |
| `api/src/worker/telegram_queries.py` (new) | worker step (limiter, session, send) | event-driven / batch | `api/src/worker/telegram.py` `_poll` (:163-209) | exact |
| `api/src/services/telegram_service.py` (mod) | service | event-driven | itself: `Reply` (:608-625), `_on_message` (:809-828), `apply_updates` (:874-922) | exact |
| `api/src/worker/telegram.py` (mod) | worker | event-driven | itself: `_refresh_bot_identity` (:138-160) for `setMyCommands` | exact |
| `api/src/services/meeting_service.py` (mod, `team_upcoming`) | service (read) | CRUD-read | `meeting_service.list_occurrences` (:890-935) | exact |
| `api/src/integrations/telegram_client.py` (mod, docstring only) | client | request-response | itself | exact |
| `api/src/tests/test_bot_commands.py` (new) | test (pure) | — | `api/src/tests/test_phase_nums.py` | exact |
| `api/src/tests/test_telegram_cards.py` (new) | test (pure) | — | tests of `telegram_format` (`test_telegram_format*.py`) | exact |
| `api/src/tests/test_telegram_queries.py`, `test_telegram_query_poll.py` (new) | test (worker integration) | — | `api/src/tests/test_telegram_poll.py` (`_fresh_process_state` :54-58, `loop.tick` + `_travel`) | exact |
| `api/src/tests/telegram_helpers.py` (mod) | test helper | — | itself (`group_text` builder; add `sender_chat`, `is_bot`, `message_id`) | exact |
| `api/src/tests/test_layering.py` (mod) | test | — | `test_telegram_format_is_pure` (:182-191) | exact |
| `api/src/tests/test_meetings_visibility.py` (mod) | test | — | `test_the_list_leaves_the_hidden_meeting_out` (:112) + `hidden` fixture (:66) | exact |
| `api/src/tests/test_telegram_team.py` (mod, D-20 private_chat expectation :310-313) | test | — | itself | exact |
| `ui/src/features/ConnectTelegram/ConnectTelegram.tsx` (mod, static hint) | component | — | itself (:293-295 `<Text type="secondary">`) | exact |
| `docs/adr/0028-*.md`, `docs/ARCHITECTURE.md` (flow 31, rule 36), `deploy/README.md`, `CLAUDE.md`, `CHANGELOG.md`, `ui/src/shared/lib/docAnchor.cases.json` (mod) | docs | — | `docs/adr/0027-*.md` and its `docAnchor.cases.json` entry | exact |

## Pattern Assignments

### `api/src/core/bot_commands.py` (pure parser)

**Analog:** `api/src/core/phase_nums.py` (module docstring states purity; `from __future__ import annotations`; `import re`; only `from .errors import UnprocessableError`), `api/src/core/ticket_keys.py` :36-52.

Parse refs only through the existing parser (never a new regex for keys):
```python
def parse_ticket_ref(value: str | int) -> int:
    if isinstance(value, bool): raise _invalid()
    ...
    elif isinstance(value, str):
        m = _REF_RE.match(value.strip())
        if not m: raise _invalid()
        n = int(m.group(1))
    if not 1 <= n <= _MAX_ID: raise _invalid()
    return n
```
Addressed-bot rule to copy (`telegram_service.py` :801-805):
```python
addressed_to = match.group(2)
if addressed_to is not None and (
    not bot_username or addressed_to.casefold() != bot_username.casefold()
):
    return None  # a command for another bot
```
Bind regex precedent (:97): `re.compile(r"^/(start|bindchat)(?:@(\w+))?\s+([A-Za-z0-9_-]{1,64})\s*$")` — new `_CMD_RE` must be ASCII-only (`[A-Za-z0-9_]`), see RESEARCH Pattern 2. `/start`, `/bindchat` are not in `QUERY_COMMANDS`; bind regexes run first.

### `api/src/integrations/telegram_cards.py` (pure renderers, `safe()`, `size_of()`, `fit_lines()`)

**Analog:** `api/src/integrations/telegram_format.py`. Reuse `u16` (:124-126), `cut_words` (:134-148, code-point limit — re-check with `u16`), `cut_line`/`_cut` (:275-308), `MIDDLE_DOT` (:68), `ELLIPSIS` (:67). Do NOT reuse `digest`/`dm_line` (HTML). Inputs are plain frozen dataclasses (never ORM). `size_of` mirrors `ui/src/shared/lib/tickets/difficulty.ts` (first known `size:*` label, case-insensitive; comment names the TS file). `safe()`: `@`→`＠`, word-leading `/`+letter→`／`, strip C0/C1 + bidi controls, fold whitespace (D-24).

### `api/src/services/telegram_query_service.py` (read side)

**Analog:** the read models listed in RESEARCH "command → service" table (lines 200-216); only `flush`, never `commit`/`rollback` (`test_layering.py::test_services_never_end_the_transaction`). Must not import `telegram_client`. Never pass `SYSTEM` to `meeting_service.visible_clause` for the group. Group meeting time: `format_when(start, TEAM_TZ, now=now)` + `zone_label`; private: `describe_for`. Memoise `team_status` once per batch. Links: `settings.PUBLIC_UI_URL.rstrip("/")` (as `mcp_server/serializers.py:31`).

### `api/src/worker/telegram_queries.py` (limiter, compute session, send)

**Analog:** `api/src/worker/telegram.py` `_poll` :180-209. Session shape to copy (open, work, commit, close; no network inside):
```python
async with session_factory() as db:  # [one txn] every binding and the new offset
    replies = await telegram_service.apply_updates(db, got.result, now=now)
    await db.commit()
# [no txn] best-effort replies after the commit
reply_deadline = min(deadline, _clock() + REPLY_BUDGET_SECONDS)
for reply in replies[:MAX_REPLIES_PER_TICK]:
    if stop.is_set():
        break
    if await _call_until(client, reply_deadline, "sendMessage", reply.payload()) is None:
        break
```
Per-item isolation to copy (`apply_updates` :907-912):
```python
try:
    async with db.begin_nested():
        reply = await _apply_one(db, parsed, now=now)
except Exception as exc:
    log.warning("telegram: update %s skipped: %s", parsed.update_id, type(exc).__name__)
    continue
```
→ for queries log `"telegram: query %s failed: %s"` with the allow-listed command name and class only, answer the generic line (D-19). Call `cycle_service.ensure_current(db, now)` first in the session, commit in the worker. Module-level `_clock` seam (`worker/telegram.py:81`) and a `_reset()` the tests' autouse fixture calls. Do NOT raise `MAX_REPLIES_PER_TICK` (pinned == 5 at `test_telegram_poll.py:326`); separate answer cap under the same reply deadline.

### `api/src/services/telegram_service.py` (modified)

- `TgMessage` (:572-581, `extra="ignore"`): add `message_id: StrictInt | None = None`.
- `Reply` (:608-625): add `reply_to: int | None = None`; in `payload()` add `"reply_parameters": {"message_id": reply_to, "allow_sending_without_reply": True}` only when set (existing bodies unchanged):
```python
if self.thread_id is not None:
    body["message_thread_id"] = self.thread_id
```
- Thread rule (:761-762): `msg.message_thread_id if msg.is_topic_message else None`.
- `_on_group_message` (:795-806): after bind regex miss, the query gate (bound `team_chat_id`, `team_last_error is None`, human `from_`, no `sender_chat`) → intent; else `return None`, no log.
- `_on_message` private branch (:819-828): after `_PRIVATE_COMMANDS`, linked-user lookup `User.telegram_chat_id == msg.chat.id, is_active, ~is_system`; unlinked keeps `Reply(msg.chat.id, HELP_TEXT)`; linked `/help`/unknown → new command-list Reply at `RANK_HELP`.
- `apply_updates` (:874-922) returns `ApplyResult(replies, intents)`; keep `sorted(replies.values(), key=lambda r: -r.rank)`; intents in arrival order. Update callers/tests that use the list return.

### `api/src/worker/telegram.py` (modified)

`setMyCommands` hooks in `_refresh_bot_identity` (:138-160) after the session that records the identity closes and before/at `_getme_at = _clock()`; via `_call_until(client, deadline, "setMyCommands", {...})`, two scopes (default, `all_group_chats`), failure logged by class only. `FakeBotApi` already answers `ok(True)` for unknown methods.

### `api/src/services/meeting_service.py` — `team_upcoming`

**Analog:** `list_occurrences` (:890-935):
```python
select(Meeting).where(
    visible_clause(actor),            # replace with Meeting.audience == "team"
    or_(Meeting.cancelled_at.is_(None), Meeting.cancelled_at > at - CANCELLED_SHOWN),
).order_by(Meeting.id)
exceptions = await _exceptions(db, [m.id for m in meetings])
for occ in recurrence.expand(rule_of(meeting), exceptions[meeting.id], start=start, end=end,
                             include_skipped=False): ...
found.sort(key=lambda item: (item[1].start, item[0].id))
found = cap_occurrences(found, "list", now=at, end_of=lambda item: item[1].end)
```
Return a frozen view without `call_url`, doc/notes path, RSVP. Test: add to `test_meetings_visibility.py` using the `hidden` fixture (:66), asserting the selected 1:1 is absent and the team meeting present.

### Tests

- Poll-level: copy `test_telegram_poll.py` autouse fixture (:54-58) and add `monkeypatch`/`_reset()` for the new limiter/queue:
```python
monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
monkeypatch.setattr(tg_worker, "_getme_at", None)
monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
```
- Purity: copy `test_telegram_format_is_pure` (`test_layering.py:182-191`) for `telegram_cards` (allow stdlib + `integrations.telegram_format`) and `bot_commands` (allow `re`, `dataclasses`, `.errors`, `.ticket_keys`, `.phase_nums`):
```python
mods = _imported_modules(tree, path)
bad = [(line, ".".join(mod)) for line, mod in mods if mod[:1] != ["<ext>"]]
allowed = {"__future__", "html", "re", "dataclasses"}
assert {mod[1] for _, mod in mods} <= allowed
```
- Keep green: `test_at_most_five_replies_per_tick`, bind-confirmation test (:657-670), `test_help_reply_never_echoes_the_input` (:291-305), `test_other_group_text_is_neither_stored_nor_logged` (add a bound-chat twin); deliberately update `test_telegram_team.py:310-313` (D-20).

### `ui/src/features/ConnectTelegram/ConnectTelegram.tsx`

Copy the existing secondary-text line (:293-295, `const { Text } = Typography` at :35):
```tsx
<Text type="secondary">
  Telegram isn't set up on this server yet. Notifications stay in the bell.
</Text>
```
Static copy only, inside the slice; extend `ConnectTelegram.test.tsx`.

## Shared Patterns

- **No network in a transaction / adapters commit:** worker opens session → work → `await db.commit()` → close → network (`worker/telegram.py:181-209`). Services only `flush`.
- **Per-unit savepoint + class-only log:** `async with db.begin_nested()` inside `try/except Exception`, `log.warning("...: %s", type(exc).__name__)` (`telegram_service.py:907-912`). Never log text, args, chat ids, names.
- **Only the worker imports `telegram_client`** (`test_layering.py:116-153`): new service and cards modules must not.
- **System user via `is_system`** in every user lookup.
- **Docs bundle:** a new ADR needs a `docAnchor.cases.json` case (`test_doc_outline.py:61-67`); follow ADR 0027 format; add "Amended by 0028" to ADR 0023.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| in-memory sliding-window limiter / pacing queue (inside `worker/telegram_queries.py`) | utility | event-driven | No in-process rate limiter exists (slowapi is HTTP-only); use RESEARCH Pattern 4 (`deque` of `time.monotonic` stamps) |

## Metadata

**Analog search scope:** `api/src/{core,services,worker,integrations,tests}`, `ui/src/features/ConnectTelegram`
**Files scanned:** ~14
**Pattern extraction date:** 2026-11-13
