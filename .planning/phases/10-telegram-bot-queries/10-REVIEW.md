---
phase: 10-telegram-bot-queries
reviewed: 2026-11-14T08:29:37Z
depth: standard
files_reviewed: 9
files_reviewed_list:
  - api/src/core/bot_commands.py
  - api/src/integrations/telegram_cards.py
  - api/src/integrations/telegram_client.py
  - api/src/services/meeting_service.py
  - api/src/services/telegram_query_service.py
  - api/src/services/telegram_service.py
  - api/src/worker/telegram.py
  - api/src/worker/telegram_queries.py
  - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
findings:
  critical: 0
  warning: 4
  info: 9
  total: 13
  necessity: 1
status: issues_found
---

# Phase 10: Code Review Report

**Reviewed:** 2026-11-14T08:29:37Z
**Depth:** standard
**Files Reviewed:** 9
**Status:** issues_found

## Summary

I reviewed the diff since `9b2a0202`: the parser, the card renderer, the query read service, the intake changes in `telegram_service`, the worker's poll, the pacing queue and answers session, `meeting_service.team_upcoming`, and the Settings hint. I also checked the read models they call (`team_query_service`, `cycle_service`, `daily_service`, `dependency_service`, `search_service`, `recurrence`, `telegram_format`) to confirm each answer matches its source.

**What holds up:**

- **Intake and the re-check gate are tight.**
  - The bound chat must match, the binding must not be broken, and the sender must be a human with no `sender_chat`.
  - In a private chat the account must be linked, active and non-system, and the private chat id must equal the sender id.
  - `still_allowed` repeats all of this inside a `BEGIN IMMEDIATE` session, so nothing can change between the check and the read.
- **No lead-only data reaches the group.** I found no path:
  - the team `/meetings` reads `team_upcoming`, which filters on `audience == "team"`;
  - `/me` in the group leaves out mentions and the report status;
  - `/find` never reads docs.
- **`@` and `/` are neutralised everywhere they need to be.** Every people-written string goes through `safe`. This covers titles, names, blockers, meeting titles, phase titles, PR titles and GitHub logins.
- **No surrogate is ever split.** Cuts work on code points or through `_longest_prefix`.
- **No session is held across a network call.** Logging carries only the command name and the exception class.
- **The parser is ASCII-only:**
  - `/t@otherbot` is ignored;
  - Unicode digits are refused by `[0-9]`;
  - `/start` and `/bindchat` never parse as queries.

No blockers. The warnings are:

- **Reply ordering:** a slow answers session in the poll now holds back bind and `/stop` confirmations, which can be lost.
- **Three answers that do not match the locked decisions or their own wording:**
  - `/daily` cuts off ticket keys in long Blockers;
  - `/week` leaves out BACKLOG and IDEA tickets and can falsely say there are no open tickets;
  - `/meetings` never shows "…and N more".

## Warnings

### WR-01: Bind and `/stop` confirmations now wait for the answers session, and are lost when it overruns

**File:** `api/src/worker/telegram.py:243-269`, `api/src/worker/telegram_queries.py:217-235`
**Issue:** Before Phase 10, the poll sent its replies right after the `apply_updates` commit, within `min(deadline, now + 3 s)`. Now `telegram_queries.compute` runs between that commit and every send. `reply_deadline` is computed only after `compute` returns:

```python
answers = await telegram_queries.compute(session_factory, due, now=now, deadline=deadline)
...
reply_deadline = min(deadline, _clock() + REPLY_BUDGET_SECONDS)
```

`compute` checks only that 1 s of the step is left before it opens its session. Inside, it can take much longer:

- the `BEGIN IMMEDIATE` wait (up to `busy_timeout` = 5 s, `core/db.py:15`);
- `ensure_current` closing a week and carrying tickets;
- up to five handlers, several of which compute the whole `team_status`.

The loop at `telegram_queries.py:224` never checks the deadline again.

