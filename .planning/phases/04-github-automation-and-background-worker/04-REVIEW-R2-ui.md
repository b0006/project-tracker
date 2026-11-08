---
phase: 04-github-automation-and-background-worker
lane: ui (R2 re-review of the ui1 + ui2 fix diff)
reviewed: 2026-11-08T00:00:00Z
depth: standard
diff_base: b956f49
files_reviewed: 26
files_reviewed_list:
  - ui/src/app/providers/router/AppRouter.test.tsx
  - ui/src/entities/GitHub/GitHub.test.tsx
  - ui/src/entities/GitHub/api/cacheTags.test.ts
  - ui/src/entities/GitHub/api/cacheTags.ts
  - ui/src/entities/GitHub/ui/GitHubTags.test.tsx
  - ui/src/entities/GitHub/ui/GitHubTags.tsx
  - ui/src/entities/GitHub/ui/PrBadge.tsx
  - ui/src/entities/User/api/cacheTags.ts
  - ui/src/features/ResyncGitHub/ResyncAllButton.tsx
  - ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx
  - ui/src/pages/GitHubPage/GitHubPage.test.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/ui/VisuallyHidden/VisuallyHidden.tsx
  - ui/src/shared/ui/VisuallyHidden/index.ts
  - ui/src/widgets/DevelopmentPanel/DevelopmentPanel.test.tsx
  - ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx
  - ui/src/widgets/GitHubStatus/DeliveriesCard.tsx
  - ui/src/widgets/GitHubStatus/JobsCard.tsx
  - ui/src/widgets/GitHubStatus/ResyncCard.tsx
  - ui/src/widgets/GitHubStatus/StatusCard.tsx
  - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/TeamView/TeamView.test.tsx
  - ui/src/widgets/TicketList/TicketList.test.tsx
findings:
  critical: 1
  warning: 3
  info: 5
  total: 9
status: issues_found
---

# Phase 4: Code Review Report (R2, UI fix diff b956f49..HEAD)

**Reviewed:** 2026-11-08
**Depth:** standard. I read every file's diff. I also read the AntD 6.3.6 internals the fixes rely on: the Tag style and render, the `@rc-component/tooltip` aria wiring, and the `modal.confirm` cancel path. I rebuilt the Development panel row layout in headless Chrome and measured it, because jsdom does no layout.
**Files Reviewed:** 26
**Status:** issues_found

## Summary

Most of the R1 fixes are real and correct. Three fixes are wrong or incomplete, and each is shown below with a measurement or a code path:

- **New bug from the ui2 WR-05 fix (Critical).** The PR state-tag slot changed from `flex: none` to `flex: 0 1 auto; min-width: 0`. Any PR title too long for its row now crushes the slot, and the `PR open` / `Merged` / `Closed` / `Draft PR` tag spills out and overlaps the title link. I measured this in Chrome. The new test locks in the bad value.
- **The ui1 IN-05 guard can be bypassed.** Pressing "Not now" or Esc while the run is still in flight re-enables "Resync all tickets". A second team reconcile can then start while the first is still running.
- **ui1 WR-03 does not achieve "read once".** The PR badge reads changes-requested and CI-failing twice. The focusable explained tags read their sentence twice, because the tooltip adds `aria-describedby` on focus.

Checked and clean:

- **Widened invalidation.** No loops and no refetch storms: no query starts a mutation, and the `me` refetch does not drop `AuthGuard` back to its spinner, because it only gates on `isInitializing`. Invalidation only refetches subscribed queries, so no lead-only query can start for a member. All the tag ids match their providers: `{Dashboard, ME}`, `{Notification, LIST}`, `{Notification, UNREAD_COUNT}`, `'cycles'`, `'reports'`, `'team'`.
- **The bell regex.** `^/report(?:\?cycle=(?:current|previous|\d{4}-W\d{2}))?$` accepts both shapes the worker writes in `api/src/worker/jobs.py:39` (`/report`, and `/report?cycle={cycle.key}` with the canonical `2026-W46` key).
- **The branch-row ellipsis.** Measured in Chrome: the clip span is 277 px wide with a scrollWidth of 828, and the ellipsis renders.
- **The merge-target tag truncation.** Measured: it is capped at 60 % with an ellipsis. AntD Tag is `inline-block` and `position: relative`, so `text-overflow` applies and the visually hidden span is placed against the tag.
- **Keyboard traps.** None. The `tabIndex=0` wrappers are plain tab stops, and they render only in the non-draggable Development panel. `PersonCard` uses `PrStateTag` without `mergedInto`, so it never gets the focusable wrapper.
- **The moved AppRouter test.** It is sound. The `vi.mock` stubs are scoped to the router test, and the member test asserts that `/github/status` is never requested.
- **`refetchOnFocus`.** `setupListeners` is wired in `app/providers/StoreProvider/store.ts:17`, so the option really fires in the app.

