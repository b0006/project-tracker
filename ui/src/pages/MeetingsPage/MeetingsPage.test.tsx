import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useNavigationType } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeetingOccurrence } from '@/entities/Meeting'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { MeetingsPage } from './MeetingsPage'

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

// Every case passes explicit zones (`me.timezone`, `tz`) and a frozen clock; nothing reads the
// host zone (Pitfall 10). The browser zone is mocked where the page compares it.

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

const member = (timezone: string, over: Partial<User> = {}): User =>
  ({
    id: 4,
    username: 'max',
    name: 'Max',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone,
    timezone_is_default: false,
    ...over,
  }) as User

const occurrence = (over: Partial<MeetingOccurrence> = {}): MeetingOccurrence => ({
  meeting_id: 3,
  occurrence_date: '2026-11-12',
  start: '2026-11-12T17:00:00Z',
  end: '2026-11-12T18:00:00Z',
  start_local: '2026-11-12T20:00',
  tz: 'Europe/Moscow',
  title: 'Weekly sync',
  kind: 'sync',
  recurrence: 'weekly',
  duration_min: 60,
  call_url: 'https://meet.example.com/sync',
  status: 'scheduled',
  moved_from: null,
  my_rsvp: null,
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 0 },
  notes_path: null,
  doc_path: null,
  is_attendee: true,
  series_cancelled: false,
  ...over,
})

const fetchMock = vi.fn()
const requests: { path: string; params: URLSearchParams }[] = []
const listRequests = () => requests.filter((r) => r.path === '/meetings')
const occurrenceRequests = () => requests.filter((r) => r.path.includes('/occurrences/'))
// The answer to `GET /meetings/{id}/occurrences/{date}` (07-17's Drawer); null falls to the 404.
let occurrenceAnswer: (path: string) => unknown = () => null
// The answer to any write (07-18's form and Manage actions); null falls to the 404.
let writeAnswer: (method: string, path: string, body: unknown) => Response | null = () => null
const writes: { method: string; path: string; body: unknown }[] = []
// AntD's CSS motion never ends in jsdom, so a closing Drawer never reaches `afterOpenChange`.
// The focus-return tests turn motion off, so a close completes as it does in a browser.
let motion = true

beforeEach(() => {
  motion = true
  fetchMock.mockReset()
  requests.length = 0
  occurrenceAnswer = () => null
  writeAnswer = () => null
  writes.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  clearAccessToken()
})

const LocationProbe = () => {
  const location = useLocation()
  const type = useNavigationType()
  const state = location.state as { fromList?: boolean } | null
  return (
    <output data-testid="location">{`${type} ${location.search}${state?.fromList ? ' fromList' : ''}`}</output>
  )
}
const location = () => screen.getByTestId('location').textContent

type ListAnswer =
  | MeetingOccurrence[]
  | ((params: URLSearchParams) => Response | MeetingOccurrence[] | Promise<Response>)

const realResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
const mockBrowserZone = (timeZone: string) =>
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
    this: Intl.DateTimeFormat,
  ) {
    return { ...realResolvedOptions.call(this), timeZone }
  })

// `GET /meetings` answers `list` (an array, or a function of the query that may return a Response
// or a promise). The browser zone is the profile zone unless `browser` says otherwise.
const renderPage = (
  user: User,
  list: ListAnswer = [],
  entry = '/meetings',
  browser: string = user.timezone,
) => {
  mockBrowserZone(browser)
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ path, params: url.searchParams })
    if (path === '/meetings' && req.method === 'GET') {
      const answer = await (typeof list === 'function' ? list(url.searchParams) : list)
      return answer instanceof Response ? answer : json(200, answer)
    }
    if (req.method !== 'GET') {
      const text = await req.clone().text()
      const body: unknown = text ? JSON.parse(text) : null
      writes.push({ method: req.method, path, body })
      const answer = writeAnswer(req.method, path, body)
      if (answer) return answer
    }
    const occ = req.method === 'GET' ? occurrenceAnswer(path) : null
    if (occ) return json(200, occ)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[entry]}>
        <ConfigProvider theme={{ token: { motion } }}>
          <App>
            <Routes>
              <Route
                path="/meetings"
                element={
                  <>
                    <MeetingsPage />
                    <LocationProbe />
                  </>
                }
              />
            </Routes>
          </App>
        </ConfigProvider>
      </MemoryRouter>
    </Provider>,
  )
}

/** The text of a row's time line. */
const timeLines = () =>
  Array.from(document.querySelectorAll('[data-time-line]')).map((el) => el.textContent)

/** Freeze `Date` only (the minute clock's timers stay real unless a test fakes them). */
const freeze = (iso: string) => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(iso))
}