**Failure scenario:** A daily `getMe` refresh tick spends about 5 s on `getMe` plus two `setMyCommands` calls, and the long poll takes another 1-2 s. A lead's `/bindchat` and a teammate's `/who` arrive in the same batch. `compute` starts with about 2 s left, waits 3 s for the write lock held by an API request, and finishes after `deadline`. Then `reply_deadline <= _clock()`, so `_call_until` returns None on the first send and the loop breaks. The bind confirmation (`TEAM_BOUND_TEXT`) or `STOPPED_TEXT` is never sent: these replies are best effort and never retried. The question taken by `take_due` is lost too. The overrun also pushes the fan-out and the sender past the deadline, so both are skipped for that tick.

**Fix:** Send the confirmation replies (rank above `RANK_HELP`) before `compute`, with their own budget. Make `compute` cooperative by checking the time before each intent:

```python
for intent in intents[:MAX_ANSWERS_PER_TICK]:
    if deadline - _clock() < MIN_COMPUTE_ROOM_SECONDS:
        break  # the rest is lost; count it in the drop counter
    text = await _answer_one(db, intent, batch)
```

Also reserve `REPLY_BUDGET_SECONDS` of the step when deciding whether `compute` may start (`deadline - _clock() >= MIN_COMPUTE_ROOM_SECONDS + REPLY_BUDGET_SECONDS`).

### WR-02: `/daily` drops ticket keys that come after ~120 characters of a Blocker (D-04 says "ticket keys kept")

**File:** `api/src/integrations/telegram_cards.py:500-502` (`BLOCKER_MAX = 120` at line 395)
**Issue:** Each Blocker becomes `cut_words(safe(text), BLOCKER_MAX)`. `cut_words` keeps the first 119 characters and adds "…", so any `UL-n` after the cut disappears. The plan (10-03) reads "keys kept" as "a key is never split mid-word". D-04 asks for the keys to be kept, and the key is the actionable part of a Blocker: `/stuck` flags a ticket as "named in a daily blocker", and `/daily` is where the team looks for which one.

**Failure scenario:** A Blocker reads "Waiting for the backend team to finish the auth refactor and the deployment pipeline review, then I can continue with UL-77". `/daily` shows the sentence up to "…continue…" and never names UL-77.

**Fix:** After cutting, append the keys the cut removed. Find them with the one key regex, `core.report_format.find_ticket_keys`:

```python
cut = cut_words(safe(text), BLOCKER_MAX)
lost = [k for k in find_ticket_keys(text) if k not in cut]
row = f"{safe(name)}: {cut}" + (f" ({', '.join(lost)})" if lost else "")
```

### WR-03: `/week` leaves out planned BACKLOG and IDEA tickets and can say "No open tickets this week." when there are some

**File:** `api/src/services/telegram_query_service.py:291-304`, `api/src/integrations/telegram_cards.py:509, 528-537`
**Issue:**

- **Planning accepts any open status.** `cycle_service.plan` refuses only closed tickets (`cycle_service.py:804`), and a ticket already in the week can be moved back to BACKLOG.
- **`/week` lists only four groups.** It shows `WEEK_GROUPS = ("IN_PROGRESS", "IN_REVIEW", "BLOCKED", "TODO")`, while `cycle_progress.total` counts every ticket in the cycle except WONTFIX.
- **The empty branch then misleads.** When the only open tickets are BACKLOG or IDEA, `sections` is empty and the answer reads `Week 2026-W46 · 0 of 4 done` followed by "No open tickets this week.". The header and the sentence contradict each other.
- **The Cycles page disagrees.** It lists these tickets, so the bot and the page show different sets.

**Failure scenario:** The lead plans three BACKLOG tickets from the roadmap import (74 of the imported tickets are BACKLOG) into the next week. On Monday `/week` says "0 of 3 done" and "No open tickets this week."

**Fix:** Either add a final "Other" section for the open statuses not in `WEEK_GROUPS`, or make the empty sentence depend on whether any open ticket exists, e.g. "No tickets in progress, review, blocked or to do." If the four groups stay locked by D-11, at least do not claim there are no open tickets.