### Verdict per R1 finding

| R1 finding | Verdict |
|---|---|
| ui1 WR-01 resync tags | **Fixed.** The tags match their providers, and the test fails on the old list. |
| ui1 WR-02 map / handle tags | **Fixed.** `mapUnmappedAccount` gains auth, team and TicketDevelopment. `createUser` and `patchUser` gain team and TicketDevelopment. Test added. |
| ui1 WR-03 aria-label on role-less spans; tooltips unreachable by keyboard | **Partly fixed.** The meaning is now real text and the tooltips take focus. "Read once" fails in two places (WR-01, WR-02 below). |
| ui1 IN-01 unknown Review/CI state | **Fixed.** |
| ui1 IN-05 double confirm / stale result | **Partly fixed.** Double clicks are blocked, but cancelling while a run is in flight releases the guard (WR-03 below). The stale result is cleared on start. |
| ui2 WR-01 incomplete resync | **Fixed.** Both the 0-checked and the n-checked incomplete runs show a warning. |
| ui2 WR-02 `last_tick_ok` ignored | **Fixed.** `null` stays healthy. |
| ui2 WR-03 live region re-announces every 15 s | **Fixed.** Only the state word is live (see IN-02 for a remount gap). |
| ui2 WR-04 deliveries / jobs never refresh | **Fixed for those two cards.** The polled Status card now lags them instead, for up to 15 s (IN-01). |
| ui2 WR-05 overflow at 320 px | **Branch row and meta line fixed.** The PR state-tag fix introduced CR-01. |
| ui2 IN-01 page test imports `app/` | **Fixed.** |
| ui2 IN-02 loose bell regex | **Fixed.** It matches the worker's writer exactly. |
| ui2 IN-04 stale Reviews-requested copy | **Fixed** (via ui1 WR-02). |

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: A long PR title now makes the PR state tag overlap the title (regression from the ui2 WR-05 fix)

**File:** `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx:128`. Also `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.test.tsx:307-308`, which locks the bug in.

**Issue:**
- **What changed.** The state-tag slot went from `flex: none` to `flex: '0 1 auto', minWidth: 0, maxWidth: '60%'`. The title link next to it (`ExternalText`, an inline-flex `<a>` with `min-width: 0`) has its full title width as its flex basis. Flexbox takes the overflow from each item in proportion to `flex-shrink × basis`, so the tag slot now loses part of its width whenever the title overflows the row.
- **Why the tag spills out.** For every state except "Merged into X", the tag inside the slot is a plain AntD Tag: `inline-block`, `nowrap`, `overflow: visible`. Its automatic minimum width is its full content, so it overflows the shrunken slot and paints under or over the title text.
- **Measured.** Headless Chrome, a 288 px card, a 101-character title, real AntD Tag metrics:

  | Layout | Slot width | Tag width | Title link starts at |
  |---|---|---|---|
  | New | 29.3 px | 76.4 px | 37.3 px (39 px of overlap) |
  | Old (`flex: none`) | 76.4 px | 76.4 px | 84.4 px (no overlap) |

- **How often it happens.** Any title wider than the space left in the row triggers it, on desktop as well as at 320 px. Typical "UL-42: …" PR titles are long, so this affects ordinary PR rows, not just edge cases. The "Merged into X" tag does not overlap, because it clips with `overflow: hidden`. It still gets crushed to a few characters next to a long title, even when the merge target is short.
- **The test.** `DevelopmentPanel.test.tsx:308` asserts `slot.style.flex` is not `'none'`, which locks in the regressing value.

