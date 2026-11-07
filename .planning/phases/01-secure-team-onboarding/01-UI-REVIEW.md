# Phase 1 — UI Review

**Audited:** 2026-11-06
**Baseline:** 01-UI-SPEC.md (approved, Revision 1)
**Screenshots:** not captured (code-only audit as instructed; no dev server started). Visual evidence for 375px, 320px and dark theme is taken from 01-UAT.md test 18.
**Interaction captures:** off (workflow.ui_interaction_capture is false). All interaction findings below come from reading the code.

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Every contract string matches. Legacy toasts in the rewritten SettingsPage ("Failed to save color", "Nothing to save") break the voice rules. |
| 2. Visuals | 3/4 | The focal points are as specified. The Header user-menu trigger is a bare `Space` with no button role or tab stop, and Settings has four primary buttons. |
| 3. Color | 4/4 | No raw hex. Tokens and presets throughout. The accent and danger colors appear only where the contract reserves them. |
| 4. Typography | 3/4 | Sizes and weights are on the contract. Two places hard-code `fontSize: 12` instead of `token.fontSizeSM`. |
| 5. Spacing | 3/4 | On-scale values everywhere, but Settings cards use `size="small"` (12px body padding), which is off the declared scale and breaks the "Card body 24px" rule. |
| 6. Experience Design | 3/4 | Full state coverage and a solid one-time secret lifecycle. Reactivate has no in-flight guard, and the table overlay spinner runs on every background refetch. |

**Overall: 19/24**

---

## Top 3 Priority Fixes

1. **The Header user-menu trigger can't be reached by keyboard** (`ui/src/widgets/Header/Header.tsx`, the `<Space style={{ cursor: 'pointer' }}>` trigger). Keyboard and screen-reader users can't open Settings or Log out from the header, and the Phase-1 role label sits in that menu. Fix: make the trigger a `<Button type="text">` (or add `role="button" tabIndex={0}` and an `aria-label="Account menu for {name}"`), and add `trigger={['click']}` so it matches the row-actions dropdown. (WARNING)
2. **Reactivate has no loading state or double-submit guard** (`ui/src/features/UserAdminActions/UserAdminActions.tsx`, `reactivate`). Nothing shows while the request runs, and a second click on the menu fires a second mutation. Fix: track `isLoading` from `useReactivateUserMutation`, disable the menu item (or the trigger button) while it runs, and return early if it is already running. (WARNING)
3. **Settings cards are `size="small"`, so their body padding is 12px** (`ui/src/pages/SettingsPage/SettingsPage.tsx`, every `Card ... size="small"`, lines ~157-255). This uses the 12px value that the spec dropped (D25) and contradicts "Card body 24px". The new Change password card adds one more of these. Fix: drop `size="small"` from the cards in this rewritten file, or log a spec exception that accepts AntD's small-card padding. (WARNING)

Further recommendations (see the pillars below): replace the hard-coded `fontSize: 12` with a token, rewrite the legacy Settings toasts, turn the Table overlay off for background refetches, and reduce the competing primary buttons in Settings.

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)

These match the contract word for word: the Create-account modal (labels, placeholders, extras, and validation copy), the reveal titles and Alerts, all five `modal.confirm` dialogs (titles, content, OK labels), the success toasts, the forced-page and Settings change-password copy for both modes, the 403 Result, the three Login banners, and the whole `getErrorCode` map (`ui/src/shared/api/getErrorCode.ts`). The `password_reused` wording depends on the mode, as specified (`ChangePasswordForm.tsx`, `copy.reused`).

