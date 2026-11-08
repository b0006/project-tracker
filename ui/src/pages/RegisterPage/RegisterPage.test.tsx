import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { RegisterPage } from './RegisterPage'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const ACCESS = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'REG-AT' })}.sig`
const PASSWORD = 'correct horse battery'
const NEW_USER = {
  id: 12,
  username: 'ivan',
  name: 'Ivan Petrov',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  email: 'ivan@example.com',
  email_verified_at: null,
  telegram_handle: 'ivan_petrov',
  github_login: 'ivan-dev',
}
const OPTIONS_ON = { registration: true, email_login: true, password_login: true }

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

const renderPage = (store = makeStore()) => {
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/group12']}>
        <App>
          <Routes>
            <Route path="/group12" element={<RegisterPage />} />
            <Route path="/" element={<div>HOME PAGE</div>} />
            <Route path="/login" element={<div>LOGIN PAGE</div>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

type Handler = (req: Request) => Response | Promise<Response>

const fetchMock = vi.fn()
let handlers: Record<string, Handler>
const bodies: Record<string, unknown[]> = {}
const paths: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  paths.length = 0
  for (const k of Object.keys(bodies)) delete bodies[k]
  handlers = {
    '/auth/options': () => json(200, OPTIONS_ON),
    '/auth/register': () => json(201, { access_token: ACCESS, expires_in: 3600, user: NEW_USER }),
  }
  fetchMock.mockImplementation(async (req: Request) => {
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    paths.push(path)
    if (req.method === 'POST') (bodies[path] ??= []).push(await req.clone().json())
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
})

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })

const fillValid = () => {
  type('GitHub username', '@ivan-dev')
  type('Username', ' ivan ')
  type('Your name', ' Ivan Petrov ')
  type('Email', ' ivan@example.com ')
  type('Password', PASSWORD)
  type('Confirm password', PASSWORD)
  type('Telegram', '@ivan_petrov')
}

describe('/group12', () => {
  it('a teammate fills the form, waits for the GitHub check and lands on / signed in', async () => {
    let release: () => void = () => {}
    handlers['/auth/register'] = () =>
      new Promise<Response>((resolve) => {
        release = () =>
          resolve(json(201, { access_token: ACCESS, expires_in: 3600, user: NEW_USER }))
      })
    const store = renderPage()

    expect(screen.getByRole('heading', { level: 3, name: /^Join / })).toBeInTheDocument()
    expect(
      screen.getByText("Create your account. You'll join the team as a member."),
    ).toBeInTheDocument()
    expect(await screen.findByLabelText('GitHub username')).toHaveFocus()

    fillValid()
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Checking your GitHub membership…')).toBeInTheDocument()
    expect(screen.getByText('Checking your GitHub membership…').closest('[aria-live]')).toHaveAttribute(
      'aria-live',
      'polite',
    )
    release()

    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/$/)
    expect(await screen.findByText('Welcome to the team, Ivan Petrov.')).toBeInTheDocument()
    // The stripped values, exactly the six fields: no confirm_password, no role (T-05.1-64).
    expect(bodies['/auth/register']).toEqual([
      {
        github_login: 'ivan-dev',
        username: 'ivan',
        name: 'Ivan Petrov',
        email: 'ivan@example.com',
        password: PASSWORD,
        telegram_handle: 'ivan_petrov',
      },
    ])
    expect(store.getState().auth.user).toMatchObject({ id: 12, username: 'ivan' })
    expect(getAccessToken()).toBe(ACCESS)
    expect(paths).not.toContain('/auth/refresh')
  })
})
