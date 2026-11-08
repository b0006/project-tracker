# Phase 04 — UI Review

**Audited:** 2026-11-08
**Baseline:** 04-UI-SPEC.md (approved, R2-updated)
**Screenshots:** not captured (no dev server; code-only audit). The orchestrator's real-browser check of the production images covered 0 CSP violations, no side-scroll at 320 px on Users, /github and Team, and no overflow or tag overlap in the Development panel.
**Interaction captures:** off (workflow.ui_interaction_capture is false)

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 4/4 | Spot-checked contract strings (errors, empties, confirm, status lines) match verbatim |
| 2. Visuals | 3/4 | Focal points and the single primary per page hold. Explanation tooltips can't be dismissed with Esc (WCAG 1.4.13) |
| 3. Color | 4/4 | No raw hex or rgb in phase files. Exactly the 3 declared primaries. Status colors via tokens |
| 4. Typography | 4/4 | No literal font sizes or weights. 12 px goes through `token.fontSizeSM`, and the Users page literal was migrated |
| 5. Spacing | 3/4 | Every value is on the scale {4, 8, 16}, but there are hand-written `marginBottom: 16` literals and one off-contract small reload button |
| 6. Experience Design | 3/4 | Loading, error and empty states are complete. The worker live region unmounts on a failed poll (IN-02 is still open) |

**Overall: 21/24**

---

## Top 3 Priority Fixes

1. **WARNING: Explained-tag tooltips can't be dismissed with Esc** (`ui/src/entities/GitHub/ui/GitHubTags.tsx`, `Explained` / `FocusTarget`, deferred IN-03). This fails WCAG 1.4.13: a keyboard user who focuses `Linked only`, `Revert` or `Merged into X` can't hide the tooltip covering nearby rows. Fix: control `open` in `Explained` and add an `onKeyDown` on `FocusTarget` that closes on `Escape`.
2. **WARNING: The worker `aria-live` region unmounts when a status poll fails** (`ui/src/widgets/GitHubStatus/StatusCard.tsx:121`, inside `Lines`, which the error Alert at line 168 replaces; deferred IN-02). A worker state change across a transient error is never announced, and remounting a live region resets it. Fix: hoist the `VisuallyHidden aria-live` span into `StatusCard` itself and drive it from the last known status. Or keep rendering `Lines` from cached `data` with an inline error Alert above it.
3. **WARNING: Spacing literals and a size mismatch.** The `marginBottom: 16` literals in the GitHub page cards (3 occurrences: the grep shows lines 136, 165 and 176 in phase files) should use `token.margin`, per the "never write by hand" rule the spec applies to 12. Separately, the **Reload unmapped accounts** button is `size="small"` (`ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx:116`), while every other reload action is the default 32 px. Fix: use the token, and drop `size="small"` so the touch height matches the other Alert actions.

---

## Detailed Findings

### Pillar 1: Copywriting (4/4)
- The error titles match the contract: `DevelopmentPanel.tsx:230`, `StatusCard.tsx:172`, `UnmappedAccountsPanel.tsx:114` and `DeliveriesCard.tsx:113`.
- The empty states match: `DevelopmentPanel.tsx:243` ("No branches or pull requests yet"), `WaitingForReviewPanel.tsx:38`, `ReviewsRequestedPanel.tsx:35` (handle-aware) and `DeliveriesCard.tsx:122`.
- The Resync-all confirm uses `Not now` (`ResyncAllButton.tsx:66`). The status lines in `StatusCard.tsx:95-150` are word-for-word the spec, including the `plural()` queue copy.
- WARNING (minor): `JobsCard.tsx:130` uses "Couldn't load the scheduled jobs.", and the DeliveriesCard error title isn't in the spec tables. Both are reasonable additions, but they should be added to UI-SPEC so the contract stays complete.
- I didn't grep the generic labels (Submit/OK) separately. The spot-check found none in the phase files.

### Pillar 2: Visuals (3/4)
- The GitHub tags follow the outlined + icon + word rule. Color is never the only cue: the status lines on `/github` pair an icon with words (`Line` in StatusCard).
- The R2 CR-01 fix (a rigid state-tag slot capped at 60 %) is in place, and the orchestrator confirmed it in a browser.
- WARNING: the Esc-dismiss gap (Fix 1) is the remaining visual-interaction defect.

