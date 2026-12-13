import { tzStatusWord, type TzStatus } from '@/entities/TzItem'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

/** The success toast of a status change (UI-SPEC "Status changes (lead)"). */
export const statusChangedMessage = (
  code: string,
  status: TzStatus,
  language: Language = 'en',
): string => translate(language, 'tz.statusToast', { code, word: tzStatusWord(status, language) })

// The contextual lines (UI-SPEC "Error code → copy map additions" and "Status changes (lead)").
const ITEM_GONE_KEY = 'tz.itemGone'
const STATUS_FAILED_KEY = 'tz.statusChangeFailed'

/**
 * The toast for a failed status PATCH: the code's line through errorMessage (`forbidden`: Only a
 * lead can do that.), the item's own line for `not_found`, and Couldn't change the status. when
 * the code has no line.
 */
export const statusChangeError = (error: unknown, language: Language = 'en'): string => {
  const code = getErrorCode(error)
  if (code === 'not_found') return translate(language, ITEM_GONE_KEY)
  const line = errorMessage(code)
  return line === GENERIC_ERROR ? translate(language, STATUS_FAILED_KEY) : line
}