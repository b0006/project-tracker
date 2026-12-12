import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { DEFAULT_LANGUAGE } from '@/shared/const/languages'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import { getStoredLanguage, useLanguage } from './useLanguage'

describe('useLanguage', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.lang = ''
  })

  it('defaults to ru when nothing is stored', () => {
    expect(getStoredLanguage()).toBe(DEFAULT_LANGUAGE)
    expect(DEFAULT_LANGUAGE).toBe('ru')
  })

  it('reads a stored language', () => {
    localStorage.setItem(STORAGE_KEYS.language, 'en')
    expect(getStoredLanguage()).toBe('en')
  })

  it('ignores an invalid stored value', () => {
    localStorage.setItem(STORAGE_KEYS.language, 'de')
    expect(getStoredLanguage()).toBe(DEFAULT_LANGUAGE)
  })

  it('sets the document lang on mount', () => {
    renderHook(() => useLanguage())
    expect(document.documentElement.lang).toBe('ru')
  })

  it('setLanguage persists the choice and updates the document lang', () => {
    const { result } = renderHook(() => useLanguage())
    act(() => result.current.setLanguage('en'))
    expect(result.current.language).toBe('en')
    expect(localStorage.getItem(STORAGE_KEYS.language)).toBe('en')
    expect(document.documentElement.lang).toBe('en')
  })
})
