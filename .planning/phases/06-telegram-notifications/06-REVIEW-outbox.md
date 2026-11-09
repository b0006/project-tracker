---
phase: 06-telegram-notifications
lane: outbox
reviewed: 2026-11-09T06:34:44Z
depth: deep
diff_base: 840f6a0
files_reviewed: 24
files_reviewed_list:
  - api/src/services/telegram_outbox_service.py
  - api/src/integrations/telegram_format.py
  - api/src/worker/telegram_outbox.py
  - api/src/api/v1/reports.py
  - api/src/schemas/report.py
  - api/src/mcp_server/tools/reports.py
  - api/src/mcp_server/server.py
  - api/src/mcp_server/__init__.py
  - api/src/services/report_service.py
  - api/src/services/event_logger.py
  - api/src/services/github_service.py
  - api/src/api/v1/github.py
  - api/src/schemas/github.py
  - api/src/schemas/event.py
  - api/src/tests/test_telegram_outbox.py
  - api/src/tests/test_telegram_fanout.py
  - api/src/tests/test_telegram_format.py
  - api/src/tests/test_telegram_post.py
  - api/src/tests/test_telegram_isolation.py
  - api/src/tests/test_github_review_requested.py
  - api/src/tests/test_github_scenarios.py
  - api/src/tests/test_github_status.py
  - api/src/tests/test_mcp_reports.py
  - api/src/tests/test_mcp.py
context_read:
  - api/src/worker/telegram.py
  - api/src/worker/loop.py
  - api/src/integrations/telegram_client.py
  - api/src/services/telegram_service.py (unlink, team bind/unbind, my_chat_member, apply_updates)
  - api/src/services/ticket_service.py, comment_service.py, cycle_service.py (A1 payloads)
  - api/src/core/report_format.py, api/src/worker/health.py, api/src/worker/outbox.py
findings:
  critical: 0
  high: 2
  warning: 8
  info: 8
  total: 18
status: issues_found
---

# Phase 6: Code Review Report (lane: outbox)

**Reviewed:** 2026-11-09T06:34:44Z
**Depth:** deep
**Files Reviewed:** 24 (plus the call chain into `worker/telegram.py`, `worker/loop.py`, `telegram_client.py` and `telegram_service.py`)
**Status:** issues_found

## Summary

I traced the DM path (fan-out, watermark, claim, send, record, lease recovery), the team-report path (preview, confirm, requeue, claim, record), the worker step wrapper and the `review_requested` / `blocked_on_you` producers.

Parts that hold up:

- **Watermark.** It is exact: SQLite has a single writer and 0016 uses AUTOINCREMENT, so ids are allocated in commit order and never reused. The fan-out inserts rows and moves the watermark in one transaction, so a crash cannot lose or double a row.
- **A1 filter.** It is correct for every producer: `CREATE` with `assignees`, `ASSIGNEE_CHANGE` with lists of ids, `take_ticket` through `update_ticket`, comment edits that only notify added mentions, and the GIT_LINK `review_requested` / `blocked_on_you` paths that use `only_recipients`.
- **HTML escaping.** Every user string goes through `esc`, hrefs go through `attr`, and the reminder link is checked against a path regex. Message lengths are measured in UTF-16 units of the visible text, and the splitter's arithmetic in `_split` checks out.
- **Bell ranking.** The `blocked_on_you` rank change has no side effect on the bell: the reason is only ever set through `only_recipients`, which bypasses `_put`.
- **Authorization.** REST and MCP both run `require_lead` first in the service. The MCP tool previews by default and wraps its output in `untrusted()`.

The defects are concentrated in the worker step wrapper and the team-chat binding:

