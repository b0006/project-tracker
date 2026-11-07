import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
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

const renderHeader = () => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(
    setUser({ id: 1, username: 'lena', name: 'Lena Petrova', role: 'lead', avatar_color: null } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter>
        <Header collapsed={false} />
      </MemoryRouter>
    </Provider>,
  )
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
