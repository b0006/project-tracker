import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetGithubStatusQuery } from '@/entities/GitHub'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { AppRouter } from '@/app/providers/router/AppRouter'
import { RoutePaths } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { GitHubPage } from './GitHubPage'

// Wrap the real hook so the test can read the options the Status card subscribes with (U24),
// while every request still goes through the store and the mocked fetch.
vi.mock('@/entities/GitHub', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/entities/GitHub')>()
  return { ...actual, useGetGithubStatusQuery: vi.fn(actual.useGetGithubStatusQuery) }
})

// The route case renders the real AppRouter (the RequireLead wrapper and its copy live there);
// the shell and My work are stubs, so only the route table and the guards are under test.
vi.mock('@/widgets/AppShell', () => ({ AppShell: () => <Outlet /> }))
vi.mock('@/pages/MyWorkPage', () => ({ MyWorkPage: () => <div>My work page</div> }))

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

const RECEIVED_AT = '2026-11-08T13:20:00Z'

const status = (over: Record<string, unknown> = {}) => ({
  org: 'ulbi-project-group-12',
  webhook_configured: true,
  token_configured: true,
  sweep_configured: true,
  worker: { age_seconds: 4, last_tick_ok: true },
  queue: { pending: 0, failed: 0 },
  unmapped_count: 0,
  last_delivery: { event: 'pull_request', action: 'opened', received_at: RECEIVED_AT },
  ...over,
})

const fetchMock = vi.fn()
const requests: string[] = []

const serve = (handler: (path: string) => Response | undefined = () => undefined) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    const res = handler(path)
    if (res) return res
    if (path === '/github/status') return json(200, status())
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const serveStatus = (over: Record<string, unknown>) =>
  serve((path) => (path === '/github/status' ? json(200, status(over)) : undefined))