### WR-04: `/meetings` never shows "…and N more → link" (D-08), because the list is cut before rendering

**File:** `api/src/services/telegram_query_service.py:415-418, 432`; `api/src/services/meeting_service.py:999`
**Issue:** D-08 says every capped list ends with "…and N more → <link>". `render_meetings` would add that line through `fit_lines(cap=MEETINGS_CAP)`, but both callers cut the list to `MEETINGS_CAP` first:

- the team path through `team_upcoming(limit=MEETINGS_CAP)`, which returns `found[:limit]`;
- the private path through `listed = [...][: telegram_cards.MEETINGS_CAP]`.

`fit_sections` then sees `total == shown`, and the answer ends with the bare link.

**Failure scenario:** A week has 14 team occurrences (daily syncs plus a retro). The team chat sees 10 and no hint that 4 more exist. A reader may assume the retro is not this week.

**Fix:** Fetch one more than the cap, or the whole list, and let the renderer cap it. For example, `team_upcoming(..., limit=MEETINGS_CAP + 1)` and pass `listed` uncut. `fit_lines` already prints the count correctly when `total > cap`. If the exact N matters, pass the full list.

## Info

### IN-01: `safe()` keeps U+061C (a bidi control) and the invisible format characters the meeting title rule denies

**File:** `api/src/integrations/telegram_cards.py:76-89`
**Issue:** The module docstring says that control and bidi characters are dropped, but `_CONTROLS` leaves several out:

- U+061C ARABIC LETTER MARK (a bidi formatting character, category Cf);
- U+200B ZERO WIDTH SPACE;
- U+2060..U+2064 (word joiners and invisible operators);
- U+FEFF (BOM / ZWNBSP);
- U+FFF9..U+FFFB (interlinear annotation).

The meeting-title deny-list in CLAUDE.md names most of these. A ticket title with U+061C can reorder how a line of the card displays; zero-width characters can make two titles look the same. `@` and `/` are still neutralised, so nobody can be pinged.
**Fix:** Add `\u061c\u200b\u2060-\u2064\ufeff\ufff9-\ufffb` to `_CONTROLS`. Keep ZWJ and ZWNJ, as the meeting rule does.

### IN-02: `/find` also matches ticket bodies and comments, so the team chat can test which tickets' comments contain a word

**File:** `api/src/services/telegram_query_service.py:516`; `api/src/services/search_service.py:63-75`
**Issue:** `search_ticket_ids` combines `tickets_fts` (title and body) with `comments_fts`. D-10 keeps bodies and comments off the card. But with D-02's "anyone in the chat", `/find <word>` lists the tickets whose body or comments contain that word: a yes/no oracle on text the bot otherwise never shows. Using `search_ticket_ids` is locked by D-11, and the data is already visible to members, so this matters only if the chat includes outsiders (the ADR names that risk).
**Fix:** Either record in ADR 0028's consequences that `/find` matches bodies and comments, or add a titles-only variant for the bot.

### IN-03: Deactivated users who stay in the team chat keep full read access

**File:** `api/src/services/telegram_service.py:864-902`
**Issue:** As D-02 decided, the team chat answers any human in it, so deactivating an account does not stop that person from reading `/who`, `/daily` (Blocker texts), `/t` and the rest. The ADR mentions outsiders but not off-boarded members.
**Fix:** Add a line to the off-boarding runbook (`deploy/README.md` "Telegram"): remove the person from the team chat when deactivating them.

### IN-04: Answers to the team chat are not spaced against the team report's posting, and 429s are ignored

**File:** `api/src/worker/telegram.py:265-269`, `api/src/worker/telegram_queries.py:180-185`
**Issue:** `_last_answer` spaces only answers. In the same tick, the `send` sub-step can post a team-report part to the same chat right after an answer. The poll's sends also ignore the outcome, so a `rate_limited` answer does not stop the next message to that chat. D-07's per-chat spacing is therefore not enforced across all bot messages to the group.
**Fix:** Stamp `_last_answer[team_chat_id]` when a report part is sent, or skip team answers in a tick where parts are waiting. Stop the reply loop for a chat that answered `rate_limited`.

