import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'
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
// The timestamp is already formatted by the caller (formatTimestamp). The words come from the
// i18n dictionaries, so the English copy stays exactly the old literals and `ru` reads Russian.
const LOOK: Record<ReportStatus, Pick<ReportStatusCopy, 'icon' | 'color' | 'primary'>> = {
  not_started: { icon: null, color: undefined, primary: true },
  draft: { icon: 'EditOutlined', color: undefined, primary: true },
  submitted: { icon: 'CheckCircleOutlined', color: 'success', primary: false },
  edited_after_submit: { icon: 'CheckCircleOutlined', color: 'success', primary: false },
}

const word = (language: Language) => (key: TranslationKey, params?: Record<string, string>) =>
  translate(language, key, params)

/** Tag, sentence and button copy for a report status (reused by My work in 03-07). */
export const reportStatusCopy = (
  status: ReportStatus,
  language: Language = 'en',
): ReportStatusCopy => {
  const t = word(language)
  const look = LOOK[status]
  switch (status) {
    case 'not_started':
      return {
        ...look,
        tag: t('report.tagNotStarted'),
        note: null,
        sentence: ({ cycleKey }) => t('report.sentenceNotStarted', { cycleKey }),
        button: t('report.buttonStart'),
      }
    case 'draft':
      return {
        ...look,
        tag: t('report.tagDraft'),
        note: null,
        sentence: ({ timestamp }) =>
          timestamp
            ? t('report.sentenceDraftSaved', { timestamp })
            : t('report.sentenceDraftUnsubmitted'),
        button: t('report.buttonOpen'),
      }
    case 'submitted':
      return {
        ...look,
        tag: t('report.tagSubmitted'),
        note: null,
        // The original builds `Submitted ${timestamp ?? ''}.` — keep the empty-timestamp spacing.
        sentence: ({ timestamp }) => t('report.sentenceSubmitted', { timestamp: timestamp ?? '' }),
        button: t('report.buttonView'),
      }
    case 'edited_after_submit':
      return {
        ...look,
        tag: t('report.tagSubmitted'),
        note: t('report.noteEditedAfterSubmit'),
        sentence: ({ timestamp }) =>
          t('report.sentenceSubmittedEdited', { timestamp: timestamp ?? '' }),
        button: t('report.buttonOpen'),
      }
  }
}
