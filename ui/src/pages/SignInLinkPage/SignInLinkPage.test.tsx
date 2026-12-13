import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { SignInLinkPage } from './SignInLinkPage'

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

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const ACCESS = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'LINK-AT' })}.sig`
const LINK_TOKEN = 'tok123'
const USER = {
  id: 7,
  username: 'ivan',
  name: 'Ivan',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
}

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

// The router's location is a MemoryRouter; the fragment is read from the real window URL, which
// is what the browser shows in the address bar.
const openAt = (url: string) => window.history.replaceState(null, '', url)

const renderPage = (store = makeStore()) => {
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/signin/link']}>
        <App>
          <Routes>
            <Route path="/signin/link" element={<SignInLinkPage />} />
            <Route path="/" element={<div>HOME PAGE</div>} />
            <Route path="/login" element={<div>LOGIN PAGE</div>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { store, view }
}

type Handler = (req: Request) => Response | Promise<Response>

describe('/signin/link', () => {
  const fetchMock = vi.fn()
  let handlers: Record<string, Handler>
  const bodies: Record<string, unknown[]> = {}

  beforeEach(() => {
    fetchMock.mockReset()
    for (const k of Object.keys(bodies)) delete bodies[k]
    handlers = {
      '/auth/email-link/consume': () =>
        json(200, { access_token: ACCESS, expires_in: 3600, user: USER }),
    }
    fetchMock.mockImplementation(async (req: Request) => {
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'POST') {
        ;(bodies[path] ??= []).push(await req.clone().json())
      }
      const handler = handlers[path]
      return handler ? handler(req) : json(404, { code: 'not_found' })
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    clearAccessToken()
    localStorage.clear()
    sessionStorage.clear()
    vi.unstubAllGlobals()
    openAt('/')
  })

  it('opening the link sends nothing and clears the fragment; pressing Sign in signs in and goes to /', async () => {
    openAt(`/signin/link#${LINK_TOKEN}`)
    const { store } = renderPage()

    const button = await screen.findByRole('button', { name: 'Sign in' })
    expect(screen.getByText('Finish signing in')).toBeInTheDocument()
    expect(screen.getByText('Press the button to sign in. This link works once.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(window.location.hash).toBe('')
    expect(window.location.pathname).toBe('/signin/link')

    fireEvent.click(button)

    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(bodies['/auth/email-link/consume']).toEqual([{ token: LINK_TOKEN }])
    expect(store.getState().auth.user).toMatchObject({ id: 7, username: 'ivan' })
    expect(getAccessToken()).toBe(ACCESS)
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/$/)
  })

  const expectIncomplete = () => {
    expect(screen.getByText('This sign-in link is incomplete.')).toBeInTheDocument()
    expect(
      screen.getByText('Open the link from the email again, or ask for a new one.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign in' })).toBeNull()
    const back = screen.getByRole('button', { name: 'Back to sign in' })
    expect(back).toHaveClass('ant-btn-primary', 'ant-btn-lg', 'ant-btn-block')
    return back
  }

  it('without a fragment the page says the link is incomplete and Back to sign in goes to /login', async () => {
    openAt('/signin/link')
    renderPage()
    const back = await screen.findByRole('button', { name: 'Back to sign in' })
    expectIncomplete()
    expect(screen.getByRole('alert')).toHaveTextContent('This sign-in link is incomplete.')
    expect(fetchMock).not.toHaveBeenCalled()

    fireEvent.click(back)
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('an empty fragment is an incomplete link too', async () => {
    openAt('/signin/link#')
    renderPage()
    await screen.findByRole('button', { name: 'Back to sign in' })
    expectIncomplete()
  })

  it('the clear replaces the history entry, so Back cannot restore it and a reload shows the incomplete state', async () => {
    openAt(`/signin/link#${LINK_TOKEN}`)
    const entries = window.history.length
    const { view } = renderPage()
    await screen.findByRole('button', { name: 'Sign in' })
    expect(window.location.href).not.toContain(LINK_TOKEN)
    expect(window.history.length).toBe(entries)

    // A reload: the same URL, now without the fragment.
    view.unmount()
    renderPage()
    await screen.findByRole('button', { name: 'Back to sign in' })
    expectIncomplete()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('a link opened in the tab that shows "incomplete" takes the new token and clears the URL', async () => {
    openAt('/signin/link')
    renderPage()
    await screen.findByRole('button', { name: 'Back to sign in' })
    expectIncomplete()

    // Same document, only the fragment differs: no reload, a new history entry with the token.
    act(() => {
      window.history.pushState(null, '', `/signin/link#${LINK_TOKEN}`)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })

    const button = await screen.findByRole('button', { name: 'Sign in' })
    expect(window.location.hash).toBe('')
    expect(window.location.href).not.toContain(LINK_TOKEN)
    expect(fetchMock).not.toHaveBeenCalled()
    fireEvent.click(button)
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/consume']).toEqual([{ token: LINK_TOKEN }])
  })

  it('a new link opened after an invalid one starts over with Sign in', async () => {
    handlers['/auth/email-link/consume'] = () =>
      json(400, { detail: 'Invalid or expired link.', code: 'invalid_link' })
    openAt('/signin/link#old-token')
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    await screen.findByRole('button', { name: 'Back to sign in' })

    handlers['/auth/email-link/consume'] = () =>
      json(200, { access_token: ACCESS, expires_in: 3600, user: USER })
    act(() => {
      window.history.pushState(null, '', `/signin/link#${LINK_TOKEN}`)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })

    const button = await screen.findByRole('button', { name: 'Sign in' })
    expect(
      screen.queryByText('This sign-in link or code is invalid or has expired. Ask for a new one.'),
    ).toBeNull()
    expect(window.location.hash).toBe('')
    fireEvent.click(button)
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/consume']).toEqual([
      { token: 'old-token' },
      { token: LINK_TOKEN },
    ])
  })

  it('Sign in is the focused control, so Enter completes the step', async () => {
    openAt(`/signin/link#${LINK_TOKEN}`)
    renderPage()
    const button = await screen.findByRole('button', { name: 'Sign in' })
    expect(button).toHaveClass('ant-btn-primary', 'ant-btn-lg', 'ant-btn-block')
    await waitFor(() => expect(button).toHaveFocus())
  })

  it('an invalid link shows the shared invalid_link line and the button becomes Back to sign in', async () => {
    handlers['/auth/email-link/consume'] = () =>
      json(400, { detail: 'Invalid or expired link.', code: 'invalid_link' })
    openAt(`/signin/link#${LINK_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText(
        'This sign-in link or code is invalid or has expired. Ask for a new one.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Sign in$/ })).toBeNull()
    const back = screen.getByRole('button', { name: 'Back to sign in' })
    expect(back).toHaveClass('ant-btn-primary', 'ant-btn-lg', 'ant-btn-block')
    expect(getAccessToken()).toBeNull()

    fireEvent.click(back)
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/consume']).toHaveLength(1)
  })

  it('a rate limit shows its line and keeps Sign in for a retry', async () => {
    handlers['/auth/email-link/consume'] = () =>
      json(429, { detail: 'Too many requests.', code: 'rate_limited' })
    openAt(`/signin/link#${LINK_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Back to sign in' })).toBeNull()

    handlers['/auth/email-link/consume'] = () =>
      json(200, { access_token: ACCESS, expires_in: 3600, user: USER })
    fireEvent.click(await screen.findByRole('button', { name: /Sign in/ }))
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/consume']).toEqual([{ token: LINK_TOKEN }, { token: LINK_TOKEN }])
  })

  it('a network failure shows the network line and keeps Sign in', async () => {
    handlers['/auth/email-link/consume'] = () => {
      throw new TypeError('Failed to fetch')
    }
    openAt(`/signin/link#${LINK_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText("Couldn't reach the server. Check your connection and try again."),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Sign in/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Back to sign in' })).toBeNull()
  })

  it('the button is loading during the request and a second press sends nothing', async () => {
    let release: (r: Response) => void = () => {}
    handlers['/auth/email-link/consume'] = () =>
      new Promise<Response>((resolve) => {
        release = resolve
      })
    openAt(`/signin/link#${LINK_TOKEN}`)
    renderPage()
    const button = await screen.findByRole('button', { name: 'Sign in' })
    fireEvent.click(button)
    fireEvent.click(button)

    await waitFor(() => expect(button).toHaveClass('ant-btn-loading'))
    fireEvent.click(button)
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))

    release(json(200, { access_token: ACCESS, expires_in: 3600, user: USER }))
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('after a link sign-in no token is in Redux, the RTK cache, localStorage or sessionStorage', async () => {
    openAt(`/signin/link#${LINK_TOKEN}`)
    const { store } = renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    await screen.findByText('HOME PAGE')

    const dump = JSON.stringify({
      state: store.getState(),
      local: { ...localStorage },
      session: { ...sessionStorage },
    })
    expect(dump).not.toContain(ACCESS)
    expect(dump).not.toContain(LINK_TOKEN)
    expect(store.getState().api.mutations).toEqual({})
    expect(window.location.href).not.toContain(LINK_TOKEN)
  })
})
