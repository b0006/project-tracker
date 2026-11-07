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
  filterEndpoints: ['me'],
}

export default config
