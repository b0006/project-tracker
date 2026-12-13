// The timeline's two summary sentences (ADR 0031): words for the server's overall `track`. The
// wording comes from the i18n dictionaries; English stays exactly the old literals.
import type { Language } from '@/shared/const/languages'
import { counted, translate, type CountForms } from '@/shared/lib/i18n'
import type { RoadmapTrack } from '@/entities/Phase'

const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

/** The overall sentence: what the plan expects by today against what is done, in tickets. */
export const overallLine = (track: RoadmapTrack, language: Language = 'en'): string => {
  const { done, expected_done: expected, total } = track
  if (total === 0) return translate(language, 'roadmap.overallEmpty')
  const key = done === 1 ? 'roadmap.overallOne' : 'roadmap.overallMany'
  return translate(language, key, { expected, tickets: counted(total, language, TICKET_FORMS), done })
}

/** `2 behind · 1 overdue · 3 without dates`: only the counts that need the lead's eye. */
export const attentionLine = (track: RoadmapTrack, language: Language = 'en'): string | null => {
  const n = (state: string) => track.phases[state] ?? 0
  const parts = [
    n('overdue') > 0 ? translate(language, 'roadmap.attentionOverdue', { count: n('overdue') }) : null,
    n('behind') > 0 ? translate(language, 'roadmap.attentionBehind', { count: n('behind') }) : null,
    n('no_dates') > 0 ? translate(language, 'roadmap.attentionNoDates', { count: n('no_dates') }) : null,
  ].filter((part): part is string => part !== null)
  return parts.length > 0
    ? translate(language, 'roadmap.attentionLine', { list: parts.join(' · ') })
    : null
}
