// ТЗ statuses read as words (UI-SPEC Copywriting); ticket statuses keep their raw enum words.

/** The four statuses in display order (filters, the lead's Select). */
export const TZ_STATUSES = ['NOT_STARTED', 'IN_PROGRESS', 'DONE', 'DROPPED'] as const

export type TzStatus = (typeof TZ_STATUSES)[number]

export const TZ_STATUS_WORD: Record<TzStatus, string> = {
  NOT_STARTED: 'Not started',
  IN_PROGRESS: 'In progress',
  DONE: 'Done',
  DROPPED: 'Dropped',
}

/** The word for a ТЗ status; an unknown value shows as sent (React text). */
export const tzStatusWord = (status: string): string =>
  (TZ_STATUS_WORD as Record<string, string>)[status] ?? status