describe('MeetingsPage', () => {
  it("tracer: a Yekaterinburg teammate sees this week's Moscow sync at their own time, asked for their own week", async () => {
    freeze('2026-11-11T09:00:00Z') // Wed 11 Nov, 14:00 in Yekaterinburg
    renderPage(member('Asia/Yekaterinburg'), [occurrence()])

    expect(screen.getByRole('heading', { level: 3, name: 'Meetings' })).toBeInTheDocument()
    expect(screen.getByText('Times in your zone: Yekaterinburg (UTC+5)')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Week' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Agenda' })).toBeInTheDocument()

    const thursday = await screen.findByRole('region', { name: 'Thu 12 Nov' })
    expect(within(thursday).getByRole('heading', { level: 5, name: 'Thu 12 Nov' })).toBeInTheDocument()
    // Today is Wednesday: the Today tag sits on Wed 11 Nov, not on the meeting's day.
    expect(within(thursday).queryByText('Today')).toBeNull()
    const wednesday = screen.getByRole('region', { name: 'Wed 11 Nov' })
    expect(within(wednesday).getByText('Today')).toBeInTheDocument()

    expect(timeLines()).toEqual(['22:00–23:00 (your time) · 20:00 MSK'])
    const title = within(thursday).getByRole('link', { name: 'Weekly sync' })
    expect(title).toHaveAttribute('href', '/meetings?occ=3%3A2026-11-12')
    expect(within(thursday).getByText('Sync')).toBeInTheDocument()

    // Monday 9 Nov 00:00 → Monday 16 Nov 00:00 in Yekaterinburg (UTC+5), as UTC ISO.
    expect(listRequests()).toHaveLength(1)
    expect(listRequests()[0].params.get('from')).toBe('2026-11-08T19:00:00.000Z')
    expect(listRequests()[0].params.get('to')).toBe('2026-11-15T19:00:00.000Z')
    expect(document.title).toBe(`Meetings · ${APP_NAME}`)
    // A clean URL is left alone.
    expect(location()).toBe('POP ')
  })
})

const lead = (timezone: string) => member(timezone, { id: 1, username: 'lead', name: 'Lead', role: 'lead' })

// Wed 11 Nov 2026, 12:00 in Moscow: this week is Mon 9 – Sun 15 Nov.
const WED = '2026-11-11T09:00:00Z'
const MOSCOW_WEEK = { from: '2026-11-08T21:00:00.000Z', to: '2026-11-15T21:00:00.000Z' }

const rowOf = (title: string) => {
  const link = screen.getByRole('link', { name: title })
  return link.closest('[data-meeting-row]') as HTMLElement
}

describe('MeetingsPage: loading and errors', () => {
  it('shows the 4-row skeleton in the tab body while the list loads', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), () => new Promise<Response>(() => {}))
    await waitFor(() => expect(listRequests()).toHaveLength(1))
    const skeleton = document.querySelector('.ant-tabs-tabpane-active .ant-skeleton')
    expect(skeleton).not.toBeNull()
    expect(skeleton!.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
  })

  it("says Couldn't load meetings. with Reload meetings, which asks again", async () => {
    freeze(WED)
    let calls = 0
    renderPage(member('Europe/Moscow'), () =>
      ++calls === 1 ? json(500, { detail: 'boom', code: 'internal' }) : [occurrence()],
    )
    expect(await screen.findByText("Couldn't load meetings.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload meetings' }))
    expect(await screen.findByRole('link', { name: 'Weekly sync' })).toBeInTheDocument()
    expect(listRequests()).toHaveLength(2)
  })
})

describe('MeetingsPage: empty, one empty day and many', () => {
  it('a fully empty week is the Empty state with the member body and no day headings', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [])
    expect(await screen.findByText('No meetings this week.')).toBeInTheDocument()
    expect(
      screen.getByText('When the lead plans a meeting, it shows up here with its time in your zone.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 5 })).toBeNull()
  })

  it('a lead gets the lead body', async () => {
    freeze(WED)
    renderPage(lead('Europe/Moscow'), [])
    expect(
      await screen.findByText(
        "Plan the team's sync, retro or a 1:1, and everyone sees it in their own time zone.",
      ),
    ).toBeInTheDocument()
  })

  it('an empty day says No meetings with no box; three meetings on one day are three rows in one box', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [
      occurrence({ meeting_id: 5, title: 'Retro', start: '2026-11-12T15:00:00Z', end: '2026-11-12T16:30:00Z' }),
      occurrence(),
      occurrence({ meeting_id: 7, title: 'Demo', start: '2026-11-12T10:00:00Z', end: '2026-11-12T11:00:00Z' }),
    ])
    const thursday = await screen.findByRole('region', { name: 'Thu 12 Nov' })
    const box = within(thursday).getByRole('list', { name: 'Thu 12 Nov' })
    const rows = within(box).getAllByRole('listitem')
    expect(rows).toHaveLength(3)
    // Sorted by start.
    expect(rows.map((r) => within(r).getAllByRole('link')[0].textContent)).toEqual([
      'Demo',
      'Retro',
      'Weekly sync',
    ])
    const monday = screen.getByRole('region', { name: 'Mon 9 Nov' })
    expect(within(monday).getByText('No meetings')).toBeInTheDocument()
    expect(within(monday).queryByRole('list')).toBeNull()
    expect(screen.getAllByRole('heading', { level: 5 })).toHaveLength(7)
  })
})

