// Codegen config for `npm run codegen` (@rtk-query/codegen-openapi).
// A JSDoc-typed .mjs, because a .ts config would need esbuild-runner or ts-node installed.
// Source: api/openapi.json, written by `python -m src.export_openapi openapi.json` (paths
// without /api/v1; rtkApi.baseUrl adds it). CI regenerates both and fails on any diff.

/** @type {import('@rtk-query/codegen-openapi').ConfigFile} */
const config = {
  schemaFile: '../api/openapi.json',
  apiFile: './src/shared/api/rtkApi.ts',
  apiImport: 'rtkApi',
  outputFile: './src/shared/api/generated/trackerApi.ts',
  exportName: 'trackerApi',
  hooks: { queries: true, lazyQueries: true, mutations: true },
  tag: true,
  // Only the auth, users, cycles and reports tags. Other endpoints are still hand-written per
  // entity (D-33), and generating them would collide with those names. The api-tokens router has
  // its own tag. Cycle handler names (getCycle, listCycles, cycleHistory, closeCycle) and report
  // handler names (getMyReport, saveReport, regenerateReport, submitReport) are distinct from
  // every hand-written endpoint.
  filterEndpoints: (_name, def) =>
    (def.operation.tags ?? []).some((t) => ['auth', 'users', 'cycles', 'reports'].includes(t)),
}

export default config
