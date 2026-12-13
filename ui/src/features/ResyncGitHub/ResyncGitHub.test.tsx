import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetDashboardQuery } from '@/entities/Dashboard'
import { useGetPhaseQuery, useGetRoadmapQuery, useListPhasesQuery } from '@/entities/Phase'
import { useListNotificationsQuery, useUnreadCountQuery } from '@/entities/Notification'
import { useGetTicketQuery, useListTicketsQuery } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import {
  clearAccessToken,
  rtkApi,
  setAccessToken,
  trackerApi,
  useGetCycleQuery,
  useGetGithubStatusQuery,
  useGetMyReportQuery,
  useGetTicketDevelopmentQuery,
  useListSystemJobsQuery,
  useTeamStatusQuery,
} from '@/shared/api'
import { ResyncAllButton } from './ResyncAllButton'
import { ResyncSchemaButton } from './ResyncSchemaButton'
import { ResyncTicketButton } from './ResyncTicketButton'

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

// Subscribes the queries a team resync must refresh: the GitHub page's status and jobs, the
// ticket lists and the team views.
const TeamSubscribers = () => {
  useGetGithubStatusQuery()
  useListSystemJobsQuery()
  useListTicketsQuery({})
  useTeamStatusQuery()
  return null
}

// ui1 WR-01: the other views a ticket move changes, the same set every ticket-moving write
// invalidates: the cycle views, the Dashboard, the bell, the report hints and the roadmap
// (phase progress counts tickets by status).
const MoveSubscribers = () => {
  useGetCycleQuery({ cycle: 'current' })
  useGetDashboardQuery()
  useListNotificationsQuery({ limit: 50 })
  useUnreadCountQuery()
  useGetMyReportQuery({ cycle: 'current' })
  useGetRoadmapQuery()
  useListPhasesQuery({ view: 'all' })
  useGetPhaseQuery({ num: '5' })
  return null
}

const renderAll = (onResult = vi.fn(), subscribe: false | 'team' | 'moves' = false) => {
  const store = makeStore('lead')
  render(
    <Provider store={store}>
      <App>
        <ResyncAllButton onResult={onResult} />
        {subscribe === 'team' && <TeamSubscribers />}
        {subscribe === 'moves' && <MoveSubscribers />}
      </App>
    </Provider>,
  )
  return { store, onResult }
}

// AntD also renders the confirm title in a hidden aria-labelledby node; read the visible one.
const confirmTitle = () =>
  screen.queryByText('Resync every ticket with GitHub links?', {
    selector: '.ant-modal-confirm-title',
  })

// jsdom fires no transitionend, so a closed confirm stays in the DOM in its leave state.
const confirmClosed = () => {
  const title = confirmTitle()
  return title === null || title.closest('.ant-modal')?.classList.contains('ant-zoom-leave') === true
}

const allButton = () => screen.getByRole('button', { name: /Resync all tickets/ })

