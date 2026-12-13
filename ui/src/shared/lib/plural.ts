import type { Language } from '@/shared/const/languages'

/**
 * Russian numeral agreement for a count: 1 -> `one`, 2-4 -> `few`, 5+ -> `many` (the mod-10 /
 * mod-100 rule: 21 день, 22 дня, 11 дней). The one Russian rule, shared by `plural` and
 * `i18n.counted` — do not copy it a third time.
 */
export const ruForm = (n: number, forms: readonly [string, string, string]): string => {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return forms[0]
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return forms[1]
  return forms[2]
}

/**
 * A counted noun: English `1 ticket`, `2 tickets` (pass `many` for irregular forms); under `ru`
 * with an `[one, few, many]` triplet, the numeral form. Language-aware since Phase 13 (L10N-02) —
 * the recorded deviation from ADR 0009's "English only": without RU agreement the English forms
 * would stay in Russian pages.
 */
export const plural = (
  n: number,
  one: string,
  many = `${one}s`,
  options: { ru?: readonly [string, string, string]; language?: Language } = {},
): string => {
  const { ru, language = 'en' } = options
  if (language === 'ru' && ru) return `${n} ${ruForm(n, ru)}`
  return `${n} ${n === 1 ? one : many}`
}
