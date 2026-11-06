import type { ThemeMode } from '@/shared/const/themes'
import { DARK_THEMES, VALID_THEMES } from '@/shared/const/themes'

export interface BaseThemeTokens {
  colorBgHeader: string
  colorBgSidebar: string
  colorBgContent: string
}

export type ThemeTokens = BaseThemeTokens

export interface ThemeConfig {
  id: ThemeMode
  icon: string
  label: string
  isDark: boolean
  tokens: ThemeTokens
}

const lightThemeTokens: BaseThemeTokens = {
  colorBgHeader: '#e6e6e6',
  colorBgSidebar: '#f0f0f0',
  colorBgContent: '#ffffff',
}

const darkThemeTokens: BaseThemeTokens = {
  colorBgHeader: '#1a1a1a',
  colorBgSidebar: '#242424',
  colorBgContent: '#2e2e2e',
}

const themeTokensMap: Record<ThemeMode, ThemeTokens> = {
  light: lightThemeTokens,
  dark: darkThemeTokens,
  system: lightThemeTokens, // overridden at runtime based on OS preference
}

const themeIconsMap: Record<ThemeMode, string> = {
  light: 'SunOutlined',
  dark: 'MoonOutlined',
  system: 'DesktopOutlined',
}

const themeLabelMap: Record<ThemeMode, string> = {
  light: 'Light',
  dark: 'Dark',
  system: 'System',
}

export const THEME_CONFIGS: ThemeConfig[] = VALID_THEMES.map((id) => ({
  id,
  icon: themeIconsMap[id],
  label: themeLabelMap[id],
  isDark: id === 'system' ? false : DARK_THEMES.includes(id),
  tokens: themeTokensMap[id],
}))

export function getThemeTokens(themeMode: ThemeMode, isDarkMode: boolean): ThemeTokens {
  const config = THEME_CONFIGS.find((c) => c.id === themeMode)
  if (config && themeMode !== 'system') return config.tokens
  return isDarkMode ? darkThemeTokens : lightThemeTokens
}
