---
title: Make the app shell usable on phones (sidebar collapse, no horizontal overflow)
created: 2026-11-07
source: Phase 1 UAT (01-UAT.md test 18)
area: ui
priority: low
---

At 375px the AppShell sidebar stays expanded (~220px), the header title wraps letter by letter, the page overflows horizontally (layout width 438px), and centred modals (for example the one-time password reveal) are clipped at the right edge. This comes from the baseline app shell, not from Phase 1. The modal content itself wraps correctly, and the Login and forced change-password pages, which sit outside the shell, are fine at 320px.

Fix idea: collapse the Sider below the `md` breakpoint (AntD `Layout.Sider breakpoint="md" collapsedWidth={0}` with a header toggle), hide the header title below `sm`, and check `/users`, `/tickets/:id` and the reveal modal at 375px.

Resolved in Phase 3 (03-07): below `md` the fixed Sider is not rendered; a header menu button (`Open navigation`) opens the same role-filtered menu in a left Drawer that closes on navigation; Content and Header start at the left edge with 16px content padding; the header title is hidden below `sm`. At `md` and up nothing changes. The 375 px / 320 px visual checks (`/users`, the password reveal modal) are recorded as backstops in 03-07-SUMMARY.md.
