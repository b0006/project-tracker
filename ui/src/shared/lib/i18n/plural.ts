import type { Language } from '@/shared/const/languages'
import { plural } from '@/shared/lib/plural'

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
 * `2 tickets`), Russian picks the numeral form (`1 тикет`, `2 тикета`, `5 тикетов`). The English
 * wording stays exactly `plural`'s, so adding a language never moves the English string.
 */
export const counted = (count: number, language: Language, forms: CountForms): string => {
  if (language !== 'ru') return plural(count, forms.one, forms.many)
  const mod10 = count % 10
  const mod100 = count % 100
  if (mod10 === 1 && mod100 !== 11) return `${count} ${forms.ruOne}`
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return `${count} ${forms.ruFew}`
  return `${count} ${forms.ruMany}`
}
