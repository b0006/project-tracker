// Entity names for the generated report types (`npm run codegen` owns the shapes; never edit them
// by hand). The UI reads every report field from these, so a schema change shows up as a type error.
import type { ReportResponse } from '@/shared/api'

export type {
  ReportResponse as Report,
  ReportSubmitResponse as SubmitResult,
  TicketRef,
  ReportSubmission,
  ReportCycleInfo,
  TeamReportResponse as TeamReport,
  MissingMember,
  // Posting the team report to the team chat (POST /reports/team/telegram): the preview or the
  // confirm, with the server's split parts; `posted` names who posted this exact text and when.
  TeamTelegramPostResponse as TeamTelegramPost,
  PostedInfo as TeamTelegramPostedInfo,
} from '@/shared/api'

/** Where a report stands (D-08); the values `ReportResponse.status` carries. */
export type ReportStatus = 'not_started' | 'draft' | 'submitted' | 'edited_after_submit'

/** `current` and `previous` are editable, `past` is read-only (D-02). */
export type ReportWeek = 'current' | 'previous' | 'past'

/** The three member-written sections, in channel order: «Что сделано», «Что планируем», «Сложности». */
export type ReportSections = Pick<ReportResponse, 'done' | 'planned' | 'problems'>
