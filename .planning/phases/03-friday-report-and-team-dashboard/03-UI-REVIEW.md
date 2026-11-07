# Phase 3 — UI Review

**Audited:** 2026-11-07
**Baseline:** 03-UI-SPEC.md (approved 2026-11-07)
**Screenshots:** not captured (code-only audit by request; no dev server). Layout evidence is cited from 03-UAT.md tests 7–13.
**Interaction captures:** off (code-only audit; interaction findings are code-derived or cited from 03-UAT.md)

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Spec copy reproduced almost verbatim; bell and comment timestamps skip the spec's timestamp format, and comment edit keeps generic Save/Cancel |
| 2. Visuals | 3/4 | Focal points match the contract (one primary per screen); icon-only edit/delete buttons in CommentsFeed have no accessible name |
| 3. Color | 2/4 | Raw `#f0f0f0` border (CommentsFeed) and raw `rgba(250,219,20,0.10)` unread fill (NotificationsPanel, rewritten this phase) break the "no raw hex" rule and dark mode |
| 4. Typography | 3/4 | Literal `fontSize: 12` (2 sites) and a hand-rolled 16/600 span instead of tokens/Title |
| 5. Spacing | 3/4 | Off-scale 12 / 6 values in four places (gap 12, padding 12 x2, marginTop 6) |
| 6. Experience Design | 3/4 | Excellent state coverage (UAT 2–13 pass); minor a11y gaps on the notification row and comment actions |

**Overall: 17/24**

---

## Top 3 Priority Fixes

1. **Raw colors in two touched surfaces** (WARNING) — in dark mode the comment card border (`#f0f0f0`) is a bright line on `#2e2e2e`, and the yellow unread tint ignores the theme — replace `ui/src/widgets/CommentsFeed/CommentsFeed.tsx:85` with `border: 1px solid ${token.colorBorderSecondary}`, `borderRadius: token.borderRadius`; replace `NotificationsPanel.tsx:69` with `token.colorWarningBg` (or `colorPrimaryBg`).
2. **Icon-only comment actions lack names** (WARNING) — screen readers announce "button" for Edit and Delete next to every comment (`CommentsFeed.tsx:96,98`) — add `aria-label="Edit comment"` / `aria-label="Delete comment"` (plus Tooltip).
3. **Literal type and spacing values** (WARNING) — `fontSize: 12` at `TeamReportPage.tsx:59` and `CommentsFeed.tsx:90` (spec: "Always `token.fontSizeSM`, never the literal 12"); `<span style={{fontSize:16,fontWeight:600}}>` at `TeamReportPage.tsx:194` instead of `token.fontSizeLG`; `gap={12}` at `TeamReportPage.tsx:216` → 16; `padding: 12` at `NotificationsPanel.tsx:70` and `CommentsFeed.tsx:85` → 16 (or 8px 16px); `marginTop: 6` at `MarkdownEditor.tsx:185` → 8.

Further recommendations (WARNING, lower priority):
4. Bell rows use `new Date(n.created_at).toLocaleString()` (`NotificationsPanel.tsx:88`), as does the comment header (`CommentsFeed.tsx:91`); use `formatTimestamp` for the spec's `Fri, Nov 13, 16:20` / `16:20` format.
5. Notification row is `role="button"` but only reacts to Enter (`NotificationsPanel.tsx:73-75`); add Space for button semantics.
6. Comment edit footer reads **Save** / **Cancel** (`CommentsFeed.tsx:106-107`); prefer **Save comment** / **Discard changes**.
7. `<Tag color="blue">` on the key in the bell (`NotificationsPanel.tsx:81`) is accent-adjacent decoration; the spec reserves accent for buttons/links/selection. Consider `TicketKey` or a neutral tag.
8. `CommentsFeed.tsx:40` uses `Space direction="vertical"` — contract rule is `Space orientation` (AntD 6 deprecation).

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)
- Verified against spec copy: My work title, "New ticket" (default), report card sentences via `reportStatusCopy`; Regenerate confirm "Rebuild the draft from this week's activity?" / **Rebuild draft** / **Keep my text** (`ReportEditor.tsx:278-283`); save status `Saving…` / `Saved {time}` (`:92-94`); submitted line incl. version ≥ 2 and edited-after-submit text (`:117-119`); team report "Not submitted yet:", "Draft started / No draft yet", "Everyone on the roster has submitted.", empty roster, pluralized missing helper with correct hasn't/haven't (`TeamReportPage.tsx:59-110,217-221`); comment placeholder and `@name notifies…` helper (`CommentForm.tsx:42,45`); `No teammate matches “{query}”.` (`MarkdownEditor.tsx:171`). UAT tests 3–5, 7, 10 confirm the copy rendered.
- Additions beyond the contract are sensible and voice-consistent (invalid future week Alert, `not_found` Empty in TeamReportPage).
- WARNING: non-spec timestamp formatting in the bell and comment headers (fix 4); generic Save/Cancel in comment edit (fix 6).

