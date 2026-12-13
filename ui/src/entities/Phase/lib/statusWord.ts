// Phase statuses read as words (UI-SPEC U29); ticket statuses keep their raw enum words. The
// words live in the i18n dictionaries (`phase.status*`), so the tag, the select and the import
// rows say the same thing in the reader's language.
import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

const STATUS_KEY: Record<string, TranslationKey> = {
  TODO: 'phase.statusTodo',
  IN_PROGRESS: 'phase.statusInProgress',
  DONE: 'phase.statusDone',
}

/** The English words (source of truth: `en`), for callers that still read one language. */
export const PHASE_STATUS_WORD: Record<string, string> = Object.fromEntries(
  Object.entries(STATUS_KEY).map(([status, key]) => [status, translate('en', key)]),
) as Record<string, string>

/** The word for a phase status; an unknown value shows as sent (React text). */
export const phaseStatusWord = (status: string, language: Language = 'en'): string => {
  const key = Object.hasOwn(STATUS_KEY, status) ? STATUS_KEY[status] : undefined
  return key ? translate(language, key) : status
}
