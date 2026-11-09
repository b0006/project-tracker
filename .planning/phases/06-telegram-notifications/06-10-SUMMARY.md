---
phase: 06-telegram-notifications
plan: 10
subsystem: ui
status: complete
tags: [telegram, team-chat, team-report, rtk-query, polling, antd, accessibility, fsd]

requires:
  - phase: 06-08
    provides: "generated useGetTeamChatQuery, useCreateTeamChatTokenMutation, useDeleteTeamChatMutation; TeamChatResponse {enabled, bound, chat_title, thread, bound_by (name|null), bound_at, broken, last_error}; TeamChatTokenResponse {startgroup_url, command, expires_at}; token route answers 200"
  - phase: 06-06
    provides: "entities/Telegram (TelegramMe tag, useGetTelegramMeQuery), getRouteSettings('telegram'), VisuallyHidden id prop, the ConnectTelegram polling and one-time-value pattern"
provides:
  - "entities/Telegram: cache tag TeamChat (getTeamChat provides it, deleteTeamChat invalidates it, createTeamChatToken invalidates nothing); types TeamChat, TeamChatToken; barrel re-exports the three team-chat hooks"
  - "features/ConnectTeamChat: TeamChatLine({teamChat}) with the TeamChatQuery prop type; ConnectTeamChatModal({open, mode, boundBefore, onClose}); TEAM_WAIT_POLL_MS 3000, TEAM_WAIT_WINDOW_MS 120000; ConnectTeamChatMode 'connect' | 'change'"
  - "pages/TeamReportPage: TeamWeekView reads useGetTeamChatQuery once (refetchOnFocus) as `teamChat` and renders TeamChatLine first in the Channel text card body"
affects: [06-13, 06-15]

tech-stack:
  added: []
  patterns:
    - "The token request is a state ('issuing') set while rendering, and an effect keyed on that state object fires the mutation once (a ref guards StrictMode); a session ref bumped on every close drops an answer that lands after the modal closed"
    - "A modal holding a one-time value uses destroyOnHidden as well as afterClose: rc-dialog memoises the hidden modal's children, so a state reset alone leaves the old DOM (and the token) in the page"
    - "Two polite live regions: one inside the modal (waiting / timed out), one beside it for the outcome, so 'Team chat connected' is not cut off by the close or by aria-modal"
    - "A new binding is detected against the server's own previous bound_at (boundBefore), never against the browser clock"

key-files:
  created:
    - ui/src/features/ConnectTeamChat/TeamChatLine.tsx
    - ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx
    - ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx
    - ui/src/features/ConnectTeamChat/index.ts
  modified:
    - ui/src/entities/Telegram/api/cacheTags.ts
    - ui/src/entities/Telegram/model/types.ts
    - ui/src/entities/Telegram/index.ts
    - ui/src/pages/TeamReportPage/TeamReportPage.tsx
    - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx

key-decisions:
  - "A binding counts as new when it is bound, not broken, and either nothing was bound when the modal opened or the server's bound_at is later than the bound_at at opening (boundBefore). This covers Change and repairing a broken chat, and browser clock skew cannot affect it"
  - "The Connect the team chat modal uses destroyOnHidden. Without it, the closed modal kept the startgroup URL and command in the DOM (found by the backstop test)"
  - "'Team chat connected' is announced from a polite region beside the modal, which survives the close. 'Waiting for the chat' and 'Still waiting for the chat' are announced from a region inside it"
  - "The broken state shows only the warning Alert and its Connect team chat button. It has no Change or Disconnect (UI-SPEC: it replaces the connected line)"
  - "Copy the UI-SPEC does not define: in the modal, a failed GET /telegram/me reads 'Couldn't load your Telegram status.' with Try again. A binding with no binder name reads 'Connected on DATE.' A binding with no title reads 'Team chat: connected', and the Alert and Popconfirm then say 'the team chat'"

requirements-completed: [TG-03]

