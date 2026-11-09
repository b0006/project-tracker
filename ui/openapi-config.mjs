// Codegen config for `npm run codegen` (@rtk-query/codegen-openapi).
// A JSDoc-typed .mjs, because a .ts config would need esbuild-runner or ts-node installed.
// Source: api/openapi.json, written by `python -m src.export_openapi openapi.json` (paths
// without /api/v1; rtkApi.baseUrl adds it). CI regenerates both and fails on any diff.

const GENERATED_TAGS = [
  'auth',
  'users',
  'cycles',
  'reports',
  'team',
  'github',
  'docs',
  'roadmap',
  'telegram',
  'tz',
  'daily',
  'meta',
  'meetings',
]

/** @type {import('@rtk-query/codegen-openapi').ConfigFile} */
const config = {
  schemaFile: '../api/openapi.json',
  apiFile: './src/shared/api/rtkApi.ts',
  apiImport: 'rtkApi',
  outputFile: './src/shared/api/generated/trackerApi.ts',
  exportName: 'trackerApi',
  hooks: { queries: true, lazyQueries: true, mutations: true },
  tag: true,
  // Only the auth, users, cycles, reports, team, github, docs, roadmap, telegram, tz, daily, meta
  // and meetings tags.
  // Other endpoints are still hand-written per entity (D-33), and generating them would collide
  // with those names. The api-tokens router has its own tag. Cycle handler names (getCycle,
  // listCycles, cycleHistory, closeCycle) and report
  // handler names (getMyReport, saveReport, regenerateReport, submitReport) are distinct from
  // every hand-written endpoint, and so are the team handler names (teamStatus, getMyWork,
  // specProgress; getMyWork, not getDashboard). The github handler names (getTicketDevelopment,
  // and later getGithubStatus, listGithubDeliveries, listSystemJobs, resyncGithub,
  // listUnmappedAccounts, mapUnmappedAccount, dismissUnmappedAccount) never collide with the
  // hand-written ticket endpoints. The generated addTagTypes gains 'github' on its own. The docs
  // handler names (listDocTree, getDocPage, and later searchDocs, createDocPage, saveDocPage,
  // listDocVersions, getDocVersion, archiveDocPage, unarchiveDocPage, listDocComments,
  // addDocComment, editDocComment, deleteDocComment, listDocBacklinks) never collide with the
  // hand-written endpoints either; 'docs' joins addTagTypes the same way. The roadmap handler
  // names (getRoadmap, listPhases, getPhase, createPhase, updatePhase, deletePhase, importRoadmap)
  // collide with no hand-written endpoint; 'roadmap' joins addTagTypes the same way (05.2-05). The
  // telegram handler names (getTelegramMe, createTelegramLink, deleteTelegramLink,
  // setTelegramNotify and the team-chat ones) never collide either; 'telegram' joins addTagTypes.
  // The ТЗ handler names (getTzOverview, listTzItems, getTzItem, updateTzItem, and later
  // 05.3-05's importTz) collide with no hand-written endpoint either; 'tz' joins addTagTypes the
  // same way (05.3-01). The daily handler names (getMyDaily, putMyDaily, getDailyDay,
  // getDailyHistory) collide with no hand-written endpoint either; 'daily' joins addTagTypes on
  // its own (05.4-09). The meta handler name (listTimezones → useListTimezonesQuery, Phase 7
  // 07-02) collides with no hand-written endpoint; 'meta' joins addTagTypes on its own, and
  // 'meetings' is listed ahead of the meeting routes (07-06).
  filterEndpoints: (_name, def) =>
    (def.operation.tags ?? []).some((t) => GENERATED_TAGS.includes(t)),
}

export default config
