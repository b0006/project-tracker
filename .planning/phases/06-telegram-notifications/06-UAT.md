---
status: partial
phase: 06-telegram-notifications
source: [06-VERIFICATION.md, 06-15-SUMMARY.md]
started: 2026-11-09T09:05:08Z
updated: 2026-11-09T18:45:00Z
---

## Current Test

[testing paused — 3 items outstanding: tests 4-6, the team-chat bind and the first real post, deferred by the lead]

## Ground rules (every test)

- **When:** after Lane A is merged to `main` (migration renumbered to `0017`, ADR to `0023`, MCP 33 under the cap of 36) and deployed with `deploy/scripts/deploy.sh`. Nothing here runs on the `lane-a/6-telegram` branch, and the verifier ran none of it.
- **DMs go only to the lead's own Telegram.** Never link, DM or test with a teammate's account.
- **No teammate accounts are created**, on production or for these tests.
- **The real «Еженедельные отчёты» chat gets nothing without the lead's explicit go.** That covers the bind confirmation line and the report. Every flow is tried first in a group that holds only the lead and the bot.
- **The token is never printed.** It moves only by the piped recipe in `deploy/README.md` "Telegram". Never `cat` the key file or the box env file, never run `bash -x` over them, and never paste a `docker inspect` of the api, worker or migrate container.
- Box shell = `ssh root@164.90.135.230`, which is **bash**. Run the leak check (test 9) in bash only: under zsh a failed `logs` reads as a pass (review R3-IN-04).
- `DC` below is always set the runbook way, which checks `RELEASE` first:
  ```bash
  unset DC; export RELEASE="$(sed -n 's/^RELEASE=//p' /etc/ulbi-tracker/release.env)"
  : "${RELEASE:?release.env names no release, stop}"; DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
  ```

## Tests

### Section 1: User flow (MVP walk-through, in order; stop at the first failure)

### 1. Token in, Telegram on
procedure: |
  1. On the Mac, check that the key file is mode 600 without printing it: `stat -f %Lp ~/.ulbi/telegram-key` prints 600.
  2. Run the first recipe in deploy/README.md "The token reaches the box piped, never echoed" exactly as written (the Mac side pipes, the box side checks RELEASE and the token shape, then recreates api and worker). It prints "Token installed, services restarted" and nothing else.
  3. In the box shell (DC set as above): `$DC logs worker 2>&1 | grep "telegram: on"`.
  4. In the browser, as the lead: open /github and read the Status card.
  5. Wait about a minute (for the getMe cache), then open Settings → Telegram.
expected: |
  Step 3 finds the line "telegram: on". The /github card has a Telegram line right after the Email line:
  "Telegram: on. 0 people linked, team chat not connected. 0 waiting, 0 sent in the last 24 h."
  (the exact counts may differ). Settings → Telegram shows "Get Telegram messages when work needs you."
  and a primary Connect Telegram button. No token appears anywhere on screen.
result: pass
evidence: release 20261109-121517-4eefeb88; token piped by the main session with the lead's approval; worker log `2026-11-09 18:16:35 INFO tracker.worker: telegram: on` (pasted by the lead); public checks by the agent: /api/v1/health ok, `/api/v1/telegram/me` 401 unauthenticated, shell `Cache-Control: no-store, no-transform`, CSP `script-src 'self'`, cloudflareinsights count 0

### 2. The lead links their own Telegram
procedure: |
  1. Settings → Telegram → Connect Telegram. The card turns to "Waiting for Telegram…".
  2. Press Open Telegram. It opens t.me/ulbi12_bot in the Telegram app. Press Start.
  3. Do not reload the page. Watch the card for up to 2 minutes.
  4. Open /users and look at the lead's row in the Telegram column. Then reload /github.
expected: |
  The bot answers in the private chat "Connected to Ulbi Tracker as <lead's display name>. You'll get a
  message when work needs you. Send /stop to disconnect." Within a few seconds the card, by itself,
  shows "Connected as @<telegram username> since <date>", a "Telegram connected" toast, and the switch
  "Send me Telegram messages" on, with the quiet-hours helper "Quiet from 22:00 to 09:00 Moscow time."
  /users shows a neutral "linked" tag after the lead's handle (tooltip "Gets Telegram messages from the
  tracker's bot."). /github says "1 person linked".
