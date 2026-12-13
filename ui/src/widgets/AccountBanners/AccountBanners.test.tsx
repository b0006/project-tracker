import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { AccountBanners } from './index'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

const EMAIL = 'ivan@example.com'
const LINK_TITLE = 'Signed in with an email link. Set a new password?'
const CONFIRM_TITLE = `Check ${EMAIL} to confirm your address.`
const CONFIRM_BODY = 'Confirming makes sure sign-in links reach you.'
const RATE_LIMITED = 'Too many attempts. Wait a few minutes and try again.'
const DISMISSED_KEY = 'emailBannerDismissed'

const baseUser = {
  id: 3,
  username: 'andrey',
  name: 'Andrey',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  email: null,
  email_verified: false,
  telegram_handle: null,
} as User

const unconfirmed = { email: EMAIL, email_verified: false }

// Unsigned test access JWTs (base64url payload). `amr: 'link'` plus `auth_time` is what a sign-in by
// email link yields (D-10); a refreshed token has neither.
const b64url = (o: object) =>
  btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
const accessJwt = (claims: object = {}) => {
  const now = Math.floor(Date.now() / 1000)
  return `${b64url({ alg: 'none' })}.${b64url({ sub: '3', exp: now + 3600, iat: now, ...claims })}.sig`
}
const linkJwt = (secondsAgo = 60) =>
  accessJwt({ amr: 'link', auth_time: Math.floor(Date.now() / 1000) - secondsAgo })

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

const Where = () => {
  const { pathname, hash } = useLocation()
  return <div data-testid="where">{`${pathname}${hash}`}</div>
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const renderBanners = (over: Partial<User> = {}, path = '/') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...baseUser, ...over }))
  render(
    <Provider store={store}>
      <App>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route
              path="*"
              element={
                <>
                  <AccountBanners />
                  <Where />
                </>
              }
            />
          </Routes>
        </MemoryRouter>
      </App>
    </Provider>,
  )
  return store
}

const alertOf = (title: string) => screen.getByText(title).closest('.ant-alert') as HTMLElement
const closeOf = (alert: HTMLElement) => alert.querySelector('.ant-alert-close-icon') as HTMLElement

