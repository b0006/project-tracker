---
phase: "08"
status: passed_with_pending
tested: "2026-11-12"
tested_head: 6b39f0cf
pass: 9
pending_lead: 2
---

# Phase 8: Sub-lead Ticket Assignment — UAT

## How this UAT was run

- On a **local copy of the branch** (`feat/sub-lead-assign` at 6b39f0cf): api (uvicorn) and the Vite UI on localhost, a scratch SQLite DB migrated to 0021, `python -m src.cli seed` (demo `admin` is now a sub-lead), `claude` promoted to lead with `set-role`, `qa` a plain member. In the in-app browser at 320 px, plus REST calls with curl. Nothing touched production, no real user's flag changed; the local servers and the DB were thrown away afterwards.
- The browser pane's own dev-server launcher cannot read the iCloud project folder (macOS "Operation not permitted"), so the two servers ran from the terminal in the background.

## Tests

| # | Check | Result |
|---|---|---|
| 1 | Plain member, bulk bar at 320 px: two rows selected → **Assign me** / **Unassign me** buttons (named "Assign me to 1 selected ticket" …), wrap below each other inside the viewport | pass |
| 2 | Plain member, bulk **Assign me**: one `PATCH /tickets/bulk`, UL-5 goes from `[claude]` to `[claude, qa]` (others kept), toast "Assigned you to 1 ticket." | pass |
| 3 | Plain member, ticket sidebar at 320 px: read-only Assignees list, full-width **Assign me**; after the click it reads **Unassign me** and the list includes the member | pass |
| 4 | REST: plain member `PATCH /tickets/UL-4 {"assignees":[claude]}` → 403 `forbidden` with the rule's sentence | pass |
| 5 | REST: sub-lead (`admin`) assigns `claude` to UL-4 → 200, `[3]` | pass |
| 6 | REST: sub-lead `PATCH /users/{qa} {"can_assign": true}` → 403 "Only a lead can do that." | pass |
| 7 | Lead, Users page at 320 px: role tags `sub-lead` / `lead` / `member` each one line (22 px); the table scrolls inside its box | pass |
| 8 | Lead, row menu for a member: **Make sub-lead** before **Make lead**; confirm (304 px wide) "Make QA Teammate a sub-lead?" with the UI-SPEC body; OK → toast "QA Teammate is now a sub-lead." and the row reads `sub-lead` | pass |
| 9 | Sub-lead, header account menu at 320 px: "Admin · @admin · sub-lead" fits, no clipping | pass |

## Pending the lead (after a deploy)

1. On production, turn **Make sub-lead** on for the FE and BE sub-leads on the Users page; only they read `sub-lead`.
2. Ask an AI client "who am I?" as a sub-lead: `whoami` shows `can_assign_others: true`; as a plain member `false`.

## Seen in passing (not Phase 8; existed before the branch)

- The ticket list table (`/backlog` and other lists) has no horizontal scroll box at 320 px, so the page itself scrolls sideways (836 px wide). Phase 8 only changed what `TicketList` passes to the bulk bar. **Fixed in `aaa2434d`:** the table has its own `scroll.x` (fixed column widths plus a Title, Labels and selection minimum); `/backlog`, `/active` and `/my-backlog` measure 320 px wide in headless Chrome at 320 px.
- The ticket page title wraps one letter per line at 320 px (the title and the Copy branch / Edit buttons share one row). **Fixed in `8d880af2`:** the row wraps and the title grows from a 240 px basis with `min-width: 0`; at 320 px "UL-1 — …" takes two lines and the buttons sit below it.
- My work: the **New ticket** button pushes the page to 366 px at 320 px. **Not reproduced on My work** (`/`, whose title row has wrapped since 03-07): 320 px wide at 260–320 px in headless Chrome as a member, a sub-lead and a lead. **Fixed in `2c324b71`** for the New ticket rows that did not wrap: My Backlog, the Backlog / Active / Archive view and Board.
- Also seen in the re-check: `/board` is 631 px wide at 320 px (the status columns, not the header). **Fixed** (see the commit after `126be895`): the columns sit in their own sideways-scrolling region ("Board columns", each column at least 220 px); `/board` measures 320 px wide at 320 px in headless Chrome.