describe('ResyncAllButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('is the primary Resync all tickets button with CloudSyncOutlined', () => {
    renderAll()
    expect(allButton()).toHaveClass('ant-btn-primary')
    expect(allButton().querySelector('.anticon-cloud-sync')).not.toBeNull()
  })

  it('asks first with the UI-SPEC confirm, and Not now sends nothing', async () => {
    renderAll()
    fireEvent.click(allButton())
    await waitFor(() => expect(confirmTitle()).toBeInTheDocument())
    expect(
      screen.getByText(
        "This can take up to a minute and may move several tickets. Each move shows in the ticket's history, credited to the PR author.",
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Resync all' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Not now' }))
    await waitFor(() =>
      expect(confirmClosed()).toBe(true),
    )
    expect(posts()).toHaveLength(0)
  })

  it('keeps OK loading until POST /github/resync {} answers, then closes and reports', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (release = resolve)))
    const { onResult } = renderAll()
    fireEvent.click(allButton())
    const ok = await screen.findByRole('button', { name: 'Resync all' })
    fireEvent.click(ok)
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(await (posts()[0][0] as Request).clone().json()).toEqual({})
    await waitFor(() => expect(ok.className).toContain('ant-btn-loading'))
    expect(confirmClosed()).toBe(false)

    const r = result({ tickets_checked: 3, tickets_moved: 1 })
    release(json(200, r))
    await waitFor(() => expect(onResult).toHaveBeenCalledWith(r))
    await waitFor(() =>
      expect(confirmClosed()).toBe(true),
    )
    expect(posts()).toHaveLength(1)
  })

  // ui1 IN-05: a fast double click must not stack two confirms (two concurrent team runs).
  it('opens one confirm on a double click and stays disabled until it closes', async () => {
    renderAll()
    fireEvent.click(allButton())
    fireEvent.click(allButton())
    await waitFor(() => expect(confirmTitle()).toBeInTheDocument())
    expect(
      screen.getAllByText('Resync every ticket with GitHub links?', {
        selector: '.ant-modal-confirm-title',
      }),
    ).toHaveLength(1)
    expect(allButton()).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Not now' }))
    await waitFor(() => expect(allButton()).not.toBeDisabled())
    expect(posts()).toHaveLength(0)
  })

  it('stays disabled while a run is in flight and calls onStart before the answer', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (release = resolve)))
    const onStart = vi.fn()
    const onResult = vi.fn()
    const store = makeStore('lead')
    render(
      <Provider store={store}>
        <App>
          <ResyncAllButton onResult={onResult} onStart={onStart} />
        </App>
      </Provider>,
    )
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(onStart).toHaveBeenCalledTimes(1)
    expect(onResult).not.toHaveBeenCalled()
    fireEvent.click(allButton())
    expect(allButton()).toBeDisabled()
    release(json(200, result()))
    await waitFor(() => expect(onResult).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(allButton()).not.toBeDisabled())
    expect(posts()).toHaveLength(1)
  })

  // R2 ui WR-03: AntD keeps Not now and Esc live while OK is loading. Cancelling then must not
  // re-enable the button, or a second team reconcile could start during the first.
  it.each([
    ['Not now', () => fireEvent.click(screen.getByRole('button', { name: 'Not now' }))],
    [
      'Esc',
      () => fireEvent.keyDown(document.querySelector('.ant-modal-wrap') as HTMLElement, { key: 'Escape' }),
    ],
  ])('stays disabled after %s during an in-flight run, until that run answers', async (_, cancel) => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (release = resolve)))
    const { onResult } = renderAll()
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    await waitFor(() => expect(posts()).toHaveLength(1))
    cancel()
    await waitFor(() => expect(confirmClosed()).toBe(true))
    expect(allButton()).toBeDisabled()
    fireEvent.click(allButton())
    expect(posts()).toHaveLength(1)
    release(json(200, result()))
    await waitFor(() => expect(onResult).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(allButton()).not.toBeDisabled())
    expect(posts()).toHaveLength(1)
  })

  it('shows the error copy as a toast, closes the confirm and reports nothing', async () => {
    fetchMock.mockResolvedValue(json(502, { detail: 'x', code: 'github_unavailable' }))
    const { onResult } = renderAll()
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    expect(
      await screen.findByText("GitHub didn't answer. Nothing was changed; try again in a minute."),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(confirmClosed()).toBe(true),
    )
    expect(onResult).not.toHaveBeenCalled()
  })

  it('refetches the GitHub status, the jobs, the ticket lists and the team after a resync', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/resync')) return json(200, result())
      if (path.endsWith('/system/jobs')) return json(200, [])
      if (path.endsWith('/tickets')) return json(200, { items: [], total: 0 })
      return json(200, {})
    })
    renderAll(vi.fn(), 'team')
    await waitFor(() =>
      expect([
        gets('/github/status'),
        gets('/system/jobs'),
        gets('/tickets'),
        gets('/team/status'),
      ]).toEqual([1, 1, 1, 1]),
    )
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    await waitFor(() => {
      expect(gets('/github/status')).toBe(2)
      expect(gets('/system/jobs')).toBe(2)
      expect(gets('/tickets')).toBe(2)
      expect(gets('/team/status')).toBe(2)
    })
  })

  it('refetches the cycle views, the Dashboard, the bell and the report after a resync (ui1 WR-01)', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/resync')) return json(200, result())
      if (path.endsWith('/notifications')) return json(200, [])
      if (path.endsWith('/notifications/unread-count')) return json(200, { count: 0 })
      return json(200, {})
    })
    renderAll(vi.fn(), 'moves')
    const watched = [
      '/cycles/current',
      '/dashboard',
      '/notifications',
      '/notifications/unread-count',
      '/reports/me',
      '/roadmap',
      '/phases',
      '/phases/5',
    ]
    await waitFor(() => expect(watched.map(gets)).toEqual([1, 1, 1, 1, 1, 1, 1, 1]))
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    await waitFor(() => expect(watched.map(gets)).toEqual([2, 2, 2, 2, 2, 2, 2, 2]))
  })

  it('refetches none of them after a failed resync', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/resync')) return json(502, { detail: 'x', code: 'github_unavailable' })
      if (path.endsWith('/notifications')) return json(200, [])
      if (path.endsWith('/notifications/unread-count')) return json(200, { count: 0 })
      return json(200, {})
    })
    renderAll(vi.fn(), 'moves')
    const watched = ['/cycles/current', '/dashboard', '/notifications', '/reports/me']
    await waitFor(() => expect(watched.map(gets)).toEqual([1, 1, 1, 1]))
    fireEvent.click(allButton())
    fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
    expect(
      await screen.findByText("GitHub didn't answer. Nothing was changed; try again in a minute."),
    ).toBeInTheDocument()
    expect(watched.map(gets)).toEqual([1, 1, 1, 1])
  })
})