1. **The step deadline cuts sends mid-flight.** `_sub_step` wraps `send_step` in a hard `asyncio.timeout`, so a send or record still running when the 15 s budget ends is cancelled. DM rows are left `sending` and later resent, and team postings fail `unknown_outcome`. The deadline test uses a fake clock, so it never sees this.
2. **Team parts follow the binding, not the posting.** They go to whatever chat is bound when they are claimed. Parts queued before an unbind, a rebind or a bot removal wait quietly and later go to the next bound chat, possibly days later and possibly without their first part. Meanwhile `already_posted` blocks a fresh post.

## High Issues

### HI-01: The Telegram step's hard deadline cancels an in-flight `sendMessage` or the record transaction

**File:** `api/src/worker/telegram.py:82-92`, `api/src/worker/telegram.py:188-194`; `api/src/worker/telegram_outbox.py:167-209`
**Evidence:**
```python
# worker/telegram.py
async def _sub_step(name, run, *, deadline):
    remaining = deadline - _clock()
    ...
    async with asyncio.timeout(remaining):
        await run()
```
`send_step` checks the deadline itself, but only before it claims (`if tg_worker._clock() >= deadline: break`, line 170). After a claim, the send can take up to `SEND_TIMEOUT_SECONDS` (10 s) and the record transaction comes after that. When the outer `asyncio.timeout(remaining)` expires inside `_send`, a `CancelledError` is raised there. It is a `BaseException`, so `except Exception` in `_send` does not catch it, and the inner timeout re-raises it. Nothing records the outcome: the claimed rows stay `sending` until `lease_until` (tick-start `now` + 60 s) passes.
**Failure scenario:** Telegram is slow and each `sendMessage` takes about 5 s. The poll takes about 1.5 s, so sends start at roughly 1.5, 6.5 and 11.5 s. The third send is cancelled at 15 s, after the request has gone out.
- (a) For a DM digest, the rows sit in `sending` for about a minute. Then `recover_expired_leases` puts them back to `pending` and they are sent again, so the user gets the same digest twice. This repeats on every degraded tick.
- (b) For a team-report part, the lease recovery fails it with `unknown_outcome` and fails every later part with `previous_part_failed`. The lead has to re-post, and the part that probably arrived is sent again.
- (c) If the cut lands in the record session (`record_dm` / `record_team_part`) after a successful send, a delivered DM is resent for certain, and a delivered team part is marked `unknown_outcome`. Cancelling an aiosqlite commit mid-flight can also leave the pooled connection in an undefined state.

`test_the_step_deadline_stops_claiming` (`test_telegram_outbox.py:663-679`) uses a fake `_clock` that advances 6 s per call without real time passing. So `asyncio.timeout(15 real seconds)` never fires, and the test asserts "3 sends at 0, 6 and 12 s". In production the third send would be cut at 15 s.
**Fix:** Keep the deadline cooperative for the send sub-step. Never put a claim → send → record unit under a cancel:
```python
# worker/telegram.py: no hard cut around send; it checks the deadline itself
if client is not None:
    try:
        await send_step(session_factory, client=client, now=now, stop=stop, deadline=deadline)
    except Exception as exc:
        log.warning("telegram send failed: %s", type(exc).__name__)

# worker/telegram_outbox.py: only claim when a whole send still fits
if deadline - tg_worker._clock() < SEND_TIMEOUT_SECONDS:
    log.info("telegram: step deadline reached; DMs wait for the next tick")
    break
```
If a hard cap is still wanted, make it `deadline + SEND_TIMEOUT_SECONDS + 5`, and wrap the record in `asyncio.shield`. Fix the test so it uses real time (a transport that `await asyncio.sleep`s) and asserts that no row is left `sending` after the step.

### HI-02: Team-report parts are posted to whatever chat is bound at claim time, including stale, partial and broken-chat postings

