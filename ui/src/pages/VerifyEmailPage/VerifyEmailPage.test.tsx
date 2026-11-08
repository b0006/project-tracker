import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { VerifyEmailPage } from './VerifyEmailPage'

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
})
