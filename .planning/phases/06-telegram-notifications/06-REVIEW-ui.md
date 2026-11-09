---
phase: 06-telegram-notifications
lane: ui
reviewed: 2026-11-09T06:34:23Z
depth: standard
diff_base: 840f6a0
files_reviewed: 40
files_reviewed_list:
  - ui/nginx.conf
  - ui/openapi-config.mjs
  - ui/src/app/providers/router/AppRouter.test.tsx
  - ui/src/entities/Notification/lib/describeEvent.test.ts
  - ui/src/entities/Notification/lib/describeEvent.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Report/api/cacheTags.ts
  - ui/src/entities/Report/index.ts
  - ui/src/entities/Report/model/types.ts
  - ui/src/entities/Telegram/api/cacheTags.ts
  - ui/src/entities/Telegram/index.ts
  - ui/src/entities/Telegram/model/types.ts
  - ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx
  - ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx
  - ui/src/features/ConnectTeamChat/TeamChatLine.tsx
  - ui/src/features/ConnectTeamChat/index.ts
  - ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx
  - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
  - ui/src/features/ConnectTelegram/index.ts
  - ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx
  - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
  - ui/src/features/PostTeamReport/PostTeamReport.test.tsx
  - ui/src/features/PostTeamReport/PostTeamReportButton.tsx
  - ui/src/features/PostTeamReport/PostTeamReportModal.tsx
  - ui/src/features/PostTeamReport/index.ts
  - ui/src/pages/GitHubPage/GitHubPage.test.tsx
  - ui/src/pages/SettingsPage/SettingsPage.test.tsx
  - ui/src/pages/SettingsPage/SettingsPage.tsx
  - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx
  - ui/src/pages/TeamReportPage/TeamReportPage.tsx
  - ui/src/pages/UsersPage/UsersPage.test.tsx
  - ui/src/pages/UsersPage/UsersPage.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/docAnchor.cases.json
  - ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx
  - ui/src/widgets/GitHubStatus/StatusCard.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
findings:
  critical: 0
  high: 2
  warning: 5
  info: 7
  total: 14
  necessity: 0
status: issues_found
---

# Phase 6: Code Review Report (lane ui)

**Reviewed:** 2026-11-09T06:34:23Z
**Depth:** standard
**Files Reviewed:** 40
**Status:** issues_found

## Summary

I reviewed every changed file under `ui/` in `840f6a0..HEAD`, except `ui/src/shared/api/generated/`, which I read only to check types. I checked them against 06-UI-SPEC.md (approved), the 06-CONTEXT.md gate log (A19: `quiet_hours` is an object, and per the server schema it is null when quiet hours are off) and the CLAUDE.md UI rules. Where a UI claim depends on server behaviour I traced it into the server code (`api/src/services/telegram_service.py`, `telegram_outbox_service.py`, `api/src/main.py`).

**Checks that ran clean:**
- `tsc -b`: clean.
- `eslint` on the scoped slices: clean.
- `vitest` for ConnectTelegram, ConnectTeamChat, PostTeamReport, TeamReportPage and SettingsPage: 127/127 pass.

**Known items, confirmed:**
- **quiet_hours null shows the 22:00–09:00 fallback (HI-01): confirmed as a bug.** The server's `quiet_hours_view()` returns `None` only when `TELEGRAM_QUIET_HOURS` is empty, which means quiet hours are off. The field is required in the schema, so the "field absent" case the fallback was written for never happens. Only the wrong case reaches the fallback, and the tests lock it in.
- **Wording around the label (WR-01): confirmed.** The body reads "between 22:00–09:00 Moscow time". It also says "wait until morning" whatever the window is.

**Known items, assessed as sound:**
- **One-time secrets.** The deep link, the startgroup URL and the command live only in component state. Each token mutation result is dropped with `req.reset()` (this really dispatches `removeMutationResult`, checked in RTK 2.11 `buildInitiate.ts:566`). The modal uses `destroyOnHidden` and `afterClose`. Unmount drops the state. Nothing is written to storage and nothing calls `console`.
  - Remaining gap: the development DevTools redaction (WR-05).
  - Minor: a stale link survives after it expires (WR-04).