describe('MeetingsPage: Agenda', () => {
  it('?view=agenda shows the intro and only dates with meetings, with Today and Tomorrow', async () => {
    freeze('2026-11-12T08:00:00Z') // Thu 12 Nov, 11:00 in Moscow
    renderPage(
      member('Europe/Moscow'),
      [
        occurrence(),
        occurrence({ meeting_id: 4, title: 'Demo', start: '2026-11-13T12:00:00Z', end: '2026-11-13T13:00:00Z', occurrence_date: '2026-11-13' }),
        occurrence({ meeting_id: 5, title: 'Retro', start: '2026-11-16T15:00:00Z', end: '2026-11-16T16:30:00Z', occurrence_date: '2026-11-16' }),
      ],
      '/meetings?view=agenda',
    )
    expect(screen.getByRole('tab', { name: 'Agenda' })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('The next 30 days, in your time zone.')).toBeInTheDocument()
    await screen.findByRole('link', { name: 'Retro' })
    expect(screen.getAllByRole('heading', { level: 5 }).map((h) => h.textContent)).toEqual([
      'Today · Thu 12 Nov',
      'Tomorrow · Fri 13 Nov',
      'Mon 16 Nov',
    ])
    // Today 00:00 → 30 days later in Moscow.
    expect(listRequests()[0].params.get('from')).toBe('2026-11-11T21:00:00.000Z')
    expect(listRequests()[0].params.get('to')).toBe('2026-12-11T21:00:00.000Z')
  })

  // Mon 9 Nov 00:10 in Moscow. The server returns every occurrence that overlaps the window:
  // a late call from Sunday 23:30 still on until 00:30, and one from 23:00 that ended at 00:05.
  const MONDAY_0010 = '2026-11-08T21:10:00Z'
  const acrossMidnight = [
    occurrence({ meeting_id: 6, title: 'Late call', start: '2026-11-08T20:30:00Z', end: '2026-11-08T21:30:00Z', occurrence_date: '2026-11-08' }),
    occurrence({ meeting_id: 7, title: 'Ended call', start: '2026-11-08T20:00:00Z', end: '2026-11-08T21:05:00Z', occurrence_date: '2026-11-08' }),
    occurrence({ meeting_id: 8, title: 'Morning sync', start: '2026-11-09T06:00:00Z', end: '2026-11-09T07:00:00Z', occurrence_date: '2026-11-09' }),
  ]

  it('a call still on from yesterday sits first under Today with Join now; nothing gets a heading before today (R1 WR-03)', async () => {
    freeze(MONDAY_0010)
    renderPage(member('Europe/Moscow'), acrossMidnight, '/meetings?view=agenda')
    await screen.findByRole('link', { name: 'Morning sync' })
    expect(screen.getAllByRole('heading', { level: 5 }).map((h) => h.textContent)).toEqual([
      'Today · Mon 9 Nov',
    ])
    const today = screen.getByRole('region', { name: 'Today · Mon 9 Nov' })
    expect(within(today).getAllByRole('link', { name: /call|sync/ }).map((a) => a.textContent)).toEqual([
      'Late call',
      'Morning sync',
    ])
    expect(within(rowOf('Late call')).getByText('Now')).toBeInTheDocument()
    expect(within(rowOf('Late call')).getByRole('link', { name: /^Join/ })).toHaveTextContent('Join now')
    expect(screen.queryByRole('link', { name: 'Ended call' })).toBeNull()
    // R2 WR-03: its start keeps its own day, and the end under today takes no "+1 day".
    expect(timeLines()).toEqual(['Sun 23:30–00:30', '09:00–10:00'])
  })

  it('the Week puts the same call still on at Monday 00:10 on Monday, not nowhere (R1 WR-03)', async () => {
    freeze(MONDAY_0010)
    renderPage(member('Europe/Moscow'), acrossMidnight)
    await screen.findByRole('link', { name: 'Morning sync' })
    const monday = screen.getByRole('region', { name: 'Mon 9 Nov' })
    expect(within(monday).getAllByRole('link', { name: /call|sync/ }).map((a) => a.textContent)).toEqual([
      'Late call',
      'Morning sync',
    ])
    expect(within(rowOf('Late call')).getByRole('link', { name: /^Join/ })).toHaveTextContent('Join now')
    expect(screen.queryByRole('link', { name: 'Ended call' })).toBeNull()
    expect(timeLines()).toEqual(['Sun 23:30–00:30', '09:00–10:00']) // R2 WR-03
  })

  it('the previous week opened just after midnight keeps the running Sunday call on Sunday (R2 IN-01)', async () => {
    freeze(MONDAY_0010)
    renderPage(member('Europe/Moscow'), acrossMidnight, '/meetings?week=2026-11-02')
    await screen.findByRole('link', { name: 'Late call' })
    const sunday = screen.getByRole('region', { name: 'Sun 8 Nov' })
    expect(within(sunday).getAllByRole('link', { name: /call/ }).map((a) => a.textContent)).toEqual([
      'Ended call',
      'Late call',
    ])
    expect(within(rowOf('Late call')).getByRole('link', { name: /^Join/ })).toHaveTextContent('Join now')
    expect(within(rowOf('Late call')).getByText('23:30–00:30 +1 day')).toBeInTheDocument()
  })

  it('an empty agenda says No meetings in the next 30 days.', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings?view=agenda')
    expect(await screen.findByText('No meetings in the next 30 days.')).toBeInTheDocument()
  })

  it('switching tabs pushes ?view', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [])
    await screen.findByText('No meetings this week.')
    fireEvent.click(screen.getByRole('tab', { name: 'Agenda' }))
    expect(location()).toBe('PUSH ?view=agenda')
    expect(await screen.findByText('No meetings in the next 30 days.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: 'Week' }))
    expect(location()).toBe('PUSH ')
  })
})

