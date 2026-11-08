---
phase: 04-github-automation-and-background-worker
lane: ui (R2)
fixed_at: 2026-11-08T03:05:00Z
review_path: .planning/phases/04-github-automation-and-background-worker/04-REVIEW-R2-ui.md
iteration: 2
findings_in_scope: 6
fixed: 6
skipped: 0
deferred_info: 3
status: all_fixed
---

# Phase 4: Code Review Fix Report (R2, UI lane)

**Fixed at:** 2026-11-08
**Source review:** `04-REVIEW-R2-ui.md`
**Scope:** every Critical and Warning finding (CR-01, WR-01, WR-02, WR-03) plus Info IN-01 and IN-04. Only `ui/src` and `04-UI-SPEC.md` were edited; `api/` was not touched.

**Summary:**
- Findings in scope: 6
- Fixed: 6. Each has a regression test, except IN-04, which is a docs change.
- Deferred Info: IN-02, IN-03, IN-05. IN-05's copy is now in the UI-SPEC through IN-04.

**Where verification ran:** the main checkout, directly on `main`. No worktree was used, as the orchestrator instructed. The full gates passed after the last code commit: `npm --prefix ui test` (81 files, 930 tests), `npm --prefix ui run build` (tsc -b + vite build; only the existing chunk-size warning) and `npm --prefix ui run lint` (clean). Each new regression test was also checked to fail with its fix reverted in place, then the file was restored from a scratch copy.

## Fixed Issues

### CR-01: A long PR title made the PR state tag overlap the title

**Files modified:** `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx`, `ui/src/widgets/DevelopmentPanel/DevelopmentPanel.test.tsx`
**Commit:** bc7f047
**Applied fix:** The state-tag slot is now `{ flex: 'none', maxWidth: '60%', display: 'inline-flex' }`, which is the layout the reviewer measured in headless Chrome. "PR open" keeps its 76.4 px and the title starts at 84.4 px. A 243 px merge tag is capped at 172.8 px with an ellipsis. The comment explains why the slot must not shrink.
**Test:** The assertion at `DevelopmentPanel.test.tsx:308` that locked the bug in (`flex` not `'none'`, `minWidth: 0px`) now checks `flexShrink === '0'`, `flexGrow === '0'` and `maxWidth === '60%'`. jsdom stores `flex: none` as `0 0 auto`, so it checks the longhands. A new case, "keeps a plain PR open tag rigid next to a long title", fails on the old `0 1 auto` value. jsdom does no layout, so the 320 px visual check should still include a long title next to a plain `open` tag when the phase is verified.

### WR-01: The PR badge read "changes requested" and "CI failing" twice

**Files modified:** `ui/src/entities/GitHub/ui/PrBadge.tsx`, `ui/src/entities/GitHub/GitHub.test.tsx`
**Commit:** 5b063be
**Applied fix:** The compact `ReviewTag` and `CiTag` in the badge each sit in their own `aria-hidden` span. A separate span for each keeps its own `Space` item, so the gap between the tags stays. The state tag's hidden text is now the only thing a screen reader reads, and that includes the dnd-kit card's accessible name.
**Test:** "reads the whole badge once": the badge's text, with every `aria-hidden` subtree removed, is exactly `Pull request: open, changes requested, CI failing`.

### WR-02: Focusing an explained tag read its explanation twice

**Files modified:** `ui/src/entities/GitHub/ui/GitHubTags.tsx`, `ui/src/entities/GitHub/ui/GitHubTags.test.tsx`
**Commit:** b9cd2b6
**Applied fix:** The review offered two options. I took the first: keep the sentence in the hidden text and make the tooltip visual only. That way the explanation is still read in browse mode, where the tooltip never opens. The second option (drop the sentence and rely on the focus description) would lose it there.
- `Explained` now uses a small `FocusTarget` span. It takes the Trigger's ref and handlers but drops the `aria-describedby` that `@rc-component/tooltip` 1.4.0 sets on its child while the tooltip is open.
- The hidden labels no longer repeat themselves: `Linked only. {sentence}`, `Revert. {sentence}`, `Pull request: merged into X, not main, so the ticket stays in review.`

