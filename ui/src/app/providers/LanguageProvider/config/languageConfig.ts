import type { Language } from '@/shared/const/languages'
import { VALID_LANGUAGES } from '@/shared/const/languages'

export interface LanguageConfig {
  id: Language
  /** Short UI label for the switcher button. */
  label: string
}

const languageLabelMap: Record<Language, string> = {
  ru: 'RU',
  en: 'EN',
}

export const LANGUAGE_CONFIGS: LanguageConfig[] = VALID_LANGUAGES.map((id) => ({
  id,
  label: languageLabelMap[id],
}))
