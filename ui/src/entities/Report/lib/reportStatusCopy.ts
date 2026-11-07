import type { ReportStatus } from '../model/types'

export interface ReportStatusCopy {
  /** The tag text; `edited_after_submit` keeps the Submitted tag and adds `note`. */
  tag: string
  /** The secondary note beside the tag (edited after submit only). */
  note: string | null
  /** The tag's icon, by its @ant-design/icons name. */
  icon: 'EditOutlined' | 'CheckCircleOutlined' | null
  /** AntD preset; undefined is the neutral tag. */
  color: 'success' | undefined
  /** The My work status card sentence (UI-SPEC "My report (status card)"). */
  sentence: (args: { cycleKey: string; timestamp?: string }) => string
  /** The status card's one button, and whether it is the primary on My work (U8). */
  button: string
  primary: boolean
}

// UI-SPEC Color "Report Submitted/Draft/Not started" and My work "My report (status card)".
// The timestamp is already formatted by the caller (formatTimestamp).
const COPY: Record<ReportStatus, ReportStatusCopy> = {
  not_started: {
    tag: 'Not started',
    note: null,
    icon: null,
    color: undefined,
    sentence: ({ cycleKey }) => `You haven't started your report for ${cycleKey}.`,
    button: 'Start my report',
    primary: true,
  },
  draft: {
    tag: 'Draft',
    note: null,
    icon: 'EditOutlined',
    color: undefined,
    sentence: ({ timestamp }) =>
      timestamp
        ? `Your draft was last saved ${timestamp}. It isn't submitted yet.`
        : `Your draft isn't submitted yet.`,
    button: 'Open my report',
    primary: true,
  },
  submitted: {
    tag: 'Submitted',
    note: null,
    icon: 'CheckCircleOutlined',
    color: 'success',
    sentence: ({ timestamp }) => `Submitted ${timestamp ?? ''}.`,
    button: 'View my report',
    primary: false,
  },
  edited_after_submit: {
    tag: 'Submitted',
    note: '· edited after submit',
    icon: 'CheckCircleOutlined',
    color: 'success',
    sentence: ({ timestamp }) =>
      `Submitted ${timestamp ?? ''}, then edited. Submit again so your lead sees the changes.`,
    button: 'Open my report',
    primary: false,
  },
}

/** Tag, sentence and button copy for a report status (reused by My work in 03-07). */
export const reportStatusCopy = (status: ReportStatus): ReportStatusCopy => COPY[status]
