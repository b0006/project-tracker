import { TZ_STATUS_WORD, type TzStatus } from '@/entities/TzItem'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'

/** The success toast of a status change (UI-SPEC "Status changes (lead)"). */
export const statusChangedMessage = (code: string, status: TzStatus): string =>
  `${code} is now ${TZ_STATUS_WORD[status]}.`

// The contextual lines (UI-SPEC "Error code → copy map additions" and "Status changes (lead)").
const ITEM_GONE = "That ТЗ item doesn't exist anymore. Reload the page."
const STATUS_FAILED = "Couldn't change the status. Try again."

/**
 * The toast for a failed status PATCH: the code's line through errorMessage (`forbidden`: Only a
 * lead can do that.), the item's own line for `not_found`, and Couldn't change the status. when
 * the code has no line.
 */
export const statusChangeError = (error: unknown): string => {
  const code = getErrorCode(error)
  if (code === 'not_found') return ITEM_GONE
  const line = errorMessage(code)
  return line === GENERIC_ERROR ? STATUS_FAILED : line
}
