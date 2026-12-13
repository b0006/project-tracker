import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, theme } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetGithubStatusQuery } from '@/entities/GitHub'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { GitHubPage } from './GitHubPage'

// Wrap the real hook so the test can read the options the Status card subscribes with (U24),
// while every request still goes through the store and the mocked fetch.
vi.mock('@/entities/GitHub', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/entities/GitHub')>()
  return { ...actual, useGetGithubStatusQuery: vi.fn(actual.useGetGithubStatusQuery) }
})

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

// The /github route and its RequireLead wiring are tested with the router, in
// app/providers/router/AppRouter.test.tsx (ui2 IN-01); this file tests the page only.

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

const TELEGRAM_ON = {
  enabled: true,
  team_chat_bound: true,
  pending: 1,
  sent_24h: 4,
  failed_24h: 0,
  linked_users: 3,
}

const SCHEMA_SHA = 'a1b2c3d4e5f60718293a4b5c6d7e8f9012345678'
const SCHEMA_COMMIT_AT = '2026-11-10T18:30:00Z'
const SCHEMA_CHECKED_AT = '2026-11-11T07:00:00Z'

// The DB schema page (Phase 11, D-07): up to date by default.
const DB_SCHEMA_OK = {
  enabled: true,
  repo: 'ulbi-project-group-12/planktonic',
  path: 'apps/api/prisma/schema.prisma',
  branch: null,
  page_path: 'generated/db-schema',
  pending: false,
  requested_at: null,
  checked_at: SCHEMA_CHECKED_AT,
  outcome: 'updated',
  error: null,
  commit_sha: SCHEMA_SHA,
  commit_at: SCHEMA_COMMIT_AT,
  ok_at: SCHEMA_CHECKED_AT,
}

const status = (over: Record<string, unknown> = {}) => ({
  org: 'ulbi-project-group-12',
  webhook_configured: true,
  token_configured: true,
  sweep_configured: true,
  worker: { age_seconds: 4, last_tick_ok: true },
  queue: { pending: 0, failed: 0 },
  unmapped_count: 0,
  last_delivery: { event: 'pull_request', action: 'opened', received_at: RECEIVED_AT },
  email: { backend: 'resend', pending: 1, sent_24h: 3, failed_24h: 0 },
  telegram: TELEGRAM_ON,
  db_schema: DB_SCHEMA_OK,
  ...over,
})

const STARTED_AT = '2026-11-06T12:00:00Z'
const FINISHED_AT = '2026-11-06T12:00:05Z'

const run = (over: Record<string, unknown> = {}) => ({
  period_key: '2026-W45',
  status: 'done',
  started_at: STARTED_AT,
  finished_at: FINISHED_AT,
  attempts: 1,
  error: null,
  ...over,
})

// The server order is not the page order: the card lays the three jobs out in its own order
// and never shows `prune` (UI-SPEC names three jobs).
const jobs = () => [
  { job: 'prune', enabled: true, off_reason: null, last_run: run({ period_key: '2026-11-06' }) },
  { job: 'github_delivery_sweep', enabled: false, off_reason: 'needs_token_and_hook', last_run: null },
  { job: 'github_reconcile', enabled: false, off_reason: 'needs_token', last_run: null },
  { job: 'friday_drafts', enabled: true, off_reason: null, last_run: run() },
]

const delivery = (over: Record<string, unknown> = {}) => ({
  delivery_id: 'd-1',
  event: 'pull_request',
  action: 'opened',
  repo: 'project-tracker',
  status: 'done',
  error: null,
  received_at: RECEIVED_AT,
  processed_at: RECEIVED_AT,
  ...over,
})

const deliveries = () => [
  delivery(),
  delivery({ delivery_id: 'd-2', event: 'ping', action: null, status: 'ignored' }),
  delivery({ delivery_id: 'd-3', event: 'push', action: null, status: 'pending', processed_at: null }),
  delivery({
    delivery_id: 'd-4',
    action: 'closed',
    status: 'failed',
    error: 'GitHub answered 502 while fetching the pull request.',
  }),
]

