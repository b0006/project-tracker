import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { WipLimitsControl } from './WipLimitsControl'

// AntD measures some components; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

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

const DEFAULTS = { person_limit: 1, blocked_extra: 1, review_limit: 5 }

type Settings = Record<string, unknown> & { revision: number }

const settings = (over: Record<string, unknown> = {}): Settings => ({
  wip: { ...DEFAULTS },
  defaults: { ...DEFAULTS },
  overridden: { person_limit: false, blocked_extra: false, review_limit: false },
  overrides: [],
  revision: 1,
  updated_at: null,
  updated_by: null,
  history: [],
  ...over,
})

const PEOPLE = [
  { id: 1, name: 'Andrew' },
  { id: 2, name: 'Olya' },
  { id: 3, name: 'Ivan' },
]

type Handler = (path: string, method: string, body: unknown) => Response | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

const serve = (handler: Handler = () => undefined, initial: Settings = settings()) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    const body = text ? (JSON.parse(text) as unknown) : undefined
    requests.push({ method: req.method, path, body })
    const res = handler(path, req.method, body)
    if (res) return res
    if (path === '/team/settings' && req.method === 'GET') return json(200, initial)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const patches = () => requests.filter((r) => r.method === 'PATCH' && r.path === '/team/settings')
const settingsGets = () =>
  requests.filter((r) => r.method === 'GET' && r.path === '/team/settings').length

const renderControl = (role: 'lead' | 'member' = 'lead') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'andrew',
      name: 'Andrew',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <App>
        <WipLimitsControl people={PEOPLE} />
      </App>
    </Provider>,
  )
  return store
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  viewport(1280)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

describe('WipLimitsControl', () => {
  it('lets a lead raise the review queue to 7 and saves only that field with the loaded revision', async () => {
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(
            200,
            settings({
              wip: { ...DEFAULTS, review_limit: 7 },
              overridden: { person_limit: false, blocked_extra: false, review_limit: true },
              revision: 2,
            }),
          )
        : undefined,
    )
    renderControl('lead')
    expect(await screen.findByText('WIP limits')).toBeInTheDocument()
    expect(
      screen.getByText('Soft limits: people get a warning, nothing is blocked.'),
    ).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Save limits' })
    expect(save).toBeDisabled()

    const review = screen.getByLabelText('Review queue')
    fireEvent.change(review, { target: { value: '7' } })
    expect(save).toBeEnabled()
    fireEvent.click(save)

    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()).toHaveLength(1)
    expect(patches()[0].body).toEqual({ revision: 1, wip: { review_limit: 7 } })
    // The PATCH invalidates TeamSettings: the control refetches the limits.
    await waitFor(() => expect(settingsGets()).toBeGreaterThanOrEqual(2))
  })

  it('shows a member the limits as one line, with nothing to edit', async () => {
    serve()
    renderControl('member')
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save limits' })).not.toBeInTheDocument()
  })
})
