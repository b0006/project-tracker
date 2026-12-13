import type { Language } from '@/shared/const/languages'
import { plural, ruForm } from '@/shared/lib/plural'

export interface CountForms {
  /** English singular, e.g. `ticket`. */
  one: string
  /** English plural; defaults to `one` + `s`. */
  many?: string
  ruOne: string
  ruFew: string
  ruMany: string
}

/**
 * A counted noun in the current language: English delegates to `plural` (`1 ticket`,
 * `2 tickets`), Russian picks the numeral form (`1 тикет`, `2 тикета`, `5 тикетов`) through the
 * one rule in `shared/lib/plural`. The English wording stays exactly `plural`'s, so adding a
 * language never moves the English string.
 */
export const counted = (count: number, language: Language, forms: CountForms): string => {
  if (language !== 'ru') return plural(count, forms.one, forms.many)
  return `${count} ${ruForm(count, [forms.ruOne, forms.ruFew, forms.ruMany])}`
}
