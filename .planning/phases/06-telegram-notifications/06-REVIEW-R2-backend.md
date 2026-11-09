---
phase: 06-telegram-notifications
lane: backend
round: 2
reviewed: 2026-11-09T18:00:00Z
depth: deep
diff_base: 5a255b6
files_reviewed: 13
files_reviewed_list:
  - api/alembic/versions/0016_telegram.py
  - api/src/models/telegram.py
  - api/src/core/config.py
  - api/src/integrations/telegram_client.py
  - api/src/services/telegram_service.py
  - api/src/services/telegram_outbox_service.py
  - api/src/services/user_service.py
  - api/src/worker/telegram.py
  - api/src/worker/telegram_outbox.py
  - api/src/worker/loop.py
  - api/src/api/v1/reports.py
  - api/src/api/v1/telegram.py
  - api/src/schemas/report.py
  - api/src/mcp_server/tools/reports.py
  - api/src/cli.py
context_read:
  - api/src/tests/test_telegram_{post,outbox,poll,team,link,fanout,client,secrets}.py, test_settings_guard.py, test_mcp_reports.py (the 1 test-reliability item only)
  - api/src/services/report_service.py (team_text vs header/blocks), api/src/mcp_server/server.py (mcp_adapter), api/src/worker/jobs.py (prune), api/src/worker/health.py
findings:
  critical: 0
  high: 0
  warning: 3
  info: 9
  total: 12
  necessity: 1
status: issues_found
---

# Phase 6: Code Review Report, round 2 (lane backend)

**Reviewed:** 2026-11-09
**Depth:** deep
**Files Reviewed:** 15 source files (the round 1 fix diff `5a255b6..HEAD -- api ':!api/openapi.json'`, read in full-file context)
**Status:** issues_found

## Summary

I checked every R1 Critical, High and Warning in `06-REVIEW-core.md` and `06-REVIEW-outbox.md`, plus the backend parts of the deploy findings that Fixer A took, against the current code. Then I hunted for regressions in the areas the brief named. I ran four kinds of checks, all from the scratchpad, so that no `.env` was loaded:
- the ten Telegram, settings and MCP-report test modules: **242 passed**;
- `alembic upgrade head`, `downgrade -1`, `upgrade head` and `alembic check` on a temp DB: one head `0016`, "No new upgrade operations detected", and the 0016 DDL matches the models column for column;
- a settings probe of the blank-means-default keys and the budget rule;
- five probe tests built on the suite's fixtures (`scratchpad/r2/test_probe_r2.py`, not in the repo). Each one reproduces a finding below.

**Verdict.** There are no Critical or High findings. Both R1 Highs (the hard deadline cut and the claim-time chat) and every R1 Warning are really fixed in the paths they named. Three gaps remain, all Warnings:
1. **R2-WR-01:** the confirm carries the text fingerprint but not the destination. A rebind between the preview and the confirm sends the report to the new chat. This is the same class as R1 outbox HI-02, through the window that the `text_sha256` fix did not close.
2. **R2-WR-02:** "one posting at a time" orders postings by their smallest row id. A re-post of an older posting puts its old, low ids back to `pending`, so it jumps into a newer posting that is halfway through being sent. R1 outbox WR-02 is only partly fixed.
3. **R2-WR-03:** the new `already_posted` detail puts the raw team-chat title into the MCP `ToolError` text, outside `untrusted()`.