coverage:
  - id: D1
    description: "Tracer: not connected → Connect team chat → modal with the startgroup anchor and the command → the polled team chat turns bound → the modal closes, the toast 'Team chat connected: Еженедельные отчёты', the line shows the title, Change and Disconnect"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx#Connect team chat, add the bot, and the line turns to \"Team chat: Еженедельные отчёты\" by itself"
        status: pass
    human_judgment: false
  - id: D2
    description: "Line states: nothing while loading, the Reload line (its click refetches), the off line with no Connect link, connected in a topic with 'Connected by Anna Lead on …', no binder, broken Alert, rebind of a broken chat, Disconnect / Keep it, the phone layout"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx#ConnectTeamChat: the Team chat line"
        status: pass
    human_judgment: false
  - id: D3
    description: "Modal: focus on Add the bot to a chat, the '(opens in a new tab)' description, the live regions, Close as the only footer button, the own-link check with no token request and the navigation to /settings#telegram, the token failure with the mapped copy and Try again, Copy command and its refusal, the 120 s window and Check again, the polling stops on Close and on unmount, Change, a fresh token on reopen"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx#ConnectTeamChat: the modal"
        status: pass
    human_judgment: false
  - id: D4
    description: "Backstops: no startgroup URL or command in the store, storage or the DOM after Close, Esc and a bind; a 128-character title carries overflowWrap anywhere in the line and the toast; a markup title stays literal text in the line, Popconfirm, Alert and toast, and no img element is created"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTeamChat/ConnectTeamChat.test.tsx#ConnectTeamChat: backstops"
        status: pass
    human_judgment: false
  - id: D5
    description: "Page: the line is first in the Channel text card. The page fetches the team chat once. Copy and the card render while the team chat loads or fails"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx#TeamReportPage: the Team chat line"
        status: pass
    human_judgment: false
  - id: D6
    description: "At 320 px a 128-character chat title and the /bindchat command wrap in the line, the modal, the Popconfirm, the broken Alert and the toasts, with no horizontal scroll on /report/team or in the modal"
    requirement: TG-03
    verification: []
    human_judgment: true
    rationale: "jsdom has no layout: the tests prove the overflowWrap styles and the vertical Flex below sm, not the rendered result. Needs a browser check at 320 px and 375 px."
  - id: D7
    description: "End to end with @ulbi12_bot: Add the bot to a chat opens Telegram's group picker, the bot binds the chat, and the open modal closes with the toast without a reload; the command in a forum topic gives ', in a topic'"
    requirement: TG-03
    verification: []
    human_judgment: true
    rationale: "Needs the live bot and a Telegram group; the tests stub the API."

duration: 14min
completed: 2026-11-09

actuals:
  tokens: 14000
  tasks: 2
  commits: 3
plan_head_before: 38070abffdffbdf17c9c106fb71de221762fb166
plan_head_after: 78f86aa71c9c6a9572c9e5d83a91a89c12b7d51f
---

# Phase 6 Plan 10: Team chat line and Connect modal Summary

**The Channel text card on `/report/team` now opens with a Team chat line, which shows off, not connected, connected (Change, Disconnect) or broken. The lead connects the chat from a modal. It checks the lead's own Telegram link first, holds a one-time startgroup link and `/bindchat` command in component state only, and polls `GET /telegram/team-chat` every 3 s for up to 2 minutes. When the bot binds the chat, the modal closes, the "Team chat connected: TITLE" toast shows, and the line updates without a reload.**

## Performance
- **Duration:** about 14 min
- **Started:** 2026-11-09T04:31:45Z
- **Completed:** 2026-11-09T04:45:05Z
- **Tasks:** 2 of 2
- **Files modified:** 9 (4 created, 5 modified)

## Accomplishments
- **`entities/Telegram`:**
  - A new `TeamChat` cache tag. The token mutation invalidates nothing, Disconnect refetches the status, and a page read and a modal poll share one cache entry.
  - The `TeamChat` and `TeamChatToken` types, and the barrel now exports the three team-chat hooks.
