// The GitHub wire types are generated from the OpenAPI schema (tag `github`); the rest of the UI
// reads them through these short names from the `entities/GitHub` barrel.
import type {
  DevBranch,
  DevelopmentResponse,
  DevPullRequest,
  GitAuthor,
  PrSummary,
  ResyncResponse,
  TeamPr,
} from '@/shared/api'

export type PullRequestRow = DevPullRequest
export type BranchRow = DevBranch
export type { DevelopmentResponse, GitAuthor, PrSummary, ResyncResponse, TeamPr }

export type PrState = DevPullRequest['state']
export type ReviewState = DevPullRequest['review_state']
export type CiState = DevPullRequest['ci_state']