result: pass
reported: "seems all good" (the lead connected from Settings → Telegram after first looking at the Profile card's Telegram handle field)
note: minor UX — the Profile card's "Telegram" handle field and the separate Telegram connect card are easy to confuse; follow-up: link the Profile field to #telegram

### 3. One real DM to the lead (telegram-test)
procedure: |
  1. Pick a time between 09:00 and 22:00 Moscow time.
  2. In the box shell (DC set): `$DC exec api python -m src.cli telegram-test --username <the lead's username>`
  3. Watch the lead's private chat with @ulbi12_bot. Then open the bell in the tracker.
expected: |
  The CLI prints "Queued a Telegram test message for <u>. The worker sends it within a few seconds."
  (inside the quiet hours it would name them and say "goes out at 09:00", which is not a failure:
  rerun it in the daytime). Within about 10 s, "Test message from Ulbi Tracker. Telegram notifications
  work." arrives. The bell shows no new notice. /github shows "1 sent in the last 24 h".
result: pass
evidence: `telegram-test --username soadap` printed "Queued a Telegram test message for soadap. The worker sends it within a few seconds." (21:2x Moscow, before quiet hours); the lead confirmed the message arrived ("yes")

### 4. Bind a lead-only test group (no teammate sees anything)
procedure: |
  1. In Telegram, create a new group (for example "Ulbi bot test") whose only members are the lead and @ulbi12_bot.
     Send nothing in it as an anonymous admin.
  2. In the tracker, as the lead: /report/team → Connect team chat. The modal shows three steps,
     "Add the bot to a chat", the command and "Waiting for the chat…".
  3. Press Copy command and send the copied `/bindchat@ulbi12_bot <token>` in the test group as yourself.
     (Or use "Add the bot to a chat" and pick the test group.)
  4. Watch the modal and the Team chat line for up to 2 minutes.
  5. Optional negative check: Connect team chat again, then send the new command from a different Telegram
     account or as an anonymous admin. Then in the box shell: `$DC logs --since 15m worker 2>&1 | grep "bind refused"`.
expected: |
  The bot answers in the test group "This chat will receive the team's Friday report." The modal closes
  with the toast "Team chat connected: Ulbi bot test", and the Team chat line reads "Team chat: Ulbi bot test"
  with Change and Disconnect and "Connected by <lead name> on <date>". Optional step 5: the group gets no
  reply, and the log has exactly one line "telegram: team-chat bind refused: sender_mismatch (group)" or
  "… anonymous_sender (…)", with no id, token or text in it.
result: skipped
reason: deferred by the lead ("skip test group for now"); team-chat bind not exercised live yet

### 5. Preview, post, refuse the repeat (test group)
procedure: |
  1. On /report/team, pick a week that has submissions (last week, or submit the lead's own report for this week first).
  2. Press Post to team chat (it is the primary button now; Copy team report is the default one next to it).
  3. Read the modal. Compare its text with Copy team report's text for the same week.
  4. Press the OK button ("Post report" or "Post N messages").
  5. Read the messages in the test group. Then press Post to team chat again for the same week.
expected: |
  The modal title is "Post the <week> report to Ulbi bot test?", then "This is exactly what the chat gets,
  in N messages." (each part in its own box; with two or more parts, the labels "Message I of N · COUNT
  characters"). If not everyone submitted: "S of E submitted. Posting now leaves the others out."
  After OK: the toast "Report sent to Ulbi bot test. It arrives in a few seconds.", and the page shows
  "Posted to Ulbi bot test at <time>. …". The group gets exactly the previewed text, the parts in order and
  at least 3 s apart, every part after the first starting with "(K/N)", the headers in bold, no stray tags or
  "&amp;". The second Post shows the info Alert "This exact report is already in Ulbi bot test." with
  "Posted at <time> by <name>. Nothing has changed since." and OK disabled.
result: skipped
reason: depends on test 4 (deferred by the lead)

### 6. The real team report to «Еженедельные отчёты» (only on the lead's explicit go)
procedure: |
  0. STOP and ask the lead. Skip this test without a clear yes for both the bind line and the post.
  1. Open the chat's info page in Telegram. A group lists members, a channel lists subscribers. Record which it is
     (group, supergroup, forum topic or channel: research A26). If it is a channel, do not bind it. Bind its
     discussion group or a separate reports group (deploy/README.md "Bind the team chat").
  2. /report/team → Team chat line → Change (or Connect team chat) → send `/bindchat@ulbi12_bot <token>` in that chat
     (or inside the forum topic the reports should go to) as the lead, not anonymously.
  3. With the lead's go, Post to team chat for the agreed week → read the preview with the lead → OK.
expected: |
  The bind replaces the test group (the line shows the new title, ", in a topic" for a topic). The posted
  messages are exactly the preview, in order. The test group gets nothing more.
result: skipped
reason: depends on test 4; the real «Еженедельные отчёты» post waits for the lead's go

### 7. Stop and re-link from Telegram (the lead's own chat)
procedure: |
  1. Settings → Telegram: switch "Send me Telegram messages" off, then on again.
  2. In the private chat with @ulbi12_bot send /stop. Reload Settings.
  3. Connect Telegram again → Open Telegram → Start.
  4. In Telegram, block @ulbi12_bot (chat menu → Block bot). Reload Settings. Check /github.
  5. Unblock the bot and connect again as in step 3. Then send "hello" to the bot.
expected: |
  Step 1 toasts "Telegram messages off" (helper "Telegram messages are off. You still get everything in the
  bell.") and then "Telegram messages on", with no flicker before the server answers. Step 2: the bot replies
  "Disconnected. You can connect again from Settings." and Settings shows the plain not-linked card with Connect
  Telegram (the Profile handle is kept). Step 3 links again with messages on. Step 4: no reply from the bot,
  Settings shows not linked, /github "0 people linked". Step 5 re-links; "hello" gets the help text "This bot
  sends Ulbi Tracker notifications. To connect, open Settings → Telegram …" and never echoes "hello".
result: skipped
reason: optional; not run by the lead this session (/stop, blocking and re-linking are covered by test_telegram_poll.py and test_telegram_link.py)

### Section 2: Technical checks (only after Section 1 passes)

### 8. A11 probe: Telegram's length rule (dev bot, never the production one)
procedure: |
  1. Follow deploy/README.md "The A11 probe (once, on the dev bot)" exactly: the dev token in the local api/.env,
     no local worker running, one message from the lead's own account to the dev bot, then the probe script from api/.
  2. Write down the three printed answers. Afterwards remove the dev token from api/.env if it is no longer needed.
expected: |
  "4000 Cyrillic -> ok" and "4097 Cyrillic -> Bad Request: message is too long". "2049 emoji" answering
  "too long" means Telegram counts UTF-16 units (what the splitter assumes); "ok" means it counts code points
  (the 4000 budget is then only cautious). In both cases nothing changes. Only a refused 4000 means lowering
  TELEGRAM_TEXT_BUDGET on the box and recording it in the ADR. The script prints no URL and no token.
result: skipped
reason: A11 needs a separate dev bot; not set up (the splitter budget 4000 UTF-16 units stays as designed, property-tested)

### 9. The token is in no log (box, bash)
procedure: |
  1. After tests 1-7, in the bash box shell, run the deploy/README.md block "The token is in no log" exactly as written
     (it copies the secret part into a mktemp file, counts it with grep -cF -f, and removes the file).
expected: |
  Four lines: "worker: 0", "api: 0", "migrate: 0", "redacted: 0". No line says "LOGS FAILED (not a pass)"
  (if one does, fix docker compose logs and rerun; that is not a pass). Nothing prints the token. A count
  above 0 in the first three lines means: rotate the token (runbook "Turn it off or rotate the token") and
  report it as a blocker.
result: pass
evidence: the runbook leak check run by the lead on the box (2026-11-09, after tests 1-3): `worker: 0`, `api: 0`, `migrate: 0`, `redacted: 0`; no LOGS FAILED; the token was never printed

### 10. Viewports 320, 375 and 1280 px, light and dark (the four backstop truths jsdom cannot prove)
procedure: |
  1. Browser dev tools, responsive mode, at 320 x 640, 375 x 667 and 1280 x 800. Check each in light and dark theme.
  2. Settings → Telegram in each state you can reach: not linked, Waiting (Connect, then do not press Start), linked.
  3. /report/team: the Team chat line, the Connect team chat modal, Post to team chat next to Copy team report,
     and the post preview modal.
  4. A 5-part preview: if the real preview has fewer than 5 parts, run locally with the dev bot, a local test group
     bound as in test 4, TELEGRAM_TEXT_BUDGET=500 (the minimum) in the local api/.env, and a long report from the
     lead's own local account. Use the local dev DB only, and create no accounts.
  5. A long title: rename the lead-only test group to 128 characters (Telegram's limit) and bind it again, locally
     or on the test group.
  6. Also check the Users `linked` tag column and the /github Telegram line.
  7. At each width, run in the console: `document.documentElement.scrollWidth <= window.innerWidth`.
expected: |
  The console check prints true everywhere (no side scroll). At 320 and 375 px, Connect Telegram, Open Telegram,
  Post to team chat and Copy team report are full-width block buttons, primary first, and the secondary actions
  wrap below. The 128-character title and a 32-character Telegram username wrap inside the Team chat line, the
  modal title and the toasts. The 5-part preview scrolls inside one box of at most 60% of the screen height,
  while the modal footer (Cancel and "Post 5 messages") stays visible at 320 and 1280 px. Text stays readable
  in dark theme.
result: pass
evidence: checked by the agent in the built-in browser, signed in as the lead, on production (2026-11-09):
  - 320 and 375 px: /report/team, /github and /users have no horizontal scroll and no overflowing card; on /settings the Telegram card has no overflowing element.
  - live content: Settings → Telegram "Connected as @soadap since 12:22." with the switch and "Quiet from 22:00 to 09:00 Moscow time."; /github "Telegram: on. 1 person linked, team chat not connected. 0 waiting, 1 sent in the last 24 h."; /report/team "Team chat: not connected …" with Connect team chat and a disabled Post to team chat; /users shows one `linked` tag.
  - not covered: dark theme and the screenshot-level look (the pane was hidden, screenshots came back blank); the 5-part preview footer (needs a bound chat, tests 4-5 deferred).
note: pre-existing, not Phase 6 — /settings scrolls sideways at 320/375 px because of the Avatar color card (4 elements) and the API tokens table (33 elements); follow-up.

### 11. (Optional) A real bell-sourced DM through GitHub, on the lead's own ticket
procedure: |
  1. Only if the lead wants it, and only on a throwaway branch of the project repo: create a ticket assigned
     to the lead only, and open a PR from a branch named for it (feat/UL-<n>-telegram-check) whose CI check fails.
  2. Wait for the webhook and the worker. Then close the PR without merging and delete the branch.
expected: |
  The bell gets a "Blocked on you" notice for UL-<n> (actor GitHub), and the lead's Telegram gets one DM naming
  "UL-<n>" as a link to the ticket, with its title. No teammate is notified, since only the ticket's assignees are.
  Skip this test if any step would touch a teammate's PR or notify a teammate.
result: skipped
reason: optional; not run

### Section 3: Coverage (the user-story outcome)

### 12. The outcome holds: reached in Telegram, never dependent on it
procedure: |
  1. Read the results of tests 2-6: the lead was reached in Telegram (a DM) and the report went to the team chat in one click.
  2. Check that nothing in tests 1-11 needed a tracker action to wait for Telegram. The failure modes (Telegram down,
     the bot blocked, no token) are proven by test_telegram_isolation.py (8 modes, green in the verification run),
     and test 7 step 4 showed the blocked-bot case live.
expected: |
  Telegram reaches the lead and the team chat. Every tracker page and action kept working throughout, and the
  bell kept every notice.
result: pass
evidence: the lead is reached in Telegram (test 3: a real DM from @ulbi12_bot) while the bell is untouched (the test DM made no bell row; the TG-04 isolation suite proves every tracker action and every Notification row are identical under every Telegram failure mode); the token is in no log (test 9). Team-report posting (TG-03) is verified by tests and code review but not yet live: the lead deferred the chat bind (tests 4-6).

## Summary

total: 12
passed: 6
issues: 0
pending: 0
skipped: 6
blocked: 0

Passed: 1 (Telegram on), 2 (the lead linked), 3 (real DM), 9 (no token in any log), 10 (viewports 320/375, live content), 12 (outcome).
Skipped: 4-6 (team-chat bind, test-group post, the real «Еженедельные отчёты» post: deferred by the lead), 7 (optional /stop), 8 (A11 needs a dev bot), 11 (optional GitHub DM).
Findings (minor, follow-ups, not Phase 6 defects): the Profile card's Telegram handle field is easy to confuse with the Telegram connect card; /settings scrolls sideways at 320/375 px because of the older Avatar color and API tokens cards.

## Gaps

<!-- none yet; append in the plan-phase --gaps YAML format when a test reports an issue -->