- **`features/ConnectTeamChat`:** every Team chat state in the UI-SPEC, with its exact copy.
  - **The line:** off, not connected, connected (with ", in a topic"), broken, and the load error with Reload. Disconnect sits behind a Popconfirm (OK `danger`, Cancel "Keep it").
  - **The modal:**
    - The "Connect your own Telegram first." Alert. In that state no token is requested.
    - The three steps, with the `t.me` anchor and the copyable command.
    - The expiry note, the waiting line and the 120 s timeout with Check again.
    - The token error with Try again, and Close as the only footer button.
    - It closes with the toast once a binding newer than the opening shows up.
- **Accessibility:**
  - Opening the modal moves focus to its primary button.
  - The anchor is described by "(opens in a new tab)" for screen readers.
  - Two polite live regions announce the waiting states and the outcome.
  - Below `sm`, the line's actions move to their own line.
- **Page:** `TeamWeekView` reads the team chat once and hands the whole query result to the line. The card and Copy never wait for it.

## Task Commits
1. **Task 1 (tracer):** the lead connects the team chat from the Team report page. `2713925` (feat)
2. **Task 2 (TDD):** every state, the 120 s window, Change, Disconnect and untrusted titles. RED `261aa4c` (test), GREEN `78f86aa` (feat)

**Plan metadata:** the docs(06-10) commit that adds this file.

## Tracer feedback gate
- The `<verify>` is automated only.
- After Task 1 the whole verify command was green: ConnectTeamChat and TeamReportPage 22/22, lint clean, build clean.
- I went on to Task 2 with no checkpoint.

## TDD Gate Compliance
- **RED `261aa4c`:** 5 of 24 tests failed on the Task 1 code, each for an intended reason:
  - The phone layout: no vertical Flex below `sm`.
  - The anchor had no `aria-describedby`.
  - Two tests found no live regions: no "Still waiting for the chat", and no "Team chat connected".
  - The storage/DOM backstop: the closed modal still held the token in the DOM.
  - Two lookups in the test itself were fixed before the RED commit: the header × is also named "Close", so the tests click the footer's Close.
- **The other 19 already passed,** because Task 1 built those states as the plan asked. Task 2 pins them down.
- **GREEN `78f86aa`:** 24/24 pass. In GREEN one assertion moved from the `<code>` element to its Typography span, which is where AntD puts the style.
- I ran the RED check by reading the vitest failure output, as 06-05 and 06-06 did. I did not run the `tdd-red-evidence` classifier.

## Test counts
- `src/features/ConnectTeamChat`: 24 tests. `src/pages/TeamReportPage`: 21 tests, 3 of them new.
- **Full UI suite: 1687 tests, up from 1660.**
  - The full runs had 5 s timeouts in unrelated files: DocsPage (both runs), MyBacklogPage and UsersPage (the first run only). The load average was about 32 because other work was running on the machine.
  - DocsPage, MyBacklogPage and UsersPage pass in isolation (96/96).
  - The last full run had 1 timeout (DocsPage IN-09) and 1686 passed.
- Lint is clean. The build (`tsc -b` + vite) is green.
- The generated client is unchanged (`git diff --exit-code -- ui/src/shared/api/generated`). The backend was not touched.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] "Newer than the modal's opening" is compared on the server's clock**
- **Found during:** Task 1
- **Issue:** Comparing the server's `bound_at` with the browser's `Date.now()` at opening fails when the browser clock runs ahead of the server. Also, a broken chat is already `bound`, so "bound" alone would close the repair modal at once.
- **Fix:**
  - `TeamChatLine` passes `boundBefore`, the `bound_at` at opening (null when nothing was bound).
  - The modal closes only on `bound && !broken && (boundBefore === null || bound_at > boundBefore)`.
  - The plan's `mode` is kept, and only the title uses it.
- **Files modified:** `ConnectTeamChatModal.tsx`, `TeamChatLine.tsx`
- **Commit:** `2713925`

