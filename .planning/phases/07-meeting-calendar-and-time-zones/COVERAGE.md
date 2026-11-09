No external API integration: Telegram reuses the Phase 6 sender unchanged (D-22), MCP is the tracker's own server, and the ICS feed is a file calendar apps fetch from us.


## Plan checker r1 disposition (orchestrator, 2026-11-09)

- 0 blockers. WARNING scope_sanity (17 plans with 4 tasks): accepted as deliberate sizing — every plan is at most 14 files and below the 5-task blocker; splitting would add ~10 more serial plans with no review benefit (one executor, one worktree).
- INFO research_resolution: fixed (RESEARCH Open Questions marked RESOLVED, pointing at the Research Gate).
