import { memo } from 'react'
import { Radio, Space } from 'antd'
import { SunOutlined, MoonOutlined, DesktopOutlined } from '@ant-design/icons'
import { useThemeContext, THEME_CONFIGS } from '@/shared/lib/theme'
import type { ThemeMode } from '@/shared/const/themes'

const ICON_MAP: Record<string, React.ReactNode> = {
  SunOutlined: <SunOutlined />,
  MoonOutlined: <MoonOutlined />,
  DesktopOutlined: <DesktopOutlined />,
}

interface ThemeSwitcherProps {
  short?: boolean
}

export const ThemeSwitcher = memo(({ short }: ThemeSwitcherProps) => {
  const { themeMode, setTheme } = useThemeContext()

  if (short) {
    return (
      <Radio.Group
        value={themeMode}
        onChange={(e) => setTheme(e.target.value as ThemeMode)}
        optionType="button"
        size="small"
      >
        {THEME_CONFIGS.map((config) => (
          <Radio.Button key={config.id} value={config.id} aria-label={config.label}>
            {ICON_MAP[config.icon]}
          </Radio.Button>
        ))}
      </Radio.Group>
    )
  }

  return (
    <Radio.Group
      value={themeMode}
      onChange={(e) => setTheme(e.target.value as ThemeMode)}
      optionType="button"
      buttonStyle="solid"
    >
      {THEME_CONFIGS.map((config) => (
        <Radio.Button key={config.id} value={config.id}>
          <Space>
            {ICON_MAP[config.icon]}
            {config.label}
          </Space>
        </Radio.Button>
      ))}
    </Radio.Group>
  )
})

ThemeSwitcher.displayName = 'ThemeSwitcher'