- **Polling.** It runs only while waiting. Polling stops on timeout, on success, on Cancel, on close (via `skip`) and on unmount, and every timer is cleared in effect cleanups. No leaks found.
- **Disabled Post button.** The wrapper `span` has `tabIndex=0`, the Tooltip triggers on hover and focus, and rc-tooltip sets `aria-describedby` while open (`@rc-component/tooltip/es/Tooltip.js:70`). OK.
- **409 already_posted.** Handled. The server merges `extra` at the top level (`api/src/main.py:128`), which matches `postedFromError`. The deeper problem is HI-02.
- **Cache tags.** `TelegramMe` and `TeamChat` override the generated `telegram` tag. A confirmed post invalidates `TeamChat`. Notify writes its response straight into the cache. OK.
- **Untrusted text.** Chat titles, usernames and report parts are React text only; no `dangerouslySetInnerHTML` anywhere in scope.
- **FSD.** Import direction is clean and only barrels are used. The generated client is untouched.
- **CSP.** `script-src 'self'` is safe: `index.html` has no inline script. There is a side effect at the edge (IN-05).

**New findings:**
- **HI-02:** after **Change** to a different team chat, the identical report is refused as `already_posted`, and the UI says it is "already in" the *new* chat.
- **WR-02 / WR-03:** the confirm can post a different week or different text from what the preview showed, even though the copy says "This is exactly what the chat gets".

## High

### HI-01: Quiet hours that are off (`quiet_hours: null`) are shown as "22:00–09:00 Moscow time"

**File:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx:41-43, 72-75, 285-288`
**Evidence:**
```ts
const QUIET_FALLBACK_BETWEEN = '22:00 and 09:00 Moscow time'
...
me.quiet_hours?.label ?? QUIET_FALLBACK_BETWEEN
...
me.quiet_hours?.label ?? QUIET_FALLBACK_FROM_TO
```
On the server, `api/src/schemas/telegram.py:30-41` says "`quiet_hours` is null when quiet hours are off", and the field is required (`QuietHours | None`, no default). `api/src/services/telegram_service.py:211-224` returns `None` only for an empty `TELEGRAM_QUIET_HOURS`; any other shape is refused at startup (`config.py:265`). `test_telegram_link.py:256` pins `off == None`, and `test_telegram_outbox.py:273` ("quiet hours off sends a night notice at once") shows that DMs then go out at night. So the "absent" case the fallback was written for can't happen, and the one case that does reach it is exactly the case where the fallback is false. `ConnectTelegram.test.tsx:248-253, 464-469` assert the wrong copy.
**Failure scenario:** the operator sets `TELEGRAM_QUIET_HOURS=` (supported, and tested on the server) to get messages at all hours. Every user's Settings card says "Messages that arrive between 22:00 and 09:00 Moscow time wait until morning", and the linked helper says "Quiet from 22:00 to 09:00 Moscow time." A user trusts that, links their account and gets a DM at 03:00. The UI promises a behaviour the server does not have.
**Fix:** treat null as "off" and drop the quiet sentence. Change the two null tests to assert the sentence is gone.
```ts
const quietSentence = (q: TelegramMe['quiet_hours']) =>
  q ? ` Messages that arrive during quiet hours (${q.label}) wait until they end.` : ''
