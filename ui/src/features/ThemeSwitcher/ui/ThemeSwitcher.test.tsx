import { render, screen, fireEvent } from '@testing-library/react'
import { describe, expect, it, beforeEach } from 'vitest'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import { ThemeSwitcher } from './ThemeSwitcher'

const renderWithTheme = (ui: React.ReactElement) =>
  render(<ThemeProvider>{ui}</ThemeProvider>)

describe('ThemeSwitcher', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('renders the three theme options', () => {
    renderWithTheme(<ThemeSwitcher />)
    expect(screen.getByText('Light')).toBeInTheDocument()
    expect(screen.getByText('Dark')).toBeInTheDocument()
    expect(screen.getByText('System')).toBeInTheDocument()
  })

  it('persists the chosen mode to localStorage on click', () => {
    renderWithTheme(<ThemeSwitcher />)
    fireEvent.click(screen.getByText('Dark'))
    expect(localStorage.getItem(STORAGE_KEYS.theme)).toBe('dark')
  })
})
