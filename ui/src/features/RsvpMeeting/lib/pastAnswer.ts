/**
 * The past wording of an answer (UI-SPEC "Meeting row" line 4): on a past occurrence the control
 * is gone and the viewer's answer reads `You went` / `You said maybe` / `You couldn't make it`;
 * `null` when they did not answer.
 */
export const pastAnswerText = (answer: string | null | undefined): string | null => {
  if (answer === 'going') return 'You went'
  if (answer === 'maybe') return 'You said maybe'
  if (answer === 'cant') return "You couldn't make it"
  return null
}

/** The toast after a saved answer (UI-SPEC "RSVP control"). */
export const savedToast = (answer: string | null): string => {
  if (answer === 'going') return "You're going"
  if (answer === 'maybe') return 'Marked as maybe'
  if (answer === 'cant') return "Marked as can't make it"
  return 'Answer cleared'
}

interface AnswerFacts {
  start: string
  end: string
  status: string
  is_attendee: boolean
  my_rsvp: string | null
}

/**
 * What an occurrence shows for the viewer's answer (Interaction Contract 7): `none` on a skipped
 * or cancelled occurrence, for a member who is not invited and on a past one they did not answer;
 * `not_invited` for a lead who is not an attendee; `past` for the past wording; else `control`.
 */
export const answerView = (
  occ: AnswerFacts,
  isLead: boolean,
  now: number,
): 'none' | 'not_invited' | 'past' | 'control' => {
  if (occ.status === 'skipped' || occ.status === 'cancelled') return 'none'
  if (!occ.is_attendee) return isLead ? 'not_invited' : 'none'
  if (Date.parse(occ.end) <= now) return pastAnswerText(occ.my_rsvp) ? 'past' : 'none'
  return 'control'
}