// not linked:
`You'll get a message when ... and for the Friday report reminder.${quietSentence(me.quiet_hours)} The bell keeps everything either way.`
// linked helper:
`For assignments, mentions, review requests, blocked PRs and the Friday reminder.${me.quiet_hours ? ` Quiet hours: ${me.quiet_hours.label}.` : ''}`
```
Also amend the UI-SPEC Copywriting line ("the literal is only the fallback when the field is absent") so it says null means no quiet-hours sentence.

### HI-02: After Change to a different team chat, the same report is refused as `already_posted` and the UI says it is "already in" the new chat (cross-lane: the root cause is in the API)

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:77-78, 141-151`, `ui/src/features/PostTeamReport/PostTeamReportButton.tsx:72-73`. Root cause: `api/src/services/telegram_outbox_service.py:568-570, 590-599, 644-662`
**Evidence:** `team_post_key(cycle_key, team_text)` = `r:<cycle>:<sha256(text)>`. The key does not include the chat. `_posted_info` returns `posted` for any earlier posting of that key, and a confirm with `posted` set is 409 `already_posted`. The UI then renders `This exact report is already in {title}`, where `title = chatName(preview.chat_title)`, the *currently bound* chat. It also calls `onPosted(data.chat_title, ...)`, so the page's Posted line says "Posted to <new chat> at …".
**Failure scenario:** the lead posts the Friday report and sees it went to the wrong group, which is the very case **Change** exists for. They press **Change** and bind the right group. Then they press **Post to team chat**. The preview says "This exact report is already in <right group>. Posted at 15:02 by Lead. Nothing has changed since." OK stays disabled, and the Posted line claims the report reached the right group. The report can't reach the right chat unless someone edits a report to change the text. The UI states two false things, and the flow the lead needs is blocked.
**Fix:** the API lane should put the chat's identity in the posting key (for example `r:<cycle>:<team_chat_id or bound_at>:<sha>`), or return `posted.chat_title` and let the lead post to a different chat. On the UI side, never show the *current* chat title as the place a past post went. Show `posted.chat_title` when the server provides it, and otherwise "in a team chat":
```tsx
title={<span>This exact report is already in {chatName(posted.chat_title)}.</span>}
// and onPosted(posted.chat_title ?? null, posted.posted_at)
```

## Warnings

### WR-01: The quiet-hours sentence reads "between 22:00–09:00 Moscow time" and assumes the window ends in the morning

**File:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx:72-75`
**Evidence:** the label is `22:00–09:00 Moscow time` (en dash, `telegram_service.py:223`), so the body renders as "Messages that arrive between 22:00–09:00 Moscow time wait until morning." That is "between X–Y" instead of "between X and Y". The test pins it (`ConnectTelegram.test.tsx:240`). "Wait until morning" is also only true for a night window, yet the server accepts any `H-H` range (for example `TELEGRAM_QUIET_HOURS=13-15` gives "between 13:00–15:00 … wait until morning").
**Failure scenario:** every not-linked user sees the awkward sentence. With a daytime window the copy is false.
**Fix:** use the wording from HI-01, "Messages that arrive during quiet hours ({label}) wait until they end." Or interpolate `start` and `end` yourself: `between ${q.start} and ${q.end} ${place}`. Update the test and the UI-SPEC row.

### WR-02: The confirm names the page's current cycle, not the week the preview showed

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:86-88` (and `PostTeamReportButton.tsx:118`, `TeamReportPage.tsx:245`)
**Evidence:** the modal title uses `preview.cycle_key`, but `confirm` sends `{ cycle: cycleKey, confirm: true }`. Here `cycleKey` is a live prop, `team.cycle.key`, from a team query that runs `refetchOnFocus` / `refetchOnReconnect` with `cycle: 'current'`. The view's `key` is the ref `'current'`, so the view is not remounted when the week behind it changes.
**Failure scenario:** the lead opens the preview for 2026-W45 on `/report/team` and switches to another tab to close the cycle (CloseCycle) or check something. They come back, focus refetches the team report and `team.cycle.key` becomes W46, while the modal still shows "Post the 2026-W45 report…". Pressing Post sends `cycle: 2026-W46`. The result is either a confusing 422 `nothing_to_post`, or a partial W46 report posted under a W45 preview. The stale Posted line has the same root.
**Fix:** confirm exactly what was previewed:
```ts
teamTelegramPostRequest: { cycle: preview.cycle_key, confirm: true }
```