const resyncResult = (over: Record<string, unknown> = {}) => ({
  mode: 'fetched',
  tickets_checked: 3,
  tickets_moved: 1,
  tickets_failed: 0,
  incomplete: false,
  moved: [],
  held: [],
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
    if (path === '/system/jobs') return json(200, jobs())
    if (path === '/github/deliveries') return json(200, deliveries())
    if (path === '/github/resync') return json(200, resyncResult())
    if (path === '/github/schema/resync') return json(202, { ...DB_SCHEMA_OK, pending: true })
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

const card = (title: string) =>
  screen.getByText(title, { selector: '.ant-card-head-title' }).closest('.ant-card') as HTMLElement

/** The job row that starts with this name. */
const jobRow = (name: string) =>
  within(card('Scheduled jobs')).getByText(name).closest('[data-job]') as HTMLElement

/** The visible worker line (icon + words). */
const workerLine = () => screen.getByText(/^Worker:/).parentElement as HTMLElement
/** The visible Email line (icon + words), 05.1 U33. */
const emailLine = () => screen.getByText(/^Email:/).parentElement as HTMLElement
/** The visible Telegram line (icon + words), Phase 6 D-31. */
const telegramLine = () => screen.getByText(/^Telegram:/).parentElement as HTMLElement
/** The visible DB schema line (icon + words), Phase 11 D-07. */
const dbSchemaLine = () => screen.getByText(/^DB schema page:/).parentElement as HTMLElement
/** The hidden live region that announces the worker state only (ui2 WR-03). */
const workerLive = () => document.querySelector('[data-visually-hidden][aria-live]') as HTMLElement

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
    expect(workerLive()).toHaveAttribute('aria-live', 'polite')
    expect(workerLive()).toHaveTextContent(/^Worker healthy$/)
    expect(line.closest('[aria-live]')).toBeNull()
    const icon = line.querySelector('.anticon-check-circle')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  // ui2 WR-03: the live region holds only the state word, so a poll that only changes the age
  // announces nothing, and a state change is announced once.
  it('keeps the live text unchanged when only the age changes, and changes it with the state', async () => {
    let worker = { age_seconds: 4, last_tick_ok: true }
    serve((path) => (path === '/github/status' ? json(200, status({ worker })) : undefined))
    const store = renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    expect(document.querySelectorAll('[aria-live]')).toHaveLength(1)
    expect(workerLive()).toHaveTextContent(/^Worker healthy$/)

    worker = { age_seconds: 9, last_tick_ok: true }
    store.dispatch(rtkApi.util.invalidateTags(['GitHubStatus']))
    await screen.findByText('Worker: last seen 9 s ago')
    expect(workerLive()).toHaveTextContent(/^Worker healthy$/)

    worker = { age_seconds: 180, last_tick_ok: true }
    store.dispatch(rtkApi.util.invalidateTags(['GitHubStatus']))
    await screen.findByText(/^Worker: last seen 3 min ago/)
    expect(workerLive()).toHaveTextContent(/^Worker may have stopped$/)
  })

  // UI audit fix 2 (IN-02): the live region stays mounted through a failed poll and keeps the
  // last known state word, so an age-only change across the error announces nothing and a state
  // change across it is still announced, by the same region.
  it('keeps the same live region through a failed poll and announces a state change across it', async () => {
    let fail = false
    let worker = { age_seconds: 4, last_tick_ok: true }
    serve((path) => {
      if (path !== '/github/status') return undefined
      return fail ? json(500, { detail: 'boom', code: 'internal' }) : json(200, status({ worker }))
    })
    const store = renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    const live = workerLive()
    expect(live).toHaveTextContent(/^Worker healthy$/)

    fail = true
    store.dispatch(rtkApi.util.invalidateTags(['GitHubStatus']))
    expect(await screen.findByText("Couldn't load the GitHub status.")).toBeInTheDocument()
    expect(screen.queryByText(/^Worker:/)).toBeNull()
    expect(workerLive()).toBe(live)
    expect(live).toHaveTextContent(/^Worker healthy$/)
    expect(within(card('Status')).getByRole('alert').closest('[aria-live]')).toBeNull()

    // Back with only a new age: same region, same words, so nothing is announced.
    fail = false
    worker = { age_seconds: 9, last_tick_ok: true }
    fireEvent.click(screen.getByRole('button', { name: 'Reload GitHub status' }))
    await screen.findByText('Worker: last seen 9 s ago')
    expect(workerLive()).toBe(live)
    expect(live).toHaveTextContent(/^Worker healthy$/)

    // A state change that happens while the poll is failing is announced once it is back.
    fail = true
    store.dispatch(rtkApi.util.invalidateTags(['GitHubStatus']))
    await screen.findByText("Couldn't load the GitHub status.")
    fail = false
    worker = { age_seconds: 180, last_tick_ok: true }
    fireEvent.click(screen.getByRole('button', { name: 'Reload GitHub status' }))
    await screen.findByText(/^Worker: last seen 3 min ago/)
    expect(workerLive()).toBe(live)
    expect(live).toHaveTextContent(/^Worker may have stopped$/)
    expect(document.querySelectorAll('[aria-live]')).toHaveLength(1)
  })

  it('keeps the live region mounted and empty while the first load is pending or failed', async () => {
    serve((path) =>
      path === '/github/status' ? json(500, { detail: 'boom', code: 'internal' }) : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load the GitHub status.")).toBeInTheDocument()
    expect(workerLive()).toHaveAttribute('aria-live', 'polite')
    expect(workerLive()).toBeEmptyDOMElement()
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
      expect.objectContaining({
        pollingInterval: 15000,
        skipPollingIfUnfocused: true,
        refetchOnFocus: true,
      }),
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

  // ui2 WR-02: a fresh heartbeat whose last tick failed is not healthy.
  it('warns when the worker is alive but its last tick failed, with WarningOutlined', async () => {
    serveStatus({ worker: { age_seconds: 4, last_tick_ok: false } })
    renderPage()
    expect(
      await screen.findByText(
        'Worker: last seen 4 s ago, but its last run hit an error. GitHub updates may be delayed.',
      ),
    ).toBeInTheDocument()
    expect(workerLine().querySelector('.anticon-warning')).not.toBeNull()
    expect(workerLine().querySelector('.anticon-check-circle')).toBeNull()
  })

  it('keeps a fresh heartbeat with an unknown tick result healthy', async () => {
    serveStatus({ worker: { age_seconds: 4, last_tick_ok: null } })
    renderPage()
    expect(await screen.findByText('Worker: last seen 4 s ago')).toBeInTheDocument()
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

  // 05.1 D-13, U33: whether mail is going out, from the `email` block of GET /github/status.
  it('says email is on with the waiting and 24 h sent counts for Resend with no failures', async () => {
    serve()
    renderPage()
    expect(
      await within(card('Status')).findByText('Email: on. 1 waiting, 3 sent in the last 24 h.'),
    ).toBeInTheDocument()
    const icon = emailLine().querySelector('.anticon-mail')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  describe('the Email line in each backend state (05.1 D-13, D-14, U33)', () => {
    const token = theme.getDesignToken()
    const emailIcon = () => emailLine().querySelector('.anticon-mail') as HTMLElement

    it('shows the on line in the success color', async () => {
      serve()
      renderPage()
      await screen.findByText('Email: on. 1 waiting, 3 sent in the last 24 h.')
      expect(emailIcon()).toHaveStyle({ color: token.colorSuccess })
    })

    it('says email is off without a Resend key, in the warning color, whatever the counts', async () => {
      serveStatus({ email: { backend: 'disabled', pending: 2, sent_24h: 0, failed_24h: 1 } })
      renderPage()
      expect(
        await screen.findByText(
          'Email: off. Sign-in links are hidden on the login page, and confirmation emails wait until RESEND_API_KEY is set on the server.',
        ),
      ).toBeInTheDocument()
      expect(emailIcon()).toHaveStyle({ color: token.colorWarning })
      expect(screen.queryByText(/failed in the last 24 h/)).toBeNull()
    })

    it('says console only for the console backend, in the warning color, whatever the counts', async () => {
      serveStatus({ email: { backend: 'console', pending: 0, sent_24h: 4, failed_24h: 2 } })
      renderPage()
      expect(
        await screen.findByText('Email: console only. Messages go to the worker log, not to inboxes.'),
      ).toBeInTheDocument()
      expect(emailIcon()).toHaveStyle({ color: token.colorWarning })
      expect(screen.queryByText(/failed in the last 24 h/)).toBeNull()
    })

    it('names one failed message with the counts, in the error color', async () => {
      serveStatus({ email: { backend: 'resend', pending: 0, sent_24h: 2, failed_24h: 1 } })
      renderPage()
      expect(
        await screen.findByText(
          'Email: 1 message failed in the last 24 h. Check the worker logs. (0 waiting, 2 sent.)',
        ),
      ).toBeInTheDocument()
      expect(emailIcon()).toHaveStyle({ color: token.colorError })
      expect(screen.queryByText(/^Email: on\./)).toBeNull()
    })

    it('pluralises two failed messages', async () => {
      serveStatus({ email: { backend: 'resend', pending: 3, sent_24h: 5, failed_24h: 2 } })
      renderPage()
      expect(
        await screen.findByText(
          'Email: 2 messages failed in the last 24 h. Check the worker logs. (3 waiting, 5 sent.)',
        ),
      ).toBeInTheDocument()
    })
  })

  describe('the Telegram line in each state (Phase 6 D-24, D-31, T20)', () => {
    const token = theme.getDesignToken()
    const telegramIcon = () => telegramLine().querySelector('.anticon-send') as HTMLElement
    const ON_COPY =
      'Telegram: on. 3 people linked, team chat connected. 1 waiting, 4 sent in the last 24 h.'

    it('says Telegram is on with people linked, the team chat and the 24 h counts, in the success color', async () => {
      serve()
      renderPage()
      expect(await within(card('Status')).findByText(ON_COPY)).toBeInTheDocument()
      expect(telegramIcon()).toHaveAttribute('aria-hidden', 'true')
      expect(telegramIcon()).toHaveStyle({ color: token.colorSuccess })
    })

    it('comes right after the Email line', async () => {
      serve()
      renderPage()
      await screen.findByText(ON_COPY)
      expect(emailLine().nextElementSibling).toBe(telegramLine())
    })

    it('says the team chat is not connected and uses one person for one', async () => {
      serveStatus({ telegram: { ...TELEGRAM_ON, team_chat_bound: false, linked_users: 1 } })
      renderPage()
      expect(
        await screen.findByText(
          'Telegram: on. 1 person linked, team chat not connected. 1 waiting, 4 sent in the last 24 h.',
        ),
      ).toBeInTheDocument()
    })

    it('uses people for zero linked', async () => {
      serveStatus({
        telegram: { ...TELEGRAM_ON, team_chat_bound: false, linked_users: 0, pending: 0, sent_24h: 0 },
      })
      renderPage()
      expect(
        await screen.findByText(
          'Telegram: on. 0 people linked, team chat not connected. 0 waiting, 0 sent in the last 24 h.',
        ),
      ).toBeInTheDocument()
    })

    it('says Telegram is off without a bot token, in the secondary color, whatever the counts', async () => {
      serveStatus({ telegram: { ...TELEGRAM_ON, enabled: false, failed_24h: 2 } })
      renderPage()
      expect(
        await screen.findByText(
          'Telegram: off. Telegram messages and team-chat posting wait until TELEGRAM_BOT_TOKEN is set on the server.',
        ),
      ).toBeInTheDocument()
      expect(telegramIcon()).toHaveStyle({ color: token.colorTextSecondary })
      expect(screen.queryByText(/^Telegram: \d+ messages? failed/)).toBeNull()
    })

    it('names one failed message with the counts and people linked, in the error color', async () => {
      serveStatus({ telegram: { ...TELEGRAM_ON, failed_24h: 1, linked_users: 1 } })
      renderPage()
      expect(
        await screen.findByText(
          'Telegram: 1 message failed in the last 24 h. Check the worker logs. (1 waiting, 4 sent, 1 person linked.)',
        ),
      ).toBeInTheDocument()
      expect(telegramIcon()).toHaveStyle({ color: token.colorError })
      expect(screen.queryByText(/^Telegram: on\./)).toBeNull()
    })

    it('pluralises two failed messages', async () => {
      serveStatus({ telegram: { ...TELEGRAM_ON, failed_24h: 2, pending: 0, sent_24h: 5 } })
      renderPage()
      expect(
        await screen.findByText(
          'Telegram: 2 messages failed in the last 24 h. Check the worker logs. (0 waiting, 5 sent, 3 people linked.)',
        ),
      ).toBeInTheDocument()
    })

    it('is not part of the live region', async () => {
      serve()
      renderPage()
      await screen.findByText(ON_COPY)
      expect(workerLive().textContent).not.toMatch(/Telegram/)
    })
  })

  describe('the DB schema line in each state (Phase 11 D-07, D-16)', () => {
    const token = theme.getDesignToken()
    const schemaIcon = () => dbSchemaLine().querySelector('.anticon-database') as HTMLElement
    const schemaButton = () => screen.getByRole('button', { name: /Resync schema/ })
    const UP_TO_DATE = `DB schema page: up to date with apps/api/prisma/schema.prisma at a1b2c3d (${formatTimestamp(SCHEMA_COMMIT_AT)}), checked ${formatTimestamp(SCHEMA_CHECKED_AT)}.`

    it('says it is up to date with the short commit and its times, links the page, in the success color', async () => {
      serve()
      renderPage()
      await screen.findByText(/^DB schema page:/)
      expect(dbSchemaLine()).toHaveTextContent(UP_TO_DATE)
      const link = within(dbSchemaLine()).getByRole('link', { name: 'Open the page' })
      expect(link).toHaveAttribute('href', '/docs/generated/db-schema')
      expect(schemaIcon()).toHaveAttribute('aria-hidden', 'true')
      expect(schemaIcon()).toHaveStyle({ color: token.colorSuccess })
      expect(schemaButton()).not.toBeDisabled()
    })

    it('says up to date for an unchanged check too', async () => {
      serveStatus({ db_schema: { ...DB_SCHEMA_OK, outcome: 'unchanged' } })
      renderPage()
      await screen.findByText(/^DB schema page:/)
      expect(dbSchemaLine()).toHaveTextContent(UP_TO_DATE)
    })

    it('comes right after the Telegram line, with the Resync schema button beside it', async () => {
      serve()
      renderPage()
      await screen.findByText(/^DB schema page:/)
      const row = telegramLine().nextElementSibling as HTMLElement
      expect(row).toContainElement(dbSchemaLine())
      expect(row).toContainElement(schemaButton())
      // It wraps at 320 px instead of scrolling sideways.
      expect(row).toHaveClass('ant-flex-wrap-wrap')
    })

    it('says the page is off in the secondary color and disables the button', async () => {
      serveStatus({
        db_schema: {
          ...DB_SCHEMA_OK,
          enabled: false,
          repo: null,
          path: null,
          checked_at: null,
          outcome: null,
          commit_sha: null,
          commit_at: null,
          ok_at: null,
        },
      })
      renderPage()
      expect(
        await screen.findByText(
          'DB schema page: off. Set DB_SCHEMA_REPO on the server to generate it.',
        ),
      ).toBeInTheDocument()
      expect(schemaIcon()).toHaveStyle({ color: token.colorTextSecondary })
      expect(schemaButton()).toBeDisabled()
    })

    it('says it was not checked yet, in the secondary color', async () => {
      serveStatus({
        db_schema: {
          ...DB_SCHEMA_OK,
          checked_at: null,
          outcome: null,
          commit_sha: null,
          commit_at: null,
          ok_at: null,
        },
      })
      renderPage()
      expect(
        await screen.findByText(
          'DB schema page: not checked yet. It is checked nightly, after a push that changes the schema, and on Resync.',
        ),
      ).toBeInTheDocument()
      expect(schemaIcon()).toHaveStyle({ color: token.colorTextSecondary })
      expect(schemaButton()).not.toBeDisabled()
    })

    it('says it is checking while a check is pending, and disables the button', async () => {
      serveStatus({ db_schema: { ...DB_SCHEMA_OK, pending: true } })
      renderPage()
      expect(await screen.findByText('DB schema page: checking for changes…')).toBeInTheDocument()
      expect(schemaIcon()).toHaveStyle({ color: token.colorTextSecondary })
      expect(schemaButton()).toBeDisabled()
    })

    it.each([
      ['schema_not_found', 'the schema file was not found on the branch'],
      ['schema_too_large', 'the schema file is over 512 KB'],
      ['schema_not_text', 'the schema file is not UTF-8 text'],
      [
        'github_rate_limited',
        "GitHub's rate limit is used up; the next push, Resync or nightly check tries again",
      ],
      ['github_unavailable', 'GitHub could not be reached'],
      ['github_token_rejected', 'GitHub refused the server token'],
      ['page_path_taken', 'another page already uses generated/db-schema'],
      ['schema_page_too_long', 'the generated page would be over 1,000,000 characters'],
      ['internal_error', 'the check hit an unexpected error; see the worker logs'],
    ])('says the last check failed for %s in words, in the error color', async (code, words) => {
      serveStatus({ db_schema: { ...DB_SCHEMA_OK, outcome: 'error', error: code } })
      renderPage()
      expect(
        await screen.findByText(
          `DB schema page: the last check failed (${words}). The page keeps its last good version.`,
        ),
      ).toBeInTheDocument()
      expect(schemaIcon()).toHaveStyle({ color: token.colorError })
      expect(dbSchemaLine().textContent).not.toContain(code)
    })

    it('words a refused request as anonymous, not the server token, when no token is set', async () => {
      serveStatus({
        token_configured: false,
        db_schema: { ...DB_SCHEMA_OK, outcome: 'error', error: 'github_token_rejected' },
      })
      renderPage()
      expect(
        await screen.findByText(
          'DB schema page: the last check failed (GitHub refused the anonymous request, likely a rate limit or blocked access). The page keeps its last good version.',
        ),
      ).toBeInTheDocument()
      expect(dbSchemaLine().textContent).not.toContain('server token')
    })

    it('asks for a check with one click, says it is queued and refetches the status', async () => {
      serve()
      renderPage()
      await screen.findByText(/^DB schema page:/)
      const before = requests.filter((p) => p === '/github/status').length
      fireEvent.click(schemaButton())
      expect(await screen.findByText('Schema check queued.')).toBeInTheDocument()
      expect(requests.filter((p) => p === '/github/schema/resync')).toHaveLength(1)
      await waitFor(() =>
        expect(requests.filter((p) => p === '/github/status').length).toBeGreaterThan(before),
      )
    })

    it('shows the off copy for a 409 db_schema_off', async () => {
      serve((path) =>
        path === '/github/schema/resync'
          ? json(409, { detail: 'server words', code: 'db_schema_off' })
          : undefined,
      )
      renderPage()
      await screen.findByText(/^DB schema page:/)
      fireEvent.click(schemaButton())
      expect(
        await screen.findByText('The DB schema page is off on this server (DB_SCHEMA_REPO is empty).'),
      ).toBeInTheDocument()
    })

    it('shows the rate-limited copy for a 429', async () => {
      serve((path) =>
        path === '/github/schema/resync'
          ? json(429, { detail: 'server words', code: 'rate_limited' })
          : undefined,
      )
      renderPage()
      await screen.findByText(/^DB schema page:/)
      fireEvent.click(schemaButton())
      expect(
        await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
      ).toBeInTheDocument()
    })

    it('is not part of the live region', async () => {
      serve()
      renderPage()
      await screen.findByText(/^DB schema page:/)
      expect(workerLive().textContent).not.toMatch(/schema/)
    })
  })

  it('shows a Skeleton in each data card on first load', async () => {
    fetchMock.mockImplementation(() => new Promise<Response>(() => {}))
    renderPage()
    await waitFor(() => expect(document.querySelectorAll('.ant-card .ant-skeleton')).toHaveLength(3))
    for (const title of ['Status', 'Scheduled jobs', 'Recent deliveries']) {
      expect(card(title).querySelector('.ant-skeleton')).not.toBeNull()
    }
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

describe('GitHubPage: Scheduled jobs card', () => {
  it('lists the three jobs in the UI-SPEC order with their schedules, and never prune', async () => {
    serve()
    renderPage()
    await screen.findByText('Friday drafts')
    const rows = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Nightly GitHub resync|Missed delivery sweep)$/,
    )
    expect(rows.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Nightly GitHub resync',
      'Missed delivery sweep',
    ])
    expect(screen.getByText('Fridays at 15:00 Moscow time')).toBeInTheDocument()
    expect(screen.getByText('every night, needs a GitHub token')).toBeInTheDocument()
    expect(
      screen.getByText('every 30 minutes, needs a GitHub token and the hook id'),
    ).toBeInTheDocument()
    expect(within(card('Scheduled jobs')).queryByText(/prune/i)).toBeNull()
    expect(card('Scheduled jobs').querySelectorAll('[data-job]')).toHaveLength(3)
  })

  it('shows Daily reminder right after Friday drafts when the server lists it (Phase 5.4)', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            ...jobs(),
            {
              job: 'daily_reminder',
              enabled: true,
              off_reason: null,
              last_run: run({ period_key: '2026-11-09' }),
            },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('Daily reminder')
    const names = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Daily reminder|Nightly GitHub resync|Missed delivery sweep)$/,
    )
    expect(names.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Daily reminder',
      'Nightly GitHub resync',
      'Missed delivery sweep',
    ])
    const row = jobRow('Daily reminder')
    expect(
      within(row).getByText('weekdays at the daily due time (13:00 Moscow time)'),
    ).toBeInTheDocument()
    expect(within(row).getByText('Done')).toBeInTheDocument()
  })

  it('shows Meeting notices right after Daily reminder, and its turned-off state (Phase 7)', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            ...jobs(),
            {
              job: 'daily_reminder',
              enabled: true,
              off_reason: null,
              last_run: run({ period_key: '2026-11-09' }),
            },
            { job: 'meeting_notify', enabled: false, off_reason: 'turned_off', last_run: null },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('Meeting notices')
    const names = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Daily reminder|Meeting notices|Nightly GitHub resync|Missed delivery sweep)$/,
    )
    expect(names.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Daily reminder',
      'Meeting notices',
      'Nightly GitHub resync',
      'Missed delivery sweep',
    ])
    const row = jobRow('Meeting notices')
    expect(
      within(row).getByText('every minute: changes, reminders and can’t alerts'),
    ).toBeInTheDocument()
    expect(within(row).getByText('Turned off in the server settings.')).toBeInTheDocument()
  })

  it('shows PR digest right after Meeting notices with its schedule and last run (Phase 12)', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            ...jobs(),
            {
              job: 'pr_digest',
              enabled: true,
              off_reason: null,
              last_run: run({ period_key: 'h:2026-11-25T10' }),
            },
            { job: 'meeting_notify', enabled: true, off_reason: null, last_run: null },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('PR digest')
    const names = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Meeting notices|PR digest|Nightly GitHub resync|Missed delivery sweep)$/,
    )
    expect(names.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Meeting notices',
      'PR digest',
      'Nightly GitHub resync',
      'Missed delivery sweep',
    ])
    const row = jobRow('PR digest')
    expect(
      within(row).getByText(
        'hourly outside the quiet hours: new PRs and PRs waiting for review, to leads on Telegram',
      ),
    ).toBeInTheDocument()
    expect(within(row).getByText('Done')).toBeInTheDocument()
    expect(
      within(row).getByText(`h:2026-11-25T10 · ${formatTimestamp(FINISHED_AT)}`),
    ).toBeInTheDocument()
  })

  it('shows PR digest as Off when PR_DIGEST_ENABLED turned it off (Phase 12)', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            ...jobs(),
            { job: 'pr_digest', enabled: false, off_reason: 'turned_off', last_run: null },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('PR digest')
    const row = jobRow('PR digest')
    expect(within(row).getByText('Off')).toBeInTheDocument()
    expect(within(row).getByText('Turned off in the server settings.')).toBeInTheDocument()
    expect(card('Scheduled jobs').querySelectorAll('[data-job]')).toHaveLength(4)
  })

  it('shows Docs sync after Friday drafts when the server lists docs_sync, with its bundle key', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            ...jobs(),
            {
              job: 'docs_sync',
              enabled: true,
              off_reason: null,
              last_run: run({ period_key: '3f9a1c0b7d2e' }),
            },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('Docs sync')
    const names = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Docs sync|Nightly GitHub resync|Missed delivery sweep)$/,
    )
    expect(names.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Docs sync',
      'Nightly GitHub resync',
      'Missed delivery sweep',
    ])
    const row = jobRow('Docs sync')
    expect(within(row).getByText('once per release, when the docs change')).toBeInTheDocument()
    expect(within(row).getByText('Done')).toBeInTheDocument()
    expect(within(row).getByText(`3f9a1c0b7d2e · ${formatTimestamp(FINISHED_AT)}`)).toBeInTheDocument()
    expect(card('Scheduled jobs').querySelectorAll('[data-job]')).toHaveLength(4)
  })

  it('shows DB schema page after the missed delivery sweep when the server lists it (Phase 11)', async () => {
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            { job: 'db_schema_refresh', enabled: true, off_reason: null, last_run: run({ period_key: 'r:3' }) },
            ...jobs(),
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('DB schema page')
    const names = within(card('Scheduled jobs')).getAllByText(
      /^(Friday drafts|Nightly GitHub resync|Missed delivery sweep|DB schema page)$/,
    )
    expect(names.map((r) => r.textContent)).toEqual([
      'Friday drafts',
      'Nightly GitHub resync',
      'Missed delivery sweep',
      'DB schema page',
    ])
    const row = jobRow('DB schema page')
    expect(
      within(row).getByText('nightly, after a push that changes the schema, and on Resync'),
    ).toBeInTheDocument()
    expect(within(row).getByText('Done')).toBeInTheDocument()
  })

  it('shows a done run with the period and the finished time', async () => {
    serve()
    renderPage()
    await screen.findByText('Friday drafts')
    const row = jobRow('Friday drafts')
    expect(within(row).getByText('Done')).toBeInTheDocument()
    expect(within(row).getByText(`2026-W45 · ${formatTimestamp(FINISHED_AT)}`)).toBeInTheDocument()
  })

  it('shows Off with the missing prerequisite for the GitHub jobs', async () => {
    serve()
    renderPage()
    await screen.findByText('Friday drafts')
    const nightly = jobRow('Nightly GitHub resync')
    expect(within(nightly).getByText('Off')).toBeInTheDocument()
    expect(within(nightly).getByText('Needs a GitHub token.')).toBeInTheDocument()
    const sweep = jobRow('Missed delivery sweep')
    expect(within(sweep).getByText('Off')).toBeInTheDocument()
    expect(within(sweep).getByText('Needs a GitHub token and GITHUB_HOOK_ID.')).toBeInTheDocument()
  })

  it('shows Running with the start time, Not run yet, and Failed with the attempt and error', async () => {
    const longError = 'x'.repeat(2000)
    serve((path) =>
      path === '/system/jobs'
        ? json(200, [
            {
              job: 'friday_drafts',
              enabled: true,
              off_reason: null,
              last_run: run({ status: 'running', finished_at: null }),
            },
            { job: 'github_reconcile', enabled: true, off_reason: null, last_run: null },
            {
              job: 'github_delivery_sweep',
              enabled: true,
              off_reason: null,
              last_run: run({ status: 'failed', attempts: 2, error: longError }),
            },
          ])
        : undefined,
    )
    renderPage()
    await screen.findByText('Friday drafts')

    const friday = jobRow('Friday drafts')
    expect(within(friday).getByText('Running')).toBeInTheDocument()
    expect(within(friday).getByText(`started ${formatTimestamp(STARTED_AT)}`)).toBeInTheDocument()

    expect(within(jobRow('Nightly GitHub resync')).getByText('Not run yet')).toBeInTheDocument()

    const sweep = jobRow('Missed delivery sweep')
    expect(within(sweep).getByText('Failed')).toBeInTheDocument()
    expect(
      within(sweep).getByText(`${formatTimestamp(FINISHED_AT)} · attempt 2 of 3`),
    ).toBeInTheDocument()
    // The 2,000-character error: two lines at most, the full text in the title. jsdom drops
    // -webkit-line-clamp, so the clamp is asserted through its marker (the look is a backstop).
    const error = within(sweep).getByText(longError)
    expect(error).toHaveAttribute('title', longError)
    expect(error).toHaveAttribute('data-clamp', '2')
    expect(error).toHaveStyle({ overflow: 'hidden' })
  })

  it('fails on its own with Reload scheduled jobs while the Status card still shows', async () => {
    let fail = true
    serve((path) =>
      path === '/system/jobs' && fail ? json(500, { detail: 'boom', code: 'internal' }) : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load the scheduled jobs.")).toBeInTheDocument()
    expect(within(card('Scheduled jobs')).getByRole('alert')).toBeInTheDocument()
    expect(await screen.findByText('Worker: last seen 4 s ago')).toBeInTheDocument()

    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload scheduled jobs' }))
    expect(await screen.findByText('Friday drafts')).toBeInTheDocument()
  })
})

