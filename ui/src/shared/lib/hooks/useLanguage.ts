import { useCallback, useEffect, useState } from 'react'
import type { Language } from '@/shared/const/languages'
import { DEFAULT_LANGUAGE } from '@/shared/const/languages'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'

const LANGUAGE_STORAGE_KEY = STORAGE_KEYS.language

export function getStoredLanguage(): Language {
  const stored = localStorage.getItem(LANGUAGE_STORAGE_KEY)
  if (stored === 'ru' || stored === 'en') {
    return stored
  }
  return DEFAULT_LANGUAGE
}

export function useLanguage() {
  const [language, setLanguageState] = useState<Language>(getStoredLanguage)

  useEffect(() => {
    document.documentElement.lang = language
  }, [language])

  const setLanguage = useCallback((lang: Language) => {
    setLanguageState(lang)
    localStorage.setItem(LANGUAGE_STORAGE_KEY, lang)
  }, [])

  return { language, setLanguage }
}