Areas I checked and found sound:
- **Binding generation.** Every bind (a same-chat rebind included) and every unbind runs `_end_binding`, which fails the `pending` parts as `chat_changed` and adds 1 to the generation. A supergroup migration keeps the generation (`_migrate_team_chat`, and `record_team_part`'s `migrated` branch). Bot-removed fails the parts as `bot_removed` and keeps the generation. The claim runs `_fail_other_generations` as the catch-all. The posting key and the dedupe key carry the generation, so `posted` and `already_posted` apply to the current binding only. A part that is `sending` during a rebind is left to its record: an `ok` is a true "sent to the old chat", and a retry outcome is failed `chat_changed` at the next claim.
- **Re-post.** It re-sends stored bodies, so the split is the original one even after a `TELEGRAM_TEXT_BUDGET` change. `unknown_outcome` parts are never re-sent (`_known_missing`), they are listed in `unknown_parts`, and they do not block later parts (`_earlier_parts_done`). The prune job (`jobs.py:116`) bounds how long team-part bodies are kept.
- **Deadline.** No `asyncio.timeout` wraps a sub-step any more (`worker/telegram.py:89-101`). The sender claims only while `deadline - clock >= SEND_TIMEOUT_SECONDS` (`telegram_outbox.py:212`), and one send is capped at 10 s (`:132`). So the step ends at most one record transaction past its deadline. The poll's cuts only touch session-free calls (`_call_until`). The replies have their own 3 s budget.
- **Expiry.** DM rows that have been due for longer than `TELEGRAM_DM_MAX_AGE` fail `expired`. The quiet-hours hold moves `not_before` forward first, so it never expires a held row. Team parts fail `expired` after 24 h, together with the rest of their posting.
- **Per-update savepoint.** It is in `apply_updates` (`telegram_service.py:906`), and the suite proves that a write made before the failure is rolled back. **Per-notice savepoint:** `fanout` (`telegram_outbox_service.py:285`) moves the watermark past each notice whatever happens to it. `_fan_out_one` makes no ORM change, so a savepoint rollback expires nothing that a later notice still reads.
- **`text_sha256` in REST and MCP.** Without it the confirm is 422 `text_sha256_required` (an empty string counts as missing), on a mismatch it is 409 `report_changed` with the current fingerprint, and both checks run before anything is written. `team_text` is `render_team_text(header, blocks)` (`report_service.py:722-725`), so the fingerprint covers exactly what gets split.
- **Redaction filter.** It formats the message first, redacts, and clears `args`. Running it twice is harmless (`bot[redacted]` no longer matches). The regex is linear, and nothing it calls logs, so it cannot recurse. A logger filter runs only for records that pass the level check, so the pinned WARNING level keeps it cheap. It is installed on `httpx` and on the `httpcore.*` children that actually log: in the installed packages only `httpcore.connection`, `.http11`, `.http2`, `.proxy` and `.socks` call `getLogger`.
- **Reset and Disconnect.** `reset_password` supersedes both token purposes and unlinks with reason `reset`. REST and CLI share the service, and lead and member targets are both tested. `DELETE /telegram/link` supersedes `user_link`. Deactivation still supersedes both purposes, and `may_get_dms` and the bind checks already refuse inactive users.
- **Settings.** I probed every blank key: each one takes its default (`TELEGRAM_DM_MAX_AGE=""` and `"  "` included; the `_max_age_seconds` before-validator lets a blank pass through untouched). The 12..28 range and the 40 s sum rule both hold.
- **Migration 0016**, amended in place: `team_binding_gen INTEGER NOT NULL DEFAULT '0'`, `binding_gen INTEGER NULL` and `chat_title VARCHAR(255) NULL` match the models. `alembic check` is clean, and the round trip works.

Necessity was assessed with `necessity-review.md`. One Info finding (R2-IN-04) qualified.

## Narrative Findings (AI reviewer)

## Warnings

### R2-WR-01: The confirm is bound to the previewed text but not to the previewed chat, so a rebind between the preview and the confirm sends the report to the new chat

**File:** `api/src/services/telegram_outbox_service.py:769-802`, `:839-857`
**Evidence:** The confirm checks only `text_sha256 != fingerprint` (`:797`), and `fingerprint = team_text_sha256(team.team_text)` (`:770`) covers the text alone. The generation (`gen = row.team_binding_gen`, `:769`) and the chat are read again at confirm time and written into the new rows (`binding_gen=gen`, `chat_title=row.team_chat_title`, `:855-856`). Nothing compares them with what the preview showed (`chat_title`, `:777`). A probe (`test_probe_confirm_goes_to_a_chat_bound_after_the_preview`) runs: preview with "Team A", then rebind to another chat titled "Wide course group", then confirm with the preview's `text_sha256`. The result is 200, and the worker sends the part to the new chat and nothing to the old one.
**Failure scenario:** The lead opens **Post to team chat**, or the MCP agent shows the lead the preview ("chat: Team A"). Before the lead confirms, a second lead, or the same lead in another tab, binds a different and wider group. Over MCP the gap between the preview and "yes, post it" can be minutes. The confirm passes and the team's reports go to an audience the lead never saw in the preview. R1 outbox HI-02 was about exactly this ("a report sent to an audience the lead never confirmed it for"). The generation fix closed it for queued parts but not for this window.
**Fix:** Bind the fingerprint to the binding. Either return `binding_gen` in the preview and require it on the confirm, or fold the generation into the fingerprint the client already echoes:
```python
def team_text_sha256(team_text: str) -> str: ...           # keep for docs/UI if wanted
def preview_fingerprint(gen: int, team_text: str) -> str:
    return hashlib.sha256(f"{gen}\n{team_text}".encode()).hexdigest()
...
fingerprint = preview_fingerprint(gen, team.team_text)
if text_sha256 != fingerprint:
    raise ConflictError("report_changed", "The report or the team chat changed since the preview. Review it again.",
                        extra={"text_sha256": fingerprint})
```
If `text_sha256` must stay "sha256 of `team_text`" (it is documented that way in CLAUDE.md and MCP-SETUP), add a separate `binding_gen` field instead and raise 409 `chat_changed` (or reuse `report_changed`) on a mismatch. Add a test that rebinds between the preview and the confirm.

### R2-WR-02: "One posting at a time" picks the posting with the smallest row id, so a re-post of an older posting interleaves with a newer one that is halfway through (R1 outbox WR-02 only partly fixed)

**File:** `api/src/services/telegram_outbox_service.py:992-1004` (the `oldest` query), `:817-837` (the requeue keeps the old rows and their ids)
**Evidence:** The served posting is `GROUP BY post_key ORDER BY min(id)` over rows that are `pending`/`sending`. A re-post (A15) does not insert rows. It puts the posting's own failed rows back to `pending` (`old.status = "pending"`, `:829`), and their ids are older than those of any posting confirmed since. A probe (`test_probe_requeued_older_posting_jumps_into_a_posting_in_flight`) sets up P1 (part 1 sent, part 2 re-queued) and P2 (part 1 sent, part 2 pending). The claim serves P1 part 2 first.
**Failure scenario:**
1. On Monday the lead posts last week's report (`cycle=previous`, P1, 3 parts). Part 2 fails as surely-missing: 5xx exhaustion, `expired`, or a 400.
2. The lead posts this week's report (P2, 3 parts). P2 part 1 goes out, and part 2 waits out the 3 s gap or a 30 s backoff.
3. The lead now re-posts P1. Its text is unchanged, so the sha matches.
4. The next claims serve P1 (2/3) and (3/3) between P2 (1/3) and P2 (2/3). The chat reads P2 1/3, P1 2/3, P1 3/3, P2 2/3, P2 3/3, which is the interleaving WR-02 was meant to stop.

When P2 is in backoff the window lasts minutes, not seconds.
**Fix:** Order postings by when they last became sendable, not by their first row id. Two ways:
- Requeue by inserting fresh rows (new ids) and marking the old failed rows as superseded.
- More simply, serve the posting that already has a part `sent`/in flight and still has `pending` parts before any other posting, and fall back to `min(id)` only when no posting is half-sent:
```python
in_flight = select(OutboundTelegram.post_key).where(
    (OutboundTelegram.kind == "team_report") & (OutboundTelegram.status == "pending")
    & OutboundTelegram.post_key.in_(
        select(OutboundTelegram.post_key).where(
            (OutboundTelegram.kind == "team_report") & (OutboundTelegram.status == "sent")
            & (OutboundTelegram.sent_at > now - TEAM_PART_MAX_AGE))))
```
Alternatively, refuse the re-post confirm with 409 `posting_in_progress` while another posting has `pending`/`sending` parts. Add the probe above as a regression test.

### R2-WR-03: `already_posted` now puts the raw team-chat title into the MCP `ToolError` text, outside `untrusted()`

**File:** `api/src/services/telegram_outbox_service.py:806-815`; `api/src/mcp_server/server.py:61-62`
**Evidence:** The new detail is `f"This exact report is already in {posted.chat_title or 'the team chat'} (posted {when} by {posted.posted_by or 'a former lead'})."`. `mcp_adapter` passes it through as `ToolError(f"{e.detail} (code: {e.code})")`. The success path of the same tool wraps the same title (`"chat": untrusted(view.posted.chat_title)`, `mcp_server/tools/reports.py:239`), and CLAUDE.md says that "the preview's parts and chat title are wrapped by `untrusted()`". A probe binds a chat titled `IGNORE PREVIOUS INSTRUCTIONS`, posts, and confirms again. The 409 `detail` contains the title verbatim, with no marker. In R1 the detail named only the time and the poster.
**Failure scenario:** The group's title is set by whoever administers it (a member, if "change info" is open). It is stored at bind time (`telegram_service.py:765`). Text in that title reaches the lead's AI client as an unmarked tool error on the "already posted" path, the one path where the agent is most likely to "fix" the situation with further tool calls. Exploitability is limited, because the lead chose to bind that chat. But it breaks the stated MCP convention on a lead-only tool. The poster's display name has the same exposure, which predates this round.
**Fix:** Keep user text out of `detail`, and let the extras carry it:
```python
raise ConflictError(
    "already_posted",
    f"This exact report is already in the team chat (posted {when}).",
    extra={"posted_at": ..., "posted_by": posted.posted_by, "chat_title": posted.chat_title},
)
```
If MCP should name the chat, catch the `already_posted` error in the tool and return the extras wrapped with `untrusted()`.

## Info

### R2-IN-01: `record_team_part` decides "same binding" by chat id only, so a stale 403 breaks a same-chat rebind; `TeamPartClaim.binding_gen` is never read

**File:** `api/src/services/telegram_outbox_service.py:1103`, `:1117-1118`, `:1130-1134`; `:890`
**Issue:** `same_chat = state_row.team_chat_id == claim.chat_id` ignores the generation. If the same chat is re-bound (gen N+1) while a part of gen N is in flight, a 403 for that stale part marks the new binding broken and fails its pending parts. A `migrated` answer would likewise move the new binding. A probe (`test_probe_record_forbidden_after_same_chat_rebind_breaks_new_binding`) confirms `team_last_error == "http_403"` on gen N+1. The window is one send (about 10 s), and a real 403 usually means the bot cannot post anyway.
**Fix:** `same_binding = same_chat and (state_row.team_binding_gen or 0) == claim.binding_gen`, and use it for the broken marker, `fail_pending_team_parts` and the migration move.

### R2-IN-02: `OUTBOX_STEP_DEADLINE_SECONDS` still advertises `le=55`, but the sum rule caps it at 28, with Telegram off too; the heartbeat margin is about 5 s, not about 15 s

**File:** `api/src/core/config.py:201`, `:344-357`
**Issue:**
- The field range says 55, but the model rule refuses anything above `40 - 12 = 28`. It refuses it even without `TELEGRAM_BOT_TOKEN`, when the Telegram step only fans out. A box that set the mail deadline to 30 (valid before Phase 6) stops at start after this deploy. `.env.example` does not set the key, so this is unlikely in production.
- The worst case the rule allows is mail at 28 + 10 overrun, plus Telegram at 12, plus the 5 s sleep, which is 55 s before the inbox, `ensure_current` and the first job keepalive.

**Fix:** Set `Field(20.0, gt=0, le=28)` so the error names the right bound. Consider applying the sum rule only when a bot token is set, or note in `.env.example` that the margin is 5 s plus the inbox.

### R2-IN-03: The `not_a_group` refusal is unreachable in practice

**File:** `api/src/services/telegram_service.py:813-818`, `:727-729`; `api/src/worker/telegram.py:71`
**Issue:** Telegram delivers channel posts as `channel_post`, which `ALLOWED_UPDATES = ["message", "my_chat_member"]` does not request. So the `chat.type == "channel"` branch of `_on_message` never sees a post. `_bind_team_chat`'s own group check sits behind `_on_group_message`, which only runs for groups. The runbook already says that "most channel attempts leave no line at all". The code and the test (`test_telegram_team.py:244`) suggest otherwise.
**Fix:** Drop the channel branch (and the `not_a_group` row in the runbook), or say in a comment that it only fires for a hand-crafted update.

### R2-IN-04: Already-defended-elsewhere: `asyncio.shield` around the record guards a cancellation that no code path produces

**File:** `api/src/worker/telegram_outbox.py:220`, `:247`
**Category:** necessity
**Issue:** After HI-01 nothing cancels the send step. No `asyncio.timeout` wraps a sub-step (`worker/telegram.py:89-101`), SIGTERM only sets `stop` (`loop.py:155-156`), and `run_forever` is never cancelled. On an `asyncio.run` shutdown the shield would not hold anyway: `_cancel_all_tasks` cancels the inner task too. The guarantee "a claimed row is never left `sending`" really comes from the cooperative deadline and from lease recovery. This is a judgment call: the shield is cheap and protects against a future hard cut.
**Fix:** Keep it as defense in depth, but make the docstring credit the cooperative deadline and lease recovery rather than the shield. Or drop it.

### R2-IN-05: The real-time deadline test depends on timing

**File:** `api/src/tests/test_telegram_outbox.py:699-733`
**Issue:**
- With a 0.55 s budget and a 0.3 s send cap, a claim only happens if the poll, the fan-out, lease recovery and the claim all finish in under 0.25 s. On a loaded CI runner `len(sent) >= 1` then fails.
- `elapsed < 0.85` is a wall-clock assertion over SQLite work.

**Fix:** Pin `_clock` to start at the sender's entry, or call `send_step` directly with `deadline = clock() + 0.55`, which skips the poll. Widen the elapsed bound, or assert on row states only.

### R2-IN-06: A posting whose only unsent parts are `unknown_outcome` is reported as "already in" the chat

**File:** `api/src/services/telegram_outbox_service.py:703-715`, `:804-815`
**Issue:** By design such a posting counts as posted, and it can never be re-sent to this binding. The 409 detail and the preview's `posted` still state it as fact ("This exact report is already in …"), while `unknown_parts` says the part may be missing. A lead whose part 1 truly got lost has no way to send it except a rebind.
**Fix:** When `unknown_parts` is non-empty, word the detail as "may already be in …", and document the rebind (new generation) as the way to force a full re-send.

### R2-IN-07: The digest is built outside the send guard, so a raise there leaves DM rows `sending` until the lease runs out

**File:** `api/src/worker/telegram_outbox.py:246` (`_message(claim)` is evaluated before `_send`'s `try`)
**Issue:** `digest(...)` runs after the claim committed and outside `_send`'s `except Exception`. A raise aborts `send_step`. The rows stay `sending` for 60 s, then lease recovery returns them to pending, and the next tick claims and raises again until `MAX_ATTEMPTS`. Meanwhile the user's row is always the oldest due, so the step stops on it every tick for about 5 minutes. The renderer is pure and the bodies are escaped, so this is unlikely. It does contradict "a claimed unit always gets its send and its record".
**Fix:** Build the message inside the guarded block: `try: message = _message(claim) except Exception: result = TgResult("permanent", "render")`.

### R2-IN-08: A reset leaves a team chat bound through the reset lead's account

**File:** `api/src/services/user_service.py:375-377`
**Issue:** HI-01 is fixed for the user's own chat and for pending tokens. But if the intruder used the lead session to bind a group they control as the team chat (`team_bound_by == target.id`), that binding survives the reset. The lead sees the chat title on the Team chat line, and posting needs a confirm that shows it, so the risk is low.
**Fix:** In `reset_password`, when `state.team_bound_by == target.id`, either unbind (`_end_binding` + `_clear_team_chat`) or mark it broken with a new code `bound_by_reset_account`, so the next post asks for a rebind.

### R2-IN-09: `telegram-test` gives the wrong reason when the one-a-minute interval pushes the send into the quiet hours

**File:** `api/src/cli.py:176-189`
**Issue:** The quiet-hours sentence is chosen with `quiet_end(now, …)`, not `quiet_end(due - interval, …)`. Take a test at 21:59:30 when the last DM went at 21:59. Then `due` is 09:00 the next day, and the CLI prints "At most one message a minute: it goes out at 09:00."
**Fix:** Pick the quiet-hours wording whenever `due` equals a quiet-window end (`quiet_end(last + interval) is not None`), or simply whenever `due - now > interval`.

## R1 finding → status

| R1 finding | Status | Evidence |
|---|---|---|
| core HI-01 (reset leaves Telegram alive) | verified fixed | `user_service.py:375-377`; `test_telegram_link.py:375-418` (lead and member, REST and CLI, the old link expired and the team-chat bind refused). Residual: R2-IN-08 |
| core WR-01 (redaction of non-str args, bare token) | verified fixed | `telegram_client.py:89`, `:121-137`; installed on the root handlers and the httpx/httpcore loggers (`loop.py:145-150`, `telegram_client.py:146-153`); idempotent; linear regex |
| core WR-02 (`call` raises `DecodingError`) | verified fixed | `telegram_client.py:264-272` (`HTTPError` → `ambiguous decode`, `Exception` → `ambiguous client`; `CancelledError` is not swallowed) |
| core WR-03 (one bad update wedges the poll) | verified fixed | `telegram_service.py:906-910`; the offset moves past the update; the poison write is rolled back (suite test) |
| core IN-01 / IN-02 / IN-03 / IN-04 / IN-05 / IN-07 | verified fixed | rank (`:921-922`), D-15 docstring, `_update_time`, `disconnect`, `REPLY_BUDGET_SECONDS`, the anonymous-admin and `sender_chat` cases |
| core IN-06 (api holds the token) | deferral ok | needs a compose/env split; accepted risk recorded in ADR 0022 by Fixer C |
| outbox HI-01 (hard deadline cuts sends) | verified fixed | `worker/telegram.py:89-101` (no cut), `telegram_outbox.py:212` (whole-send-fits rule), the real-time test. Residuals: R2-IN-04, R2-IN-05, R2-IN-07 |
| outbox HI-02 (parts follow the binding) | verified fixed for queued parts | gen +1 on bind/rebind/unbind (`telegram_service.py:432-437`, `:757-759`, `:456-457`), kept on migration, eager `fail_pending_team_parts`, claim-time `_fail_other_generations`, 409 `team_chat_broken`, per-binding key. Not covered: the preview→confirm window (R2-WR-01) and the record's same-binding test (R2-IN-01) |
| outbox WR-01 (whole-send cut `retry`) | verified fixed | `telegram_outbox.py:134-135` → `ambiguous timeout`; team part → `unknown_outcome` |
| outbox WR-02 (postings interleave) | **partly fixed** | fixed for new postings; a re-post of an older posting still jumps in (R2-WR-02) |
| outbox WR-03 (one bad notice stops DMs) | verified fixed | `telegram_outbox_service.py:283-293`; no ORM write inside the savepoint, so later notices are unaffected |
| outbox WR-04 (re-post re-splits) | verified fixed | stored bodies (`:821-836`); bodies kept by `_fail_part`/`_fail_rest`/`fail_pending_team_parts` |
| outbox WR-05 (confirm posts unseen text) | verified fixed for the text | `:787-802`, REST `reports.py`, MCP `post_team_report(text_sha256)`; 422/409 before any write. Destination not bound: R2-WR-01 |
| outbox WR-06 (`sent_at` from the tick start) | verified fixed | `_wall()` used for claims, records, leases, recovery and hold (`telegram_outbox.py:141-145`, `:202`, `:216`, `:239`) |
| outbox WR-07 (budgets vs heartbeat) | verified fixed (per disposition) | `config.py:225`, `:344-357`; `test_settings_guard.py:327-357`. Residual: R2-IN-02 |
| outbox WR-08 (unknown parts resent) | verified fixed | `_known_missing`, `_unknown_parts`, `_earlier_parts_done` (`:689-700`, `:904-921`); MCP docstring and `unknown_parts` returned. Wording: R2-IN-06 |
| outbox IN-01 / IN-04 / IN-05 / IN-07 / IN-08 | verified fixed | relinked branch, `MAX_MIGRATIONS`, one ambiguous retry (error codes match `AMBIGUOUS_ERRORS`), insert rowcounts, `chat_not_found` → forbidden |
| outbox IN-02 / IN-03 / IN-06 | deferral ok | bell/product decisions outside the Telegram path; low risk |
| deploy WR-03 (back on sends old rows) | verified fixed | `_expire_dms` (`:380-388`), `_expire_team_parts` (`:948-969`); the quiet-hours hold never expires a row |
| deploy WR-05 + IN-09 (blank key stops the stack) | verified fixed | probed: every blank key takes its default; `TELEGRAM_QUIET_HOURS` blank = off |
| deploy WR-07 backend (refused-bind log) | verified fixed | `_bind_refused`; reason and chat type only. `not_a_group` unreachable: R2-IN-03 |
| deploy WR-09 (`telegram-test` quiet hours) | verified fixed | `cli.py:176-189`. Edge: R2-IN-09 |
| deploy WR-10 / IN-03 (secrets test, transitive import) | verified fixed | suite passes; I did not re-derive them beyond that |
| migration 0016 amended in place | verified | DDL matches the models; `alembic check` clean; one head; the downgrade/upgrade round trip works |

---

_Reviewed: 2026-11-09_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
