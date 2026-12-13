import type { CountForms } from '@/shared/lib/i18n'

/**
 * The counted nouns the phase copy shares (`counted`, `shared/lib/i18n/plural`). The English
 * side stays exactly `plural`'s wording, so the English UI never moves; the Russian side carries
 * the three numeral forms.
 */

/** `1 day` / `1 день`, `2 дня`, `5 дней` — the days left or late in the track line. */
export const DAY_FORMS: CountForms = { one: 'day', ruOne: 'день', ruFew: 'дня', ruMany: 'дней' }

/** `1 open ticket` / `1 открытый тикет`, `2 открытых тикета`, `5 открытых тикетов`. */
export const OPEN_TICKET_FORMS: CountForms = {
  one: 'open ticket',
  ruOne: 'открытый тикет',
  ruFew: 'открытых тикета',
  ruMany: 'открытых тикетов',
}
