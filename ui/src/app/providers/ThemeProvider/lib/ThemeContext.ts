import { createContext, useContext } from 'react'
import type { ThemeMode } from '@/shared/const/themes'
import type { ThemeTokens } from '../config/themeConfig'

export interface ThemeContextValue {
  isDarkMode: boolean
  themeMode: ThemeMode
  setTheme: (theme: ThemeMode) => void
  toggleTheme: () => void
  tokens: ThemeTokens
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)

export function useThemeContext(): ThemeContextValue {
  const context = useContext(ThemeContext)
  if (!context) {
    throw new Error('useThemeContext must be used within a ThemeProvider')
  }
  return context
}
