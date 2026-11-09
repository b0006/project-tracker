---
phase: 06-telegram-notifications
plan: 13
subsystem: ui
status: complete
tags: [telegram, team-report, post-to-team-chat, rtk-query, antd, accessibility, fsd, tdd]

requires:
  - phase: 06-11
    provides: "generated usePostTeamReportTelegramMutation {cycle, confirm} → TeamTelegramPostResponse {applied, cycle_key, chat_title, parts [{text, chars}], submitted, expected, posted {posted_at, posted_by} | null, queued}; 409 already_posted body with posted_at / posted_by"
  - phase: 06-10
    provides: "TeamWeekView's single useGetTeamChatQuery read, TeamChatLine, the TeamChat cache tag"
  - phase: 06-06
    provides: "error copy for telegram_unavailable, team_chat_not_bound, already_posted, nothing_to_post"
provides:
  - "features/PostTeamReport: PostTeamReportButton({cycleKey, empty, teamChat, primary, block?, onPosted(chatTitle, at), onTeamChatChanged()}), PostTeamReportModal, type PostTeamChatState"
  - "entities/Report: re-exports usePostTeamReportTelegramMutation and the types TeamTelegramPost / TeamTelegramPostedInfo; postTeamReportTelegram invalidates TeamChat only when applied (a preview invalidates nothing)"
  - "CopyTeamReportButton: type?: 'primary' | 'default' (default primary) and block?"
  - "pages/TeamReportPage: Post + Copy composition (T11 primary rule), the Posted line under the Team chat line, the responsive button placement"
affects: [06-14, 06-15]

actuals:
  tokens: 12000
  tasks: 2
  commits: 3
plan_head_before: d4536aa852f88e5a28b8b6d49e6ef8e394ba902f
plan_head_after: 4794b39002c47577efd3afc8474a0eec2a2ece9a

tech-stack:
  added: []
  patterns:
    - "Each preview gets a fresh modal instance (key = preview round), so a 409 conflict state from the last preview never carries over"
    - "A disabled action with a reason is wrapped in a tabIndex=0 span whose Tooltip opens on hover and focus; the enabled button has a plain wrapper (no extra tab stop)"

key-files:
  created:
    - ui/src/features/PostTeamReport/PostTeamReportButton.tsx
    - ui/src/features/PostTeamReport/PostTeamReportModal.tsx
    - ui/src/features/PostTeamReport/PostTeamReport.test.tsx
    - ui/src/features/PostTeamReport/index.ts
  modified:
    - ui/src/entities/Report/api/cacheTags.ts
    - ui/src/entities/Report/index.ts
    - ui/src/entities/Report/model/types.ts
    - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
    - ui/src/features/CopyTeamReport/CopyTeamReportButton.test.tsx
    - ui/src/pages/TeamReportPage/TeamReportPage.tsx
    - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx

key-decisions:
  - "Post is not rendered while the team chat status is unknown (loading or failed), as well as when Telegram is off: the button cannot know whether Telegram is on, and the Team chat line already explains both states"
  - "A preview failure with a mapped code (team_chat_not_bound, telegram_unavailable, nothing_to_post, forbidden) toasts its mapped copy; network errors and unmapped codes toast 'Couldn't load the preview. Check your connection and try again.'"
  - "The 409 already_posted extras are read by a small local guard in the modal (posted_at / posted_by from the error body). getErrorKeys only reads 422 `keys`, so it does not fit"
  - "Esc, the mask and Cancel do nothing while the confirm is in flight: AntD 6 Modal ignores onCancel while confirmLoading. The confirm's own end still decides, as Contract 4 requires"
  - "The Posted line's time is the confirm response's posted.posted_at when present, else now; from a preview's posted or a 409 it is the server's posted_at"
  - "Phone layout: the buttons stack, block, primary first (Copy first when Post isn't postable); sm–md: one wrapping row in the body; md+: the card extra"

patterns-established:
  - "Telegram post flow: preview → modal with the server's parts → one confirm; the UI never builds or splits report text"

requirements-completed: [TG-03]

