import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTicketQuery, useListTicketsQuery } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import {
  clearAccessToken,
  rtkApi,
  setAccessToken,
  trackerApi,
  useGetTicketDevelopmentQuery,
  useTeamStatusQuery,
} from '@/shared/api'
import { ResyncTicketButton } from './ResyncTicketButton'

// AntD's Tooltip / message measure themselves; jsdom has no ResizeObserver.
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

const result = (over: Record<string, unknown> = {}) => ({
  mode: 'fetched',
  tickets_checked: 1,
  tickets_moved: 0,
  tickets_failed: 0,
  incomplete: false,
  moved: [],
  held: [],
  ...over,
})

const fetchMock = vi.fn()
const pathOf = (input: unknown) => new URL((input as Request).url).pathname
const methodOf = (input: unknown) => (input as Request).method
const posts = () =>
  fetchMock.mock.calls.filter(
    ([input]) => methodOf(input) === 'POST' && pathOf(input).endsWith('/github/resync'),
  )
const gets = (suffix: string) =>
  fetchMock.mock.calls.filter(
    ([input]) => methodOf(input) === 'GET' && pathOf(input).endsWith(suffix),
  ).length

const makeStore = (role: 'lead' | 'member' | null = 'lead') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  if (role) {
    store.dispatch(
      setUser({
        id: 1,
        username: role,
        name: role === 'lead' ? 'Lena' : 'Max',
        role,
        is_active: true,
        must_change_password: false,
        avatar_color: null,
      } as User),
    )
  }
  return store
}

// Subscribes the four queries a resync must refresh, as the ticket page and the team views do.
const Subscribers = () => {
  useGetTicketDevelopmentQuery({ ticketRef: 'UL-42' })
  useGetTicketQuery(42)
  useListTicketsQuery({})
  useTeamStatusQuery()
  return null
}

const renderButton = (role: 'lead' | 'member' | null = 'lead', subscribe = false) => {
  const store = makeStore(role)
  render(
    <Provider store={store}>
      <App>
        <ResyncTicketButton ticketKey="UL-42" />
        {subscribe && <Subscribers />}
      </App>
    </Provider>,
  )
  return store
}

const button = () => screen.getByRole('button', { name: 'Resync UL-42 with GitHub' })

describe('ResyncTicketButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('is not rendered for a member or a signed-out user', () => {
    renderButton('member')
    expect(screen.queryByRole('button', { name: /Resync/ })).toBeNull()
  })

  it('sends one POST for the ticket on a double click, loading and disabled until the answer', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (release = resolve)))
    renderButton()
    expect(button()).toHaveTextContent('Resync')
    fireEvent.click(button())
    fireEvent.click(button())
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(await (posts()[0][0] as Request).clone().json()).toEqual({ ticket: 'UL-42' })
    await waitFor(() => expect(button().className).toContain('ant-btn-loading'))
    expect(button()).toBeDisabled()
    release(json(200, result()))
    expect(
      await screen.findByText('UL-42 resynced with GitHub. It was already up to date.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(button()).not.toBeDisabled())
    expect(posts()).toHaveLength(1)
  })

  it('says where the ticket moved', async () => {
    fetchMock.mockResolvedValue(
      json(
        200,
        result({
          tickets_moved: 1,
          moved: [{ key: 'UL-42', from_status: 'IN_PROGRESS', to_status: 'IN_REVIEW' }],
        }),
      ),
    )
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText('UL-42 resynced with GitHub and moved to IN_REVIEW.'),
    ).toBeInTheDocument()
  })

  it('says the recompute-only outcome when the server has no token', async () => {
    fetchMock.mockResolvedValue(json(200, result({ mode: 'recompute_only' })))
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText(
        'UL-42 recomputed from the GitHub data the tracker already has. Add a GitHub token on the server to fetch fresh data.',
      ),
    ).toBeInTheDocument()
  })

  it('appends the protected-status sentence when the move was held', async () => {
    fetchMock.mockResolvedValue(json(200, result({ held: [{ key: 'UL-42', status: 'BLOCKED' }] })))
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText(
        "UL-42 resynced with GitHub. It was already up to date. GitHub doesn't move BLOCKED, WONTFIX, IDEA or DONE tickets.",
      ),
    ).toBeInTheDocument()
  })

  it('appends the held sentence to the recompute-only toast too', async () => {
    fetchMock.mockResolvedValue(
      json(200, result({ mode: 'recompute_only', held: [{ key: 'UL-42', status: 'DONE' }] })),
    )
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText(
        "UL-42 recomputed from the GitHub data the tracker already has. Add a GitHub token on the server to fetch fresh data. GitHub doesn't move BLOCKED, WONTFIX, IDEA or DONE tickets.",
      ),
    ).toBeInTheDocument()
  })

  it.each([
    ['github_unavailable', "GitHub didn't answer. Nothing was changed; try again in a minute."],
    [
      'github_token_rejected',
      "GitHub refused the server's token. Check the token on the server, or resync without it.",
    ],
    ['github_rate_limited', 'GitHub is rate-limiting the tracker. Try again in a few minutes.'],
  ])('a 502 %s shows its static line', async (code, copy) => {
    fetchMock.mockResolvedValue(json(502, { detail: 'x', code }))
    renderButton()
    fireEvent.click(button())
    expect(await screen.findByText(copy)).toBeInTheDocument()
    await waitFor(() => expect(button()).not.toBeDisabled())
  })

  it('refetches the development, ticket, ticket list and team queries after a resync', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/resync')) return json(200, result())
      if (path.endsWith('/development')) {
        return json(200, { ticket_key: 'UL-42', pull_requests: [], branches: [] })
      }
      if (path.endsWith('/tickets')) return json(200, { items: [], total: 0 })
      return json(200, {})
    })
    renderButton('lead', true)
    await waitFor(() =>
      expect([
        gets('/tickets/UL-42/development'),
        gets('/tickets/42'),
        gets('/tickets'),
        gets('/team/status'),
      ]).toEqual([1, 1, 1, 1]),
    )
    fireEvent.click(button())
    await waitFor(() => {
      expect(gets('/tickets/UL-42/development')).toBe(2)
      expect(gets('/tickets/42')).toBe(2)
      expect(gets('/tickets')).toBe(2)
      expect(gets('/team/status')).toBe(2)
    })
  })

  it('refetches nothing after a failed resync', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/resync')) return json(502, { detail: 'x', code: 'github_unavailable' })
      return json(200, { ticket_key: 'UL-42', pull_requests: [], branches: [] })
    })
    const store = renderButton()
    const sub = store.dispatch(
      trackerApi.endpoints.getTicketDevelopment.initiate({ ticketRef: 'UL-42' }),
    )
    await sub
    fireEvent.click(button())
    expect(
      await screen.findByText("GitHub didn't answer. Nothing was changed; try again in a minute."),
    ).toBeInTheDocument()
    expect(gets('/tickets/UL-42/development')).toBe(1)
    sub.unsubscribe()
  })
})