### WR-03: "This is exactly what the chat gets" is not guaranteed: the confirm builds the text again on the server

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:81-96, 133-135`. Contract: `api/src/services/telegram_outbox_service.py:631-640` (the confirm runs `team_report(...)` and `split_report(...)` again)
**Evidence:** the confirm body carries only `{cycle, confirm}`. Nothing ties it to the parts the lead reviewed. Teammates can submit or regenerate while the modal is open: there is no lock, and the team report itself refetches on focus.
**Failure scenario:** the lead opens the preview at 15:00 with 5 of 8 submitted and reads it. A member submits, then the lead presses **Post 2 messages**. The server posts a 3-part report with a block the lead never saw, while the modal promised "exactly what the chat gets". A post can't be unsent, which is why the spec puts it behind a preview at all.
**Fix:** this is a cross-lane change. Return the `post_key` (or the text hash) in the preview, send it back in the confirm, and have the server answer 409 `report_changed` when it differs. The UI then shows "The report changed since the preview" and fetches the preview again. Until then, soften the intro copy, or compare `result.parts` with `preview.parts` after the confirm and warn when they differ.

### WR-04: The Settings "Still not connected" state keeps a link that may have expired; `expiresAt` is stored but never used

**File:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx:46-50, 167, 309-365`
**Evidence:** `DeepLink.expiresAt` is set (line 167) and never read. The `timedOut` state lasts as long as the page is open. It keeps **Open Telegram** pointing at `link.url` and says "The link works for 30 minutes. Open it again…".
**Failure scenario:** the user starts Connect, gets distracted, and comes back 45 minutes later. The card still offers **Open Telegram**. They press it and then **Start**, and the bot replies "This link has expired…". The card restarts a 2-minute wait that can never succeed. To recover, the user has to guess that they should press Cancel and then Connect. The expired credential also stays in the DOM `href` for the rest of the visit.
**Fix:** once `Date.now() >= Date.parse(link.expiresAt)`, drop the link. One way is a timer set to `expiresAt` in the same effect pattern that moves the flow to `idle`. The other is to check on click: if expired, call `connect()` instead of opening the link. The team-chat modal has the same gap: it shows the expiry time, but **Add the bot to a chat** stays live after it. Apply the same timer there.

### WR-05: Development Redux DevTools record the Telegram one-time credentials unredacted

**File:** `ui/src/app/providers/StoreProvider/devTools.ts:7-14` (not changed in this phase, but its contract now covers the new secrets). Producers: `entities/Telegram/api/cacheTags.ts:24-26, 33-35`
**Evidence:** `SECRET_KEYS` holds `password`, `current_password`, `new_password`, `temporary_password`, `access_token` and `token`. The new responses carry their credentials in `url` (`https://t.me/<bot>?start=<token>`), `startgroup_url` and `command` (`/bindchat <token>`). The fulfilled thunk action and the state snapshot taken before `req.reset()` both pass through `actionSanitizer` and `stateSanitizer` untouched. The UI-SPEC says these "live in component state only, never in Redux, the RTK cache, storage or logs". In production DevTools are off, so the token is in Redux only for one tick. In development the DevTools history keeps it for the whole session.
**Failure scenario:** a developer runs the UI against a staging or dev bot and shares or screenshots a DevTools session or an exported action log. The 30-minute link token is in it, and whoever has it can bind *their* Telegram to the developer's account (D-15 binds whoever presses /start). The same goes for a team-chat token, within D-17's extra checks.
**Fix:** add `'url'`, `'startgroup_url'` and `'command'` to `SECRET_KEYS`, or better, redact by endpoint name: `meta.arg.endpointName in {createTelegramLink, createTeamChatToken}` redacts the whole `payload`. Add a test in the existing devTools test style.

## Info

### IN-01: Reopening the team chat modal during its close animation can leave it stuck on the skeleton

**File:** `ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx:110-158, 354`
**Issue:** `close()` bumps `session`, so an in-flight token is dropped, but the flow goes back to `idle` only in `afterClose`. rc-dialog does not fire `afterClose` when the dialog is reopened before the close motion ends. If the lead closes while the flow is `issuing` and reopens within about 300 ms, the flow is still the same `issuing` object: `started.current === issuing` blocks a new request, and the old response is discarded. The modal then shows the Skeleton until it is closed and reopened again. The window is narrow and the state is recoverable.
**Fix:** in `close()`, also reset the stale request guard (`started.current = null`) and `setFlow(f => f.phase === 'issuing' ? { phase: 'idle' } : f)`. Or have `TeamChatLine` key the modal by an open counter, so each opening starts from a fresh instance.