describe('MeetingsPage: ?week and the navigator', () => {
  it('?week=2026-11-18 (a Wednesday) is replaced by its Monday before the list request', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings?week=2026-11-18')
    await waitFor(() => expect(location()).toBe('REPLACE ?week=2026-11-16'))
    expect(await screen.findByText('16–22 Nov')).toBeInTheDocument()
    await screen.findByText('No meetings this week.')
    // Only next week's range, Monday 16 Nov 00:00 → Monday 23 Nov 00:00 in Moscow: no request
    // for this week (the fallback) or for the Wednesday went out first.
    expect(listRequests().map((r) => [r.params.get('from'), r.params.get('to')])).toEqual([
      ['2026-11-15T21:00:00.000Z', '2026-11-22T21:00:00.000Z'],
    ])
  })

  it('a clean ?week asks for exactly that week', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings?week=2026-11-09')
    await screen.findByText('No meetings this week.')
    expect(location()).toBe('POP ?week=2026-11-09')
    expect(listRequests().map((r) => [r.params.get('from'), r.params.get('to')])).toEqual([
      [MOSCOW_WEEK.from, MOSCOW_WEEK.to],
    ])
  })

  it.each(['junk', '2026-02-30', '2026-11-9'])('?week=%s is removed before any request', async (bad) => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], `/meetings?week=${bad}&view=agenda`)
    await waitFor(() => expect(location()).toBe('REPLACE ?view=agenda'))
    await screen.findByText('No meetings in the next 30 days.')
    expect(listRequests()).toHaveLength(1)
  })

  it.each(['9999-12-27', '9999-12-31', '2099-12-28', '1999-12-27', '1066-10-14'])(
    '?week=%s, outside the weeks the server answers, is removed and the page still renders (R1 WR-01)',
    async (far) => {
      freeze(WED)
      renderPage(member('Europe/Moscow'), [], `/meetings?week=${far}`)
      await waitFor(() => expect(location()).toBe('REPLACE '))
      expect(await screen.findByText('9–15 Nov')).toBeInTheDocument()
      await screen.findByText('No meetings this week.')
      expect(listRequests().map((r) => [r.params.get('from'), r.params.get('to')])).toEqual([
        [MOSCOW_WEEK.from, MOSCOW_WEEK.to],
      ])
    },
  )

  it('Next week is disabled on the last week and Previous week on the first (R1 WR-01)', async () => {
    freeze(WED)
    const { unmount } = renderPage(member('Europe/Moscow'), [], '/meetings?week=2099-12-21')
    expect(await screen.findByText('21–27 Dec 2099')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next week' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Previous week' })).toBeEnabled()
    unmount()
    renderPage(member('Europe/Moscow'), [], '/meetings?week=2000-01-03')
    expect(await screen.findByText('3–9 Jan 2000')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous week' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Next week' })).toBeEnabled()
  })

  it('an unknown ?view is dropped with replace', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings?view=grid')
    await waitFor(() => expect(location()).toBe('REPLACE '))
    expect(screen.getByRole('tab', { name: 'Week' })).toHaveAttribute('aria-selected', 'true')
  })

  it('Previous and Next push; This week shows only off this week and removes week; the label is live', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [])
    const label = await screen.findByText('9–15 Nov')
    expect(label).toHaveAttribute('aria-live', 'polite')
    expect(screen.queryByRole('button', { name: 'This week' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Next week' }))
    expect(location()).toBe('PUSH ?week=2026-11-16')
    expect(await screen.findByText('16–22 Nov')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next week' }))
    fireEvent.click(screen.getByRole('button', { name: 'Next week' }))
    expect(location()).toBe('PUSH ?week=2026-11-30')
    expect(await screen.findByText('30 Nov – 6 Dec')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Previous week' }))
    expect(location()).toBe('PUSH ?week=2026-11-23')
    fireEvent.click(screen.getByRole('button', { name: 'This week' }))
    expect(location()).toBe('PUSH ')
    expect(await screen.findByText('9–15 Nov')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('button', { name: 'This week' })).toBeNull())
  })

  it('a week across the new year carries the year on both ends', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings?week=2026-12-28')
    expect(await screen.findByText('28 Dec 2026 – 3 Jan 2027')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'This week' })).toBeInTheDocument()
  })

  it('opening a row pushes ?occ with { fromList: true }', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?week=2026-11-09')
    fireEvent.click(await screen.findByRole('link', { name: 'Weekly sync' }))
    expect(location()).toBe('PUSH ?week=2026-11-09&occ=3%3A2026-11-12 fromList')
  })
})