describe('AccountBanners', () => {
  const fetchMock = vi.fn()
  let resendResponse: () => Response

  beforeEach(() => {
    sessionStorage.clear()
    localStorage.clear()
    clearAccessToken()
    viewport(1024)
    resendResponse = () => json(202, { message: 'sent' })
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (req: Request) => {
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (path === '/auth/verify-email/resend') return resendResponse()
      return json(404, { code: 'not_found' })
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  describe('the link-session banner (D-10, U29, U30)', () => {
    it('shows an info Alert whose small default action goes to /settings#password', async () => {
      setAccessToken(linkJwt())
      renderBanners()
      const alert = alertOf(LINK_TITLE)
      expect(alert).toHaveClass('ant-alert-info')
      const action = within(alert).getByRole('button', { name: 'Set a new password' })
      expect(action).toHaveClass('ant-btn-sm')
      expect(action).not.toHaveClass('ant-btn-primary')
      fireEvent.click(action)
      await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/settings#password'))
    })

    it('is not shown on /settings, where the password card has its own note', () => {
      setAccessToken(linkJwt())
      renderBanners({}, '/settings')
      expect(screen.queryByText(LINK_TITLE)).toBeNull()
    })

    it('is not shown without a link session', () => {
      setAccessToken(accessJwt())
      renderBanners()
      expect(screen.queryByText(LINK_TITLE)).toBeNull()
    })

    it('closing it hides it for the rest of the window, with no storage', () => {
      setAccessToken(linkJwt())
      renderBanners()
      fireEvent.click(closeOf(alertOf(LINK_TITLE)))
      expect(screen.queryByText(LINK_TITLE)).toBeNull()
      expect(sessionStorage.length).toBe(0)
      expect(localStorage.length).toBe(0)
    })

    it('goes away by itself when the window ends (one timer)', () => {
      vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
      vi.setSystemTime(new Date('2026-11-13T13:20:00Z'))
      setAccessToken(linkJwt(60))
      renderBanners()
      expect(screen.getByText(LINK_TITLE)).toBeInTheDocument()
      act(() => vi.advanceTimersByTime(14 * 60 * 1000 - 1000))
      expect(screen.getByText(LINK_TITLE)).toBeInTheDocument()
      act(() => vi.advanceTimersByTime(1001))
      expect(screen.queryByText(LINK_TITLE)).toBeNull()
    })
  })

  describe('the confirm-email banner (D-19, D-20, U29, U30)', () => {
    it('shows while the saved email is unconfirmed, with the body line and a small default Resend', () => {
      renderBanners(unconfirmed)
      const alert = alertOf(CONFIRM_TITLE)
      expect(alert).toHaveClass('ant-alert-info')
      expect(within(alert).getByText(CONFIRM_BODY)).toBeInTheDocument()
      const resend = within(alert).getByRole('button', { name: /Resend confirmation/ })
      expect(resend).toHaveClass('ant-btn-sm')
      expect(resend).not.toHaveClass('ant-btn-link')
      expect(resend).not.toHaveClass('ant-btn-primary')
    })

    it('is absent for a confirmed address and for no address', () => {
      renderBanners({ email: EMAIL, email_verified: true })
      expect(screen.queryByText(CONFIRM_TITLE)).toBeNull()
      expect(screen.queryByText(CONFIRM_BODY)).toBeNull()
    })

    it('is absent without an address', () => {
      renderBanners()
      expect(screen.queryByText(CONFIRM_BODY)).toBeNull()
    })

    it('closing it stores only the address in sessionStorage, never in localStorage', () => {
      renderBanners(unconfirmed)
      fireEvent.click(closeOf(alertOf(CONFIRM_TITLE)))
      expect(screen.queryByText(CONFIRM_TITLE)).toBeNull()
      expect(sessionStorage.getItem(DISMISSED_KEY)).toBe(EMAIL)
      expect(localStorage.length).toBe(0)
    })

    it('stays hidden for the same address and comes back for a different one', () => {
      const store = renderBanners(unconfirmed)
      fireEvent.click(closeOf(alertOf(CONFIRM_TITLE)))
      act(() => {
        store.dispatch(setUser({ ...baseUser, ...unconfirmed, name: 'Refetched' }))
      })
      expect(screen.queryByText(CONFIRM_TITLE)).toBeNull()
      act(() => {
        store.dispatch(setUser({ ...baseUser, email: 'boris@example.com', email_verified: false }))
      })
      expect(screen.getByText('Check boris@example.com to confirm your address.')).toBeInTheDocument()
    })

    it('a dismissal from earlier in this session keeps it hidden on a new mount', () => {
      sessionStorage.setItem(DISMISSED_KEY, EMAIL)
      renderBanners(unconfirmed)
      expect(screen.queryByText(CONFIRM_TITLE)).toBeNull()
    })

    it('Resend toasts the 48-hour line', async () => {
      renderBanners(unconfirmed)
      fireEvent.click(within(alertOf(CONFIRM_TITLE)).getByRole('button', { name: /Resend confirmation/ }))
      expect(
        await screen.findByText(`Confirmation link sent to ${EMAIL}. It works for 48 hours.`),
      ).toBeInTheDocument()
    })

    it('a rate-limited Resend toasts the shared line', async () => {
      resendResponse = () => json(429, { detail: 'Too many requests.', code: 'rate_limited' })
      renderBanners(unconfirmed)
      fireEvent.click(within(alertOf(CONFIRM_TITLE)).getByRole('button', { name: /Resend confirmation/ }))
      expect(await screen.findByText(RATE_LIMITED)).toBeInTheDocument()
    })
  })

  describe('layout (Interaction Contract 6)', () => {
    it('puts the link banner first, 16px apart and 16px above the page', () => {
      setAccessToken(linkJwt())
      renderBanners(unconfirmed)
      const alerts = Array.from(document.querySelectorAll('.ant-alert'))
      expect(alerts.map((a) => a.querySelector('.ant-alert-title')?.textContent)).toEqual([
        LINK_TITLE,
        CONFIRM_TITLE,
      ])
      const stack = alerts[0].parentElement as HTMLElement
      expect(stack).toBe(alerts[1].parentElement)
      expect(stack).toHaveStyle({ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '16px' })
    })

    it('renders nothing (no gap) when no banner applies', () => {
      renderBanners({ email: EMAIL, email_verified: true })
      expect(document.querySelector('.ant-alert')).toBeNull()
      expect(screen.getByTestId('where').previousElementSibling).toBeNull()
    })

    it('from sm up, each action sits in the action slot', () => {
      setAccessToken(linkJwt())
      renderBanners(unconfirmed)
      for (const title of [LINK_TITLE, CONFIRM_TITLE]) {
        const alert = alertOf(title)
        expect(alert.querySelector('.ant-alert-actions button')).not.toBeNull()
        expect(alert.querySelector('.ant-alert-description button')).toBeNull()
      }
    })

    it('below sm, each action renders inside the description instead', () => {
      viewport(375)
      setAccessToken(linkJwt())
      renderBanners(unconfirmed)
      for (const title of [LINK_TITLE, CONFIRM_TITLE]) {
        const alert = alertOf(title)
        expect(alert.querySelector('.ant-alert-actions')).toBeNull()
        expect(alert.querySelector('.ant-alert-description button')).not.toBeNull()
      }
      expect(within(alertOf(CONFIRM_TITLE)).getByText(CONFIRM_BODY)).toBeInTheDocument()
    })
  })
})