**File:** `api/src/services/telegram_outbox_service.py:630-632`, `:665-690`, `:763-808`, `:875-881`; `api/src/services/telegram_service.py:397-416`, `:650-692`, `:745-761`
**Evidence:**
- `claim_next_team_part` reads `state_row.team_chat_id` / `team_thread_id` at claim time (lines 805-806). Nothing on the row records which binding it was confirmed for.
- `post_team_report` refuses only when `team_chat_id is None` (line 631). It accepts a confirm while the binding is broken (`team_last_error` is `bot_removed` or `http_403`) and returns `applied=True`, but the claim then refuses to send (line 771), so the parts wait.
- `_clear_team_chat` (unbind), `_bind_team_chat` (rebind) and `_on_my_chat_member` (bot removed) never touch the pending `team_report` rows.
- `_posted_info` treats `pending` parts as posted (it returns None only when a part is `failed`), so a re-post of the same text is 409 `already_posted`, and the preview shows "Posted to … at …".
- The A15 requeue (lines 665-690) re-sends only the failed parts, to the current binding, even when the sent parts went to a different chat.
- `record_team_part` `migrated` with `same_chat == False` puts the part back to `pending` for the new binding (lines 875-881).
- `test_the_chat_is_read_at_claim_time` (`test_telegram_post.py:448-460`) locks this behaviour in.

**Failure scenarios:**
1. On Friday the group admin removes the bot. The poll sets `team_last_error = bot_removed`. The lead does not notice and presses Post. The API answers 200 and the UI says "Posted to Team at 15:02". Nothing is sent, and a second Post is 409 `already_posted`. Ten days later the lead binds a different chat, say a wider course group. The old week's report is posted there at once.
2. Part 2 of 3 gets a 403, so the binding is marked broken. The lead binds chat B and re-posts. Only parts "(2/3)" and "(3/3)" are requeued, and they go to chat B, which never got part 1. Chat A has only part 1.
3. A posting is in backoff and the lead unbinds the chat, then later binds another one. The leftover parts of last week's posting go to the new chat without any confirm against it.

This is a report sent to an audience the lead never confirmed it for. It is the team's own content, but the destination can be a different and wider group, and the lead is told it was posted when it was not.
**Fix:**
1. Add a binding generation: `telegram_state.team_binding_seq INTEGER NOT NULL DEFAULT 0` and `outbound_telegram.binding_seq INTEGER NULL`. 0016 is new on this branch, so amend it before merge. `_bind_team_chat` and `_clear_team_chat` increment it; `_migrate_team_chat` does not, since it is the same chat.
2. On confirm and on requeue, write `binding_seq = state.team_binding_seq`. In `claim_next_team_part`, fail a row whose `binding_seq` differs:
   ```python
   if row.binding_seq != state_row.team_binding_seq:
       await _fail_part(db, row, "chat_changed"); await db.flush(); continue
   ```
3. When the binding is cleared, rebound or marked broken, eagerly fail that binding's `pending` team parts with `chat_changed` / `bot_removed`, so `_posted_info` becomes None and the lead sees that the post did not go out.
4. In `post_team_report`, raise 409 `team_chat_broken` when `row.team_last_error is not None`, before queueing anything.
5. In the A15 requeue, if any `sent` part of the posting has a different `binding_seq` than the current one, requeue all parts, the sent ones included, so the new chat gets the whole report. Or refuse with 409 `chat_changed_repost`.
6. Rewrite `test_the_chat_is_read_at_claim_time` so it asserts that a rebind fails the queued parts and sends nothing to either chat.

## Warnings

### WR-01: The whole-send timeout is classified `retry`, so a team part that may have arrived is resent (breaks A7)

