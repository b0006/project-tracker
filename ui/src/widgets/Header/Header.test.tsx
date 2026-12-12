import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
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
vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
    LANGUAGE_CONFIGS: [
      { id: 'ru', label: 'RU' },
      { id: 'en', label: 'EN' },
    ],
  }
})

const viewport = (width: number) =>
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    return {
      matches: (!min || width >= Number(min[1])) && (!max || width <= Number(max[1])),
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    } as MediaQueryList
  })

const LENA = { id: 1, username: 'lena', name: 'Lena Petrova', role: 'lead', avatar_color: null } as User

const renderHeader = (
  onOpenSearch = vi.fn(),
  phone?: { onOpenNav: () => void },
  me: User = LENA,
) => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(setUser(me))
  render(
    <Provider store={store}>
      <MemoryRouter>
        <Header
          collapsed={false}
          onOpenSearch={onOpenSearch}
          isPhone={Boolean(phone)}
          onOpenNav={phone?.onOpenNav}
        />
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

describe('Header role tag (08 UI-SPEC §2)', () => {
  it('a sub-lead sees one sub-lead tag in the account menu', async () => {
    renderHeader(vi.fn(), undefined, { ...LENA, role: 'member', can_assign: true } as User)
    fireEvent.click(screen.getByRole('button', { name: 'Account menu for Lena Petrova' }))
    expect(await screen.findByText('sub-lead')).toBeInTheDocument()
    expect(screen.queryByText('member')).not.toBeInTheDocument()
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

describe('Header at phone width (U27)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('starts at the left edge and opens the navigation from a menu button', () => {
    viewport(600)
    const onOpenNav = vi.fn()
    renderHeader(vi.fn(), { onOpenNav })
    const bar = document.querySelector('.ant-layout-header') as HTMLElement
    expect(bar).toHaveStyle({ left: '0px' })
    const btn = screen.getByRole('button', { name: 'Open navigation' })
    expect(btn.querySelector('.anticon-menu')).not.toBeNull()
    fireEvent.click(btn)
    expect(onOpenNav).toHaveBeenCalledTimes(1)
    // Between sm and md the title still shows.
    expect(screen.getByText(APP_NAME)).toBeInTheDocument()
  })

  it('hides the app title below sm', () => {
    viewport(375)
    renderHeader(vi.fn(), { onOpenNav: vi.fn() })
    expect(screen.queryByText(APP_NAME)).toBeNull()
  })

  it('on a desktop shows no menu button and offsets past the sidebar', () => {
    viewport(1280)
    renderHeader()
    expect(screen.queryByRole('button', { name: 'Open navigation' })).toBeNull()
    expect(screen.getByText(APP_NAME)).toBeInTheDocument()
    const bar = document.querySelector('.ant-layout-header') as HTMLElement
    expect(bar).toHaveStyle({ left: '220px' })
  })
})