### Pillar 2: Visuals (3/4)
- Focal points follow Interaction Contract 0: My work header button demoted to default (`MyWorkPage.tsx:30`), report card primary only while not submitted (`ReportStatusCard.tsx:56`); primaries elsewhere only on Submit (modal), Copy team report, CommentForm submit.
- Page titles `Title level={3}`, section headings `level={5}` with `id` for `aria-labelledby` (`ReportEditor.tsx:380`).
- Layout at 1280/768/375/320 verified in UAT 12 (no horizontal scroll, Drawer nav, long Russian name ellipsizes, 8-ticket card without inner scroll); UAT 7–9 confirm card structure.
- WARNING: icon-only Edit/Delete buttons without `aria-label` (`CommentsFeed.tsx:96,98`). The phase's own icon buttons (mark-read, nav toggle) are labelled.

### Pillar 3: Color (2/4)
- Good: Free/Stuck/progress use spec presets, accent kept off Regenerate/Create drafts/Take; success-colored icon for "Everyone submitted" via `token.colorSuccess`.
- WARNING: `#f0f0f0` hardcoded (`CommentsFeed.tsx:85`) — a file this phase touched; wrong in dark theme.
- WARNING: `rgba(250, 219, 20, 0.10)` unread background in the rewritten `NotificationsPanel` row (`:69`) — raw color in new code, which the spec forbids ("No raw hex in new component code").
- Minor: `Tag color="blue"` key tags in the bell; Sidebar logo text in `token.colorPrimary` (pre-existing, decorative accent use).
- Score held at 2 because two contract-rule violations sit in the shell surfaces every user sees, and both break dark mode.

### Pillar 4: Typography (3/4)
- Only levels 3 and 5 used for titles; weights stay 400/600 in new code.
- WARNING: literal `fontSize: 12` at `TeamReportPage.tsx:59`, `CommentsFeed.tsx:90` (contract says never literal 12). `MarkdownEditor` hint migrated correctly to `token.fontSizeSM` (`:193`).
- WARNING: `TeamReportPage.tsx:194` hand-rolls 16/600 in a span rather than tokens.
- Pre-existing: Sidebar app title `fontSize: 18, fontWeight: 'bold'` (`Sidebar.tsx:135,191,199`) — off the 4-size/2-weight scale (700). Not introduced this phase but in a touched file.

### Pillar 5: Spacing (3/4)
- Rows follow Contract 8 (`padding: '8px 0'`, `gap={8}`, `colorBorderSecondary` top border) in MyCycleTicketsPanel, WaitingOnYouPanel, SpecProgressPanel, TeamTicketRow, MissingList. Page stacks use 16; editor sections 24; 880 column cap on both report pages.
- WARNING off-scale values: `gap={12}` (`TeamReportPage.tsx:216`), `padding: 12` (`NotificationsPanel.tsx:70`, `CommentsFeed.tsx:85`), `marginTop: 6` (`MarkdownEditor.tsx:185`), `borderRadius: 6` (`CommentsFeed.tsx:85`). The spec allows 12 only as Card size="small"'s intrinsic body.

### Pillar 6: Experience Design (3/4)
- State coverage is thorough: loading skeletons and `currentData` refetch retention, per-card errors with specific reload actions, invalid/future cycle handling, stale_draft / unknown keys / problems_required / too-long paths, danger confirm for Regenerate, promise-returning confirm, disabled Copy/Create with reasons, phone Drawer. UAT 2–13 all pass with browser evidence.
- WARNING: notification row keyboard (Enter only) and unlabeled comment icon buttons (above).
- Registry audit: shadcn not initialized (`shadcn_initialized: false`, no third-party registries) — skipped.

---

## Files Audited
ui/src/pages/{MyWorkPage,TeamPage,ReportPage,TeamReportPage}; ui/src/widgets/{MyWork,TeamView,ReportWeekSelector,AppShell,Header,Sidebar,NotificationsPanel,CommentsFeed}; ui/src/features/{EditReport,CopyTeamReport,GenerateDrafts,CommentForm,MarkdownEditor}; ui/src/entities/{Report,Team}; ui/src/shared/ui/ChannelText; ui/src/shared/lib/formatTeamDay.ts. Evidence: 03-UI-SPEC.md, 03-UAT.md.
