import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
// The page owns the step state, so the flow is driven through it (the tracer of 05.1-07).
import { LoginPage } from '@/pages/LoginPage'

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const TOKEN = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'CODE-AT' })}.sig`
const USER = {
  id: 7,
  username: 'ivan',
  name: 'Ivan',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
}

const renderAt = (store = makeStore()) => {
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/login']}>
        <App>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<div>HOME PAGE</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

type Handler = (req: Request) => Response | Promise<Response>

describe('Sign in by email link and code', () => {
  const fetchMock = vi.fn()
  let handlers: Record<string, Handler>
  const bodies: Record<string, unknown[]> = {}

  beforeEach(() => {
    fetchMock.mockReset()
    for (const k of Object.keys(bodies)) delete bodies[k]
    handlers = {
      '/auth/options': () => json(200, { email_login: true, registration: false, password_login: true }),
      '/auth/email-link': () => json(202, { message: 'If an account uses this address, we sent a link.' }),
      '/auth/email-link/code': () => json(200, { access_token: TOKEN, expires_in: 3600, user: USER }),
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
    vi.unstubAllGlobals()
  })

  it('a person types their email, then the 6-digit code, and lands on / signed in', async () => {
    const store = renderAt()
    fireEvent.click(await screen.findByRole('button', { name: /Sign in by email link/ }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: ' ivan@example.com ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))

    expect(await screen.findByText('Check your email')).toBeInTheDocument()
    expect(bodies['/auth/email-link']).toEqual([{ email: 'ivan@example.com' }])

    fireEvent.input(screen.getByLabelText('Digit 1 of 6'), { target: { value: '123456' } })

    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/code']).toEqual([{ email: 'ivan@example.com', code: '123456' }])
    expect(store.getState().auth.user).toMatchObject({ id: 7, username: 'ivan' })
    expect(getAccessToken()).toBe(TOKEN)
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(TOKEN))
  })
})