describe('MeetingsPage: row states', () => {
  it('a moved row shows Moved with the original time in the viewer zone in a tooltip', async () => {
    freeze(WED)
    renderPage(member('Asia/Yekaterinburg'), [
      occurrence({
        status: 'moved',
        start: '2026-11-13T17:00:00Z',
        end: '2026-11-13T18:00:00Z',
        moved_from: '2026-11-12T17:00:00Z',
      }),
    ])
    await screen.findByRole('link', { name: 'Weekly sync' })
    const tag = within(rowOf('Weekly sync')).getByText('Moved')
    expect(tag.closest('.ant-tag')).toHaveClass('ant-tag-warning')
    fireEvent.mouseEnter(tag)
    expect(await screen.findByText('Moved from Thu 12 Nov 22:00')).toBeInTheDocument()
  })

  it('a lead sees a skipped row struck through with Skipped and no counts; a cancelled row shows Cancelled', async () => {
    freeze(WED)
    renderPage(lead('Europe/Moscow'), [
      occurrence({ status: 'skipped', rsvp_counts: { going: 2, maybe: 0, cant: 0, none: 1 } }),
      occurrence({ meeting_id: 8, title: 'Old demo', status: 'cancelled', occurrence_date: '2026-11-13', start: '2026-11-13T12:00:00Z', end: '2026-11-13T13:00:00Z' }),
    ])
    const skipped = rowOf((await screen.findByRole('link', { name: 'Weekly sync' })).textContent!)
    expect(within(skipped).getByText('Skipped')).toBeInTheDocument()
    expect(within(skipped).getByRole('link', { name: 'Weekly sync' })).toHaveStyle({
      textDecoration: 'line-through',
    })
    expect(within(skipped).queryByText(/going|No answers yet/)).toBeNull()
    expect(within(skipped).queryByRole('link', { name: /^Join/ })).toBeNull()

    const cancelled = rowOf('Old demo')
    expect(within(cancelled).getByText('Cancelled')).toBeInTheDocument()
    expect(within(cancelled).getByRole('link', { name: 'Old demo' })).toHaveStyle({
      textDecoration: 'line-through',
    })
    expect(within(cancelled).queryByRole('link', { name: /^Join/ })).toBeNull()
    expect(within(cancelled).queryByText('No answers yet')).toBeNull()
  })

  it('a member never sees a skipped row, even if one arrives', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [occurrence({ status: 'skipped' })])
    expect(await screen.findByText('No meetings this week.')).toBeInTheDocument()
  })

  it('no call link means no Join; the counts leave out zero parts; nobody answered is No answers yet', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [
      occurrence({ call_url: null, rsvp_counts: { going: 2, maybe: 0, cant: 1, none: 3 } }),
      occurrence({ meeting_id: 9, title: '1:1 Max', kind: 'one_on_one', occurrence_date: '2026-11-13', start: '2026-11-13T12:00:00Z', end: '2026-11-13T12:15:00Z' }),
      occurrence({ meeting_id: 10, title: 'Bad link', call_url: 'javascript:alert(1)', occurrence_date: '2026-11-14', start: '2026-11-14T12:00:00Z', end: '2026-11-14T12:15:00Z' }),
    ])
    const sync = rowOf((await screen.findByRole('link', { name: 'Weekly sync' })).textContent!)
    expect(within(sync).getByText("2 going · 1 can't · 3 no answer")).toBeInTheDocument()
    expect(within(sync).queryByRole('link', { name: /^Join/ })).toBeNull()

    const one = rowOf('1:1 Max')
    expect(within(one).getByText('No answers yet')).toBeInTheDocument()
    expect(within(one).getByText('1:1')).toBeInTheDocument()
    const join = within(one).getByRole('link', { name: 'Join' })
    expect(join).toHaveAttribute('href', 'https://meet.example.com/sync')
    expect(join).toHaveAttribute('target', '_blank')
    expect(join).toHaveAttribute('rel', 'noopener noreferrer')
    expect(join).toHaveAccessibleDescription('(opens in a new tab)')

    expect(within(rowOf('Bad link')).queryByRole('link', { name: /^Join/ })).toBeNull()
  })

  it('a title with markup renders as text', async () => {
    freeze(WED)
    const title = '<img src=x onerror=alert(1)>'
    renderPage(member('Europe/Moscow'), [occurrence({ title })])
    expect(await screen.findByRole('link', { name: title })).toBeInTheDocument()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  it('a page left open turns Join into Join now at start − 15 min, shows Now at the start and turns past at the end, with no refetch', async () => {
    // shouldAdvanceTime: Testing Library's own polling runs on the faked setInterval too.
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'], shouldAdvanceTime: true })
    vi.setSystemTime(new Date('2026-11-12T16:44:00Z')) // 16 minutes before 17:00Z
    renderPage(member('Europe/Moscow'), [occurrence()])
    await screen.findByRole('link', { name: 'Weekly sync' })
    const row = () => rowOf('Weekly sync')
    const join = () => within(row()).queryByRole('link', { name: /^Join/ })
    expect(join()).toHaveTextContent(/^Join$/)
    expect(join()).not.toHaveClass('ant-btn-primary')
    expect(row()).not.toHaveAttribute('data-past')

    act(() => vi.advanceTimersByTime(60_000)) // start − 15 min
    expect(join()).toHaveTextContent('Join now')
    expect(join()).toHaveClass('ant-btn-primary')
    expect(within(row()).queryByText('Now')).toBeNull()

    act(() => vi.advanceTimersByTime(15 * 60_000)) // the start
    expect(within(row()).getByText('Now').closest('.ant-tag')).toHaveClass('ant-tag-success')
    expect(join()).toHaveTextContent('Join now')

    expect(row()).not.toHaveAttribute('data-past')

    act(() => vi.advanceTimersByTime(60 * 60_000)) // the end
    expect(row()).toHaveAttribute('data-past')
    expect(join()).toBeNull()
    expect(within(row()).queryByText('Now')).toBeNull()
    expect(listRequests()).toHaveLength(1)
  })
})

