import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { LanguageProvider } from '@/app/providers/LanguageProvider'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import { LanguageSwitcher } from './LanguageSwitcher'

const renderWithLanguage = (ui: React.ReactElement) =>
  render(<LanguageProvider>{ui}</LanguageProvider>)

describe('LanguageSwitcher', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('renders the two language options', () => {
    renderWithLanguage(<LanguageSwitcher />)
    expect(screen.getByText('RU')).toBeInTheDocument()
    expect(screen.getByText('EN')).toBeInTheDocument()
  })

  it('persists the chosen language to localStorage on click', () => {
    renderWithLanguage(<LanguageSwitcher />)
    fireEvent.click(screen.getByText('EN'))
    expect(localStorage.getItem(STORAGE_KEYS.language)).toBe('en')
  })
})
