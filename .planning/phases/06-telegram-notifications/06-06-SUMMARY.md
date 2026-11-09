---
phase: 06-telegram-notifications
plan: 06
subsystem: ui
tags: [telegram, settings, rtk-query, polling, antd, accessibility, fsd]

requires:
  - phase: 06-05
    provides: "REST /telegram (me, link, unlink, notify) and the generated hooks useGetTelegramMeQuery, useCreateTelegramLinkMutation, useDeleteTelegramLinkMutation, useSetTelegramNotifyMutation; quiet_hours {start, end, tz, label} | null; 503 telegram_unavailable, 429 rate_limited"
provides:
  - "entities/Telegram: barrel over the four generated hooks; types TelegramMe, TelegramLink, TelegramQuietHours; cache tag TelegramMe (addTagTypes in the entity)"
  - "features/ConnectTelegram: ConnectTelegram (the Settings Telegram card content and its idle/issuing/waiting/timedOut/connected state machine); WAIT_POLL_MS 3000, WAIT_WINDOW_MS 120000"
  - "pages/SettingsPage: Card id=telegram title Telegram after Profile, before Change password; #telegram scrolls it in once per visit"
  - "shared/const/router: getRouteSettings('password' | 'telegram')"
  - "shared/api/getErrorCode: telegram_unavailable, team_chat_not_bound, already_posted, nothing_to_post copy"
  - "shared/ui/VisuallyHidden: optional id prop (for aria-describedby)"
affects: [06-10, 06-11, 06-15]

actuals:
  tokens: 13400
  tasks: 2
  commits: 3
plan_head_before: abba85dccab2f54d689f4272239e443b10afb96d
plan_head_after: f02fda5eef5cf848e8e8b84f546af7be7140b509

tech-stack:
  added: []
  patterns:
    - "One-time server values: mutation result read with req.unwrap().finally(() => req.reset()), held in a discriminated-union component state that only the waiting/timedOut phases carry"
    - "Conditional polling: pollingInterval WAIT_POLL_MS only while waiting, skipPollingIfUnfocused false, refetchOnFocus true; the 120 s window is a setTimeout keyed on a round counter"
    - "A link detected while waiting is handled during render (setFlow to 'connected'); the toast and focus move run in an effect keyed on the phase (react-hooks 7 set-state-in-effect clean)"
    - "Focus moves asked for by handlers go through a pendingFocus ref that a no-deps effect resolves once the target is mounted"
    - "Real store + fetch stub + fake timers (setTimeout/clearTimeout, shouldAdvanceTime) to count actual polling requests"

key-files:
  created:
    - ui/src/entities/Telegram/api/cacheTags.ts
    - ui/src/entities/Telegram/model/types.ts
    - ui/src/entities/Telegram/index.ts
    - ui/src/features/ConnectTelegram/ConnectTelegram.tsx
    - ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx
    - ui/src/features/ConnectTelegram/index.ts
  modified:
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/pages/SettingsPage/SettingsPage.test.tsx
    - ui/src/shared/const/router.ts
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts
    - ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx

key-decisions:
  - "createTelegramLink invalidates nothing (overrides the generated 'telegram' invalidation); getTelegramMe provides TelegramMe; delete and notify invalidate TelegramMe"
  - "setTelegramNotify also writes its response (the new me) into the cached getTelegramMe at once, so the switch never flips back between the save and the refetch"
  - "refetchOnFocus stays on in every state, not just while waiting: coming back to the tab also picks up a /stop or a blocked bot (T8)"
  - "A link that turns up while timed out (Check again or a refocus) counts as connected too: toast, live region, focus on the switch"
  - "Open Telegram restarts the 120 s window in the waiting state as well as in the timed-out one"
  - "A failed switch save toasts errorMessage(code) when the code has copy, otherwise the Couldn't save fallback (GENERIC_ERROR is replaced by it)"
  - "Disconnect toasts after DELETE resolves; me refetches through the tag and focus lands on Connect Telegram once it renders"
  - "The handle hint shows only when handle_mismatch is true and both names are present; a leading @ is stripped before adding one"

