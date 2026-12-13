import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { VerifyEmailPage } from './VerifyEmailPage'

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

const VERIFY_TOKEN = 'vtok'

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

// The router's location is a MemoryRouter; the fragment is read from the real window URL, which
// is what the browser shows in the address bar.
const openAt = (url: string) => window.history.replaceState(null, '', url)

const renderPage = (store = makeStore()) => {
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/verify-email']}>
        <App>
          <Routes>
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/" element={<div>HOME PAGE</div>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { store, view }
}

type Handler = (req: Request) => Response | Promise<Response>

describe('/verify-email', () => {
  const fetchMock = vi.fn()
  let handlers: Record<string, Handler>
  const bodies: Record<string, unknown[]> = {}

  beforeEach(() => {
    fetchMock.mockReset()
    for (const k of Object.keys(bodies)) delete bodies[k]
    handlers = {
      '/auth/verify-email': () => json(200, { email_verified: true }),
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

  it('opening the link sends nothing and clears the fragment; Confirm email confirms without signing in', async () => {
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    const { store } = renderPage()

    const button = await screen.findByRole('button', { name: 'Confirm email' })
    expect(screen.getByRole('heading', { level: 3, name: 'Confirm your email' })).toBeInTheDocument()
    expect(
      screen.getByText(/Press the button to confirm this address for your .+ account\./),
    ).toBeInTheDocument()
    expect(button).toHaveClass('ant-btn-primary', 'ant-btn-lg', 'ant-btn-block')
    expect(fetchMock).not.toHaveBeenCalled()
    expect(window.location.hash).toBe('')
    expect(window.location.pathname).toBe('/verify-email')

    fireEvent.click(button)

    expect(await screen.findByText('Email confirmed')).toBeInTheDocument()
    expect(
      screen.getByText('You can now use this address to sign in, by password or by email link.'),
    ).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(bodies['/auth/verify-email']).toEqual([{ token: VERIFY_TOKEN }])
    // D-20: confirming never signs anyone in.
    expect(store.getState().auth.user).toBeNull()
    expect(getAccessToken()).toBeNull()
    expect(screen.queryByRole('button', { name: 'Confirm email' })).toBeNull()

    const home = screen.getByRole('button', { name: 'Go to the tracker' })
    expect(home).toHaveClass('ant-btn-primary')
    fireEvent.click(home)
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/$/)
  })
  const expectGoHomeOnly = () => {
    expect(screen.queryByRole('button', { name: /Confirm email/ })).toBeNull()
    const home = screen.getByRole('button', { name: 'Go to the tracker' })
    expect(home).toHaveClass('ant-btn-primary', 'ant-btn-lg', 'ant-btn-block')
    return home
  }

  const expectIncomplete = () => {
    expect(screen.getByRole('alert')).toHaveTextContent('This confirmation link is incomplete.')
    expect(screen.getByText('Open it from the email again.')).toBeInTheDocument()
    return expectGoHomeOnly()
  }

  it('without a fragment the page says the link is incomplete and Go to the tracker goes to /', async () => {
    openAt('/verify-email')
    renderPage()
    const home = await screen.findByRole('button', { name: 'Go to the tracker' })
    expectIncomplete()
    expect(fetchMock).not.toHaveBeenCalled()

    fireEvent.click(home)
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('an empty fragment is an incomplete link too', async () => {
    openAt('/verify-email#')
    renderPage()
    await screen.findByRole('button', { name: 'Go to the tracker' })
    expectIncomplete()
  })

  it('the clear replaces the history entry, so a reload shows the incomplete state', async () => {
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    const entries = window.history.length
    const { view } = renderPage()
    await screen.findByRole('button', { name: 'Confirm email' })
    expect(window.location.href).not.toContain(VERIFY_TOKEN)
    expect(window.history.length).toBe(entries)

    // A reload: the same URL, now without the fragment.
    view.unmount()
    renderPage()
    await screen.findByRole('button', { name: 'Go to the tracker' })
    expectIncomplete()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('a link opened in the tab that shows "incomplete" takes the new token and clears the URL', async () => {
    openAt('/verify-email')
    renderPage()
    await screen.findByRole('button', { name: 'Go to the tracker' })
    expectIncomplete()

    act(() => {
      window.history.pushState(null, '', `/verify-email#${VERIFY_TOKEN}`)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })

    const button = await screen.findByRole('button', { name: 'Confirm email' })
    expect(window.location.href).not.toContain(VERIFY_TOKEN)
    fireEvent.click(button)
    expect(await screen.findByText('Email confirmed')).toBeInTheDocument()
    expect(bodies['/auth/verify-email']).toEqual([{ token: VERIFY_TOKEN }])
  })

  it('Confirm email is the focused control, so Enter completes the step', async () => {
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    renderPage()
    const button = await screen.findByRole('button', { name: 'Confirm email' })
    await waitFor(() => expect(button).toHaveFocus())
  })

  it('an invalid link shows the page-specific line pointing at Settings, not the shared sign-in line (U12)', async () => {
    handlers['/auth/verify-email'] = () =>
      json(400, { detail: 'Invalid or expired link.', code: 'invalid_link' })
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email' }))

    expect(
      await screen.findByText('This confirmation link is invalid or has expired.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Sign in and send a new one from Settings.')).toBeInTheDocument()
    expect(screen.queryByText(/sign-in link or code/)).toBeNull()
    const home = expectGoHomeOnly()

    fireEvent.click(home)
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/verify-email']).toHaveLength(1)
  })

  it('a rate limit shows the shared line and keeps Confirm email for a retry', async () => {
    handlers['/auth/verify-email'] = () =>
      json(429, { detail: 'Too many requests.', code: 'rate_limited' })
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email' }))

    expect(
      await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Go to the tracker' })).toBeNull()

    handlers['/auth/verify-email'] = () => json(200, { email_verified: true })
    fireEvent.click(await screen.findByRole('button', { name: /Confirm email/ }))
    expect(await screen.findByText('Email confirmed')).toBeInTheDocument()
    expect(bodies['/auth/verify-email']).toEqual([{ token: VERIFY_TOKEN }, { token: VERIFY_TOKEN }])
  })

  it('a network failure shows the network line and keeps Confirm email', async () => {
    handlers['/auth/verify-email'] = () => {
      throw new TypeError('Failed to fetch')
    }
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email' }))

    expect(
      await screen.findByText("Couldn't reach the server. Check your connection and try again."),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Confirm email/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Go to the tracker' })).toBeNull()
  })

  it('the button is loading during the request and two quick presses send one request', async () => {
    let release: (r: Response) => void = () => {}
    handlers['/auth/verify-email'] = () =>
      new Promise<Response>((resolve) => {
        release = resolve
      })
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    renderPage()
    const button = await screen.findByRole('button', { name: 'Confirm email' })
    fireEvent.click(button)
    fireEvent.click(button)

    await waitFor(() => expect(button).toHaveClass('ant-btn-loading'))
    fireEvent.click(button)
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))

    release(json(200, { email_verified: true }))
    expect(await screen.findByText('Email confirmed')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('after confirming, the token is in no store, cache or storage', async () => {
    openAt(`/verify-email#${VERIFY_TOKEN}`)
    const { store } = renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email' }))
    await screen.findByText('Email confirmed')

    const dump = JSON.stringify({
      state: store.getState(),
      local: { ...localStorage },
      session: { ...sessionStorage },
    })
    expect(dump).not.toContain(VERIFY_TOKEN)
    expect(store.getState().api.mutations).toEqual({})
    expect(window.location.href).not.toContain(VERIFY_TOKEN)
  })
})
