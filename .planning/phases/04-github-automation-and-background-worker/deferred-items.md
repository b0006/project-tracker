# Phase 4 deferred items

Out-of-scope discoveries logged by executors (not fixed in the plan that found them).

## From 04-17

- **UI test timeouts under heavy load (pre-existing, unrelated files).** `ui/src/pages/MyBacklogPage/MyBacklogPage.test.tsx` and `ui/src/widgets/TicketListView/TicketListView.test.tsx`, test "a failed refetch of the same query keeps its rows (WR-R2-04) > rows and the selection stay under a non-blocking alert, and Reload tickets clears it", exceed vitest's default 5 s timeout in the full `npm --prefix ui test` run when the machine's load average is about 50. Each takes about 1.9 s in isolation, and the full suite is 763/763 green with `--testTimeout=20000`. Option: give these two tests an explicit longer timeout, or split their multi-step flow.