### IN-05: Questions lost after `take_due` are not counted anywhere

**File:** `api/src/worker/telegram_queries.py:159-187, 236-238`; `api/src/worker/telegram.py:265-269`
**Issue:** `take_due` removes questions from the queue before `compute` runs. Some of these questions are then lost with no `_drop()` and no log line:

- when `compute` fails (the class is logged, the count is not);
- when the reply loop breaks on its 3 s budget, with up to 5 replies and 5 answers.

The operator's only signal, `telegram: queries dropped by rate limit (N)`, undercounts.
**Fix:** Count unsent answers in the drop counter, and maybe rename the line to "queries dropped (N)", since age drops are already counted there too.

### IN-06: Impossible-state guard: the status filter in `team_upcoming`

**File:** `api/src/services/meeting_service.py:956, 986`
**Category:** necessity
**Issue:** The filter `occurrence_status(meeting, occ) in _TEAM_LISTED` can never exclude anything:

- **No cancelled status.** The query keeps only `Meeting.cancelled_at.is_(None)`, so `cancelled_by_series` (`meeting_service.py:839`) is always False and `occurrence_status` never returns `cancelled`.
- **No skipped status.** `expand(..., include_skipped=False)` never returns a skipped occurrence (`core/recurrence.py:233-234`).

`_build` produces only `scheduled`, `moved` or `skipped`, so every occurrence that reaches the filter passes. `occurrence_status` is also called a second time when the view is built.
**Fix:** Drop the filter and use `occ.status` in the view, or keep one call and add a comment that it is defence in depth.

### IN-07: The parser splits arguments from the uncut remainder, with a different whitespace rule

**File:** `api/src/core/bot_commands.py:65-66, 89-90`
**Issue:**

- **`raw` and `args` disagree on length.** `raw` is cut to `RAW_MAX` (200), but `args` comes from the whole remainder of a message of up to 4096 characters. A single argument can be about 4000 characters, reaches `parse_ticket_ref` and `normalise_num`, and waits in the in-memory queue.
- **The whitespace rules differ.** `_CMD_RE` uses `re.A` (ASCII `\s`) and `_ARG_SPLIT` uses Unicode `\s`. `/t UL-1` (an em space after the name) does not parse: silence in the group, the help text in a private chat. `/t UL-1 UL-2` splits into two refs.

Both are harmless today; they are inconsistent rather than wrong.
**Fix:** Split `rest[:RAW_MAX]` instead of `rest`, and compile `_ARG_SPLIT` with `re.A` (or accept Unicode spaces in both).

### IN-08: The Settings hint teaches bare commands for the team chat, which privacy mode usually does not deliver

**File:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx:44, 480-489`
**Issue:** The hint says "In the team chat: /t UL-123, /who, /week… — /help for all". With privacy mode on, a group delivers a bare `/who` only when this bot posted last. ADR 0028 records that, and the bot's own help teaches `/who@bot`. A teammate who follows the hint usually gets silence, and a bare `/help` is not delivered either. The copy is fixed by D-16, so this is a note for the lead rather than a code defect.
**Fix:** Mention the `@bot` form, e.g. "In the team chat: /t@<bot> UL-123, /who@<bot>…". `me.bot_username` is available when Telegram is on.

### IN-09: `render_cards` drops whole tickets silently when they exceed the budget

**File:** `api/src/integrations/telegram_cards.py:243-248`
**Issue:** The `while len(cards) > 1 and … > budget: cards.pop()` loop removes trailing cards with no note. `TELEGRAM_TEXT_BUDGET` may be set as low as 500 (`core/config.py:267`). Three cards with 200-character titles and several assignees then exceed it, and `/t UL-1 UL-2 UL-3` answers one card with no hint that two were left out. This is unreachable at the default of 4000.
**Fix:** When a card is popped, add a note such as "UL-3: not shown (too long), ask for it alone".

---

_Reviewed: 2026-11-14T08:29:37Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