patterns-established:
  - "AntD Button keeps the first ref it got: two Buttons with different refs at the same tree position need distinct keys (key=connect / key=open), or the second ref never attaches"
  - "Telegram card tests: the fetch stub keeps a mutable `me`; DELETE /telegram/link and PUT /telegram/notify update it like the server does"

requirements-completed: [TG-01]

coverage:
  - id: D1
    description: "Connect Telegram issues the link, shows Open Telegram (anchor, new tab, focused), polls me every 3 s and turns to 'Connected as @ivan_tg since …' with the toast, the live region and focus on the switch"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#Connect, then Open Telegram, then the card turns to \"Connected as @ivan_tg\" by itself"
        status: pass
    human_judgment: false
  - id: D2
    description: "Loading skeleton, load-error Alert with Reload, the off line (no button), the not-linked body with the server quiet hours or the literal fallback, Connect loading, telegram_unavailable and rate_limited toasts"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#ConnectTelegram: loading, errors and the off and not-linked states"
        status: pass
    human_judgment: false
  - id: D3
    description: "The 120 s window: timed-out copy, no request after it, Check again refetches once, Open Telegram restarts polling, Cancel and unmount stop polling, Copy link toasts"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#ConnectTelegram: waiting, the 120 s window and Cancel"
        status: pass
    human_judgment: false
  - id: D4
    description: "Linked: status with or without a username, the labelled never-optimistic switch and its toasts and failure copy, Disconnect behind its Popconfirm, the handle-mismatch hint, markup in a username stays text"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#ConnectTelegram: linked, the switch, Disconnect and the handle hint"
        status: pass
    human_judgment: false
  - id: D5
    description: "Backstop: no deep link or token in Redux, the RTK cache, localStorage or sessionStorage after Connect, Cancel, success and unmount"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#no deep link or token stays in the store or storage after Connect, Cancel, success and unmount"
        status: pass
    human_judgment: false
  - id: D6
    description: "Settings card order (Profile, Telegram, Change password), id=telegram, #telegram scroll once with scroll-margin-top 80px; getRouteSettings('telegram'); the four new error-code lines"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#/settings#telegram scrolls the Telegram card in below the header, once (UI-SPEC Contract 2)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts#reads the Telegram codes from {detail, code} bodies (D-25)"
        status: pass
    human_judgment: false
  - id: D7
    description: "At 320 px and 375 px the card's Open Telegram and Connect Telegram are block-level, the secondary actions wrap to the next line, and /settings never scrolls sideways"
    requirement: TG-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx#below sm the main actions are block-level, the others wrap to the next line (T26)"
        status: pass
    human_judgment: true
    rationale: "jsdom has no layout: the test proves the block class and the wrapping row, not the absence of side scroll at 320/375 px. Needs a visual check in a browser."
  - id: D8
    description: "End to end with a real bot: press Start in Telegram and see the card turn to connected without a reload; /stop then shows not-linked on the next load"
    requirement: TG-01
    verification: []
    human_judgment: true
    rationale: "Needs a live Telegram bot and account; the tests stub the API."

duration: 11min
completed: 2026-11-09
status: complete
---

# Phase 6 Plan 06: Settings Telegram Card Summary

**Settings now has a Telegram card. Connect Telegram issues a one-time deep link, which the browser keeps in component state only. The card polls `GET /telegram/me` every 3 s, also while the tab is unfocused, for up to 2 minutes, and turns to "Connected as @name since …" when the bot binds the chat. Once linked, the card has a switch for Telegram messages that is never optimistic, Disconnect behind a Popconfirm, and the handle-mismatch hint.**

## Performance

- **Duration:** about 11 min
- **Started:** 2026-11-09T02:44:55Z
- **Completed:** 2026-11-09T02:55:31Z
- **Tasks:** 2
- **Files modified:** 12 (6 created, 6 modified)

## Accomplishments
- **`entities/Telegram`:** a new slice over the generated hooks, with the `TelegramMe` cache tag.
  - The link mutation's result is read once, then dropped with `req.reset()`, and it invalidates nothing.
  - The notify answer is also written into the cached `me`.
