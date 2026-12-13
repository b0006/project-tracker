// ТЗ statuses read as words (UI-SPEC Copywriting); ticket statuses keep their raw enum words. The
// words live in the i18n dictionaries (`tz.status*`), so the tag, the selects and the toasts say
// the same thing in the reader's language.
import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

/** The four statuses in display order (filters, the lead's Select). */
export const TZ_STATUSES = ['NOT_STARTED', 'IN_PROGRESS', 'DONE', 'DROPPED'] as const

export type TzStatus = (typeof TZ_STATUSES)[number]

const STATUS_KEY: Record<TzStatus, TranslationKey> = {
  NOT_STARTED: 'tz.statusNotStarted',
  IN_PROGRESS: 'tz.statusInProgress',
  DONE: 'tz.statusDone',
  DROPPED: 'tz.statusDropped',
}

/** The English words (source of truth: `en`), for callers that still read one language. */
export const TZ_STATUS_WORD: Record<TzStatus, string> = Object.fromEntries(
  TZ_STATUSES.map((status) => [status, translate('en', STATUS_KEY[status])]),
) as Record<TzStatus, string>

/** The word for a ТЗ status; an unknown value shows as sent (React text). */
export const tzStatusWord = (status: string, language: Language = 'en'): string => {
  const key = Object.hasOwn(STATUS_KEY, status) ? STATUS_KEY[status as TzStatus] : undefined
  return key ? translate(language, key) : status
}
