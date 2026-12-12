import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { Link, MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import { AppShell } from './AppShell'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

vi.mock('@/features/Logout', () => ({ useLogout: () => vi.fn() }))
vi.mock('@/widgets/NotificationBell', () => ({ NotificationBell: () => null }))
vi.mock('@/widgets/AccountBanners', () => ({
  AccountBanners: () => <div data-testid="account-banners" />,
}))
vi.mock('@/widgets/QuickOpen', () => ({
  QuickOpen: () => null,
  useQuickOpenShortcut: () => ({ open: false, setOpen: () => {}, restoreFocus: () => {} }),
}))
vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({
    isDarkMode: false,
    toggleTheme: () => {},
    tokens: { colorBgHeader: '', colorBgSidebar: 'transparent', colorBgContent: '' },
  }),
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

/** A viewport `width` px wide: answers AntD's min-width / max-width breakpoint queries. */
const viewport = (width: number) => {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    const matches = (!min || width >= Number(min[1])) && (!max || width <= Number(max[1]))
    return {
      matches,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    } as MediaQueryList
  })
}

const renderShell = (role: 'lead' | 'member' = 'member', path = '/') => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(
    setUser({ id: 1, username: 'me', name: 'Me', role, avatar_color: null } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route element={<AppShell />}>
              <Route
                path="/"
                element={
                  <>
                    <div>Home page</div>
                    {/* Stands in for any navigation that is not a menu click (Back, a link). */}
                    <Link to="/board">elsewhere</Link>
                    <HomeForward />
                  </>
                }
              />
              <Route path="/board" element={<BoardStub />} />
            </Route>
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

// Board page with history buttons, standing in for the browser's Back and Forward.
const BoardStub = () => {
  const navigate = useNavigate()
  return (
    <>
      <div>Board page</div>
      <button onClick={() => navigate(-1)}>history back</button>
    </>
  )
}
const HomeForward = () => {
  const navigate = useNavigate()
  return <button onClick={() => navigate(1)}>history forward</button>
}

const content = () => screen.getByText(/page$/).closest('.ant-layout-content') as HTMLElement
const header = () => document.querySelector('.ant-layout-header') as HTMLElement

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

describe('AppShell at phone width (below md, U27)', () => {
  it('renders no fixed Sider and gives the content the full width with 16px padding', () => {
    viewport(375)
    renderShell()
    expect(document.querySelector('.ant-layout-sider')).toBeNull()
    expect(content()).toHaveStyle({ marginLeft: '0px', padding: '16px' })
    expect(header()).toHaveStyle({ left: '0px' })
  })

  it('opens the same menu in a left Drawer from the header button', async () => {
    viewport(375)
    renderShell('member')
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    const drawer = await waitFor(() => {
      const el = document.querySelector('.ant-drawer-left.ant-drawer-open')
      if (!el) throw new Error('drawer not open')
      return el as HTMLElement
    })
    const labels = within(drawer).getAllByRole('menuitem').map((el) => el.textContent)
    expect(labels.slice(0, 6)).toEqual(['My work', 'Team', 'Daily', 'Meetings', 'Report', 'Board'])
    // Members never get Users, in the Drawer either.
    expect(labels).not.toContain('Users')
  })

  it('a lead sees Users in the Drawer', async () => {
    viewport(375)
    renderShell('lead')
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    await waitFor(() => expect(screen.getByRole('menuitem', { name: /Users/ })).toBeInTheDocument())
  })

  it('navigates and closes the Drawer when an item is picked', async () => {
    viewport(375)
    renderShell()
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: /Board/ }))
    expect(await screen.findByText('Board page')).toBeInTheDocument()
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
  })

  it('closes the Drawer from its close button', async () => {
    viewport(375)
    renderShell()
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Close navigation' }))
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
    expect(screen.getByText('Home page')).toBeInTheDocument()
  })

  // UI2-WR-03: Back, or any link outside the menu, must not leave the Drawer over the new page.
  it('closes the Drawer on any route change, not only a menu click', async () => {
    viewport(375)
    renderShell()
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).not.toBeNull())
    fireEvent.click(screen.getByRole('link', { name: 'elsewhere', hidden: true }))
    expect(await screen.findByText('Board page')).toBeInTheDocument()
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
  })

  // R2-WR-02: history keeps each entry's key, so Back then Forward must not reopen the Drawer.
  it('does not reopen the Drawer on Back then Forward', async () => {
    viewport(375)
    renderShell()
    fireEvent.click(screen.getByRole('link', { name: 'elsewhere' }))
    expect(await screen.findByText('Board page')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).not.toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'history back', hidden: true }))
    expect(await screen.findByText('Home page')).toBeInTheDocument()
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: 'history forward', hidden: true }))
    expect(await screen.findByText('Board page')).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 50))
    expect(document.querySelector('.ant-drawer-open')).toBeNull()
  })

  // UI2-IN-06: the menu button says whether the Drawer is open, and the Drawer has a name.
  it('marks the menu button expanded and names the Drawer', async () => {
    viewport(375)
    renderShell()
    const btn = screen.getByRole('button', { name: 'Open navigation' })
    expect(btn).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(btn)
    await waitFor(() => expect(btn).toHaveAttribute('aria-expanded', 'true'))
    expect(document.querySelector('[role="dialog"][aria-label="Navigation"]')).not.toBeNull()
  })

  it('ignores the stored collapsed state on a phone', () => {
    localStorage.setItem(STORAGE_KEYS.sidebarCollapsed, 'true')
    viewport(375)
    renderShell()
    expect(content()).toHaveStyle({ marginLeft: '0px' })
  })
})

describe('AppShell from md up (unchanged)', () => {
  it('renders the fixed Sider, no menu button and 24px padding', () => {
    viewport(1280)
    renderShell()
    expect(document.querySelector('.ant-layout-sider')).not.toBeNull()
    expect(screen.queryByRole('button', { name: 'Open navigation' })).toBeNull()
    expect(content()).toHaveStyle({ marginLeft: '220px', padding: '24px' })
  })

  it('keeps the stored collapsed state', () => {
    localStorage.setItem(STORAGE_KEYS.sidebarCollapsed, 'true')
    viewport(800)
    renderShell()
    expect(document.querySelector('.ant-layout-sider-collapsed')).not.toBeNull()
    expect(content()).toHaveStyle({ marginLeft: '48px' })
  })
})

describe('AppShell: account banners (U29, Interaction Contract 6)', () => {
  it('renders the banners inside the content, directly above the page', () => {
    viewport(1024)
    renderShell()
    const banners = screen.getByTestId('account-banners')
    expect(content()).toContainElement(banners)
    expect(banners.nextElementSibling).toHaveTextContent('Home page')
  })
})
