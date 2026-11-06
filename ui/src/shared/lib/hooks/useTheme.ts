import { useState, useEffect, useCallback } from 'react'
import type { ThemeMode } from '@/shared/const/themes'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'

const THEME_STORAGE_KEY = STORAGE_KEYS.theme

function getSystemPreference(): boolean {
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

function getStoredTheme(): ThemeMode {
  const stored = localStorage.getItem(THEME_STORAGE_KEY)
  if (stored === 'light' || stored === 'dark' || stored === 'system') {
    return stored
  }
  return 'system'
}

export function useTheme() {
  const [themeMode, setThemeMode] = useState<ThemeMode>(getStoredTheme)
  const [systemIsDark, setSystemIsDark] = useState(getSystemPreference)

  const isDarkMode =
    themeMode === 'system' ? systemIsDark : themeMode === 'dark'

  useEffect(() => {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
    const handler = (e: MediaQueryListEvent) => setSystemIsDark(e.matches)
    mediaQuery.addEventListener('change', handler)
    return () => mediaQuery.removeEventListener('change', handler)
  }, [])

  const setTheme = useCallback((theme: ThemeMode) => {
    setThemeMode(theme)
    localStorage.setItem(THEME_STORAGE_KEY, theme)
  }, [])

  const toggleTheme = useCallback(() => {
    const nextTheme = isDarkMode ? 'light' : 'dark'
    setTheme(nextTheme)
  }, [isDarkMode, setTheme])

  return { isDarkMode, themeMode, setTheme, toggleTheme }
}