- **`features/ConnectTelegram`:** every Settings state in the UI-SPEC with its exact copy.
  - The states: loading, load error, off, not linked, issuing, waiting, timed out, linked with and without a username, the switch on and off, Disconnect and the hint.
  - Focus moves as Contract 8 says: Connect → Open Telegram, linked → switch, Cancel or Disconnect → Connect Telegram.
  - A polite live region announces "Waiting for Telegram", "Still not connected" and "Telegram connected".
- **Settings page:** the Telegram card sits between Profile and Change password, with `id="telegram"`. Arriving on `#telegram` scrolls it in once. `getRouteSettings('telegram')` builds that link.
- **Error copy:** lines for `telegram_unavailable`, `team_chat_not_bound`, `already_posted` and `nothing_to_post` (D-25).

## Task Commits

1. **Task 1 (tracer): Connect Telegram in Settings turns the card to "Connected as @name" by itself.** `319630b` (feat)
2. **Task 2 (TDD): every state of the card.** RED `5f16b9f` (test), GREEN `f02fda5` (feat)

**Plan metadata:** see the docs(06-06) commit that adds this file.

## Tracer feedback gate
- Interactive mode with `human_verify_mode: end-of-phase`, and the `<verify>` is automated only.
- After Task 1 I re-ran the whole verify command:
  - ConnectTelegram and SettingsPage tests: 27 passed.
  - Lint and build: both clean.
- So I went on to Task 2 with no checkpoint.

## TDD Gate Compliance
- **RED `5f16b9f`:** 11 of 31 tests failed on the Task 1 code, each for an intended reason:
  - 10 found no `role="switch"` named "Send me Telegram messages". The label wiring, toggle, helper and Disconnect were not there yet, and the storage backstop waits for that switch after success.
  - 1 found no handle-mismatch hint text.
- **The other 20 already passed**, because Task 1 built those states as the plan asked: skeleton, error, off, not linked, the 120 s window, Cancel, unmount, Copy link and the phone layout. Task 2 pins them down.
- **GREEN `f02fda5`:** 31/31 pass.
- I ran the RED check by reading the vitest failure output. I did not run the `tdd-red-evidence` classifier, the same way 06-05 did it.

## Files Created/Modified
- `ui/src/entities/Telegram/api/cacheTags.ts`: `enhanceEndpoints` with `addTagTypes: ['TelegramMe']`, the four endpoint overrides, and the notify cache write.
- `ui/src/entities/Telegram/model/types.ts`: aliases `TelegramMe`, `TelegramLink` and `TelegramQuietHours`.
- `ui/src/entities/Telegram/index.ts`: the barrel (the hooks and the types).
- `ui/src/features/ConnectTelegram/ConnectTelegram.tsx`: the card content and its state machine.
- `ui/src/features/ConnectTelegram/ConnectTelegram.test.tsx`: 31 tests on a real store with a fetch stub and fake timers.
- `ui/src/features/ConnectTelegram/index.ts`: the barrel.
- `ui/src/pages/SettingsPage/SettingsPage.tsx`: the Telegram card and the `#telegram` scroll effect.
- `ui/src/pages/SettingsPage/SettingsPage.test.tsx`: mocks `@/features/ConnectTelegram`, checks the new card order, and adds a placement test and a `#telegram` scroll test.
- `ui/src/shared/const/router.ts`: the section union `'password' | 'telegram'`.
- `ui/src/shared/api/getErrorCode.ts` and `getErrorCode.test.ts`: the four codes, with their copy and tests.
- `ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx`: an optional `id` prop.

## Decisions Made
See `key-decisions` in the frontmatter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] VisuallyHidden gained an optional `id` prop**
- **Found during:** Task 1.
- **Issue:** Contract 8 asks for `aria-describedby` on a VisuallyHidden "(opens in a new tab)". The component took no `id`, so nothing could point at it.
- **Fix:** an optional `id` prop, passed to the span. Existing callers are unchanged. The team chat modal's "Add the bot to a chat" anchor in 06-10/11 can use it too.
- **Files modified:** `ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx`
- **Committed in:** `319630b`

**2. [Rule 1 - Bug] AntD Button kept the Connect button's ref after it turned into Open Telegram**
- **Found during:** Task 1, when the tracer's focus assertion failed.
- **Issue:** the not-linked row and the waiting row have the same shape, so React reused the Connect `Button` instance for Open Telegram. AntD's Button composes the first `ref` it receives and never switches to a new one, so `openRef` stayed null and focus never moved. I confirmed this in a two-line repro.
- **Fix:** `key="connect"` and `key="open"` on the two buttons, with a comment.
- **Committed in:** `319630b`

