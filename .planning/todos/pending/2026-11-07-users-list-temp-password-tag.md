---
title: Users list keeps the "temp password" tag after the teammate sets their own password
created: 2026-11-07
source: Phase 1 UAT (01-UAT.md observations)
area: ui
priority: low
---

The lead's Users list is cached by RTK Query. After a teammate completes the forced change, the lead keeps seeing `temp password` on that row until the list refetches (a reload or any users mutation). Fix idea: `refetchOnFocus`/`refetchOnMountOrArgChange` for `listUsers`, or polling while any row has `must_change_password`.
