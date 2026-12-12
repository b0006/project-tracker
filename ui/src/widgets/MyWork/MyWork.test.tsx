import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MINUTE_MS, type DailyPost, type MyDailyResponse } from '@/entities/Daily'
import type { TeamPr } from '@/entities/GitHub'
import type { MeetingOccurrence } from '@/entities/Meeting'
import type { MentionRow, TeamTicket } from '@/entities/Team'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import {
  MyCycleTicketsPanel,
  ReviewsRequestedPanel,
  UpcomingMeetingsCard,
  YourDailyCard,
} from './index'
import { WaitingOnYouPanel } from './WaitingOnYouPanel'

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

// AntD's ellipsis measures text; jsdom has no ResizeObserver.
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

const mention = (id: number, over: Partial<MentionRow> = {}): MentionRow => ({
  notification_id: 100 + id,
  ticket_id: 40 + id,
  ticket_key: `UL-${40 + id}`,
  title: `Ticket ${40 + id}`,
  actor: { username: 'bob', name: 'Bob' },
  excerpt: `@me can you look at ${40 + id}?`,
  day: '2026-11-12',
  created_at: '2026-11-12T10:00:00Z',
  ...over,
})

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

const serve = () => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    requests.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    if (path === '/notifications/read') return new Response(null, { status: 204 })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const reads = () => requests.filter((r) => r.method === 'POST' && r.path === '/notifications/read')