**2. [Rule 1 - Bug] The closed modal kept the token in the DOM**
- **Found during:** Task 2 (the backstop test)
- **Issue:** rc-dialog memoises a hidden modal's children. The `afterClose` state reset never re-rendered them, so the startgroup URL and the command stayed in the hidden DOM.
- **Fix:** I added `destroyOnHidden` to the Modal, the same as the other one-time-value modals.
- **Files modified:** `ConnectTeamChatModal.tsx`
- **Commit:** `78f86aa`

**3. [Rule 2 - Accessibility] "Team chat connected" is announced from beside the modal**
- **Found during:** Task 2
- **Issue:** The modal closes the moment the chat is bound, and content inside an `aria-modal` dialog is unmounted on close. An announcement placed only inside the modal would be lost.
- **Fix:** A second polite region sits next to the Modal and says "Team chat connected" until the next open.
- **Commit:** `78f86aa`

**4. [Rule 2 - Missing state] Copy for states the UI-SPEC does not cover**
- In the modal, a failed `GET /telegram/me` shows an error Alert, "Couldn't load your Telegram status.", with Try again.
- `bound_by: null` reads "Connected on DATE."
- A null `chat_title` falls back as described in key-decisions.
- These should be checked in the UI review.

### Other notes
- **`TeamChatQuery` has no `isLoading`:** the plan's props list `isLoading`, but the type is `{data?, isError, isFetching?, refetch}`. "Loading" is `!data && !isError`, which also covers a skipped query. The page passes the whole hook result.

**Total deviations:** 4 auto-fixed (2 bugs, 2 missing a11y/state). **Impact:** none on the scope. Each one closes a correctness gap in the plan's own must-haves.

## Known Stubs
None.

## Threat Flags
None beyond the plan's threat model.
- **T-06-28:** mitigated. The token mutation invalidates nothing and is followed by `req.reset()`. The value lives in component state, which `destroyOnHidden` and `afterClose` drop. The backstop test dumps the store, both storages and the DOM after Close, Esc and a bind.
- **T-06-29:** mitigated. Titles are React text only; the markup test covers the line, the Popconfirm, the Alert and the toast.
- **T-06-SC:** no package was installed.

## Hand-offs for later plans
- **06-13 (Post to team chat):**
  - `TeamWeekView` already holds `teamChat` (the `useGetTeamChatQuery` result). Pass `teamChat.data` (`enabled`, `bound`, `broken`, `chat_title`) to `PostTeamReport`, and do not add a second read.
  - The Posted line goes under `<TeamChatLine />`, which is the first child of the Channel text card's `Flex vertical gap={16}`.
  - The `TeamChat` tag exists, so the post confirm can do `invalidatesTags: ['TeamChat']`.
  - Telegram off: the line already explains it, so the Post button should not render (T12).
- **06-15 (docs / runbook):** the lead must link their own Telegram first. The modal says so and requests no token without it.
- **UI review / verify-work, visual checks left (jsdom has no layout):**
  - At 320 px and 375 px, check the Team chat line with a 128-character title (text first, actions on their own line).
  - Check the modal at 320 px:
    - the `/bindchat@ulbi12_bot <token>` command wraps;
    - the numbered steps sit with their 24 px indent;
    - the primary anchor fits.
  - Check the broken Alert with its Connect team chat action at 320 px.
  - Check that the Disconnect Popconfirm with a long title stays inside the viewport.
  - Check the toasts with a long title, and confirm there is no horizontal scroll on `/report/team` or in the modal.

## Self-Check: PASSED
- FOUND: ui/src/features/ConnectTeamChat/TeamChatLine.tsx, ConnectTeamChatModal.tsx, ConnectTeamChat.test.tsx, index.ts
- FOUND: 2713925, 261aa4c, 78f86aa (ancestors of HEAD)
- STATE.md, ROADMAP.md and REQUIREMENTS.md were not touched (lane rule).
