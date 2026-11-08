// Phase statuses read as words (UI-SPEC U29); ticket statuses keep their raw enum words.
export const PHASE_STATUS_WORD: Record<string, string> = {
  TODO: 'To do',
  IN_PROGRESS: 'In progress',
  DONE: 'Done',
}

/** The word for a phase status; an unknown value shows as sent (React text). */
export const phaseStatusWord = (status: string) => PHASE_STATUS_WORD[status] ?? status
