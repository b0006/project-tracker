import { describe, expect, it } from 'vitest'
import { THEME_CONFIGS, getThemeTokens } from './themeConfig'

describe('THEME_CONFIGS', () => {
  it('exposes exactly light/dark/system', () => {
    expect(THEME_CONFIGS.map((c) => c.id).sort()).toEqual(['dark', 'light', 'system'])
  })

  it('marks dark as dark, light as light, system as non-dark (runtime overrides via OS)', () => {
    const byId = Object.fromEntries(THEME_CONFIGS.map((c) => [c.id, c]))
    expect(byId.dark.isDark).toBe(true)
    expect(byId.light.isDark).toBe(false)
    expect(byId.system.isDark).toBe(false)
  })
})

describe('getThemeTokens', () => {
  it('returns explicit tokens for "light" regardless of system preference', () => {
    const t = getThemeTokens('light', true)
    expect(t.colorBgContent).toBe('#ffffff')
  })

  it('returns explicit tokens for "dark" regardless of system preference', () => {
    const t = getThemeTokens('dark', false)
    expect(t.colorBgContent).toBe('#2e2e2e')
  })

  it('defers to isDarkMode when mode is "system"', () => {
    expect(getThemeTokens('system', true).colorBgContent).toBe('#2e2e2e')
    expect(getThemeTokens('system', false).colorBgContent).toBe('#ffffff')
  })
})
