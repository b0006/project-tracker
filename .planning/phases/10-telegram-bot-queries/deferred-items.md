# Phase 10 deferred items (out of scope, found during execution)

## 10-06: timing flakes in the full UI suite at default parallelism (pre-existing, untouched files)

- **Seen:** `npx vitest run` on an 18-core Mac, default workers, failed 3 to 8 tests per run. The failing tests changed from run to run, all in files this phase did not touch: `src/pages/TzPage/TzPage.test.tsx` (`Unable to find role="list" and name "ТЗ items"`, "typing, then another change within 300 ms" cases), `src/pages/DailyPage/DailyPage.test.tsx` ("replaces ?day=2026-11-20 with today"), `src/features/EditPhase/PhaseEditor.test.tsx` ("renumbers 5 to 5.5").
- **Evidence it is timing:** the same files pass alone (180 of 180), and the whole suite passes with `npx vitest run --maxWorkers=4` (158 files, 3254 tests). The first run was also slowed by the api suite running at the same time.
- **Suggested follow-up:** raise the `findBy` / `waitFor` timeouts in those tests, or cap `maxWorkers` in `ui/vitest.config.ts`. CI runs on fewer cores and has not shown it.
