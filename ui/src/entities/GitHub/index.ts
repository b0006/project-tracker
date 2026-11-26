import './api/cacheTags'

export type {
  PullRequestRow,
  BranchRow,
  DevelopmentResponse,
  GitAuthor,
  PrSummary,
  ResyncResponse,
  TeamPr,
  PrState,
  ReviewState,
  CiState,
} from './model/types'
// GitHub endpoints are generated from the OpenAPI schema (tag `github`); the rest of the UI
// reaches them only through this barrel. Run `npm run codegen` after changing a GitHub route.
export {
  useGetTicketDevelopmentQuery,
  useResyncGithubMutation,
  useResyncDbSchemaMutation,
  useGetGithubStatusQuery,
  useListSystemJobsQuery,
  useListGithubDeliveriesQuery,
  useListUnmappedAccountsQuery,
  useMapUnmappedAccountMutation,
  useDismissUnmappedAccountMutation,
} from '@/shared/api'
export type {
  GithubStatusResponse,
  DbSchemaStatus,
  JobState,
  JobRun,
  DeliveryRow,
  InviteResult,
  UnmappedAccountRow,
  UnmappedSuggestion,
} from '@/shared/api'
export { normalizeGithubHandle, isValidGithubHandle, githubProfileUrl } from './lib/githubHandle'
export { PrStateTag, ReviewTag, CiTag, LinkedOnlyTag, RevertTag } from './ui/GitHubTags'
export { PrBadge } from './ui/PrBadge'
export { InviteOutcomeAlert } from './ui/InviteOutcomeAlert'
export { PrRow } from './ui/PrRow'
// The one GitHub link guard lives in shared (04-10); this is a re-export, never a second copy.
export { safeGithubUrl } from '@/shared/lib/safeGithubUrl'