describe('MeetingsPage: the device zone hint (U47)', () => {
  it('a Yekaterinburg device with a Moscow profile gets the info Alert with Change in Settings; closing hides it', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings', 'Asia/Yekaterinburg')
    const title = 'Your device is set to Asia/Yekaterinburg (UTC+5).'
    await waitFor(() => expect(screen.queryByText(title)).not.toBeNull())
    const alert = screen.getByText(title).closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-info')
    expect(within(alert).getByText('Times here use your profile zone, Europe/Moscow.')).toBeInTheDocument()
    expect(within(alert).getByRole('link', { name: 'Change in Settings' })).toHaveAttribute(
      'href',
      '/settings#timezone',
    )
    fireEvent.click(within(alert).getByRole('button', { name: /close/i }))
    await waitFor(() => expect(screen.queryByText(/Your device is set to/)).toBeNull())
  })

  it('a profile zone this browser cannot format: the subtitle names the zone the times use (R1 IN-03)', async () => {
    freeze(WED)
    renderPage(member('Mars/Olympus'), [occurrence()], '/meetings', 'Asia/Yekaterinburg')
    await screen.findByRole('link', { name: 'Weekly sync' })
    expect(screen.getByText('Times in your zone: Yekaterinburg (UTC+5)')).toBeInTheDocument()
    expect(timeLines()).toEqual(['22:00–23:00 (your time) · 20:00 MSK'])
  })

  it('Minsk on a Moscow profile (the same offset) gets no hint', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [], '/meetings', 'Europe/Minsk')
    await screen.findByText('No meetings this week.')
    expect(screen.queryByText(/Your device is set to/)).toBeNull()
  })
})

/** The detail of `occurrence()` for the Drawer. */
const detailOf = (occ: MeetingOccurrence) => ({
  ...occ,
  agenda_md: '',
  attendees: [],
  audience: 'team',
  cancelled_at: null,
  cancelled_by: null,
  organizer: { id: 1, name: 'Lead', username: 'lead', avatar_color: null },
  revision: 1,
  until_date: null,
})