const renderPanel = (items: MentionRow[] | undefined, today = '2026-11-12') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/']}>
        <App>
          <Routes>
            <Route path="/" element={<WaitingOnYouPanel items={items} today={today} />} />
            <Route path="/tickets/:ref" element={<div>Ticket page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  serve()
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('WaitingOnYouPanel', () => {
  it('lists one row per unread mention in the server order', () => {
    renderPanel([mention(2), mention(1, { day: '2026-11-11' })])
    const links = screen.getAllByRole('link').map((a) => a.textContent)
    expect(links).toEqual(['Ticket 42', 'Ticket 41'])
  })

  it('shows key, title link, who mentioned me and when, and the excerpt', () => {
    renderPanel([mention(2), mention(1, { day: '2026-11-11', actor: { username: 'ann', name: 'Ann' } })])
    const link = screen.getByRole('link', { name: 'Ticket 42' })
    expect(link).toHaveAttribute('href', '/tickets/UL-42')
    expect(link).toHaveAttribute('title', 'Ticket 42')
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(screen.getByText('Bob mentioned you · today')).toBeInTheDocument()
    expect(screen.getByText('Ann mentioned you · yesterday')).toBeInTheDocument()
    expect(screen.getByText('@me can you look at 42?')).toBeInTheDocument()
  })

  it('names the ticket on the mark-read button', () => {
    renderPanel([mention(2)])
    expect(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })).toBeInTheDocument()
  })

  it('marks the mention read once, with its notification id, and shows no toast', async () => {
    renderPanel([mention(2)])
    const btn = screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })
    fireEvent.click(btn)
    fireEvent.click(btn)
    await waitFor(() => expect(reads()).toHaveLength(1))
    expect(reads()[0].body).toEqual({ ids: [102] })
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  // UI2-WR-02: the row stays until the /me/work refetch removes it; the guard must hold until then.
  it('sends no second mark-read after the first one succeeds and the row is still shown', async () => {
    renderPanel([mention(2)])
    const btn = screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })
    fireEvent.click(btn)
    await waitFor(() => expect(reads()).toHaveLength(1))
    await new Promise((r) => setTimeout(r, 20))
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    await new Promise((r) => setTimeout(r, 20))
    expect(reads()).toHaveLength(1)
  })

  it('lets me retry after a failed mark-read and says it failed', async () => {
    fetchMock.mockImplementationOnce(async (input: unknown) => {
      const req = input as Request
      requests.push({ method: req.method, path: new URL(req.url).pathname.replace(/^\/api\/v1/, ''), body: null })
      return json(500, { detail: 'boom' })
    })
    renderPanel([mention(2)])
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    expect(await screen.findByText("Couldn't mark it as read. Try again.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    await waitFor(() => expect(reads()).toHaveLength(2))
  })

  it('marks the mention read when I open the ticket from it', async () => {
    renderPanel([mention(2)])
    fireEvent.click(screen.getByRole('link', { name: 'Ticket 42' }))
    expect(await screen.findByText('Ticket page')).toBeInTheDocument()
    await waitFor(() => expect(reads()).toHaveLength(1))
    expect(reads()[0].body).toEqual({ ids: [102] })
  })

  it('says nothing is waiting when the list is empty', () => {
    renderPanel([])
    expect(screen.getByText('Nothing is waiting on you.')).toBeInTheDocument()
  })

  it('shows a skeleton while loading', () => {
    renderPanel(undefined)
    expect(screen.getByText('Waiting on you')).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeNull()
  })

  it('falls back to the username, then to someone, for the actor', () => {
    renderPanel([
      mention(2, { actor: { username: 'bob', name: '' } }),
      mention(1, { actor: null }),
    ])
    expect(screen.getByText('bob mentioned you · today')).toBeInTheDocument()
    expect(screen.getByText('Someone mentioned you · today')).toBeInTheDocument()
  })

  it('renders an HTML excerpt as literal text, never as markup (backstop)', () => {
    renderPanel([mention(2, { excerpt: '<img src=x onerror=alert(1)>' })])
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('keeps titles and excerpts to one line', () => {
    renderPanel([mention(2, { excerpt: 'x'.repeat(400) })])
    const row = screen.getByRole('link', { name: 'Ticket 42' }).closest('[data-mention-row]') as HTMLElement
    expect(row).not.toBeNull()
    expect(screen.getByRole('link', { name: 'Ticket 42' })).toHaveStyle({ whiteSpace: 'nowrap' })
    expect(within(row).getByText('x'.repeat(400))).toHaveClass('ant-typography-ellipsis')
  })
})

const reviewPr = (number: number, title: string, over: Partial<TeamPr> = {}): TeamPr => ({
  repo: 'ulbi-project-group-12/project-tracker',
  repo_name: 'project-tracker',
  number,
  title,
  url: `https://github.com/ulbi-project-group-12/project-tracker/pull/${number}`,
  state: 'open',
  review_state: 'review_required',
  ci_state: 'none',
  head_ref: `feat/UL-${number}-x`,
  ticket_keys: [`UL-${number}`],
  author: { login: 'bob-dev', name: 'Bob', user_id: 4 },
  waiting_days: null,
  requested_on: '2026-11-12',
  updated_at: '2026-11-12T10:00:00Z',
  ...over,
})

const renderReviews = (props: Parameters<typeof ReviewsRequestedPanel>[0]) =>
  render(
    <MemoryRouter>
      <ReviewsRequestedPanel {...props} />
    </MemoryRouter>,
  )

describe('ReviewsRequestedPanel (D-26, U13)', () => {
  it('lists the reviews asked of me in server order with key, author and the requested day', () => {
    renderReviews({
      items: [
        reviewPr(42, 'Login page', { requested_on: '2026-11-12' }),
        reviewPr(43, 'Search API', { requested_on: '2026-11-11', author: { login: 'zed', name: null, user_id: null } }),
      ],
      hasHandle: true,
      today: '2026-11-12',
    })
    expect(screen.getByText('Reviews requested')).toBeInTheDocument()
    const titles = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('target') === '_blank')
      .map((a) => a.textContent)
    expect(titles).toEqual(['Login page', 'Search API'])
    expect(screen.getByText('requested today')).toBeInTheDocument()
    expect(screen.getByText('requested yesterday')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'UL-42' })).toHaveAttribute('href', '/tickets/UL-42')
    expect(screen.getByText('project-tracker#43')).toBeInTheDocument()
    expect(screen.getByText('Bob')).toBeInTheDocument()
    expect(screen.getByText('@zed')).toBeInTheDocument()
  })

  it('says no reviews are requested when my handle is set', () => {
    renderReviews({ items: [], hasHandle: true, today: '2026-11-12' })
    expect(screen.getByText('No reviews requested from you.')).toBeInTheDocument()
  })

  it('explains the empty list when my GitHub handle is not set', () => {
    renderReviews({ items: [], hasHandle: false, today: '2026-11-12' })
    expect(
      screen.getByText('Review requests show up here once your lead adds your GitHub handle.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('No reviews requested from you.')).not.toBeInTheDocument()
  })

  it('shows a skeleton while loading', () => {
    renderReviews({ items: undefined, hasHandle: true })
    expect(screen.getByText('Reviews requested')).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeNull()
  })

  it('renders a markup title as literal text and never shows a count', () => {
    renderReviews({
      items: [reviewPr(44, '<img src=x onerror=alert(1)>'), reviewPr(45, 'Second')],
      hasHandle: true,
      today: '2026-11-12',
    })
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    const head = screen.getByText('Reviews requested', { selector: '.ant-card-head-title' })
    expect(head.closest('.ant-card-head')?.textContent).toBe('Reviews requested')
  })
})

// --- Your daily (05.4-12, D-13, U27, U28) ------------------------------------------------------

const dailyPost = (over: Partial<DailyPost> = {}): DailyPost => ({
  id: 7,
  user: { id: 4, username: 'max', name: 'Max', avatar_color: null },
  day: '2026-11-09',
  progress: 'Сделал UL-41, жду ревью PR #23',
  blocker: 'Жду доступ к стенду',
  help: '',
  revision: 2,
  posted_at: '2026-11-09T07:42:00Z',
  updated_at: '2026-11-09T07:42:00Z',
  on_time: true,
  tickets: [{ id: 41, key: 'UL-41', title: 'Login', status: 'in_review', section: 'S' }],
  ...over,
})

// Monday 2026-11-09; the due time is 13:00 Moscow (10:00Z) unless a test moves it.
const myDaily = (over: Partial<MyDailyResponse> = {}): MyDailyResponse => ({
  day: '2026-11-09',
  tz: 'Europe/Moscow',
  due_at: '2999-11-09T10:00:00Z',
  revision: null,
  post: null,
  ...over,
})

type DailyAnswer = { status: number; body: unknown }

/** `GET /daily/me` answers each item of `answers` in turn (the last one repeats). */
const renderDailyCard = (answers: DailyAnswer[] | MyDailyResponse | null) => {
  const queue =
    answers === null ? null : Array.isArray(answers) ? [...answers] : [{ status: 200, body: answers }]
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push({ method: req.method, path, body: null })
    if (path === '/daily/me') {
      if (!queue) return new Promise<Response>(() => {})
      const next = queue.length > 1 ? queue.shift()! : queue[0]
      return json(next.status, next.body)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/']}>
        <App>
          <Routes>
            <Route path="/" element={<YourDailyCard />} />
            <Route path="/daily" element={<div>Daily page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('YourDailyCard (D-13, U27, U28)', () => {
  it("not posted before the due time: the sentence and a default Post today's daily button to /daily", async () => {
    renderDailyCard(myDaily({ due_at: '2999-11-09T10:00:00Z' }))
    expect(screen.getByText('Your daily')).toBeInTheDocument()
    expect(await screen.findByText(/You haven't posted today's daily\./)).toBeInTheDocument()
    const due = screen.getByText(/^Due \d\d:\d\d\.$/)
    expect(due).not.toHaveClass('ant-typography-warning')
    const button = screen.getByRole('button', { name: "Post today's daily" })
    expect(button).not.toHaveClass('ant-btn-primary')
    fireEvent.click(button)
    expect(await screen.findByText('Daily page')).toBeInTheDocument()
  })

  it('names the due time in team time', async () => {
    renderDailyCard(myDaily({ due_at: '2999-11-11T10:00:00Z', day: '2026-11-11' }))
    expect(await screen.findByText('Due 13:00.')).toBeInTheDocument()
  })

  it('says Not posted yet · due 13:00 in warning text after the due time on a weekday', async () => {
    renderDailyCard(myDaily({ day: '2026-11-09', due_at: '2026-11-09T10:00:00Z' }))
    expect(await screen.findByText('Not posted yet · due 13:00')).toHaveClass(
      'ant-typography-warning',
    )
    expect(screen.getByText(/You haven't posted today's daily\./)).toBeInTheDocument()
    expect(screen.queryByText('Due 13:00.')).not.toBeInTheDocument()
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('turns the due line on its own clock at the due time, with no refetch', async () => {
    // Only Date is faked; the card's one-minute interval is caught so the test steps it.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-11T09:59:30Z'))
    let tick: (() => void) | undefined
    const real = globalThis.setInterval
    const spy = vi.spyOn(globalThis, 'setInterval').mockImplementation(((
      fn: () => void,
      ms?: number,
      ...rest: unknown[]
    ) => {
      if (ms !== MINUTE_MS) return real(fn, ms, ...rest)
      tick = fn
      return 0
    }) as unknown as typeof setInterval)
    try {
      renderDailyCard(myDaily({ day: '2026-11-11', due_at: '2026-11-11T10:00:00Z' }))
      expect(await screen.findByText('Due 13:00.')).toBeInTheDocument()
      const before = requests.filter((r) => r.path === '/daily/me').length
      vi.setSystemTime(new Date('2026-11-11T10:00:30Z'))
      act(() => {
        tick?.()
      })
      expect(await screen.findByText('Not posted yet · due 13:00')).toHaveClass(
        'ant-typography-warning',
      )
      expect(requests.filter((r) => r.path === '/daily/me')).toHaveLength(before)
    } finally {
      spy.mockRestore()
      vi.useRealTimers()
    }
  })

  it('keeps Not posted yet · due 13:00 secondary at the weekend, even past the due time', async () => {
    renderDailyCard(myDaily({ day: '2026-11-08', due_at: '2026-11-08T10:00:00Z' }))
    const line = await screen.findByText('Not posted yet · due 13:00')
    expect(line).toHaveClass('ant-typography-secondary')
    expect(line).not.toHaveClass('ant-typography-warning')
  })

  it('posted: Posted 10:42 with the check icon, the sections and Edit on the Daily page', async () => {
    renderDailyCard(myDaily({ post: dailyPost(), revision: 2 }))
    expect(await screen.findByText('Posted 10:42')).toBeInTheDocument()
    expect(document.querySelector('.anticon-check-circle')).not.toBeNull()
    expect(screen.getByText('Progress')).toBeInTheDocument()
    expect(screen.getByText('Blocker')).toBeInTheDocument()
    expect(screen.queryByText('Help')).not.toBeInTheDocument()
    expect(screen.getByText('Жду доступ к стенду')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'UL-41' })).toHaveAttribute('href', '/tickets/UL-41')
    expect(screen.getByRole('link', { name: 'Edit on the Daily page' })).toHaveAttribute(
      'href',
      '/daily',
    )
    expect(screen.queryByRole('button', { name: "Post today's daily" })).not.toBeInTheDocument()
    expect(screen.queryAllByRole('textbox')).toHaveLength(0)
  })

  it('renders untrusted markup in your daily as text', async () => {
    renderDailyCard(myDaily({ post: dailyPost({ progress: '<img src=x onerror=alert(1)>' }) }))
    expect(await screen.findByText('Posted 10:42')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('shows a 2-row skeleton while /daily/me loads', () => {
    renderDailyCard(null)
    expect(screen.getByText('Your daily')).toBeInTheDocument()
    const skeleton = document.querySelector('.ant-skeleton')
    expect(skeleton).not.toBeNull()
    expect(skeleton!.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(2)
  })

  it("says Couldn't load your daily. and Reload your daily loads it", async () => {
    renderDailyCard([
      { status: 500, body: { detail: 'boom', code: 'internal_error' } },
      { status: 200, body: myDaily() },
    ])
    expect(await screen.findByText("Couldn't load your daily.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload your daily' }))
    expect(await screen.findByText(/You haven't posted today's daily\./)).toBeInTheDocument()
  })
})

const myTicket = (id: number, title: string, over: Partial<TeamTicket> = {}): TeamTicket => ({
  id,
  key: `UL-${id}`,
  title,
  status: 'IN_PROGRESS',
  priority: 'MEDIUM',
  stuck_days: null,
  ...over,
})

describe('MyCycleTicketsPanel stuck reasons (D-14, U30)', () => {
  const rowOf = (title: string) =>
    screen.getByRole('link', { name: title }).parentElement as HTMLElement

  it('tags each row by its reasons, with today / yesterday from the server day', () => {
    render(
      <MemoryRouter>
        <MyCycleTicketsPanel
          today="2026-11-12"
          groups={[
            {
              status: 'IN_PROGRESS',
              tickets: [
                myTicket(1, 'Aged only', { stuck_days: 4, reasons: ['age'] }),
                myTicket(2, 'Blocker only', {
                  stuck_days: null,
                  reasons: ['daily_blocker'],
                  daily_blocker: { user_id: 5, user_name: 'Olya', day: '2026-11-11' },
                }),
                myTicket(3, 'Both', {
                  stuck_days: 5,
                  reasons: ['age', 'daily_blocker'],
                  daily_blocker: { user_id: 6, user_name: 'Ann', day: '2026-11-12' },
                }),
                myTicket(4, 'Old server', { stuck_days: 3 }),
              ],
            },
          ]}
        />
      </MemoryRouter>,
    )
    expect(within(rowOf('Aged only')).getByText('Stuck · 4 days')).toBeInTheDocument()
    expect(within(rowOf('Aged only')).queryByText('Daily blocker')).not.toBeInTheDocument()

    const blocker = rowOf('Blocker only')
    expect(
      within(blocker).getByRole('img', { name: "Named as a blocker in Olya's daily yesterday" }),
    ).toHaveTextContent('Daily blocker')
    expect(within(blocker).queryByText(/Stuck ·/)).not.toBeInTheDocument()

    const both = rowOf('Both')
    expect(within(both).getByText('Stuck · 5 days')).toBeInTheDocument()
    expect(
      within(both).getByRole('img', { name: "Named as a blocker in Ann's daily today" }),
    ).toBeInTheDocument()

    expect(within(rowOf('Old server')).getByText('Stuck · 3 days')).toBeInTheDocument()
  })
})

// --- Upcoming meetings (07-19, D-17, U31, U32) ---------------------------------------------------

const occurrence = (over: Partial<MeetingOccurrence> = {}): MeetingOccurrence => ({
  call_url: 'https://meet.example.com/sync',
  doc_path: null,
  duration_min: 60,
  start: '2026-11-12T17:00:00Z',
  end: '2026-11-12T18:00:00Z',
  is_attendee: true,
  series_cancelled: false,
  kind: 'sync',
  meeting_id: 3,
  moved_from: null,
  my_rsvp: null,
  notes_path: null,
  occurrence_date: '2026-11-12',
  recurrence: 'weekly',
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 1 },
  start_local: '2026-11-12T20:00',
  status: 'scheduled',
  title: 'Weekly sync',
  tz: 'Europe/Moscow',
  ...over,
})

const viewer = (timezone: string) =>
  ({
    id: 4,
    username: 'max',
    name: 'Max',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone,
  }) as User

const Where = () => {
  const { pathname, search } = useLocation()
  return <div data-testid="where">{pathname + search}</div>
}

type MeetingsAnswer = { status: number; body: unknown }

/** `GET /meetings` answers each item of `answers` in turn (the last one repeats); null = pending. */
const renderUpcoming = (answers: MeetingsAnswer[] | MeetingOccurrence[] | null, zone = 'Asia/Vladivostok') => {
  const queue =
    answers === null
      ? null
      : answers.length > 0 && 'status' in answers[0] && 'body' in answers[0]
        ? [...(answers as MeetingsAnswer[])]
        : [{ status: 200, body: answers }]
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method: req.method, path: path + url.search, body: null })
    if (path === '/meetings') {
      if (!queue) return new Promise<Response>(() => {})
      const next = queue.length > 1 ? queue.shift()! : queue[0]
      return json(next.status, next.body)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(viewer(zone)))
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/']}>
        <App>
          <Routes>
            <Route path="/" element={<UpcomingMeetingsCard />} />
            <Route path="/meetings" element={<div>Meetings page</div>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const timeLines = () =>
  Array.from(document.querySelectorAll('[data-time-line]')).map((el) => el.textContent)

describe('UpcomingMeetingsCard (D-17, U31, U32)', () => {
  beforeEach(() => {
    // Only Date is faked: Thu 2026-11-12 18:00 in Vladivostok (08:00Z).
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-12T08:00:00Z'))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('tracer: two meetings in 7 days are two rows in my own time, relative, with the organizer hint', async () => {
    renderUpcoming([
      // 20:00 in Vladivostok, organized there: no hint.
      occurrence({
        meeting_id: 5,
        title: 'Design review',
        start: '2026-11-12T10:00:00Z',
        end: '2026-11-12T11:00:00Z',
        tz: 'Asia/Vladivostok',
        start_local: '2026-11-12T20:00',
      }),
      // 20:00 Moscow is 03:00 on Friday in Vladivostok.
      occurrence(),
    ])
    expect(await screen.findByText('Upcoming meetings')).toBeInTheDocument()
    expect(timeLines()).toEqual(['Today 20:00', 'Tomorrow 03:00 (your time) · Thu 20:00 MSK'])
    expect(screen.getByRole('link', { name: 'Design review' })).toHaveAttribute(
      'href',
      '/meetings?occ=5%3A2026-11-12',
    )
    expect(screen.getByRole('link', { name: 'All meetings' })).toHaveAttribute('href', '/meetings')
    // Join and the answer control on line 3 of each row.
    expect(screen.getAllByRole('link', { name: /^Join/ })).toHaveLength(2)
    expect(screen.getAllByRole('radiogroup')).toHaveLength(2)
    // The range is now → now + 7 days, as UTC instants.
    const get = requests.find((r) => r.path.startsWith('/meetings?'))!
    const params = new URLSearchParams(get.path.split('?')[1])
    expect(params.get('from')).toBe('2026-11-12T08:00:00Z')
    expect(params.get('to')).toBe('2026-11-19T08:00:00Z')
  })

  it('shows at most 3, drops skipped, cancelled and ended ones, and tags the one on now', async () => {
    renderUpcoming([
      occurrence({ meeting_id: 1, title: 'Ended', start: '2026-11-12T06:00:00Z', end: '2026-11-12T07:00:00Z' }),
      occurrence({ meeting_id: 2, title: 'On now', start: '2026-11-12T07:30:00Z', end: '2026-11-12T08:30:00Z' }),
      occurrence({ meeting_id: 3, title: 'Skipped one', status: 'skipped' }),
      occurrence({ meeting_id: 4, title: 'Cancelled one', status: 'cancelled' }),
      occurrence({ meeting_id: 6, title: 'Moved one', status: 'moved', start: '2026-11-13T17:00:00Z', end: '2026-11-13T18:00:00Z', occurrence_date: '2026-11-13' }),
      occurrence({ meeting_id: 7, title: 'Second', start: '2026-11-14T17:00:00Z', end: '2026-11-14T18:00:00Z', occurrence_date: '2026-11-14' }),
      occurrence({ meeting_id: 8, title: 'Fourth', start: '2026-11-15T17:00:00Z', end: '2026-11-15T18:00:00Z', occurrence_date: '2026-11-15' }),
    ])
    expect(await screen.findByRole('link', { name: 'On now' })).toBeInTheDocument()
    const titles = Array.from(document.querySelectorAll('[data-upcoming-row] a[href^="/meetings?occ"]')).map(
      (a) => a.textContent,
    )
    expect(titles).toEqual(['On now', 'Moved one', 'Second'])
    expect(screen.getByText('Now')).toHaveClass('ant-tag-success')
    expect(screen.getAllByText('Now')).toHaveLength(1)
    expect(screen.getByRole('link', { name: 'Join now' })).toBeInTheDocument()
  })

  it('renders no card when nothing is coming in the next 7 days', async () => {
    renderUpcoming([])
    await waitFor(() => expect(requests.some((r) => r.path.startsWith('/meetings'))).toBe(true))
    await act(async () => {})
    expect(screen.queryByText('Upcoming meetings')).not.toBeInTheDocument()
    expect(document.querySelector('.ant-card')).toBeNull()
  })

  it('renders no card (no skeleton) while the meetings load', () => {
    renderUpcoming(null)
    expect(screen.queryByText('Upcoming meetings')).not.toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).toBeNull()
  })

  it("says Couldn't load your meetings. and Reload meetings loads them", async () => {
    renderUpcoming([
      { status: 500, body: { detail: 'boom', code: 'internal_error' } },
      { status: 200, body: [occurrence()] },
    ])
    expect(await screen.findByText("Couldn't load your meetings.")).toBeInTheDocument()
    expect(screen.getByText('Upcoming meetings')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload meetings' }))
    expect(await screen.findByRole('link', { name: 'Weekly sync' })).toBeInTheDocument()
  })

  it('a click on the title pushes the occ link of the Drawer', async () => {
    renderUpcoming([occurrence()])
    fireEvent.click(await screen.findByRole('link', { name: 'Weekly sync' }))
    expect(await screen.findByText('Meetings page')).toBeInTheDocument()
    expect(screen.getByTestId('where')).toHaveTextContent('/meetings?occ=3%3A2026-11-12')
  })

  it('renders a markup title as text and lets a long one wrap anywhere', async () => {
    const long = 'x'.repeat(120)
    renderUpcoming([
      occurrence({ title: '<img src=x onerror=alert(1)>' }),
      occurrence({ meeting_id: 9, title: long, start: '2026-11-13T17:00:00Z', end: '2026-11-13T18:00:00Z', occurrence_date: '2026-11-13' }),
    ])
    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByRole('link', { name: long })).toHaveStyle({ overflowWrap: 'anywhere' })
  })
})
