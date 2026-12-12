import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Outlet, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { AppRouter } from './AppRouter'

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

// The route table and its guards are under test (the /github RequireLead wiring and its copy live
// in AppRouter), not the pages: the shell and My work are stubs. Moved here from the GitHub page
// test (ui2 IN-01), where importing `app/` went against the FSD direction.
// The spy tells the public routes (no sidebar, header or bell) from the shelled ones.
const shell = vi.hoisted(() => ({ renders: 0 }))
vi.mock('@/widgets/AppShell', () => ({
  AppShell: () => {
    shell.renders += 1
    return <Outlet />
  },
}))
vi.mock('@/pages/MyWorkPage', () => ({ MyWorkPage: () => <div>My work page</div> }))
vi.mock('@/pages/ChangePasswordPage', () => ({
  ChangePasswordPage: () => <div>Change password page</div>,
}))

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
  email: { backend: 'console', pending: 0, sent_24h: 0, failed_24h: 0 },
  telegram: {
    enabled: false,
    team_chat_bound: false,
    pending: 0,
    sent_24h: 0,
    failed_24h: 0,
    linked_users: 0,
  },
  // Phase 11 (D-07): the DB schema page, off here.
  db_schema: {
    enabled: false,
    repo: null,
    path: null,
    branch: null,
    page_path: 'generated/db-schema',
    pending: false,
    requested_at: null,
    checked_at: null,
    outcome: null,
    error: null,
    commit_sha: null,
    commit_at: null,
    ok_at: null,
  },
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

const emptyRoadmap = {
  counts: { TODO: 0, IN_PROGRESS: 0, DONE: 0, backlog: 0 },
  open: [],
  recently_closed: [],
  backlog: [],
}

const emptyDaily = {
  day: '2026-11-09',
  tz: 'Europe/Moscow',
  due_at: '2026-11-09T10:00:00Z',
  revision: null,
  post: null,
}

