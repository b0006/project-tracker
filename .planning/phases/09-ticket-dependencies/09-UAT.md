---
phase: "9"
slug: "ticket-dependencies"
status: passed
tested: "2026-11-13"
viewport: "320x800"
branch: "feat/ticket-deps @ 0d0684ca"
---

# Phase 9 — UAT (browser at 320 px + REST)

## Setup

- A **local copy of the branch** (`feat/ticket-deps` at 0d0684ca): uvicorn on :8100 and the Vite UI on :5173, a scratch SQLite DB migrated 0001→0022, `python -m src.cli seed`, `claude` promoted to lead with `set-role`, `qa` a plain member.
- Test data was created through REST as the lead:
  - phase 3 with UL-6…UL-12;
  - UL-8 needs UL-6 and UL-7;
  - UL-9 needs UL-7 and UL-8;
  - UL-10 needs UL-9 and UL-1 (outside the phase);
  - UL-11 needs UL-8 and UL-3 (outside the phase, set to WONTFIX);
  - UL-12 needs UL-8 and UL-11;
  - UL-6 set to DONE.
- Driven in the in-app browser at 320 × 800. Nothing touched production; the servers were stopped afterwards and the DB is scratch-only.

## Results

| # | Check | Result |
|---|-------|--------|
| 1 | REST: a link that would close a loop (`PUT /tickets/UL-7/dependencies/UL-12`) → 422 `dependency_cycle`, `path` UL-7 → UL-12 → UL-8 → UL-7, and the detail spells the loop | pass |
| 2 | REST: self link → 422 `dependency_self` | pass |
| 3 | REST: plain member's real change → 403 `forbidden` ("Only a lead or a sub-lead can change dependencies."); a member's no-op PUT of an existing link → 200 | pass |
| 4 | REST: rows carry `depends_on` and `readiness`; DONE and WONTFIX needs count as closed (UL-11 is blocked only by UL-8); `blocks_count` counts open dependants | pass |
| 5 | REST: needs tree of UL-12 is breadth-first with closed flags | pass |
| 6 | Lead, ticket page UL-8 at 320 px: Dependencies card shows "Blocked by UL-7 · Blocks 3", Needs with ✗ (UL-7 TODO) and ✓ (UL-6 DONE), Blocks UL-9/11/12, + Needs / + Blocks, × per row; long title cut with an ellipsis; page width 320 (no sideways page scroll) | pass |
| 7 | Show tree: Needs/Blocks switch and Collapse all; deep titles cut and the tree scrolls inside its own box; page stays 320 wide | pass |
| 8 | Add in two clicks: + Needs → type "CI" → pick UL-1 → one `PUT …/dependencies/UL-1` (200); the card refetches to "Needs 3" and "Blocked by UL-1, UL-7"; the picker stays open for the next pick | pass |
| 9 | Remove in one click: × on UL-1 → one DELETE; the phase table afterwards shows UL-8 "Blocked by UL-7" | pass |
| 10 | Activity line: "added UL-6, UL-7 to Needs" | pass |
| 11 | Phase page `/roadmap/3` at 320 px: the tickets table scrolls inside its box; the Readiness column shows Ready + Blocks 2 (UL-7), Blocked by …, Blocks N, and a dash for the DONE ticket; the readiness tags (outlined, hourglass) read differently from status tags | pass |
| 12 | Table / Graph switch: Graph sets `?view=graph`; levels 0–3 stack vertically at 320 px; each card shows key, status, title, readiness and Needs chips; outside needs are links with an external icon | pass |
| 13 | "Outside this phase / Needed by tickets here": UL-1 TODO for UL-10, UL-3 **won't fix** for UL-11 | pass |
| 14 | Plain member (`qa`), ticket page UL-8 at 320 px: the card is read-only (same needs, blocks and readiness, Show tree), with no + Needs / + Blocks / × controls | pass |

## Notes

- One screenshot right after the pick still showed "Needs 2". The network log shows the PUT 200 followed by the ticket refetch, and the next screenshot showed "Needs 3". This was a capture taken before the refetch landed, not a defect.
- Not exercised in the browser, but covered by unit tests: the 30-needs cap message, the forbidden toast and its `/auth/me` refetch, the tree truncation notice (needs more than 200 nodes), and the chip jump highlight.