describe('MeetingsPage: the occurrence Drawer (?occ, U10, U11)', () => {
  const answerSync = () => {
    occurrenceAnswer = (path) =>
      path === '/meetings/3/occurrences/2026-11-12' ? detailOf(occurrence()) : null
  }

  it.each(['/meetings?occ=3:2026-11-12', '/meetings?view=agenda&occ=3%3A2026-11-12'])(
    '%s opens the Drawer and asks for that occurrence',
    async (entry) => {
      freeze(WED)
      answerSync()
      renderPage(member('Europe/Moscow'), [occurrence()], entry)
      const dialog = await screen.findByRole('dialog')
      expect(await within(dialog).findByText('Organized by Lead')).toBeInTheDocument()
      expect(occurrenceRequests().map((r) => r.path)).toEqual(['/meetings/3/occurrences/2026-11-12'])
      expect(location()).toBe(`POP ${entry.slice('/meetings'.length)}`)
    },
  )

  it.each([
    '12:2026-13-40',
    'abc',
    '3:2026-02-30',
    '3:2026-11-12x',
    '1234567890123456789:2026-11-12',
    // Past Number.MAX_SAFE_INTEGER's 16 digits, the id would be read as another one (R1 IN-04).
    '1234567890123456:2026-11-12',
    '999999999999999999:2026-11-12',
  ])(
    'a malformed ?occ=%s is removed with replace and nothing is requested',
    async (occ) => {
      freeze(WED)
      answerSync()
      renderPage(member('Europe/Moscow'), [occurrence()], `/meetings?week=2026-11-09&occ=${occ}`)
      await waitFor(() => expect(location()).toBe('REPLACE ?week=2026-11-09'))
      await screen.findByRole('link', { name: 'Weekly sync' })
      expect(occurrenceRequests()).toHaveLength(0)
      expect(screen.queryByRole('dialog')).toBeNull()
    },
  )

  it('the longest id kept (15 digits) is asked for exactly as written (R1 IN-04)', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?week=2026-11-09&occ=999999999999999:2026-11-12')
    await screen.findByRole('dialog')
    await waitFor(() => expect(occurrenceRequests().map((r) => r.path)).toEqual(['/meetings/999999999999999/occurrences/2026-11-12']))
    expect(location()).toBe('POP ?week=2026-11-09&occ=999999999999999:2026-11-12')
  })

  it('closing a deep-linked Drawer replaces occ away and puts focus on the active tab', async () => {
    motion = false
    freeze(WED)
    answerSync()
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?week=2026-11-09&occ=3:2026-11-12')
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(location()).toBe('REPLACE ?week=2026-11-09'))
    // AntD adds a polite live copy of the label inside a focused tab, so match the element.
    await waitFor(() => {
      const active = document.activeElement
      expect(active?.getAttribute('role')).toBe('tab')
      expect(active?.getAttribute('aria-selected')).toBe('true')
      expect(active?.getAttribute('aria-controls')).toMatch(/week$/)
    })
  })

  it('closing a Drawer opened from a row goes back in history, and focus returns to the title link', async () => {
    motion = false
    freeze(WED)
    answerSync()
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?week=2026-11-09')
    const link = await screen.findByRole('link', { name: 'Weekly sync' })
    fireEvent.click(link)
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(location()).toBe('POP ?week=2026-11-09'))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('link', { name: 'Weekly sync' })))
  })

  it('a 404 occurrence shows the Result in the Drawer; Back to meetings removes occ', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?occ=3:2026-11-12')
    expect(await screen.findByText("This meeting isn't available.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Back to meetings' }))
    await waitFor(() => expect(location()).toBe('REPLACE '))
  })
})