describe('GitHubPage: Recent deliveries card', () => {
  it('shows each delivery with its time, event.action, repo and status tag', async () => {
    serve()
    renderPage()
    const box = await waitFor(() => {
      const c = card('Recent deliveries')
      expect(within(c).getByText('pull_request.opened')).toBeInTheDocument()
      return c
    })
    const code = within(box).getByText('pull_request.opened')
    expect(code.closest('code')).not.toBeNull()
    expect(within(box).getByText('ping')).toBeInTheDocument()
    expect(within(box).getByText('push')).toBeInTheDocument()
    expect(within(box).getByText('pull_request.closed')).toBeInTheDocument()
    expect(within(box).getAllByText('project-tracker')).toHaveLength(4)
    expect(within(box).getAllByText(formatTimestamp(RECEIVED_AT))).toHaveLength(4)
    for (const tag of ['Processed', 'Ignored', 'Queued', 'Failed']) {
      expect(within(box).getByText(tag)).toBeInTheDocument()
    }
  })

  it('shows the failed delivery error on one line with the full text in the title', async () => {
    serve()
    renderPage()
    const text = 'GitHub answered 502 while fetching the pull request.'
    const error = await screen.findByText(text)
    expect(error).toHaveAttribute('title', text)
    expect(error).toHaveStyle({ whiteSpace: 'nowrap', textOverflow: 'ellipsis', overflow: 'hidden' })
  })

  it('asks for at most 20 deliveries', async () => {
    serve()
    renderPage()
    await screen.findByText('pull_request.opened')
    const urls = fetchMock.mock.calls.map(([input]) => (input as Request).url)
    expect(urls.some((u) => /\/github\/deliveries\?limit=20$/.test(u))).toBe(true)
  })

  it('says no deliveries yet when the list is empty', async () => {
    serve((path) => (path === '/github/deliveries' ? json(200, []) : undefined))
    renderPage()
    expect(
      await screen.findByText(
        "No deliveries yet. Once the webhook is set up, GitHub's ping shows up here.",
      ),
    ).toBeInTheDocument()
  })

  it('is read-only: no redeliver button', async () => {
    serve()
    renderPage()
    await screen.findByText('pull_request.opened')
    expect(within(card('Recent deliveries')).queryByRole('button')).toBeNull()
    expect(screen.queryByText(/redeliver/i)).toBeNull()
  })

  it('fails on its own with Reload recent deliveries, and reloads', async () => {
    let fail = true
    serve((path) =>
      path === '/github/deliveries' && fail
        ? json(500, { detail: 'boom', code: 'internal' })
        : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load recent deliveries.")).toBeInTheDocument()
    expect(within(card('Recent deliveries')).getByRole('alert')).toBeInTheDocument()
    expect(await screen.findByText('Friday drafts')).toBeInTheDocument()

    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload recent deliveries' }))
    expect(await screen.findByText('pull_request.opened')).toBeInTheDocument()
  })

  it('places jobs and deliveries full width below the first row', async () => {
    serve()
    renderPage()
    await screen.findByText('pull_request.opened')
    for (const title of ['Scheduled jobs', 'Recent deliveries']) {
      const col = card(title).closest('.ant-col')
      expect(col).toHaveClass('ant-col-24')
      expect(col).not.toHaveClass('ant-col-lg-12')
    }
  })

  it('offers no configuration: no switches, inputs or selects on the page', async () => {
    serve()
    renderPage()
    await screen.findByText('pull_request.opened')
    expect(screen.queryByRole('switch')).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.queryByRole('combobox')).toBeNull()
  })
})