**File:** `api/src/worker/telegram_outbox.py:120-129`; `api/src/services/telegram_outbox_service.py:897-900`
**Evidence:** `_send` returns `TgResult("retry", "timeout")` when its own `asyncio.timeout(SEND_TIMEOUT_SECONDS)` fires. httpx's 10 s limit applies to each phase separately, so the whole-call cut fires whenever connect + write + read together pass 10 s while each phase stays under it (for example a 3 s connect and an 8 s read). By then the request has been written. `record_team_part` treats `retry` as a backoff and resends. A7 says only connect-phase errors are a safe retry for team parts; its risk column is "Silent duplicate report posts in the team chat".
**Failure scenario:** Under a slow network, part 2 is delivered but the response arrives at 10.5 s in total. The part is resent after 30 s, and the group sees "(2/3)" twice.
**Fix:** Classify the whole-call cut as ambiguous. DMs already treat `ambiguous` as a retry, so only team parts change behaviour:
```python
except TimeoutError:
    return TgResult("ambiguous", "timeout")
```

### WR-02: Two postings can interleave in the team chat

**File:** `api/src/services/telegram_outbox_service.py:776-809`
**Evidence:** Candidates are every due `pending` team row ordered by `id`. A row is skipped only when its own earlier parts are not `sent`. When posting P1's part 2 is in backoff (`not_before` in the future) it is not a candidate, but P2's part 1 is. The docstring says "oldest posting first".
**Failure scenario:** The lead posts P1 (3 parts) and part 2 hits a 5xx. A member then revises their report, and the lead posts the changed text P2, which D-20 allows. The chat gets P1 (1/3), then P2 (1/2), (2/2), then P1 (2/3), (3/3).
**Fix:** Do not claim from a posting while an older posting still has `pending` or `sending` parts. For example, take the lowest `post_key` (by its minimum id) that has unsent parts, and only claim its next part. Alternatively, refuse a new confirm with 409 `posting_in_progress` while another posting for the cycle is unfinished.

### WR-03: One notice that cannot be turned into a DM stops all DMs for good

**File:** `api/src/services/telegram_outbox_service.py:255-277`
**Evidence:** The fan-out loop has no per-notice isolation. Any exception in `dm_input`, `_mention_excerpt`, `_actor_name` or `dm_line` rolls back the whole batch, including the watermark move. The next tick reads the same notice first and fails again. `_sub_step` only logs `telegram fanout failed: <Class>`, so no DM is ever queued again while the bell keeps working.
**Failure scenario:** Any malformed row does this, for example an event whose `payload_json` is not a dict (`payload.get` raises `AttributeError`), or a future producer that stores an unexpected type. The head of the queue is poisoned and Telegram goes silent with only a WARNING class name in the log.
**Fix:** Isolate each notice and always advance the watermark:
```python
for note, event, user in rows:
    try:
        async with db.begin_nested():
            ...  # build and insert the row
    except Exception as exc:
        log.warning("telegram: notice %s not fanned out: %s", note.id, type(exc).__name__)
    state.notify_watermark = note.id
```

### WR-04: The A15 requeue re-renders with the current split, which can mismatch the parts already sent

**File:** `api/src/services/telegram_outbox_service.py:665-690`
**Evidence:** The requeue takes `rendered[old.part - 1].html` from a fresh `split_report(..., budget=settings.TELEGRAM_TEXT_BUDGET)`. The `post_key` hashes only `team_text`, not the split. If `TELEGRAM_TEXT_BUDGET` changed between the first post and the re-post (A11 says the budget is tuned by a UAT probe), the part boundaries and N differ.
- Parts with `old.part > len(rendered)` are left `failed` forever, so `_posted_info` stays None and every re-post requeues nothing (`queued=0`) while saying `applied=True`.
- The requeued parts carry text cut at different boundaries from the sent part 1, so lines are duplicated or lost, and the "(k/N)" counts no longer match. `parts` is never updated.

**Fix:** Store the split parameters (budget) on the rows, or include them in the hash (`post_key = sha(team_text + f"|b={budget}")`). On requeue, if `len(rendered) != existing[0].parts`, requeue every part, the sent ones included, as a new posting, or refuse. Return 409 rather than `applied=True, queued=0`.

### WR-05: Confirm posts the text as it is at confirm time, not the text the lead previewed