### IN-02: The live regions keep "Telegram connected" / "Team chat connected" after the state is gone

**File:** `ui/src/features/ConnectTelegram/ConnectTelegram.tsx:61, 64-68, 214`, `ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx:340-345`
**Issue:** the `connected` flow is never left. After a later **Disconnect** the card shows the not-linked state, but its hidden polite region still holds "Telegram connected". A screen-reader user who browses the card hears a stale status. The team chat region behaves the same way after a disconnect.
**Fix:** go back to `idle` when `me.linked` turns false while the flow is `connected` (the same render-time rule used for `pending`), or clear the announcement after the toast.

### IN-03: The Users page `linked` tag can be stale after the lead disconnects their own Telegram

**File:** `ui/src/entities/Telegram/api/cacheTags.ts:27-29`, `ui/src/pages/UsersPage/UsersPage.tsx:57`
**Issue:** `deleteTelegramLink` invalidates only `TelegramMe`. `useListUsersQuery()` has no `refetchOnMountOrArgChange`, so for up to `keepUnusedDataFor` (60 s) `/users` still shows the lead as `linked`. Links made through the bot can't be invalidated from the UI at all. That is acceptable, but the one mutation the UI owns could invalidate `users` too.
**Fix:** `deleteTelegramLink: { invalidatesTags: ['TelegramMe', 'users'] }`, or `refetchOnMountOrArgChange: 30` on the users list.

### IN-04: The team chat modal trusts a cached `me` before it issues a token

**File:** `ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx:86-91, 122`
**Issue:** `useGetTelegramMeQuery(undefined, { skip: !open, refetchOnFocus: true })` reuses a cached `me` for up to 60 s. If the lead sent `/stop` in Telegram in the meantime, the modal still issues a token and waits. The bot then silently ignores `/bindchat` (D-17: no oracle) for the full 2 minutes.
**Fix:** add `refetchOnMountOrArgChange: true` to the modal's `me` subscription, so every opening checks the current link state.

### IN-05: Expect a CSP violation report on every page load until Cloudflare Web Analytics is turned off at the edge

**File:** `ui/nginx.conf:34-41, 57, 67`
**Issue:** the change is correct and safe: `index.html` has no inline script, and blocking the beacon stops the fragment leak. But the edge still injects the beacon, so every shell load POSTs a violation to `/api/v1/csp-report`. These are rate-limited per client and logged. That noise can bury a real violation.
**Fix:** turn off Web Analytics automatic setup (RUM) for `ulbi.soadap.com` in Cloudflare and record that in `deploy/README.md`. Or filter `blocked-uri` = `static.cloudflareinsights.com` in the csp-report logger.

### IN-06: Unused public exports in two new feature barrels

**File:** `ui/src/features/ConnectTeamChat/index.ts:2`, `ui/src/features/PostTeamReport/index.ts:1-2`
**Issue:** `ConnectTeamChatModal`, `ConnectTeamChatMode`, `PostTeamReportModal` and `PostTeamChatState` are exported but imported nowhere outside their own slice. The tests import them by relative path. That widens the public API, and a page could start rendering a modal without its owner.
**Fix:** export only `TeamChatLine`, `TeamChatQuery` and `PostTeamReportButton`.

### IN-07: `onOk={confirm}` comment is misleading; `n === 0` labels read "Post 0 messages"

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:80, 123, 134`
**Issue:** the comment says "Returned to onOk, so the OK button stays loading". A plain `Modal` ignores the return value of `onOk`; `confirmLoading` is what keeps OK loading. Also, if the server ever returns `parts: []`, the copy reads "in 0 messages" and the button "Post 0 messages" (it is disabled).
**Fix:** fix the comment. For `n === 0`, render the `nothing_to_post` copy instead of the empty preview.

---

_Reviewed: 2026-11-09T06:34:23Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
