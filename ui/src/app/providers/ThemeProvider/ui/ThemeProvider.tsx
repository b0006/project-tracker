import type { ReactNode } from 'react'
import { App, ConfigProvider, theme } from 'antd'
import { useTheme } from '@/shared/lib/hooks'
import { ThemeContext } from '../lib/ThemeContext'
import { getThemeTokens } from '../config/themeConfig'

interface ThemeProviderProps {
  children: ReactNode
}

export function ThemeProvider({ children }: ThemeProviderProps) {
  const { isDarkMode, themeMode, setTheme, toggleTheme } = useTheme()
  const tokens = getThemeTokens(themeMode, isDarkMode)

  return (
    <ThemeContext.Provider value={{ isDarkMode, themeMode, setTheme, toggleTheme, tokens }}>
      <ConfigProvider
        theme={{
          algorithm: isDarkMode ? theme.darkAlgorithm : theme.defaultAlgorithm,
          token: {
            colorBgLayout: tokens.colorBgSidebar,
            colorBgContainer: tokens.colorBgContent,
            colorBgElevated: tokens.colorBgHeader,
          },
        }}
      >
        <App>{children}</App>
      </ConfigProvider>
    </ThemeContext.Provider>
  )
}