**File:** `api/src/services/telegram_outbox_service.py:633-655`; `api/src/schemas/report.py:123-127`; `api/src/mcp_server/tools/reports.py:198-245`
**Evidence:** `post_team_report(confirm=True)` re-reads `report_service.team_report`. Neither REST nor MCP passes back a fingerprint of the previewed text. The MCP convention (preview by default, confirm only after agreement) assumes that the confirm applies the preview.
**Failure scenario:** The lead previews at 15:00. A member submits or revises at 15:01. The lead (or the agent, after the lead said "yes") confirms at 15:02, and text the lead never saw goes to the group.
**Fix:** Return `post_key` (or its sha) in the preview and accept `expected_key` on confirm. If it differs, return 409 `report_changed` with the new preview. The UI and the MCP tool echo it back.

### WR-06: `sent_at` and leases use the tick-start `now`, so the 60 s DM interval can be as short as about 15 s in real time

**File:** `api/src/worker/telegram_outbox.py:174-180`, `:199-208`; `api/src/services/telegram_outbox_service.py:449`, `:872`, `:225-227`
**Evidence:** `now` is computed once in `run_forever` before the inbox, the mail outbox (up to about 30 s) and the Telegram step. `record_dm` stores `sent_at = now`, and `dm_not_before` measures the interval from that stale value.
**Failure scenario:** The tick starts at T, the mail outbox is slow, and the digest actually goes out at T+45 with `sent_at = T`. A new notice arrives, and the next tick, starting at T+60, sends another DM. The user gets two DMs 15 s apart, which breaks D-10's "at most one DM a minute". The same skew applies to `TEAM_PART_GAP`.
**Fix:** In the record transactions, use the real time: pass `now=datetime.now(UTC)` from `send_step` to `record_dm` and `record_team_part`, and `now + CLAIM_LEASE` from the real clock at claim time.

### WR-07: The Telegram step budget is not reconciled with the 60 s heartbeat

**File:** `api/src/core/config.py:218`; `api/src/worker/health.py:21`; `api/src/worker/outbox.py:20-23`
**Evidence:** The mail outbox's 20 s deadline was sized so that "the 60 s heartbeat never goes stale". The mail step can overrun to about 30 s, because its deadline is only checked before a claim and each send has a 10 s cap. Phase 6 adds the Telegram step to the same tick, with up to 15 s by default and up to 40 s as allowed by `le=40`. Inbox, cycle and the start of jobs come on top, plus the 5 s sleep. The heartbeat is only written at the end of the tick, or by keepalive inside jobs.
**Failure scenario:** Resend and Telegram are both slow and `TELEGRAM_STEP_DEADLINE_SECONDS=40`. Then 5 + 30 + 40 + inbox > 60 s, so `health.main` reports the worker unhealthy. That contradicts D-27: "A Telegram outage never makes the worker unhealthy".
**Fix:** Write the heartbeat (`_keepalive()`) between steps in `tick`, or cap `TELEGRAM_STEP_DEADLINE_SECONDS` so that the mail worst case + Telegram + margin stays under `HEARTBEAT_MAX_AGE_SECONDS`, and add a settings-guard test for the sum.

### WR-08: The re-post resends `unknown_outcome` parts, but MCP and the preview say only the parts "that did not arrive" are resent

**File:** `api/src/mcp_server/tools/reports.py:210-211`; `api/src/services/telegram_outbox_service.py:669-679`
**Evidence:** The requeue takes every `failed` part, including `unknown_outcome` ones (which may have arrived, A7 and A8). The MCP docstring tells the agent "confirm re-queues only the parts that did not arrive". After a failure, the preview shows all parts with `posted: None`, not which parts will be sent again.
**Failure scenario:** A read timeout on part 2 marks it `unknown_outcome`, though it was delivered. The agent tells the lead that only the missing parts will be resent. The lead confirms, and "(2/3)" appears twice in the group.
**Fix:** In the preview, return per-part status (`sent`, `will_send`, `may_have_arrived`) so the UI and MCP can show exactly what a confirm will send. Correct the docstring.