coverage:
  - id: D1
    description: "Tracer: bound chat, two parts → Post to team chat → modal with 'Message 1 of 2 · 3,912 characters' and 'Post 2 messages' → OK → one confirm {cycle, confirm: true}, the toast 'Report sent to TITLE. It arrives in a few seconds.', onPosted"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/PostTeamReport/PostTeamReport.test.tsx#previews the two parts, posts them with one confirm and reports where they went"
        status: pass
    human_judgment: false
  - id: D2
    description: "Disabled reasons (no chat, broken, nothing submitted) on a focusable wrapper; hidden with Telegram off or status unknown"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/PostTeamReport/PostTeamReport.test.tsx#PostTeamReportButton: when it shows and why it is disabled"
        status: pass
    human_judgment: false
  - id: D3
    description: "Preview states: one part (no label, Post report), five parts (en-US counts, Post 5 messages, one 60vh scroll), 6 of 8 submitted, posted preview (Alert, OK disabled, Posted line), network error (toast, no modal), double press"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/PostTeamReport/PostTeamReport.test.tsx#PostTeamReportButton: the preview"
        status: pass
    human_judgment: false
  - id: D4
    description: "Confirm: double click sends one, 409 already_posted keeps the modal open with the Alert from the extras, team_chat_not_bound / telegram_unavailable / nothing_to_post close with their toasts (the first two refetch the team chat), Esc in flight"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/PostTeamReport/PostTeamReport.test.tsx#PostTeamReportButton: the confirm"
        status: pass
    human_judgment: false
  - id: D5
    description: "Page: Post primary and Copy default when bound, Copy primary when unbound / broken / off, the Posted line after a post and after a reload (preview posted), TeamChat refetched after a confirm"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx#TeamReportPage: Post to team chat"
        status: pass
    human_judgment: false
  - id: D6
    description: "Untrusted chat title with img onerror markup is literal text in the modal title, the Alert, the toast and the Posted line; no img element"
    requirement: TG-03
    verification:
      - kind: automated_ui
        ref: "ui/src/features/PostTeamReport/PostTeamReport.test.tsx#a chat title with markup is literal text in the title, the Alert and the toast"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/TeamReportPage/TeamReportPage.test.tsx#a chat title with markup is literal text in the Posted line; no img element"
        status: pass
    human_judgment: false
  - id: D7
    description: "Backstops: a 5-part preview stays in one 60vh scroll with the footer visible at 320 px and 1280 px; at 320 px and 375 px Post and Copy stack as block buttons, primary first, with no horizontal page scroll"
    requirement: TG-03
    verification: []
    human_judgment: true
    rationale: "jsdom has no layout; the scroll container, footer visibility and stacking need a real viewport"

duration: 7min
completed: 2026-11-09
---

# Phase 6 Plan 13: Post to team chat (UI) Summary

**The lead presses Post to team chat on /report/team, sees the server's exact Telegram messages ("Message i of n · count characters"), posts them with one guarded confirm, and the page shows "Posted to TITLE at TIME"; duplicates, refusals and disabled states each have their UI-SPEC copy.**

## Performance
- **Duration:** about 7 min
- **Started:** 2026-11-09T05:38Z
- **Completed:** 2026-11-09T05:45Z
- **Tasks:** 2
- **Files:** 11 (4 created, 7 modified)

## Accomplishments
- **`features/PostTeamReport`:**
  - **Post to team chat** (`SendOutlined`) runs the preview `{cycle: team.cycle.key}` and stays `loading` while it runs. It then opens a 720 px modal.
  - **Modal title:** "Post the CYCLE report to TITLE?"
  - **Intro:** "This is exactly what the chat gets, in N messages."
  - **Missing members:** "S of E submitted. Posting now leaves the others out."
  - **Parts:** each server part is in its own `ChannelText`, all inside one 60vh scroll container. With 2 or more parts, each has a label with an en-US count.
  - **OK:** reads "Post report" for one part and "Post N messages" for more. It uses `confirmLoading` and a ref guard.
  - **Success:** the modal closes, the toast shows, and `onPosted` is called.
  - **Already posted:** the info Alert "This exact report is already in TITLE." shows "Posted at TIME by NAME. Nothing has changed since." and disables OK. It shows for a preview that carries `posted`, and for a confirm answered 409 `already_posted`. In the 409 case the modal stays open.
  - **Other refusals:** `team_chat_not_bound` and `telegram_unavailable` close the modal with their toasts and refetch the team chat. `nothing_to_post` closes the modal with its toast.
  - **Disabled reasons:** "Connect the team chat first.", "Connect the team chat again first." and "Nothing to post yet." show on a focusable wrapper (`tabIndex={0}`, tooltip on hover and focus).
  - **Telegram off:** the button is not rendered.
- **`entities/Report`:**
  - Re-exports `usePostTeamReportTelegramMutation`, `TeamTelegramPost` and `TeamTelegramPostedInfo`.
  - An applied post invalidates `TeamChat` only. A preview invalidates nothing, and the generated `reports` invalidation is overridden.
- **`CopyTeamReportButton`:** new `type?: 'primary' | 'default'` (default `'primary'`) and `block?` props. Existing callers are unchanged.
- **`TeamReportPage`:**
  - Post is the primary when Telegram is on and the chat is bound and not broken. Copy then steps down to default.
  - The Posted line (`CheckCircleOutlined`, success) sits under the Team chat line. It comes from this visit's confirm, a preview's `posted`, or a 409.
  - Layout: md+ in the card `extra`; sm–md in the body above the helper text; below sm stacked, `block`, primary first.

## Task Commits
1. **Task 1 (tracer):** the button, the modal, the entity export and cache rule, the Copy `type` prop, the page composition. `e561af5` (feat)
2. **Task 2 (TDD):**
   - RED `232364c` (test): 5 of 19 feature tests failed. The disabled wrapper was not focusable, and a 409 closed the modal.
   - GREEN `4794b39` (feat).

## Tracer feedback gate
`<verify>` was re-run end to end after Task 1 and passed: 32 tests, lint and build. Expansion continued with no checkpoint (`end-of-phase` mode, automated-only verify).

