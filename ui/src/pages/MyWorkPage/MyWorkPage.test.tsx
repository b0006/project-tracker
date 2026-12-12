import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Navigate, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useMarkReadMutation } from '@/entities/Notification'
import {
  useCreateMissingDraftsMutation,
  useRegenerateReportMutation,
  useSubmitReportMutation,
} from '@/entities/Report'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { MyWorkPage } from './MyWorkPage'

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

const W46 = { key: '2026-W46', first_day: '2026-11-09', last_day: '2026-11-13' }

const ticket = (id: number, title: string, over: Record<string, unknown> = {}) => ({
  id,
  key: `UL-${id}`,
  title,
  status: 'IN_PROGRESS',
  priority: 'MEDIUM',
  stuck_days: null,
  ...over,
})

// `/me/work` `wip` (05.4-05): the env defaults, nobody over, the review queue below its limit.
const LIMITS = { person: 1, blocked_extra: 1, person_with_blocked: 2, review: 5 }
const wip = (
  me: Partial<{ count: number; limit: number; over: boolean }> = {},
  review: Partial<{ count: number; limit: number; full: boolean; over: boolean }> = {},
) => ({
  limits: LIMITS,
  me: { count: 1, limit: 1, over: false, ...me },
  review: { count: 2, limit: 5, full: false, over: false, ...review },
})

const myWork = (over: Record<string, unknown> = {}) => ({
  today: '2026-11-12',
  cycle: W46,
  this_week: [
    { status: 'IN_PROGRESS', tickets: [ticket(11, 'Login page', { stuck_days: 5 })] },
    { status: 'IN_REVIEW', tickets: [ticket(12, 'Search API', { status: 'IN_REVIEW' })] },
    { status: 'TODO', tickets: [ticket(13, 'Avatars', { status: 'TODO', priority: 'HIGH' })] },
    { status: 'DONE', tickets: [ticket(14, 'Deploy script', { status: 'DONE' })] },
  ],
  waiting_on_you: [],
  reviews: [],
  report: { status: 'not_started', cycle_key: '2026-W46', updated_at: null, submitted_at: null },
  cycle_progress: { ...W46, done: 12, total: 30 },
  wip: wip(),
  ...over,
})

const dashboard = { stats: {}, my_open_tickets: [], my_watched_updates: [] }

const workGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/me/work').length

type Handler = (path: string, method: string) => Response | undefined

let submitApplied = true
const fetchMock = vi.fn()
const requests: { method: string; path: string }[] = []

const serve = (handler: Handler = () => undefined) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method: req.method, path })
    const res = handler(path, req.method)
    if (res) return res
    if (path === '/me/work') return json(200, myWork())
    if (path === '/dashboard') return json(200, dashboard)
    // Your daily (05.4-12): not posted yet, due later today.
    if (path === '/daily/me') {
      return json(200, {
        day: '2026-11-09',
        tz: 'Europe/Moscow',
        due_at: '2999-11-09T10:00:00Z',
        revision: null,
        post: null,
      })
    }
    if (path === '/reports/9/submit') {
      return json(200, { applied: submitApplied, report: null, rendered_text: '', submission: null })
    }
    if (path === '/reports/9/regenerate') return json(200, {})
    if (path === '/reports/team/drafts') return json(200, { created: 1 })
    if (path === '/notifications/read') return new Response(null, { status: 204 })
    // Upcoming meetings (07-19): none coming, so the card is not rendered.
    if (path === '/meetings') return json(200, [])
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

// Stand-ins for the report editor, the team report and the bell drawer: the same mutations from
// their entity barrels, so the test proves the cache tags, not a component's own refetch.
const Elsewhere = () => {
  const [submit] = useSubmitReportMutation()
  const [regenerate] = useRegenerateReportMutation()
  const [createDrafts] = useCreateMissingDraftsMutation()
  const [markRead] = useMarkReadMutation()
  const body = { done: '', planned: '', problems: 'Нет', revision: 1 }
  return (
    <div>
      <button onClick={() => void submit({ reportId: 9, reportSubmitRequest: { ...body, confirm: true } })}>
        submit-applied
      </button>
      <button onClick={() => void submit({ reportId: 9, reportSubmitRequest: { ...body, confirm: false } })}>
        submit-preview
      </button>
      <button onClick={() => void regenerate({ reportId: 9, reportRegenerateRequest: { revision: 1 } })}>regenerate</button>
      <button onClick={() => void createDrafts({ createDraftsRequest: {} })}>create-drafts</button>
      <button onClick={() => void markRead([777])}>bell-mark-read</button>
    </div>
  )
}