## Info

### IN-01: A 403 skips the digest's rows even when the user has re-linked to a new chat

**File:** `api/src/services/telegram_outbox_service.py:460-463`, `:474-478`
**Issue:** The unlink is correctly limited to `telegram_chat_id == claim.chat_id`, but the rows are set to `skipped` without that condition. A user who re-linked between the claim and the record loses those notices.
**Fix:** When `user.telegram_chat_id != claim.chat_id`, put the rows back to `pending` and give back the attempt.

### IN-02: A review request on a PR that names N tickets sends N notices to the same reviewer

**File:** `api/src/services/github_service.py:853-867`
**Issue:** There is one `review_requested` GIT_LINK per linked ticket, so the reviewer's digest has N near-identical lines (same PR number).
**Fix:** Acceptable for the bell. For Telegram, consider deduping DM lines by `(reason, payload.pr)` in `claim_next_dm` / `digest`.

### IN-03: An out-of-order snapshot with the same `updated_at` second can re-notify a reviewer

**File:** `api/src/services/github_service.py:648-650`, `:723-728`
**Issue:** The stale guard lets equal seconds through. Suppose snapshot A has `[Y, Z]` and an older B in the same second has `[Y]`. B is applied after A, so the stored list drops Z, and the next snapshot `[Y, Z]` notifies Z a second time.
**Fix:** Only remove reviewers from the stored list on a strictly newer `updated_at`, or include `requested_at` in the diff.

### IN-04: A team part that is `migrated` gives back its attempt every time, with no bound

**File:** `api/src/services/telegram_outbox_service.py:875-881`
**Issue:** If Telegram keeps answering with `migrate_to_chat_id` (for example pointing at the same id, or ping-ponging), the part is retried at once on every unit forever.
**Fix:** Count the attempt when `migrate_to == claim.chat_id`, or cap migrations per row at 1.

### IN-05: An ambiguous DM is retried up to `MAX_ATTEMPTS` times

**File:** `api/src/services/telegram_outbox_service.py:468-473`
**Issue:** If delivery succeeds but the response is lost repeatedly (a flaky path), the same digest can arrive up to 5 times. A7 accepts "a rare duplicate"; five is not rare.
**Fix:** After one `ambiguous` retry, fail the row with `unknown_outcome`.

### IN-06: `blocked_on_you` DMs the assignee for CI failing on their own push

**File:** `api/src/services/github_service.py:806-812`, `:536-539`
**Issue:** The actor of a CI event is the GitHub system user, so the PR author who is also the assignee is not excluded. Every failing push (each new head resets `base_ci`) becomes a DM, limited to one a minute. This follows D-07, but it is noise.
**Fix:** Consider excluding the PR author's mapped user from the CI `failure` recipients, or limiting it to one per PR per hour.

### IN-07: `queued` is reported even when nothing new was queued

**File:** `api/src/services/telegram_outbox_service.py:691-721`, `:665-690`
**Issue:** On a concurrent double confirm, the second insert is ignored (`on_conflict_do_nothing`) but `queued=len(rendered)` is still returned. On requeue, `queued=0` is returned with `applied=True`, for example after WR-04.
**Fix:** Sum the insert `rowcount`s. Return 409 when a requeue finds nothing to queue.

### IN-08: A DM that gets 400 "chat not found" fails each row permanently and leaves the user linked

**File:** `api/src/integrations/telegram_client.py:155-156`; `api/src/services/telegram_outbox_service.py:464-467`
**Issue:** A private chat that no longer exists (for example a deleted account that reports 400 instead of 403) makes every future digest fail permanently, while Settings still shows "Connected".
**Fix:** In `record_dm`, unlink after N consecutive `permanent` failures for the same chat, or surface it in `GET /telegram/me`.

---

_Reviewed: 2026-11-09T06:34:44Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
