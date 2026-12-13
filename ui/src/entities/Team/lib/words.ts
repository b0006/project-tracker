import type { Language } from '@/shared/const/languages'
import { plural } from '@/shared/lib/plural'

/**
 * `5 days` in English, the Russian forms `1 день` / `2 дня` / `5 дней` in `ru` (the one rule lives
 * in `shared/lib/plural`). Team views only: the wording of a span of team days (`Stuck · N days`,
 * `Waiting N days`, `for N days`).
 */
export const daysWord = (count: number, language: Language = 'en'): string =>
  plural(count, 'day', undefined, { ru: ['день', 'дня', 'дней'], language })

/**
 * The word after `of` in the week progress line: `1 ticket` / `2 tickets` in English, the
 * Russian genitive after «из» (`из 1 тикета`, `из 3 тикетов`).
 */
export const ticketsWord = (count: number, language: Language = 'en'): string => {
  if (language === 'ru') return count % 10 === 1 && count % 100 !== 11 ? 'тикета' : 'тикетов'
  return count === 1 ? 'ticket' : 'tickets'
}