const renderPage = (path = '/', userOver: Partial<User> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'me',
      name: 'Me',
      role: 'member',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
      github_login: null,
      ...userOver,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route
              path={RoutePaths.root}
              element={
                <>
                  <MyWorkPage />
                  <Elsewhere />
                </>
              }
            />
            {/* The same redirect AppRouter declares for the old Home. */}
            <Route path={RoutePaths.dashboard} element={<Navigate to={RoutePaths.root} replace />} />
            <Route path={RoutePaths.report} element={<div>My report page</div>} />
            <Route path={RoutePaths.cycles} element={<div>Cycles page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const card = (title: string) => {
  const head = screen.getByText(title, { selector: '.ant-card-head-title' })
  const el = head.closest('.ant-card')
  if (!el) throw new Error(`no card ${title}`)
  return el as HTMLElement
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  submitApplied = true
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('MyWorkPage', () => {
  it('titles the page My work with the cycle key and range, and New ticket is not primary', async () => {
    serve()
    renderPage()
    const heading = await screen.findByRole('heading', { name: 'My work' })
    await waitFor(() =>
      expect(within(heading.parentElement as HTMLElement).getByText('2026-W46 · Nov 9–13')).toBeInTheDocument(),
    )
    const newTicket = screen.getByRole('button', { name: /New ticket/ })
    expect(newTicket).not.toHaveClass('ant-btn-primary')
  })

  it('groups my tickets in the server order with word labels and no counts', async () => {
    serve()
    renderPage()
    await screen.findByText('Login page')
    const week = card('This week')
    const labels = Array.from(week.querySelectorAll('section')).map((s) => s.getAttribute('aria-label'))
    expect(labels).toEqual(['In progress', 'In review', 'To do', 'Done this week'])
    expect(within(week).queryByText('Blocked')).toBeNull()
    expect(within(week).queryByText(/\(\d+\)|^\d+$/)).toBeNull()
  })

  it('shows the key, an ellipsized title link with a title attribute and the priority tag', async () => {
    serve()
    renderPage()
    const link = await screen.findByRole('link', { name: 'Avatars' })
    expect(link).toHaveAttribute('href', '/tickets/UL-13')
    expect(link).toHaveAttribute('title', 'Avatars')
    expect(link).toHaveStyle({ whiteSpace: 'nowrap', textOverflow: 'ellipsis' })
    const row = link.parentElement as HTMLElement
    expect(within(row).getByText('UL-13')).toBeInTheDocument()
    expect(within(row).getByText('HIGH')).toBeInTheDocument()
  })

  it('flags a stuck ticket and nothing else', async () => {
    serve()
    renderPage()
    await screen.findByText('Login page')
    expect(screen.getByLabelText('No status change for 5 days')).toBeInTheDocument()
    expect(screen.getAllByText(/^Stuck ·/)).toHaveLength(1)
  })

  it('draws done rows in secondary text', async () => {
    serve()
    renderPage()
    const done = await screen.findByRole('link', { name: 'Deploy script' })
    const open = screen.getByRole('link', { name: 'Search API' })
    expect(done.style.color).not.toBe('')
    expect(open.style.color).toBe('')
  })

  it("shows the empty state with Open this week when nothing of mine is in the cycle", async () => {
    serve((p) => (p === '/me/work' ? json(200, myWork({ this_week: [] })) : undefined))
    renderPage()
    expect(await screen.findByText("Nothing of yours in this week's cycle")).toBeInTheDocument()
    expect(
      screen.getByText(/Take a ticket from Unassigned in this cycle, or move one of yours to IN_PROGRESS/),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Open this week' }))
    expect(await screen.findByText('Cycles page')).toBeInTheDocument()
  })

  it.each([
    ['not_started', null, null, "You haven't started your report for 2026-W46.", 'Start my report', true],
    [
      'draft',
      '2026-11-12T13:20:00Z',
      null,
      /^Your draft was last saved .+\. It isn't submitted yet\.$/,
      'Open my report',
      true,
    ],
    ['submitted', '2026-11-12T13:20:00Z', '2026-11-12T13:20:00Z', /^Submitted .+\.$/, 'View my report', false],
    [
      'edited_after_submit',
      '2026-11-13T09:00:00Z',
      '2026-11-12T13:20:00Z',
      /^Submitted .+, then edited\. Submit again so your lead sees the changes\.$/,
      'Open my report',
      false,
    ],
  ])('the report card for %s says one sentence and offers one button', async (status, updated, submitted, sentence, button, primary) => {
    serve((p) =>
      p === '/me/work'
        ? json(
            200,
            myWork({ report: { status, cycle_key: '2026-W46', updated_at: updated, submitted_at: submitted } }),
          )
        : undefined,
    )
    renderPage()
    const btn = await screen.findByRole('button', { name: button })
    const report = card('My report')
    expect(within(report).getByText(sentence)).toBeInTheDocument()
    expect(within(report).getAllByRole('button')).toHaveLength(1)
    if (primary) expect(btn).toHaveClass('ant-btn-primary')
    else expect(btn).not.toHaveClass('ant-btn-primary')
  })

  it('the report button opens /report', async () => {
    serve()
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Start my report' }))
    expect(await screen.findByText('My report page')).toBeInTheDocument()
  })

  it('never asks for the report itself on load, so opening My work creates no draft', async () => {
    serve()
    renderPage()
    await screen.findByRole('button', { name: 'Start my report' })
    expect(requests.some((r) => r.path.startsWith('/reports'))).toBe(false)
  })

  it('shows both error Alerts with their own reload buttons, and a reload asks again', async () => {
    serve((p) => (p === '/me/work' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load your work.")).toBeInTheDocument()
    expect(screen.getByText("Couldn't load your report status.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload report status' })).toBeInTheDocument()
    const before = requests.filter((r) => r.path === '/me/work').length
    serve()
    fireEvent.click(screen.getByRole('button', { name: 'Reload my work' }))
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    expect(requests.filter((r) => r.path === '/me/work').length).toBeGreaterThan(before)
  })

  it('reuses the cycle progress card and keeps Updates on tickets I watch, with no statistic tiles', async () => {
    serve()
    renderPage()
    await screen.findByText('12 of 30 tickets done')
    expect(card('Cycle progress')).toBeInTheDocument()
    expect(await screen.findByText('Updates on tickets I watch')).toBeInTheDocument()
    expect(document.querySelector('.ant-statistic')).toBeNull()
    expect(screen.queryByText('My backlog')).toBeNull()
  })

  it('puts My report first on narrow screens (DOM order)', async () => {
    serve()
    renderPage()
    await screen.findByText('Login page')
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map((el) => el.textContent)
    expect(titles.indexOf('My report')).toBeLessThan(titles.indexOf('This week'))
  })

  it('an old /dashboard link lands on My work', async () => {
    serve()
    renderPage('/dashboard')
    expect(await screen.findByRole('heading', { name: 'My work' })).toBeInTheDocument()
  })
  it('puts Waiting on you then Reviews requested between My report and Cycle progress, after This week on narrow screens', async () => {
    serve()
    renderPage()
    await screen.findByText('Login page')
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map((el) => el.textContent)
    expect(titles.slice(0, 6)).toEqual([
      'My report',
      'Your daily',
      'This week',
      'Waiting on you',
      'Reviews requested',
      'Cycle progress',
    ])
  })

  // 07-19 (D-17, U31, Interaction Contract 8): right after Your daily in both layouts.
  const upcoming = {
    call_url: null,
    doc_path: null,
    duration_min: 60,
    start: '2999-11-12T17:00:00Z',
    end: '2999-11-12T18:00:00Z',
    is_attendee: true,
    series_cancelled: false,
    kind: 'sync',
    meeting_id: 3,
    moved_from: null,
    my_rsvp: null,
    notes_path: null,
    occurrence_date: '2999-11-12',
    recurrence: 'once',
    rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 1 },
    start_local: '2999-11-12T20:00',
    status: 'scheduled',
    title: 'Weekly sync',
    tz: 'Europe/Moscow',
  }

  it('puts Upcoming meetings right after Your daily on narrow screens', async () => {
    serve((path) => (path === '/meetings' ? json(200, [upcoming]) : undefined))
    renderPage()
    await screen.findByText('Upcoming meetings')
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map((el) => el.textContent)
    expect(titles.slice(0, 3)).toEqual(['My report', 'Your daily', 'Upcoming meetings'])
  })

  it('puts Upcoming meetings right after Your daily in the right column from lg', async () => {
    const wide = vi.spyOn(window, 'matchMedia').mockImplementation(
      (media: string) =>
        ({
          matches: true,
          media,
          onchange: null,
          addListener: () => {},
          removeListener: () => {},
          addEventListener: () => {},
          removeEventListener: () => {},
          dispatchEvent: () => false,
        }) as MediaQueryList,
    )
    try {
      serve((path) => (path === '/meetings' ? json(200, [upcoming]) : undefined))
      renderPage()
      await screen.findByText('Upcoming meetings')
      const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map((el) => el.textContent)
      expect(titles.slice(0, 4)).toEqual(['This week', 'My report', 'Your daily', 'Upcoming meetings'])
    } finally {
      wide.mockRestore()
    }
  })

  it('a failed /meetings shows the card with its reload and leaves the rest of My work', async () => {
    serve((path) =>
      path === '/meetings' ? json(500, { detail: 'boom', code: 'internal_error' }) : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load your meetings.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload meetings' })).toBeInTheDocument()
    expect(await screen.findByText('Login page')).toBeInTheDocument()
  })

  it("shows Your daily right after My report, and a failed /daily/me leaves the rest of My work", async () => {
    serve((path) =>
      path === '/daily/me' ? json(500, { detail: 'boom', code: 'internal_error' }) : undefined,
    )
    renderPage()
    expect(await screen.findByText("Couldn't load your daily.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload your daily' })).toBeInTheDocument()
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map((el) => el.textContent)
    expect(titles.indexOf('Your daily')).toBe(titles.indexOf('My report') + 1)
  })

  it('lists my unread mentions and the reviews requested from me', async () => {
    serve((p) =>
      p === '/me/work'
        ? json(
            200,
            myWork({
              waiting_on_you: [
                {
                  notification_id: 501,
                  ticket_id: 42,
                  ticket_key: 'UL-42',
                  title: 'Fix the login page',
                  actor: { username: 'bob', name: 'Bob' },
                  excerpt: '@me please review',
                  day: '2026-11-12',
                  created_at: '2026-11-12T10:00:00Z',
                },
              ],
              reviews: [
                {
                  repo: 'ulbi-project-group-12/project-tracker',
                  repo_name: 'project-tracker',
                  number: 7,
                  title: 'A pull request',
                  url: 'https://github.com/ulbi-project-group-12/project-tracker/pull/7',
                  state: 'open',
                  review_state: 'review_required',
                  ci_state: 'none',
                  head_ref: 'feat/UL-42-login',
                  ticket_keys: ['UL-42'],
                  author: { login: 'bob-dev', name: 'Bob', user_id: 4 },
                  waiting_days: null,
                  requested_on: '2026-11-12',
                  updated_at: '2026-11-12T10:00:00Z',
                },
              ],
            }),
          )
        : undefined,
    )
    renderPage()
    expect(await screen.findByText('Bob mentioned you · today')).toBeInTheDocument()
    const reviews = card('Reviews requested')
    expect(within(reviews).getByRole('link', { name: 'A pull request' })).toBeInTheDocument()
    expect(within(reviews).getByText('requested today')).toBeInTheDocument()
  })

  it('explains an empty Reviews requested by the missing GitHub handle', async () => {
    serve()
    renderPage()
    await screen.findByText('Login page')
    expect(
      within(card('Reviews requested')).getByText(
        'Review requests show up here once your lead adds your GitHub handle.',
      ),
    ).toBeInTheDocument()
  })

  it('says no reviews are requested when my GitHub handle is set', async () => {
    serve()
    renderPage('/', { github_login: 'me-dev' })
    await screen.findByText('Login page')
    expect(within(card('Reviews requested')).getByText('No reviews requested from you.')).toBeInTheDocument()
  })

  it('drops Reviews requested like Waiting on you when /me/work fails', async () => {
    serve((p) => (p === '/me/work' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load your work.")).toBeInTheDocument()
    expect(screen.queryByText('Reviews requested')).not.toBeInTheDocument()
    expect(screen.queryByText('Waiting on you')).not.toBeInTheDocument()
  })

  it('a mark-read on My work drops the row after the refetch', async () => {
    let read = false
    const row = {
      notification_id: 501,
      ticket_id: 42,
      ticket_key: 'UL-42',
      title: 'Fix the login page',
      actor: { username: 'bob', name: 'Bob' },
      excerpt: 'hi',
      day: '2026-11-12',
      created_at: '2026-11-12T10:00:00Z',
    }
    serve((p, m) => {
      if (p === '/notifications/read' && m === 'POST') {
        read = true
        return new Response(null, { status: 204 })
      }
      if (p === '/me/work') return json(200, myWork({ waiting_on_you: read ? [] : [row] }))
      return undefined
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    expect(await screen.findByText('Nothing is waiting on you.')).toBeInTheDocument()
  })

  it.each(['submit-applied', 'regenerate', 'create-drafts', 'bell-mark-read'])(
    'asks for /me/work again after %s',
    async (action) => {
      serve()
      renderPage()
      await screen.findByText('Login page')
      const before = workGets()
      fireEvent.click(screen.getByRole('button', { name: action }))
      await waitFor(() => expect(workGets()).toBeGreaterThan(before))
    },
  )

  it('does not refetch My work after a submit preview', async () => {
    submitApplied = false
    serve()
    renderPage()
    await screen.findByText('Login page')
    const before = workGets()
    fireEvent.click(screen.getByRole('button', { name: 'submit-preview' }))
    await waitFor(() => expect(requests.some((r) => r.path === '/reports/9/submit')).toBe(true))
    await new Promise((r) => setTimeout(r, 50))
    expect(workGets()).toBe(before)
  })
})

// UI2-WR-01: My work stays fresh without polling (Interaction Contract 4).
describe('MyWorkPage: refetch on focus', () => {
  it('refetches /me/work when the window regains focus', async () => {
    serve()
    const store = renderPage()
    await waitFor(() => expect(workGets()).toBe(1))
    store.dispatch(rtkApi.internalActions.onFocus())
    await waitFor(() => expect(workGets()).toBe(2))
  })
})

describe('MyWorkPage: WIP banners (D-07, UI-SPEC §9, U8, U9)', () => {
  const serveWip = (w: ReturnType<typeof wip>) =>
    serve((path) => (path === '/me/work' ? json(200, myWork({ wip: w })) : undefined))

  it('says the review queue is full right under the title, with a link to the queue', async () => {
    serveWip(wip({}, { count: 5, full: true }))
    renderPage()
    const banner = await screen.findByText('Review queue is full (5/5). Review first.')
    const alert = banner.closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-warning')
    expect(within(alert).getByRole('link', { name: 'Open review queue' })).toHaveAttribute(
      'href',
      '/active?status=IN_REVIEW',
    )
    // Right under the title row: the alert follows the row that holds the heading.
    const titleRow = screen.getByRole('heading', { name: 'My work' }).closest('.ant-flex')
      ?.parentElement as HTMLElement
    expect(titleRow.nextElementSibling).toBe(alert)
  })

  it('shows no banner while the review queue is below its limit', async () => {
    serveWip(wip())
    renderPage()
    await screen.findByText('Login page')
    expect(screen.queryByText(/Review queue/)).not.toBeInTheDocument()
  })
})

describe('MyWorkPage: own over-limit banner (D-07, UI-SPEC §9)', () => {
  const serveWip = (w: ReturnType<typeof wip>) =>
    serve((path) => (path === '/me/work' ? json(200, myWork({ wip: w })) : undefined))
  const OWN = 'You have 2 tickets in progress (limit 1). Finish one before taking another.'

  it('tells me I am over my own limit, with no action, when the queue is fine', async () => {
    serveWip(wip({ count: 2, limit: 1, over: true }))
    renderPage()
    const banner = await screen.findByText(OWN)
    const alert = banner.closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-warning')
    expect(within(alert).queryByRole('link')).not.toBeInTheDocument()
    expect(within(alert).queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByText(/Review queue/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('puts the review banner first, then my own banner', async () => {
    serveWip(wip({ count: 3, limit: 2, over: true }, { count: 6, full: true, over: true }))
    renderPage()
    const own = await screen.findByText(
      'You have 3 tickets in progress (limit 2). Finish one before taking another.',
    )
    const review = screen.getByText('Review queue is over its limit (6/5). Review first.')
    expect(review.compareDocumentPosition(own) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // Both sit above This week.
    const week = card('This week')
    expect(own.compareDocumentPosition(week) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('says "1 ticket" in the singular', async () => {
    serveWip(wip({ count: 1, limit: 0, over: true }))
    renderPage()
    expect(
      await screen.findByText(
        'You have 1 ticket in progress (limit 0). Finish one before taking another.',
      ),
    ).toBeInTheDocument()
  })

  it('shows no banner when nobody is over and the queue is fine', async () => {
    serveWip(wip())
    renderPage()
    await screen.findByText('Login page')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.queryByText(/Finish one before taking another/)).not.toBeInTheDocument()
  })

  it('keeps New ticket enabled while I am over (soft, D-07)', async () => {
    serveWip(wip({ count: 2, limit: 1, over: true }, { count: 6, full: true, over: true }))
    renderPage()
    await screen.findByText(OWN)
    expect(screen.getByRole('button', { name: /New ticket/ })).toBeEnabled()
  })
})