**Fix:** keep the slot rigid, and let `max-width` alone cap a long merge-target tag. I measured this version in Chrome: "PR open" keeps 76.4 px, the title starts at 84.4 px, and a 243 px merge tag is capped at 172.8 px (60 %) with an ellipsis.
```tsx
<span style={{ flex: 'none', maxWidth: '60%', display: 'inline-flex' }}>
  <PrStateTag … />
</span>
```
In the test, replace `expect(slot.style.flex).not.toBe('none')` and the `minWidth` assertion with `expect(slot.style.flex).toBe('none')` and `expect(slot.style.maxWidth).toBe('60%')`. Add a case with a long title next to a plain `open` tag to the 320 px visual check at verify time.

## Warnings

### WR-01: The PR badge reads "changes requested" and "CI failing" twice

**File:** `ui/src/entities/GitHub/ui/PrBadge.tsx:68-86`

**Issue:**
- **What a screen reader gets.** The state tag's hidden text already ends with `, changes requested` and `, CI failing` (lines 70-72, per UI-SPEC line 224). The compact `ReviewTag` and `CiTag` rendered next to it now carry their own real hidden text: `Review: changes requested` and `CI checks: failing`. So a screen reader reads "Pull request: open, changes requested, CI failing, Review: changes requested, CI checks: failing".
- **Where.** This is on every board card and ticket-list row where it applies. It also lands in the accessible name of the dnd-kit draggable card.
- **Why it is new.** Before the fix, those labels were `aria-label`s on generic spans, which screen readers mostly ignored. Now they are guaranteed to be read.
- **Tests.** None catches it: `GitHub.test.tsx` checks only the state tag's own hidden text, never the badge's full read-out. The fix report's claim that "the meaning is read once" is untrue for the badge.

**Fix:** hide the two compact tags from assistive tech inside the badge, since the state tag already speaks for them:
```tsx
<GhTag color={s.color} icon={s.icon} label={label} compact>{s.text}</GhTag>
<span aria-hidden="true" style={{ display: 'contents' }}>
  {changesRequested && <ReviewTag state="changes_requested" compact />}
  {ciFailing && <CiTag state="failure" compact />}
</span>
```
Alternatively, give `GhTag` a `silent` prop that drops the `VisuallyHidden` and hides the word. Add a test that the badge's text without its `aria-hidden` subtrees equals exactly `Pull request: open, changes requested, CI failing`.

### WR-02: Focusing an explained tag reads its explanation twice (hidden text plus tooltip `aria-describedby`)

**File:** `ui/src/entities/GitHub/ui/GitHubTags.tsx:77-84`, `:127`, `:218`, `:233`

**Issue:**
- **What happens on focus.** `Explained` uses `trigger={['hover', 'focus']}`. `@rc-component/tooltip` (`es/Tooltip.js:69-72`) clones its child and sets `aria-describedby` to the popup id while the tooltip is open. So when the `tabIndex=0` span takes focus, the tooltip opens inside the same React focus event, and the span gains a description that is the tooltip sentence.
- **Why that repeats.** Commit 22a8eb0 also put that same sentence into the tag's hidden text: `Linked only: doesn't move the ticket. ${title}`, and the same for Revert and "Merged into X". On focus, NVDA and VoiceOver read the name, which includes the sentence, and then the description, which is the sentence again.
- **Worst case.** For "Linked only" that is two sentences read twice. The label text itself also repeats "doesn't move the ticket".

**Fix:** keep only one channel. Either:
- keep the sentence in the hidden text and stop the tooltip from describing the span (render the Tooltip as visual only, or wrap it so the describedby lands on an `aria-hidden` element); or, simpler,
- drop `${why}`, `${title}` and `${REVERT_WHY}` from the hidden `label`, and keep the short meaning ("Linked only: doesn't move the ticket"). The focus tooltip then supplies the explanation as the description.

Update the `GitHubTags.test.tsx` "spoken" assertions to match.

### WR-03: Cancelling the confirm while "Resync all" is running re-enables the button, so two team reconciles can run at once

**File:** `ui/src/features/ResyncGitHub/ResyncAllButton.tsx:33-36, 46, 60`

**Issue:**
- **Why Cancel still works during the run.** AntD 6 `modal.confirm` keeps the Cancel button ("Not now") and Esc active while `onOk`'s promise is pending. `ActionButton` tracks loading per button (`_util/ActionButton.js:25`), and `ConfirmDialog` never disables Cancel.
- **What the guard does then.** Both paths call `onCancel` (`confirm.js:56-58` with `triggerCancel`), which is `release`. That clears `busyRef` and re-enables the button while the first `POST /github/resync` (up to the 40 s budget) is still in flight.
- **Result.**
  - The lead can confirm a second run, which is exactly the "two concurrent team reconciles" that ui1 IN-05 set out to prevent.
  - The two runs also race on the result. The second run's `onStart` clears the card, then the first run's `onResult` writes its outcome, and then the second overwrites it. Which result stays on screen depends on response order.
  - The later `.finally(release)` from run 1 fires while run 2 is still in flight, so it re-enables the button during run 2 as well.
- **Tests.** The new tests cover a double click and a click during the run, never a cancel during the run.

**Fix:** only a cancel before the run may release the guard. Release from the run itself, and only for the run that is current:
```ts
const runningRef = useRef(false)
const run = () => {
  runningRef.current = true
  onStart?.()
  return resync({ resyncRequest: {} }).unwrap().then(onResult)
    .catch((e: unknown) => { message.error(errorMessage(getErrorCode(e))) })
    .finally(() => { runningRef.current = false; release() })
}
// …
onCancel: () => { if (!runningRef.current) release() },
```
Or pass `cancelButtonProps` / `keyboard: false` through `modal.update` once the run starts. Add a test: confirm, click "Not now" (or press Esc) before the server answers, and expect the button to stay disabled and `posts()` to stay at 1.

## Info

### IN-01: The polled Status card now lags the focus-refetched Deliveries card by up to 15 s

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:29`

