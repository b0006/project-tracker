import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Outlet, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { AppRouter } from './AppRouter'

// The route table and its guards are under test (the /github RequireLead wiring and its copy live
// in AppRouter), not the pages: the shell and My work are stubs. Moved here from the GitHub page
// test (ui2 IN-01), where importing `app/` went against the FSD direction.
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

const githubStatus = {
  org: 'ulbi-project-group-12',
  webhook_configured: true,
  token_configured: true,
  sweep_configured: true,
  worker: { age_seconds: 4, last_tick_ok: true },
  queue: { pending: 0, failed: 0 },
  unmapped_count: 0,
  last_delivery: null,
}

const architecture = {
  id: 7,
  path: 'tracker/architecture',
  title: 'Architecture: Project Tracker',
  source: 'repo',
  kind: 'page',
  status: null,
  visibility: 'team',
  superseded_by: null,
  supersedes: [],
  spec_labels: [],
  body_md: '# Architecture: Project Tracker\n\n## Data model\n',
  sections: [],
  version: 1,
  revision: 1,
  author: null,
  updated_at: '2026-11-08T13:20:00Z',
  archived: false,
  archived_at: null,
}

const lead = {
  id: 1,
  username: 'lead',
  name: 'Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const fetchMock = vi.fn()
const requests: string[] = []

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

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

const renderRoute = (role: 'lead' | 'member', url = '/github') => {
  const user = { ...lead, id: role === 'lead' ? 1 : 4, role } as User
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    if (path === '/auth/me') return json(200, user)
    if (path === '/github/status') return json(200, githubStatus)
    if (path === '/system/jobs' || path === '/github/deliveries') return json(200, [])
    if (path === '/docs/pages/by-path/tracker/architecture') return json(200, architecture)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          <AppRouter />
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('AppRouter: /github route', () => {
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

describe('AppRouter: /docs routes', () => {
  it('loads the lazy Docs page for a member, with no lead gate', async () => {
    renderRoute('member', '/docs/tracker/architecture')
    const heading = await screen.findByRole('heading', { level: 2, name: 'Data model' })
    expect(heading).toHaveAttribute('id', 'data-model')
    expect(screen.queryByText('Leads only')).toBeNull()
    expect(requests).toContain('/docs/pages/by-path/tracker/architecture')
  })
})