const emptyTz = {
  scope: 'required',
  overall: {
    total: 0,
    by_status: { NOT_STARTED: 0, IN_PROGRESS: 0, DONE: 0, DROPPED: 0 },
    dropped: 0,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  },
  sections: [],
  uncovered: [],
  differs_count: 0,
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
  shell.renders = 0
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
    if (path === '/roadmap') return json(200, emptyRoadmap)
    if (path === '/daily/me') return json(200, emptyDaily)
    if (path === '/tz') return json(200, emptyTz)
    if (path === '/meetings') return json(200, [])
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

describe('AppRouter: /signin/link route', () => {
  const linkUser = {
    ...lead,
    id: 9,
    username: 'olga',
    role: 'member',
    must_change_password: true,
  } as User

  // A fresh tab opened from the email: no session in memory and the store still initializing.
  const openLink = (url: string) => {
    clearAccessToken()
    window.history.replaceState(null, '', url)
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
      requests.push(path)
      if (path === '/auth/email-link/consume')
        return json(200, { access_token: freshToken(), expires_in: 3600, user: linkUser })
      if (path === '/auth/me') return json(200, linkUser)
      return json(404, { detail: 'nope', code: 'not_found' })
    })
    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/signin/link']}>
          <App>
            <AppRouter />
            <Where />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    return store
  }

  afterEach(() => window.history.replaceState(null, '', '/'))

  it('is public: no shell, no session boot and no request on open', async () => {
    openLink('/signin/link#tok123')
    expect(await screen.findByText('Finish signing in')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(window.location.hash).toBe('')
    expect(shell.renders).toBe(0)
    expect(requests).toEqual([])
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('a link sign-in that must change its password lands on /change-password, never in the shell', async () => {
    const store = openLink('/signin/link#tok123')
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Change password page')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/change-password$/)
    expect(store.getState().auth.user).toMatchObject({ id: 9, must_change_password: true })
    expect(shell.renders).toBe(0)
    expect(screen.queryByText('My work page')).toBeNull()
    expect(requests).not.toContain('/auth/refresh')
  })
})

describe('AppRouter: /verify-email route', () => {
  // A fresh tab opened from the confirmation mail: no session in memory.
  const openConfirm = (url: string) => {
    clearAccessToken()
    window.history.replaceState(null, '', url)
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
      requests.push(path)
      if (path === '/auth/verify-email') return json(200, { email_verified: true })
      return json(404, { detail: 'nope', code: 'not_found' })
    })
    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/verify-email']}>
          <App>
            <AppRouter />
            <Where />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    return store
  }

  afterEach(() => window.history.replaceState(null, '', '/'))

  it('is public: no shell, no session boot and no request on open, and the fragment is cleared', async () => {
    openConfirm('/verify-email#vtok')
    expect(await screen.findByRole('button', { name: 'Confirm email' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'Confirm your email' })).toBeInTheDocument()
    expect(window.location.hash).toBe('')
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/verify-email$/)
    expect(shell.renders).toBe(0)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('confirming stays outside the shell and signs nobody in', async () => {
    const store = openConfirm('/verify-email#vtok')
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email' }))
    expect(await screen.findByText('Email confirmed')).toBeInTheDocument()
    expect(requests).toEqual(['/auth/verify-email'])
    expect(store.getState().auth.user).toBeNull()
    expect(shell.renders).toBe(0)
  })

  it('a reload after the clear shows the incomplete state, still outside the shell', async () => {
    openConfirm('/verify-email')
    expect(await screen.findByText('This confirmation link is incomplete.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Go to the tracker' })).toBeInTheDocument()
    expect(shell.renders).toBe(0)
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('AppRouter: /group12 route', () => {
  // A teammate opens the registration link in a fresh tab: no session in memory.
  const openRegister = () => {
    clearAccessToken()
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
      requests.push(path)
      if (path === '/auth/options')
        return json(200, { registration: true, email_login: true, password_login: true })
      return json(404, { detail: 'nope', code: 'not_found' })
    })
    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/group12']}>
          <App>
            <AppRouter />
            <Where />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    return store
  }

  it('is public: the registration form renders without the app shell and never boots a session', async () => {
    const store = openRegister()
    expect(await screen.findByLabelText('GitHub username')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: /^Join / })).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/group12$/)
    expect(shell.renders).toBe(0)
    // The options, then the public zone list for the Time zone field (07-02, 07-04); no session.
    expect(requests).toEqual(['/auth/options', '/meta/timezones'])
    expect(requests).not.toContain('/auth/refresh')
    expect(store.getState().auth.user).toBeNull()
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

describe('AppRouter: /roadmap route', () => {
  it('loads the lazy Roadmap page for a member, with no lead gate', async () => {
    renderRoute('member', '/roadmap')
    expect(await screen.findByRole('heading', { level: 3, name: 'Roadmap' })).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).toBeNull()
    await waitFor(() => expect(requests).toContain('/roadmap'))
  })
})

describe('AppRouter: /daily route', () => {
  it('loads the lazy Daily page for a member, inside the shell, with no lead gate', async () => {
    renderRoute('member', '/daily')
    expect(await screen.findByRole('heading', { level: 3, name: 'Daily' })).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).toBeNull()
    expect(shell.renders).toBeGreaterThan(0)
    await waitFor(() => expect(requests).toContain('/daily/me'))
  })
})

describe('AppRouter: /meetings route', () => {
  it('loads the lazy Meetings page for a member, inside the shell, with no lead gate', async () => {
    renderRoute('member', '/meetings')
    expect(await screen.findByRole('heading', { level: 3, name: 'Meetings' })).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).toBeNull()
    expect(shell.renders).toBeGreaterThan(0)
    expect(await screen.findByText('No meetings this week.')).toBeInTheDocument()
    expect(requests).toContain('/meetings')
  })
})

describe('AppRouter: /tz route', () => {
  it('loads the lazy ТЗ page for a member, with no lead gate', async () => {
    renderRoute('member', '/tz')
    expect(
      await screen.findByRole('heading', { level: 1, name: 'ТЗ coverage' }),
    ).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).toBeNull()
    await waitFor(() => expect(requests).toContain('/tz'))
  })
})

describe('AppRouter: /roadmap/:num route', () => {
  it('loads the lazy Phase page for a member, with no lead gate', async () => {
    renderRoute('member', '/roadmap/5')
    // The mock answers every unknown path 404 not_found: the page asked and shows its 404 Result.
    expect(await screen.findByText('No phase 5')).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).toBeNull()
    expect(requests).toContain('/phases/5')
  })
})