**Issue:** `skipPollingIfUnfocused` skips polls while the tab is in the background, and RTK does not poll immediately on refocus. The next poll comes on the following interval tick. In the D-09 ping check (go to GitHub, press ping, come back), Recent deliveries now shows the ping right away. The Status card keeps saying "Webhook: on. No deliveries yet. Send a ping…" for up to 15 s. That is the R1 contradiction in reverse, though it is now bounded.

**Fix:** `const POLLING = { pollingInterval: 15000, skipPollingIfUnfocused: true, refetchOnFocus: true } as const`.

### IN-02: The worker live region unmounts on a failed poll, so a state change across an error is never announced

**File:** `ui/src/widgets/GitHubStatus/StatusCard.tsx:115, 161-174`

**Issue:** The `VisuallyHidden aria-live` span lives inside `Lines`, which is replaced by the error Alert when a poll fails (`isError` is checked before `data`). When polling recovers, the region is created already holding its text. Screen readers generally do not announce a live region that is inserted with its content. So a change such as healthy → not running that happens across a transient API error (a deploy, for example) is silent.

**Fix:** render the live span in `StatusCard` itself, outside the `isError` / `data` branching, fed from the last known `status`. Or keep showing `Lines` from the cached `data` with an inline error, rather than swapping the whole body.

### IN-03: The explanation tooltips cannot be dismissed with Esc

**File:** `ui/src/entities/GitHub/ui/GitHubTags.tsx:77-84`

**Issue:** The focus-triggered tooltip now covers nearby content while a keyboard user tabs through the Development panel. AntD Tooltip has no Esc dismissal, so WCAG 1.4.13 (content on hover or focus must be dismissible) is not met.

**Fix:** control `open` and close it on `onKeyDown` Escape in `Explained`. Or accept this and record the decision.

### IN-04: The UI-SPEC still describes the old accessibility model and lacks the new copy

**File:** `.planning/phases/04-github-automation-and-background-worker/04-UI-SPEC.md:224, 370, 421, 424`

**Issue:**
- The spec still says the meaning is in the state tag's `aria-label`, and that "the worker line is `aria-live`".
- The code now uses visually hidden text, focusable explained tags and a separate state-word live region.
- The incomplete-resync sentence and the "last run hit an error" line are still missing. The fix report lists the copy follow-ups but not the accessibility-model changes.

**Fix:** update those rows when the copy follow-ups are applied, so that verification checks against the shipped contract.

### IN-05: `pr_not_found` copy has no UI caller and is not in the UI-SPEC

**File:** `ui/src/shared/api/getErrorCode.ts:57-58`

**Issue:** The surface-lane fix added this line for the MCP-only `link_pr` error (`api/src/core/errors.py:25`). No UI flow can receive it today, and the UI-SPEC error-copy table does not list it.

**Fix:** keep it if a link-PR UI is planned. Either way, add it to the UI-SPEC copy table so the "one static line per server code" rule stays checkable.

---

_Reviewed: 2026-11-08_
_Reviewer: Claude (gsd-code-reviewer), R2 UI lane_
_Depth: standard_