// ── Resync schema (Phase 11, D-16) ───────────────────────────────────────────

const schemaPosts = () =>
  fetchMock.mock.calls.filter(
    ([input]) => methodOf(input) === 'POST' && pathOf(input).endsWith('/github/schema/resync'),
  )

const SCHEMA_PENDING = {
  enabled: true,
  repo: 'ulbi-project-group-12/planktonic',
  path: 'apps/api/prisma/schema.prisma',
  branch: null,
  page_path: 'generated/db-schema',
  pending: true,
  requested_at: '2026-11-14T10:00:00Z',
  checked_at: null,
  outcome: null,
  error: null,
  commit_sha: null,
  commit_at: null,
  ok_at: null,
}

// The GitHub page's two other cards, subscribed as /github does, to see what a Resync refetches.
const StatusAndJobs = () => {
  useGetGithubStatusQuery()
  useListSystemJobsQuery()
  return null
}

const renderSchema = (disabled = false) => {
  const store = makeStore('lead')
  render(
    <Provider store={store}>
      <App>
        <ResyncSchemaButton disabled={disabled} />
        <StatusAndJobs />
      </App>
    </Provider>,
  )
  return store
}

const schemaButton = () => screen.getByRole('button', { name: /Resync schema/ })

describe('ResyncSchemaButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const serveSchema = (answer: () => Response | Promise<Response>) =>
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = pathOf(input)
      if (path.endsWith('/github/schema/resync')) return answer()
      if (path.endsWith('/system/jobs')) return json(200, [])
      return json(200, {})
    })

  it('is a default button with a visible label and a decorative icon', () => {
    serveSchema(() => json(202, SCHEMA_PENDING))
    renderSchema()
    expect(schemaButton()).toHaveTextContent('Resync schema')
    expect(schemaButton()).not.toHaveClass('ant-btn-primary')
    expect(schemaButton().querySelector('.anticon')).toHaveAttribute('aria-hidden', 'true')
  })

  it('is disabled when the card says so, and sends nothing', () => {
    serveSchema(() => json(202, SCHEMA_PENDING))
    renderSchema(true)
    expect(schemaButton()).toBeDisabled()
    fireEvent.click(schemaButton())
    expect(schemaPosts()).toHaveLength(0)
  })

  it('sends one POST with no confirm on a double click, disabled until it answers, then says it is queued', async () => {
    let release: (r: Response) => void = () => {}
    serveSchema(() => new Promise<Response>((resolve) => (release = resolve)))
    renderSchema()
    fireEvent.click(schemaButton())
    fireEvent.click(schemaButton())
    await waitFor(() => expect(schemaPosts()).toHaveLength(1))
    expect(screen.queryByRole('dialog')).toBeNull()
    await waitFor(() => expect(schemaButton()).toBeDisabled())
    release(json(202, SCHEMA_PENDING))
    expect(await screen.findByText('Schema check queued.')).toBeInTheDocument()
    await waitFor(() => expect(schemaButton()).not.toBeDisabled())
    expect(schemaPosts()).toHaveLength(1)
  })

  it('refetches the GitHub status and the jobs after a Resync', async () => {
    serveSchema(() => json(202, SCHEMA_PENDING))
    renderSchema()
    await waitFor(() => expect([gets('/github/status'), gets('/system/jobs')]).toEqual([1, 1]))
    fireEvent.click(schemaButton())
    await waitFor(() => expect([gets('/github/status'), gets('/system/jobs')]).toEqual([2, 2]))
  })

  it.each([
    [
      409,
      'db_schema_off',
      'The DB schema page is off on this server (DB_SCHEMA_REPO is empty).',
    ],
    [429, 'rate_limited', 'Too many attempts. Wait a few minutes and try again.'],
  ])('shows the copy for a %s %s and refetches nothing', async (status, code, copy) => {
    serveSchema(() => json(status, { detail: 'server words', code }))
    renderSchema()
    await waitFor(() => expect(gets('/github/status')).toBe(1))
    fireEvent.click(schemaButton())
    expect(await screen.findByText(copy)).toBeInTheDocument()
    expect(screen.queryByText('server words')).toBeNull()
    expect(screen.queryByText('Schema check queued.')).toBeNull()
    await waitFor(() => expect(schemaButton()).not.toBeDisabled())
    expect(gets('/github/status')).toBe(1)
  })
})
