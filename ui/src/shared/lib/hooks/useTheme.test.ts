import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useTheme } from './useTheme'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'

describe('useTheme', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('defaults to "system" when nothing is stored', () => {
    const { result } = renderHook(() => useTheme())
    expect(result.current.themeMode).toBe('system')
  })

  it('reads the stored mode on mount', () => {
    localStorage.setItem(STORAGE_KEYS.theme, 'dark')
    const { result } = renderHook(() => useTheme())
    expect(result.current.themeMode).toBe('dark')
    expect(result.current.isDarkMode).toBe(true)
  })

  it('isDarkMode follows explicit modes regardless of system preference', () => {
    localStorage.setItem(STORAGE_KEYS.theme, 'light')
    const { result } = renderHook(() => useTheme())
    expect(result.current.isDarkMode).toBe(false)
  })

  it('setTheme persists to localStorage and updates state', () => {
    const { result } = renderHook(() => useTheme())
    act(() => result.current.setTheme('dark'))
    expect(localStorage.getItem(STORAGE_KEYS.theme)).toBe('dark')
    expect(result.current.themeMode).toBe('dark')
    expect(result.current.isDarkMode).toBe(true)
  })

  it('ignores invalid stored values and falls back to "system"', () => {
    localStorage.setItem(STORAGE_KEYS.theme, 'neon-green')
    const { result } = renderHook(() => useTheme())
    expect(result.current.themeMode).toBe('system')
  })

  it('toggleTheme flips between light and dark', () => {
    localStorage.setItem(STORAGE_KEYS.theme, 'light')
    const { result } = renderHook(() => useTheme())
    act(() => result.current.toggleTheme())
    expect(result.current.themeMode).toBe('dark')
    act(() => result.current.toggleTheme())
    expect(result.current.themeMode).toBe('light')
  })
})
