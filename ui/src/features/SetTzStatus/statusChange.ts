import { TZ_STATUS_WORD, type TzStatus } from '@/entities/TzItem'

/** The success toast of a status change (UI-SPEC "Status changes (lead)"). */
export const statusChangedMessage = (code: string, status: TzStatus): string =>
  `${code} is now ${TZ_STATUS_WORD[status]}.`
