import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { Header } from './Header'

// AntD's Dropdown and Avatar measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const logout = vi.fn()
vi.mock('@/features/Logout', () => ({ useLogout: () => logout }))
vi.mock('@/widgets/NotificationBell', () => ({ NotificationBell: () => null }))
vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({ isDarkMode: false, toggleTheme: vi.fn(), tokens: { colorBgHeader: '' } }),
}))

const renderHeader = (onOpenSearch = vi.fn()) => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(
    setUser({ id: 1, username: 'lena', name: 'Lena Petrova', role: 'lead', avatar_color: null } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter>
        <Header collapsed={false} onOpenSearch={onOpenSearch} />
      </MemoryRouter>
    </Provider>,
  )
  return { onOpenSearch }
}

describe('Header user menu (UI audit fix 1)', () => {
  it('the trigger is a focusable, named button', () => {
    renderHeader()
    const trigger = screen.getByRole('button', { name: 'Account menu for Lena Petrova' })
    trigger.focus()
    expect(trigger).toHaveFocus()
  })

  it('opens on click (not only on hover) and offers Settings and Log out', async () => {
    renderHeader()
    fireEvent.click(screen.getByRole('button', { name: 'Account menu for Lena Petrova' }))
    expect(await screen.findByText('Settings')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Log out'))
    expect(logout).toHaveBeenCalled()
  })
})

describe('Header search trigger (UI-SPEC U4)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('below sm it is icon-only with an aria-label and opens Quick open', () => {
    const { onOpenSearch } = renderHeader()
    const trigger = screen.getByRole('button', { name: 'Search tickets (Ctrl+K)' })
    expect(trigger).not.toHaveTextContent('Search')
    fireEvent.click(trigger)
    expect(onOpenSearch).toHaveBeenCalledTimes(1)
  })

  it('from sm up it shows the Search label and the Ctrl K hint', () => {
    vi.spyOn(window, 'matchMedia').mockImplementation(
      (query: string) =>
        ({
          matches: true,
          media: query,
          onchange: null,
          addListener: () => {},
          removeListener: () => {},
          addEventListener: () => {},
          removeEventListener: () => {},
          dispatchEvent: () => false,
        }) as MediaQueryList,
    )
    const { onOpenSearch } = renderHeader()
    const trigger = screen.getByRole('button', { name: 'Search tickets (Ctrl+K)' })
    expect(trigger).toHaveTextContent('Search')
    expect(within(trigger).getByText('Ctrl K').closest('kbd')).not.toBeNull()
    fireEvent.click(trigger)
    expect(onOpenSearch).toHaveBeenCalledTimes(1)
  })
})