**3. [Scope] The tests use a real store instead of `vi.mock('@/entities/Telegram')`**
- **Issue:** the plan suggested `vi.mock` of the entity. With mocked hooks, the polling backstops ("no request after 120 s or after unmount") could only check the options passed to the hook, not real requests.
- **Fix:** I followed the EditReport precedent: a real `configureStore` with the api reducer, a fetch stub and fake timers. The tests count real `GET /telegram/me` requests, and the same setup also exercises the entity's cache-tag overrides and `req.reset()`.
- **Files:** `ConnectTelegram.test.tsx`

**4. [Rule 2 - Test coverage] `getErrorCode.test.ts` covers the four new codes**
- That file is not in the plan's `files_modified`.
- The four codes join its copy table, and a new test reads each one from a `{detail, code}` body.

**Total deviations:** 2 auto-fixed (one blocking, one bug), 1 test-approach change, 1 test addition. **Impact:** no change to scope or to the contract.

## Issues Encountered
- **The AntD Button ref reuse (deviation 2).** It cost a few debugging runs.
- **Misleading debug output.** `String(anchorElement)` returns the anchor's href, and some `console.log` output from inside callback refs does not show in vitest, so the debug runs pointed the wrong way at first.

## Known Stubs
None.

## Threat Flags
None. The card adds no new endpoint and no new trust-boundary surface:
- T-06-15 is mitigated and tested by the store/storage backstop.
- T-06-16 is mitigated and tested by the markup-username test.

## Hand-offs for later plans
- **Visual check left for verification (backstop, D7).** At 320 px and 375 px:
  - Connect Telegram and Open Telegram must be full width.
  - Copy link / Check again and Cancel must wrap to the next line.
  - /settings must not scroll sideways, including with a 32-character Telegram username in "Connected as @…".
  - The tests prove only the `ant-btn-block` class and the wrapping row.
- **Copy question for the UI-SPEC owner: null `quiet_hours`.** In 06-05, `quiet_hours: null` means quiet hours are *off*. The plan and the UI-SPEC still say to show the literal fallback ("22:00 and 09:00 Moscow time") when it is null, and the card does that as specified. With the default config `quiet_hours` is never null, so this only matters if `TELEGRAM_QUIET_HOURS` is switched off. Then the copy would promise quiet hours the server doesn't apply. The fix would be to drop the quiet sentence when it is null.
- **Grammar of the label sentence.** Interpolated, the not-linked body reads "Messages that arrive between 22:00–09:00 Moscow time wait until morning". That is the spec's literal pattern. The fallback reads "between 22:00 and 09:00".
- **06-10/06-11 (team chat modal):**
  - Use `getRouteSettings('telegram')` for "connect your own Telegram first".
  - `useGetTelegramMeQuery` is in `@/entities/Telegram`; add the team-chat endpoints and the `TeamChat` tag to the same `cacheTags.ts`.
  - `VisuallyHidden` now takes an `id` for the anchor's "(opens in a new tab)".
  - Mind the AntD Button ref/key pitfall if a modal button turns into an anchor in place.
- **Not changed:** the generated client (`git diff --exit-code -- ui/src/shared/api/generated` is clean). The api was not touched, so the api suite was not re-run (2843 passed at 06-05).

## Test counts
- UI: **1660 passed** (106 files). Before this plan: 1622.
- The 38 new tests: 31 in ConnectTelegram, 2 in SettingsPage, 1 new Telegram-codes test, and 4 new `it.each` copy rows.
- `npm --prefix ui run lint`: clean.
- `npm --prefix ui run build`: clean (the usual chunk-size warning only).

## User Setup Required
None.

## Next Phase Readiness
- TG-01 works from Settings in the UI: link, see it active, mute, unlink.
- 06-07 (the sender) and 06-10/06-11 (team chat) can build on `entities/Telegram`.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- All 6 created files exist; commits 319630b, 5f16b9f and f02fda5 are ancestors of HEAD.
