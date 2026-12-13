import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

/**
 * The past wording of an answer (UI-SPEC "Meeting row" line 4): on a past occurrence the control
 * is gone and the viewer's answer reads `You went` / `You said maybe` / `You couldn't make it`;
 * `null` when they did not answer.
 */
export const pastAnswerText = (
  answer: string | null | undefined,
  language: Language = 'en',
): string | null => {
  if (answer === 'going') return translate(language, 'meetings.pastWent')
  if (answer === 'maybe') return translate(language, 'meetings.pastMaybe')
  if (answer === 'cant') return translate(language, 'meetings.pastCant')
  return null
}

/** The toast after a saved answer (UI-SPEC "RSVP control"). */
export const savedToast = (answer: string | null, language: Language = 'en'): string => {
  if (answer === 'going') return translate(language, 'meetings.toastGoing')
  if (answer === 'maybe') return translate(language, 'meetings.toastMaybe')
  if (answer === 'cant') return translate(language, 'meetings.toastCant')
  return translate(language, 'meetings.toastCleared')
}

interface AnswerFacts {
  start: string
  end: string
  status: string
  is_attendee: boolean
  my_rsvp: string | null
  /** The series is cancelled (R2): a held occurrence keeps its status but takes no answer. */
  series_cancelled: boolean
}

/**
 * What an occurrence shows for the viewer's answer (Interaction Contract 7): `none` on a skipped
 * or cancelled occurrence, for a member who is not invited, on a past one they did not answer and
 * on one not over yet of a cancelled series (`series_cancelled`, R2 WR-05);
 * `not_invited` for a lead who is not an attendee; `past` for the past wording; else `control`.
 */
export const answerView = (
  occ: AnswerFacts,
  isLead: boolean,
  now: number,
): 'none' | 'not_invited' | 'past' | 'control' => {
  if (occ.status === 'skipped' || occ.status === 'cancelled') return 'none'
  if (!occ.is_attendee) return isLead && !occ.series_cancelled ? 'not_invited' : 'none'
  if (Date.parse(occ.end) <= now) return pastAnswerText(occ.my_rsvp) ? 'past' : 'none'
  // A call held or under way when its series was cancelled keeps `scheduled`, but every answer
  // is refused (409 `meeting_cancelled`), so no answer group is offered (R2 WR-05).
  if (occ.series_cancelled) return 'none'
  return 'control'
}