- WARNING: `SettingsPage.tsx` `saveAvatarColor` uses `message.error('Failed to save color')`. This file was rewritten in this phase. The string ignores the "Couldn't …" voice and skips `errorMessage(getErrorCode(e))`, so a `forbidden` or network error gets a vague message. Fix: `message.error(errorMessage(getErrorCode(e)))`, or "Couldn't save the color. Try again."
- WARNING: `SettingsPage.tsx` `message.info('Nothing to save')`, "Avatar color saved" and the bare **Save** button label are legacy strings that don't follow the contract's sentence-plus-period style. Fix: "Nothing changed." and **Save color**.
- Minor: `UsersPage.tsx` adds a "Couldn't refresh users." warning Alert that is not in the contract. It is a sensible addition (WR-UI-03), but it should go into UI-SPEC so the contract stays the source of truth.
- Minor: `getErrorCode.ts` maps `account_deactivated` → "Your account is deactivated." with no body. That works on the Login error slot, but it is shorter than the banner copy. Check that the LoginForm error path uses the full banner text.

### Pillar 2: Visuals (3/4)

- The focal points are as specified. The Users page has a single primary button, **Create account**, in the title row (`UsersPage.tsx`). The reveal value is 16px/600 monospace in a full-width box with copy buttons under it (`OneTimeSecret.tsx`). The forced page has a large block **Set password** button with a muted link under it (`ChangePasswordPage.tsx`).
- The icon-only row trigger has `aria-label={`Actions for ${name}`}` (`UserAdminActions.tsx`). Good.
- WARNING: the Header user-menu trigger is a non-focusable `Space` with a pointer cursor (`Header.tsx`). It has no accessible name and no tab stop. This is fix #1.
- WARNING: Settings has four primary buttons at once: Save (avatar), Save profile, Change password and Issue token. The spec's focal-point rule says the Change password card "adds no second accent", and each card does keep one, but the page as a whole has no single anchor. Consider making Save profile and Save color default buttons.
- Minor: the secret box uses `aria-label` on a plain `div`, and the label is already visible text above it. Use `<Text id>` with `aria-labelledby`, or a read-only `Input`, so screen readers announce the value as a field.
- Out of scope: the app shell overflows at 375px. It was already filed as backlog todo `2026-11-07-responsive-app-shell.md` (UAT test 18).

### Pillar 3: Color (4/4)

- The changed files contain no raw hex. The only hex match is in a test fixture (`SettingsPage.test.tsx:144`). LoginPage and ChangePasswordPage use `token.colorBgLayout`, so the old `#f5f5f5` is gone and dark mode works (confirmed in UAT 18).
- Accent: the primary buttons are exactly the contract list. Reset password and the role confirms use the default primary OK. Only Deactivate is `danger`, both on the menu item and on the confirm OK.
- Tags: lead is `purple` (`RoleTag.tsx`), member and deactivated are neutral, active is `success`, temp password is `warning`. They match the contract.
- `OneTimeSecret` reads `colorBorder`, `colorFillQuaternary` and `borderRadius` from `theme.useToken()`.
- Note (pre-existing, out of scope): the Sidebar logo uses `colorPrimary` text and `fontWeight: 'bold'`.

### Pillar 4: Typography (3/4)

- Sizes in use: 12 (helper text and extras), 14 (body), 16 (secret, modal titles, Header app name), 24 (`Title level={3}`). Weights: 400 and 600 (`strong` and `fontWeight: 600`). There is no 700 in the new code. This matches the contract.
- WARNING: `UsersPage.tsx:47` (" (you)") and `SettingsPage.tsx:200` (the roles helper) hard-code `fontSize: 12`. ChangePasswordPage correctly uses `token.fontSizeSM`. Use `token.fontSizeSM` everywhere so the files are consistent and follow any future token change.
- Minor: the Header app name is `fontSize: 16` as a literal (existing code, but the file was touched). Use `token.fontSizeLG`.

### Pillar 5: Spacing (3/4)