describe('MeetingsPage: New meeting (07-18)', () => {
  it('a member sees no New meeting, in the title row or the empty state', async () => {
    freeze(WED)
    renderPage(member('Europe/Moscow'), [])
    expect(await screen.findByText('No meetings this week.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New meeting' })).toBeNull()
  })

  it('a lead gets New meeting in the title row and the empty state; creating refetches the week with the new row', async () => {
    freeze(WED)
    let created = false
    writeAnswer = (method, path) =>
      method === 'POST' && path === '/meetings' ? ((created = true), json(201, { id: 3 })) : null
    renderPage(lead('Europe/Moscow'), () => (created ? [occurrence()] : []))
    expect(await screen.findByText('No meetings this week.')).toBeInTheDocument()
    const buttons = screen.getAllByRole('button', { name: 'New meeting' })
    expect(buttons).toHaveLength(2)
    expect(listRequests()).toHaveLength(1)

    fireEvent.click(buttons[0])
    const form = await screen.findByRole('dialog')
    expect(within(form).getByText('New meeting')).toBeInTheDocument()
    fireEvent.change(within(form).getByLabelText('Title'), { target: { value: 'Weekly sync' } })
    fireEvent.change(within(form).getByLabelText('Date'), { target: { value: '2026-11-12' } })
    fireEvent.change(within(form).getByLabelText('Start time'), { target: { value: '20:00' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Create meeting' }))

    expect(
      await screen.findByText('Meeting created. Attendees get a notice in a minute.'),
    ).toBeInTheDocument()
    expect(writes.filter((w) => w.path === '/meetings')).toHaveLength(1)
    expect(await screen.findByRole('link', { name: 'Weekly sync' })).toBeInTheDocument()
    // The first GET, the POST, and the GET the Meetings tag set off.
    expect(listRequests()).toHaveLength(3)
  })
})

describe('MeetingsPage: the lead tools in the Drawer (07-18)', () => {
  const SERIES = {
    ...detailOf(occurrence()),
    id: 3,
    start_local: '2026-11-12T20:00',
    created_at: '2026-11-01T10:00:00Z',
    updated_at: '2026-11-01T10:00:00Z',
    next_occurrences: [],
  }
  const sectionTitles = (dialog: HTMLElement) =>
    Array.from(dialog.querySelectorAll('section > div > strong, section strong')).map((el) => el.textContent)

  it('a member gets no Manage section, no Restore and no Create notes', async () => {
    freeze(WED)
    occurrenceAnswer = (path) =>
      path === '/meetings/3/occurrences/2026-11-12' ? detailOf(occurrence()) : null
    renderPage(member('Europe/Moscow'), [occurrence()], '/meetings?occ=3:2026-11-12')
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    expect(within(dialog).queryByText('Manage')).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Create notes' })).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Restore this occurrence' })).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Edit series' })).toBeNull()
    expect(within(dialog).getByText('No notes yet.')).toBeInTheDocument()
  })

  it('a lead gets Manage as the last section and Create notes in Notes; Edit series closes the Drawer and opens the form', async () => {
    freeze(WED)
    occurrenceAnswer = (path) => {
      if (path === '/meetings/3/occurrences/2026-11-12') return detailOf(occurrence())
      if (path === '/meetings/3') return SERIES
      return null
    }
    renderPage(lead('Europe/Moscow'), [occurrence()], '/meetings?occ=3:2026-11-12')
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    const titles = sectionTitles(dialog)
    expect(titles[titles.length - 1]).toBe('Manage')
    expect(within(dialog).getByRole('button', { name: 'Create notes' })).toBeInTheDocument()
    expect(within(dialog).queryByText('No notes yet.')).toBeNull()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Edit series' }))
    await waitFor(() => expect(location()).toBe('REPLACE '))
    expect(await screen.findByText('Edit Weekly sync')).toBeInTheDocument()
  })

  it('Edit series from a Drawer opened from a row leaves focus on the form Title; closing the form returns it to the row title (R1 WR-04)', async () => {
    motion = false
    freeze(WED)
    occurrenceAnswer = (path) => {
      if (path === '/meetings/3/occurrences/2026-11-12') return detailOf(occurrence())
      if (path === '/meetings/3') return SERIES
      return null
    }
    renderPage(lead('Europe/Moscow'), [occurrence()], '/meetings?week=2026-11-09')
    const link = await screen.findByRole('link', { name: 'Weekly sync' })
    link.focus()
    fireEvent.click(link)
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    const editButton = within(dialog).getByRole('button', { name: 'Edit series' })
    editButton.focus()
    fireEvent.click(editButton)
    await waitFor(() => expect(location()).toBe('POP ?week=2026-11-09'))
    const title = await screen.findByRole('textbox', { name: 'Title' })
    await waitFor(() => expect(document.activeElement).toBe(title))
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20))
    })
    expect(document.activeElement).toBe(title)

    fireEvent.click(screen.getByRole('button', { name: 'Stop editing' }))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('link', { name: 'Weekly sync' })))
  })

  it("a lead's skipped occurrence has Restore in the Alert; Create notes links the new page after the refetch", async () => {
    freeze(WED)
    let notes: string | null = null
    occurrenceAnswer = (path) =>
      path === '/meetings/3/occurrences/2026-11-12'
        ? detailOf(occurrence({ status: 'skipped', notes_path: notes }))
        : null
    writeAnswer = (method, path) => {
      if (method === 'POST' && path.endsWith('/notes')) {
        notes = 'meetings/2026-11-12-sync'
        return json(200, { created: true, notes_path: notes })
      }
      return null
    }
    renderPage(lead('Europe/Moscow'), [occurrence({ status: 'skipped' })], '/meetings?occ=3:2026-11-12')
    const dialog = await screen.findByRole('dialog')
    const alert = (await within(dialog).findByText('This occurrence is skipped.')).closest('.ant-alert') as HTMLElement
    expect(within(alert).getByRole('button', { name: 'Restore this occurrence' })).toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Create notes' }))
    expect(await screen.findByText('Notes page meetings/2026-11-12-sync is ready.')).toBeInTheDocument()
    expect(await within(dialog).findByRole('link', { name: /meetings\/2026-11-12-sync/ })).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Create notes' })).toBeNull()
  })
})