**Test:** The "spoken" assertions match the new labels. The merge-elsewhere test and each explained-tag case now focus the wrapper, wait for the tooltip, and assert there is no `aria-describedby`. All four fail with the prop let through.

### WR-03: Cancelling the confirm during "Resync all" re-enabled the button

**Files modified:** `ui/src/features/ResyncGitHub/ResyncAllButton.tsx`, `ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx`
**Commit:** 50a7c79
**Applied fix:** A `runningRef` is set from OK until the server answers. `onCancel` releases the guard only when no run is in flight. During a run, "Not now" or Esc only closes the confirm, and the run's own `finally` releases the guard. Only one run can be in flight, so the result race and run 1's late release while run 2 is in flight can no longer happen.
**Test:** "stays disabled after Not now / Esc during an in-flight run, until that run answers". It confirms, cancels before the server answers, and checks that the button stays disabled, a further click sends nothing, `posts()` stays at 1, and the button re-enables after the answer. Both cases fail without the fix.

### IN-01: The polled Status card lagged the focus-refetched Deliveries card

**Files modified:** `ui/src/widgets/GitHubStatus/StatusCard.tsx`, `ui/src/pages/GitHubPage/GitHubPage.test.tsx`
**Commit:** fd5932c
**Applied fix:** `POLLING` now includes `refetchOnFocus: true`.
**Test:** The polling-options test expects `refetchOnFocus: true`. The D-09 ping test now checks both cards: after `onFocus`, Recent deliveries shows the ping and the webhook line reads `Webhook: on. Last delivery {time} (ping).` It fails without the option.

### IN-04: The UI-SPEC described the old accessibility model and lacked the new copy

**Files modified:** `.planning/phases/04-github-automation-and-background-worker/04-UI-SPEC.md`
**Commit:** b44399c
**Applied fix:**
- **PR badge table and Contract 2:** they now describe the visually hidden text instead of an `aria-label`, and say the compact tags are `aria-hidden`.
- **Explained tags:** a new Development-panel row gives their screen-reader text and the visual-only focus tooltip.
- **Contract 9 accessibility notes:** they now cover hidden text, the focusable explained tags, and the separate hidden live region for the worker state word.
- **New copy:**
  - Worker line: `Worker: last seen 4 s ago, but its last run hit an error. GitHub updates may be delayed.` It applies when `last_tick_ok === false`; `null` stays healthy.
  - Incomplete resync: `It stopped before checking every ticket; the nightly resync finishes the rest, or run it again.` It is appended to the n-checked result, and stands alone when 0 tickets were checked. Both are warnings.
  - Cancel during a run: a new rule row in the Resync section.
  - PR row line 1: the rigid, 60 %-capped state-tag slot.
- **Error-code table:** added `github_rate_limited`, `invalid_pr_url` and `pr_not_found`, the last two marked as MCP-only today. The U33 list matches. The polling rule notes `refetchOnFocus`, and the coverage rows no longer say `aria-label`.

## Deferred Info

These were out of scope for this pass and stay open:

### IN-02: The worker live region unmounts on a failed poll
`ui/src/widgets/GitHubStatus/StatusCard.tsx`. The hidden `aria-live` span lives inside `Lines`, which the error Alert replaces. A state change that happens across a transient API error is therefore not announced. Suggested fix: render the live span in `StatusCard` itself from the last known status, or keep `Lines` from cached data with an inline error.

### IN-03: The explanation tooltips cannot be dismissed with Esc
`ui/src/entities/GitHub/ui/GitHubTags.tsx` (`Explained`). This fails WCAG 1.4.13 (content on hover or focus must be dismissible). Suggested fix: control `open` and close on Escape in `Explained`, or record an accepted decision. The WR-02 `FocusTarget` is a natural place to add the `onKeyDown`.

### IN-05: `pr_not_found` copy has no UI caller
`ui/src/shared/api/getErrorCode.ts`. The line is kept and is now listed in the UI-SPEC error-copy table (IN-04), marked as MCP-only today. No code change.

---

_Fixed: 2026-11-08_
_Fixer: Claude (gsd-code-fixer), R2 UI lane_
_Iteration: 2_
