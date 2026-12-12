export type Language = 'ru' | 'en'

export const VALID_LANGUAGES: Language[] = ['ru', 'en']

/** The interface language on first load; the user's choice is kept in localStorage. */
export const DEFAULT_LANGUAGE: Language = 'ru'