const serveResync = (over: Record<string, unknown>) =>
  serve((path) => (path === '/github/resync' ? json(200, resyncResult(over)) : undefined))

/** Resync all tickets → confirm → OK. */
const resyncAll = async () => {
  await screen.findByText('Worker: last seen 4 s ago')
  fireEvent.click(screen.getByRole('button', { name: /Resync all tickets/ }))
  fireEvent.click(await screen.findByRole('button', { name: 'Resync all' }))
}

describe('GitHubPage: Resync card', () => {
  it('explains the resync and sits next to Status at lg', async () => {
    serve()
    renderPage()
    await screen.findByText('Worker: last seen 4 s ago')
    expect(
      within(card('Resync')).getByText(
        'Fetches every open ticket that has GitHub links and moves the ones that are behind. Tickets in BLOCKED, WONTFIX, IDEA or DONE are never moved. Without a token it recomputes from stored data only.',
      ),
    ).toBeInTheDocument()
    const col = card('Resync').closest('.ant-col')
    expect(col).toHaveClass('ant-col-xs-24')
    expect(col).toHaveClass('ant-col-lg-12')
    // Status first, Resync second, jobs and deliveries after: the stacking order below lg.
    const titles = [...document.querySelectorAll('.ant-card-head-title')].map((t) => t.textContent)
    expect(titles).toEqual(['Status', 'Resync', 'Scheduled jobs', 'Recent deliveries'])
  })

  it('has Resync all tickets as the only primary button on the page', async () => {
    serve()
    renderPage()
    await screen.findByText('pull_request.opened')
    const primaries = document.querySelectorAll('.ant-btn-primary')
    expect(primaries).toHaveLength(1)
    expect(primaries[0]).toHaveTextContent('Resync all tickets')
  })

  it('shows the counts in a success Alert', async () => {
    serve()
    renderPage()
    await resyncAll()
    const alert = await within(card('Resync')).findByText(
      'Checked 3 tickets: 1 moved, 2 already up to date.',
    )
    expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-success')
  })

  it('warns when some tickets could not be fetched', async () => {
    serveResync({ tickets_failed: 1 })
    renderPage()
    await resyncAll()
    const alert = await screen.findByText(
      "Checked 3 tickets: 1 moved, 1 already up to date. 1 couldn't be fetched; try again later.",
    )
    expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-warning')
  })

  // ui2 WR-01: a time-boxed run is not a full success.
  it('warns when the run stopped before checking every ticket', async () => {
    serveResync({ incomplete: true })
    renderPage()
    await resyncAll()
    const alert = await screen.findByText(
      'Checked 3 tickets: 1 moved, 2 already up to date. It stopped before checking every ticket; the nightly resync finishes the rest, or run it again.',
    )
    expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-warning')
  })

  it('warns, not "no links yet", when the run stopped before checking any ticket', async () => {
    serveResync({ incomplete: true, tickets_checked: 0, tickets_moved: 0 })
    renderPage()
    await resyncAll()
    const alert = await screen.findByText(
      'It stopped before checking every ticket; the nightly resync finishes the rest, or run it again.',
    )
    expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-warning')
    expect(screen.queryByText('No open tickets have GitHub links yet.')).toBeNull()
  })

  it('says it recomputed from stored data without a token, with one ticket', async () => {
    serveResync({ mode: 'recompute_only', tickets_checked: 1, tickets_moved: 0 })
    renderPage()
    await resyncAll()
    expect(
      await screen.findByText(
        'Recomputed from stored data. Checked 1 ticket: 0 moved, 1 already up to date.',
      ),
    ).toBeInTheDocument()
  })

  it('says there is nothing to resync when no ticket was checked', async () => {
    serveResync({ tickets_checked: 0, tickets_moved: 0 })
    renderPage()
    await resyncAll()
    const alert = await screen.findByText('No open tickets have GitHub links yet.')
    expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-info')
  })

  // ui1 IN-05: a failed run (a toast) must not leave the previous run's success on screen.
  it('clears the previous result when a new run fails', async () => {
    let fail = false
    serve((path) =>
      path === '/github/resync' && fail
        ? json(502, { detail: 'x', code: 'github_unavailable' })
        : undefined,
    )
    renderPage()
    await resyncAll()
    const text = 'Checked 3 tickets: 1 moved, 2 already up to date.'
    await screen.findByText(text)
    fail = true
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Resync all tickets/ })).not.toBeDisabled(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Resync all tickets/ }))
    const oks = await screen.findAllByRole('button', { name: 'Resync all' })
    fireEvent.click(oks[oks.length - 1])
    expect(
      await screen.findByText("GitHub didn't answer. Nothing was changed; try again in a minute."),
    ).toBeInTheDocument()
    expect(screen.queryByText(text)).toBeNull()
  })

  it('closes the result Alert', async () => {
    serve()
    renderPage()
    await resyncAll()
    const text = 'Checked 3 tickets: 1 moved, 2 already up to date.'
    const alert = (await screen.findByText(text)).closest('.ant-alert') as HTMLElement
    fireEvent.click(within(alert).getByRole('button'))
    await waitFor(() => expect(screen.queryByText(text)).toBeNull())
  })

  it('refreshes the status and the jobs after a resync', async () => {
    serve()
    renderPage()
    await screen.findByText('Friday drafts')
    const count = (p: string) => requests.filter((r) => r === p).length
    const statusBefore = count('/github/status')
    const jobsBefore = count('/system/jobs')
    await resyncAll()
    await screen.findByText('Checked 3 tickets: 1 moved, 2 already up to date.')
    await waitFor(() => {
      expect(count('/github/status')).toBeGreaterThan(statusBefore)
      expect(count('/system/jobs')).toBeGreaterThan(jobsBefore)
    })
  })
})