const lead = {
  id: 1,
  username: 'lead',
  name: 'Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const renderPage = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(lead))
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/github']}>
        <App>
          <Routes>
            <Route path="/github" element={<GitHubPage />} />
            <Route path={RoutePaths.users} element={<div>Users page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const workerLine = () => screen.getByText(/^Worker:/).closest('[aria-live]') as HTMLElement

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('GitHubPage: Status card', () => {
  it('shows the title with the org, and a healthy worker line with the success icon', async () => {
    serve()
    renderPage()
    expect(await screen.findByText('Worker: last seen 4 s ago')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'GitHub' })).toBeInTheDocument()
    expect(screen.getByText('ulbi-project-group-12')).toBeInTheDocument()

    const line = workerLine()
    expect(line).toHaveAttribute('aria-live', 'polite')
    const icon = line.querySelector('.anticon-check-circle')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('places the Status card in a half-width column on large screens', async () => {
    serve()
    renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    const head = screen.getByText('Status', { selector: '.ant-card-head-title' })
    const col = head.closest('.ant-col')
    expect(col).toHaveClass('ant-col-xs-24')
    expect(col).toHaveClass('ant-col-lg-12')
  })

  it('calls the status query with 15 s polling that pauses while the tab is unfocused', async () => {
    serve()
    renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    expect(vi.mocked(useGetGithubStatusQuery)).toHaveBeenCalledWith(
      undefined,
      expect.objectContaining({ pollingInterval: 15000, skipPollingIfUnfocused: true }),
    )
  })

  it('says the worker may have stopped after 60 s, with WarningOutlined', async () => {
    serveStatus({ worker: { age_seconds: 180, last_tick_ok: true } })
    renderPage()
    expect(
      await screen.findByText(
        "Worker: last seen 3 min ago. It may have stopped; scheduled drafts and GitHub updates wait until it's back.",
      ),
    ).toBeInTheDocument()
    const icon = workerLine().querySelector('.anticon-warning')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('keeps exactly 60 s healthy (the compose healthcheck boundary)', async () => {
    serveStatus({ worker: { age_seconds: 60, last_tick_ok: true } })
    renderPage()
    expect(await screen.findByText('Worker: last seen 1 min ago')).toBeInTheDocument()
  })

  it('says the worker is not running when there is no heartbeat, with DisconnectOutlined', async () => {
    serveStatus({ worker: { age_seconds: null, last_tick_ok: null } })
    renderPage()
    expect(
      await screen.findByText('Worker: not running. Scheduled drafts and GitHub updates are paused.'),
    ).toBeInTheDocument()
    const icon = workerLine().querySelector('.anticon-disconnect')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('shows the last delivery when the webhook is on and has deliveries', async () => {
    serve()
    renderPage()
    expect(
      await screen.findByText(
        `Webhook: on. Last delivery ${formatTimestamp(RECEIVED_AT)} (pull_request).`,
      ),
    ).toBeInTheDocument()
  })

  it('tells the lead to send a ping when the webhook is on but nothing arrived yet', async () => {
    serveStatus({ last_delivery: null })
    renderPage()
    expect(
      await screen.findByText(
        "Webhook: on. No deliveries yet. Send a ping from the hook's settings on GitHub.",
      ),
    ).toBeInTheDocument()
  })

  it('says deliveries are refused when the secret is not set', async () => {
    serveStatus({ webhook_configured: false, last_delivery: null })
    renderPage()
    expect(
      await screen.findByText(
        'Webhook: off. GitHub deliveries are refused until GITHUB_WEBHOOK_SECRET is set on the server.',
      ),
    ).toBeInTheDocument()
  })

  it('shows the token, sweep and empty-queue lines when everything is configured', async () => {
    serve()
    renderPage()
    expect(
      await screen.findByText(
        'GitHub token: set. Resync fetches fresh data from GitHub, and org invites are on.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Missed deliveries: recovered every 30 minutes.')).toBeInTheDocument()
    expect(screen.getByText('Queue: empty.')).toBeInTheDocument()
    // No unmapped accounts: no line at all.
    expect(screen.queryByText(/unmapped GitHub account/)).toBeNull()
  })

  it('shows the not-set token and sweep lines, the queue counts and the unmapped link', async () => {
    serveStatus({
      token_configured: false,
      sweep_configured: false,
      queue: { pending: 2, failed: 1 },
      unmapped_count: 3,
    })
    renderPage()
    expect(
      await screen.findByText(
        'GitHub token: not set. Resync recomputes from the data the tracker already has, and org invites are off.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Missed deliveries are recovered only by resync.')).toBeInTheDocument()
    expect(screen.getByText('Queue: 2 waiting, 1 failed delivery')).toBeInTheDocument()
    expect(screen.getByText('3 unmapped GitHub accounts.')).toBeInTheDocument()

    const link = screen.getByRole('link', { name: 'Map them on Users' })
    expect(link).toHaveAttribute('href', RoutePaths.users)
    fireEvent.click(link)
    expect(await screen.findByText('Users page')).toBeInTheDocument()
  })

  it('pluralises the failed deliveries and one unmapped account', async () => {
    serveStatus({ queue: { pending: 0, failed: 2 }, unmapped_count: 1 })
    renderPage()
    expect(await screen.findByText('Queue: 0 waiting, 2 failed deliveries')).toBeInTheDocument()
    expect(screen.getByText('1 unmapped GitHub account.')).toBeInTheDocument()
  })

  it('shows a Skeleton in the Status card on first load', async () => {
    fetchMock.mockImplementation(() => new Promise<Response>(() => {}))
    renderPage()
    await waitFor(() => expect(document.querySelectorAll('.ant-card .ant-skeleton')).toHaveLength(1))
    expect(screen.getByText('Status', { selector: '.ant-card-head-title' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'GitHub' })).toBeInTheDocument()
  })

  it('fails inside the card with Reload GitHub status, and reloads', async () => {
    let fail = true
    serve((path) =>
      path === '/github/status' && fail ? json(500, { detail: 'boom', code: 'internal' }) : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load the GitHub status.")).toBeInTheDocument()
    const card = screen.getByText('Status', { selector: '.ant-card-head-title' }).closest('.ant-card')
    expect(within(card as HTMLElement).getByRole('alert')).toBeInTheDocument()

    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload GitHub status' }))
    expect(await screen.findByText('Worker: last seen 4 s ago')).toBeInTheDocument()
    expect(requests.filter((p) => p === '/github/status').length).toBeGreaterThanOrEqual(2)
  })
})

describe('GitHubPage: cache', () => {
  it('refetches the status when the GitHubStatus tag is invalidated', async () => {
    serve()
    const store = renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    const before = requests.filter((p) => p === '/github/status').length
    store.dispatch(rtkApi.util.invalidateTags(['GitHubStatus']))
    await waitFor(() =>
      expect(requests.filter((p) => p === '/github/status').length).toBeGreaterThan(before),
    )
  })
})

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

const renderRoute = (role: 'lead' | 'member') => {
  const user = { ...lead, id: role === 'lead' ? 1 : 4, role } as User
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  serve((path) => (path === '/auth/me' ? json(200, user) : undefined))
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/github']}>
        <App>
          <AppRouter />
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('/github route', () => {
  it('keeps a member out with the GitHub copy and sends them to My work', async () => {
    renderRoute('member')
    expect(await screen.findByText('Leads only')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Only a team lead can see the GitHub status. Your tickets still follow your branches and PRs.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/^Worker:/)).toBeNull()
    expect(requests).not.toContain('/github/status')

    const goHome = screen.getByRole('button', { name: 'Go to My work' })
    expect(goHome).toHaveClass('ant-btn-primary')
    fireEvent.click(goHome)
    expect(await screen.findByText('My work page')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/$/)
  })

  it('opens the GitHub page for a lead', async () => {
    renderRoute('lead')
    expect(await screen.findByText('Worker: last seen 4 s ago')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'GitHub' })).toBeInTheDocument()
  })
})
