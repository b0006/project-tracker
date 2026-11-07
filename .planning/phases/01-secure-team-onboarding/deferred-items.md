## Deferred Items

- npm audit reports 23 advisories in ui/ (8 high), already in the tree before 01-05
  status: open
  **What:** high: react-router / react-router-dom, vite (launch-editor), postcss, nanoid, browserslist, source-map-js, undici; moderate: vitest/@vitest/mocker and others. The 01-05 lint toolchain adds only a moderate, dev-only `minimatch` glob-DoS advisory via eslint / typescript-eslint. Found during 01-05 Task 3. Upgrade under D-39 (newest release at least 14 days old) in a dependency-hygiene task; react-router is a runtime dependency, so check it first.
- `ui/node_modules` is a real directory, not a symlink to `node_modules.nosync`
  status: open
  **What:** it was created at 2026-11-06 13:58, before 01-05, and `ui/node_modules.nosync` is empty, so iCloud may sync the whole dependency tree. It's gitignored, so nothing is committed. Found during 01-05 Task 1; it was not touched, per the project rule. **RESOLVED by the orchestrator after 01-05 (commit 0e1a2fe):** moved to `node_modules.nosync`, `node_modules` is a symlink again, and vitest/eslint exclude `*.nosync`.
- `shared/lib/tickets/useUsersById.ts` imports `@/entities/User` (shared → entities, an upward FSD import)
  status: open
  **What:** this predates 01-05. The plan keeps the file unchanged. It's the kind of violation the deferred FSD boundary lint (01-09 ADR) would flag.
- Lint warning: `widgets/TicketList/TicketList.tsx:125` useMemo is missing the `orderFor` dependency (react-hooks/exhaustive-deps)
  status: open
  **What:** this predates 01-05 (research measured the same 1 warning). Warnings don't fail `npm run lint`.