### Pillar 3: Color (4/4)
- Hex and `rgb(` grep over all phase UI files: 0 hits.
- `type="primary"`: 3 uses, exactly the contract set (`ResyncAllButton.tsx:76`, `GitHubHandleModal.tsx:130`, `UsersPage.tsx:140`). No primary in the Development panel, the unmapped prompt, Team or My work.
- Status lines use `token.colorSuccess`, `colorError` and `colorTextSecondary`. The queue line turns red only when `failed > 0`.

### Pillar 4: Typography (4/4)
- `fontSize:` with a numeric literal: 0 hits. Every 12 px use is `token.fontSizeSM` (UsersPage 55/91/190, DevelopmentPanel 97/157/186, PrRow 67).
- No `fontWeight` literals. The 600 weight comes only from AntD `Text strong`, Card titles and Title.

### Pillar 5: Spacing (3/4)
- The `gap` values seen are 4, 8 and 16 only, all on the declared scale. The `margin: 0` and `padding: 0` values are resets.
- WARNING: the `marginBottom: 16` literals (3 occurrences) and the small reload button (Fix 3).

### Pillar 6: Experience Design (3/4)
- Every card has Skeleton, error Alert + reload, and empty states. The Development panel uses `Card size="small"` per the exception.
- The phone touch rule is implemented through `Grid.useBreakpoint()` (`MapGitHubAccount.tsx:87`, `ResyncTicketButton.tsx:41`, `UnmappedAccountsPanel.tsx:44`).
- The single-flight Resync-all guard is fixed (R2 WR-03). The badge reads once (WR-01), and the explained tags are not double-announced (WR-02).
- The live region carries only the state word (`StatusCard.tsx:58-84`: not running / running with errors / healthy / may have stopped), as the contract requires.
- WARNING: IN-02, the live region unmounts on error (Fix 2).
- WARNING: IN-03, Esc dismiss (Fix 1).

---

## Files Audited
ui/src/widgets/DevelopmentPanel/DevelopmentPanel.tsx, ui/src/entities/GitHub/ui/{GitHubTags,PrBadge,PrRow,InviteOutcomeAlert}.tsx, ui/src/features/ResyncGitHub/{ResyncAllButton,ResyncTicketButton}.tsx, ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx, ui/src/features/UserAdminActions/GitHubHandleModal.tsx, ui/src/widgets/GitHubStatus/{StatusCard,JobsCard,DeliveriesCard,ResyncCard}.tsx, ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx, ui/src/pages/GitHubPage/GitHubPage.tsx, ui/src/pages/UsersPage/UsersPage.tsx, ui/src/widgets/TeamView/{PersonCard,WaitingForReviewPanel}.tsx, ui/src/widgets/MyWork/ReviewsRequestedPanel.tsx

---

## Fixes applied

2026-11-08. Gates run in the main checkout after the last code fix: `npm --prefix ui test` (81 files, 937 tests), `npm --prefix ui run build` and `npm --prefix ui run lint`, all green.

| Fix | Change | Commit |
|-----|--------|--------|
| 1. Esc dismiss on explained tags (IN-03, WCAG 1.4.13) | No component change needed. AntD 6.3.6's trigger already closes the topmost open popup on Esc, through the window Esc stack in `@rc-component/portal`, on focus and on hover. The audit's premise doesn't hold for the installed version. Regression tests in `GitHubTags.test.tsx` now pin it for `Linked only`, `Revert` and `Merged into` (focus stays, the R2 rules hold: no `aria-describedby`, the sentence read once), and a note on `Explained` says to keep it if `open` is ever controlled | `16458a0` |
| 2. Worker live region survives a failed poll (IN-02) | The `aria-live` span moved from `Lines` into `StatusCard`, above the error / lines switch, and reads the state word from RTK's last successful `data` (`workerState`). A state change across an error is announced by the same region. An age-only change still announces nothing (ui2 WR-03). Tests in `GitHubPage.test.tsx` | `39fbff0` |
| 3. Spacing tokens + reload size | The 3 `marginBottom: 16` on the Users page now use `token.margin`. The unmapped card and its error Alert used `token.marginMD`, which is 20 px and off the scale (this audit missed it); they now use `token.margin`. **Reload unmapped accounts** is now the default 32 px size. Tests in `UsersPage.test.tsx` and `UnmappedAccountsPanel.test.tsx` | `bd09c49` |
| Minor: copy contract | Added `Couldn't load the scheduled jobs.` / `Couldn't load recent deliveries.` and their reload actions to the GitHub page table in `04-UI-SPEC.md` | `ad6272a` |
