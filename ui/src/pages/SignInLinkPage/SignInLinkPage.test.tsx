import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { SignInLinkPage } from './SignInLinkPage'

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
})