## TDD Gate Compliance
- RED: `232364c` adds the behaviour tests. 5 failed for the two missing behaviours: the focusable wrapper ×3, the 409 Alert, and the markup 409 path. The other 14 already passed on the Task 1 code (the plan's Task 1 already required them).
- GREEN: `4794b39`, 19/19.
- REFACTOR: none needed.

## Test counts
- UI full suite: **1714 passed** (108 files). The baseline was 1687, so +27: 19 in PostTeamReport, 2 in CopyTeamReportButton, 6 in TeamReportPage.
- `grep -c "it(" PostTeamReport.test.tsx` = 13. Two `it.each` add 6 more cases, for 19 tests.
- Lint is clean. The build (`tsc -b` + vite) is green.
- The generated client is unchanged (`git diff --exit-code d4536aa -- ui/src/shared/api/generated`). The backend was not touched.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing functionality] `CopyTeamReportButton` also gains `block`**
- **Found during:** Task 1
- **Issue:** The UI-SPEC wants both buttons stacked as `block` below sm. Copy had no `block` prop.
- **Fix:** Added `block?`. The wrapper span turns `display: block` with it. Added a test.
- **Commit:** `e561af5`

**2. [Rule 3 - Blocking] 409 extras are read by a local guard, not `getErrorKeys`**
- **Issue:** `getErrorKeys` reads only a 422 `keys` array.
- **Fix:** The modal reads `posted_at` / `posted_by` from the error body with a typed guard. A malformed body falls back to "Nothing has changed since." `shared/api` is unchanged.
- **Commit:** `4794b39`

**3. [Rule 1 - Contract vs library] Esc in flight does not close the modal**
- **Issue:** Contract 4 says "Esc and the mask while it is in flight only close the modal". AntD 6's Modal ignores `onCancel` while `confirmLoading` is set.
- **Effect:** The confirm's own end still decides, which is the contract's intent.
- **Test:** It now pins the AntD behaviour: Esc changes nothing, then the post lands, closes the modal and is reported.
- **Commit:** `232364c`

**4. Type aliases in `entities/Report/model/types.ts`**
- This file was not listed in `files_modified`. The response type alias the plan asks for lives with the other report aliases.

**5. Post hidden while the team chat status is unknown**
- The plan says "not rendered when `enabled` is false". With no data, `enabled` is unknown, so Post is hidden too. Copy stays primary.

**6. Page-level markup test**
- Task 2 listed only the feature files. The Posted-line half of the markup backstop is on the page, so its test is in `TeamReportPage.test.tsx`.

**Total deviations:** 3 auto-fixed, 3 notes. **Impact:** none on scope.

## Known Stubs
None.

## Threat Flags
None beyond the plan's threat model.
- **T-06-37:** mitigated.
  - The preview comes first.
  - OK has `confirmLoading` and a ref guard. A double click sends one confirm, and so does a double press on Post.
  - The server's `already_posted` is shown inside the modal and OK is disabled.
  - The Posted line and the Alert name who posted and when.
- **T-06-38:** mitigated. Parts render through `ChannelText`, and titles and names are React text. Two tests check the img-onerror title in the modal title, the Alert, the toast and the Posted line, and no `img` element is created.
- **T-06-SC:** no package was installed.

## Hand-offs for later plans
- **06-14 / 06-15 (docs, runbook):**
  - The UI posts through `POST /reports/team/telegram`: a preview, then `confirm: true`.
  - With Telegram off, the button is hidden. With no chat, a broken chat or no submissions, it is disabled with a reason.
  - CLAUDE.md's "The tracker never posts the report" line is still to be reworded (06-11 hand-off).
- **Known edge:** the button moves between the card `extra` (md+) and the body (below md). A resize across 768 px while the preview modal is open remounts the button and closes the modal. Nothing is sent, and the lead presses Post again.
- **UI review / verify-work, visual checks left (jsdom has no layout):**
  - Open a 5-part preview at 320 px and 1280 px. All parts should scroll in one 60vh container, OK and Cancel should stay visible, and nothing should scroll sideways.
  - At 320 px and 375 px, Post to team chat and Copy team report should stack as block buttons, primary first (Copy first when Post is disabled), with no horizontal page scroll on `/report/team`.
  - At 576–767 px, both buttons should sit in one wrapping row in the body. At 768 px+, they should sit in the card header with a gap of 8.
  - Check the modal title, the Alert, the toasts and the Posted line with a 128-character chat title. Each should wrap (`overflowWrap: anywhere`).
  - Check keyboard use: Tab reaches the disabled Post wrapper and its tooltip shows. Closing the modal returns focus to Post.

## Self-Check: PASSED
- FOUND: ui/src/features/PostTeamReport/PostTeamReportButton.tsx, PostTeamReportModal.tsx, PostTeamReport.test.tsx, index.ts
- FOUND commits: e561af5, 232364c, 4794b39 (ancestors of HEAD)
- STATE.md, ROADMAP.md, REQUIREMENTS.md untouched (lane rule)
