import type { Language } from '@/shared/const/languages'
import { en } from './en'
import type { TranslationKey } from './en'
import { ru } from './ru'

export { en } from './en'
export type { TranslationKey } from './en'
export { ru } from './ru'
export { counted } from './plural'
export type { CountForms } from './plural'

const dictionaries: Record<Language, Record<TranslationKey, string>> = { ru, en }

/**
 * Resolve a translation key for a language, falling back to English when a key is missing
 * (defensive — `ru` is typed to cover every key). Optional `{name}`-style params interpolate.
 */
export function translate(
  language: Language,
  key: TranslationKey,
  params?: Record<string, string | number>,
): string {
  const template = dictionaries[language][key] ?? en[key]
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in params ? String(params[name]) : match,
  )
}