describe('GitHubPage: cache', () => {
  it('refetches the jobs and deliveries when their tags are invalidated', async () => {
    serve()
    const store = renderPage()
    await screen.findByText('pull_request.opened')
    await screen.findByText('Friday drafts')
    const count = (p: string) => requests.filter((r) => r === p).length
    const jobsBefore = count('/system/jobs')
    const deliveriesBefore = count('/github/deliveries')
    store.dispatch(rtkApi.util.invalidateTags(['GitHubJobs']))
    await waitFor(() => expect(count('/system/jobs')).toBeGreaterThan(jobsBefore))
    store.dispatch(rtkApi.util.invalidateTags(['GitHubDeliveries']))
    await waitFor(() => expect(count('/github/deliveries')).toBeGreaterThan(deliveriesBefore))
  })

  // ui2 WR-04: the D-09 ping check happens in another tab; coming back must refresh the cards
  // that are not polled, so they agree with the polled Status card.
  it('refetches the jobs and deliveries when the window regains focus or goes online', async () => {
    serve()
    const store = renderPage()
    await screen.findByText('pull_request.opened')
    await screen.findByText('Friday drafts')
    const count = (p: string) => requests.filter((r) => r === p).length
    const jobsBefore = count('/system/jobs')
    const deliveriesBefore = count('/github/deliveries')
    store.dispatch(rtkApi.internalActions.onFocus())
    await waitFor(() => {
      expect(count('/system/jobs')).toBeGreaterThan(jobsBefore)
      expect(count('/github/deliveries')).toBeGreaterThan(deliveriesBefore)
    })
    const jobsAfterFocus = count('/system/jobs')
    store.dispatch(rtkApi.internalActions.onOnline())
    await waitFor(() => expect(count('/system/jobs')).toBeGreaterThan(jobsAfterFocus))
  })

  it('shows the ping in Recent deliveries after the lead comes back from GitHub', async () => {
    let rows: unknown[] = []
    let last: Record<string, unknown> | null = null
    serve((path) => {
      if (path === '/github/deliveries') return json(200, rows)
      if (path === '/github/status') return json(200, status({ last_delivery: last }))
      return undefined
    })
    const store = renderPage()
    expect(
      await screen.findByText(
        "No deliveries yet. Once the webhook is set up, GitHub's ping shows up here.",
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText("Webhook: on. No deliveries yet. Send a ping from the hook's settings on GitHub."),
    ).toBeInTheDocument()
    rows = [delivery({ event: 'ping', action: null, status: 'ignored' })]
    last = { event: 'ping', action: null, received_at: RECEIVED_AT }
    store.dispatch(rtkApi.internalActions.onFocus())
    expect(await within(card('Recent deliveries')).findByText('ping')).toBeInTheDocument()
    // R2 ui IN-01: the polled Status card refetches on focus too, so it never still says
    // "No deliveries yet" next to the ping for up to 15 s.
    expect(
      await screen.findByText(`Webhook: on. Last delivery ${formatTimestamp(RECEIVED_AT)} (ping).`),
    ).toBeInTheDocument()
  })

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
