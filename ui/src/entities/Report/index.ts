import './api/cacheTags'

export type {
  Report,
  SubmitResult,
  TicketRef,
  ReportSubmission,
  ReportCycleInfo,
  ReportStatus,
  ReportWeek,
  ReportSections,
  TeamReport,
  MissingMember,
  TeamTelegramPost,
  TeamTelegramPostedInfo,
} from './model/types'
// Report endpoints are generated from the OpenAPI schema (tag `reports`); the rest of the UI
// reaches them only through this barrel. Run `npm run codegen` after changing a report route.
export {
  useGetMyReportQuery,
  useLazyGetMyReportQuery,
  useSaveReportMutation,
  useRegenerateReportMutation,
  useSubmitReportMutation,
  useGetTeamReportQuery,
  useCreateMissingDraftsMutation,
  usePostTeamReportTelegramMutation,
} from '@/shared/api'
export { reportStatusCopy, type ReportStatusCopy } from './lib/reportStatusCopy'
export { ReportStatusTag } from './ui/ReportStatusTag'
export { parseReportCycleRef } from './lib/parseReportCycleRef'