- The new code uses only {4, 8, 16, 24, 48}. Specifically: the title row → table is 16, the Alert → content gaps are 16, the copy buttons sit 8px below the value, the tag pair is 4, the forced-page padding is 24, the Result paddingTop is 48, the Settings helper → control gaps are now 8 (the old 12 is gone) and the card stack is 16.
- WARNING: every Settings `Card` is `size="small"`, and AntD renders small cards with 12px body padding (`paddingSM`). That is the dropped 12px token, and it contradicts "Card body 24px" in the spacing table. This is fix #3.
- Minor: `OneTimeSecret.tsx` puts the label 4px above the value box (`marginBottom: 4`). The box is a form-like control, but this follows the xs token rather than the 8px "helper text → control" rule. Consider 8.
- Minor: `ChangePasswordForm.tsx` gives the submit `Form.Item` an 8px bottom margin in forced mode. That is intentional for the gap to the Log out link and is on the scale.

### Pillar 6: Experience Design (3/4)

State coverage against the UI Considerations table:
- Users: loading (`Table loading`), first-load error with Retry, a stale-data warning on a failed refetch, the onboarding Alert at one active user, the last-lead disabled items with a Tooltip, active-then-name sorting, and ellipsis with `scroll.x 720`. All are present.
- Create: a double-submit guard (`submitting` ref), the modal can't be dismissed while the request runs, field errors for `username_taken`/`username_invalid`, the trimmed value is submitted, the mutation cache is reset after a single read, and the reveal can't be dismissed (`closable`/`maskClosable`/`keyboard` set to false, plus `destroyOnHidden`).
- Reset: confirm → reveal, with the reveal kept mounted across refetches (WR-UI-03).
- Change password: D-13 rules run in order with `validateFirst`, server codes map to field errors, the token is swapped in on success, and the mutation cache is reset.
- Guards: `AuthGuard` sends a forced change in both directions and keeps `from`. `RequireLead` shows the 403 in place. The Sidebar Users item is gated on `selectIsLead`.

Findings:
- WARNING: `reactivate` in `UserAdminActions.tsx` runs with no loading state and no guard. This is fix #2.
- WARNING: `UsersPage.tsx` passes `loading={isFetching}`, so the full-table spinner overlay shows on every background refetch (after each role, deactivate or reactivate mutation invalidates the tag). Use `loading={isLoading}`, or show `isFetching` as a subtle indicator only.
- WARNING: the Header dropdown uses the default hover trigger and can't be reached by keyboard (fix #1). On touch devices, hover-only menus behave inconsistently.
- Minor: the menu items disabled for the last lead wrap their label in a `Tooltip` on a `span`. In some AntD versions a disabled menu item has pointer-events quirks. UAT confirmed the tooltip shows, so this is low risk. Keep it covered by a test.
- Minor: a lead's own row with `isLastLead` true shows one disabled **Make member** item and nothing else. That is correct, but you need two clicks to learn that nothing can be done. This is acceptable.

---

## Registry Safety

shadcn is not initialized, and no third-party registries are declared. The registry audit was skipped.

---

## Files Audited

- ui/src/shared/ui/OneTimeSecret/OneTimeSecret.tsx
- ui/src/features/UserForm/UserForm.tsx
- ui/src/features/UserAdminActions/UserAdminActions.tsx
- ui/src/features/ChangePassword/ChangePasswordForm.tsx
- ui/src/features/Logout/useLogout.ts (existence only)
- ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
- ui/src/pages/UsersPage/UsersPage.tsx
- ui/src/pages/SettingsPage/SettingsPage.tsx
- ui/src/pages/LoginPage/LoginPage.tsx
- ui/src/features/AuthByCredentials/LoginForm.tsx (grep only)
- ui/src/app/providers/router/RequireLead.tsx
- ui/src/app/providers/router/AuthGuard.tsx (grep for redirects)
- ui/src/widgets/Header/Header.tsx
- ui/src/widgets/Sidebar/Sidebar.tsx (grep for gating)
- ui/src/entities/User/ui/RoleTag/RoleTag.tsx
- ui/src/shared/api/getErrorCode.ts
- .planning/phases/01-secure-team-onboarding/01-UI-SPEC.md, 01-UAT.md
