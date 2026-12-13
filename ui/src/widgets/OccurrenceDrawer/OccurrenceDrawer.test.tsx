import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { useState } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeetingOccurrenceDetail, OccurrenceAttendee } from '@/entities/Meeting'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { OccurrenceDrawer } from './OccurrenceDrawer'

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

// Every case passes explicit zones (`viewerZone`, `tz`) and a frozen clock (Pitfall 10).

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

const person = (id: number, name: string) => ({ id, name, username: name.toLowerCase(), avatar_color: null })
const LEAD = person(1, 'Lead')
const ALICE = person(4, 'Alice')

const me = (id: number, role: 'lead' | 'member'): User =>
  ({
    id,
    username: id === 1 ? 'lead' : 'alice',
    name: id === 1 ? 'Lead' : 'Alice',
    role,
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone: 'Asia/Yekaterinburg',
    timezone_is_default: false,
  }) as User

const attendee = (user: ReturnType<typeof person>, response: string | null, reason: string | null = null): OccurrenceAttendee => ({
  user,
  response,
  reason,
})

const detail = (over: Partial<MeetingOccurrenceDetail> = {}): MeetingOccurrenceDetail => ({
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
  until_date: null,
  call_url: 'https://meet.example.com/sync',
  status: 'scheduled',
  moved_from: null,
  my_rsvp: null,
  my_reason: null,
  rsvp_counts: { going: 1, maybe: 0, cant: 1, none: 1 },
  notes_path: 'meetings/2026-11-12-weekly-sync',
  doc_path: 'project/sync',
  is_attendee: true,
  series_cancelled: false,
  agenda_md: '## Plan\n\n- the release',
  attendees: [
    attendee(LEAD, 'going'),
    attendee(person(5, 'Boris'), 'cant', 'at work until 21:00'),
    attendee(ALICE, null),
  ],
  audience: 'team',
  organizer: LEAD,
  revision: 2,
  cancelled_at: null,
  cancelled_by: null,
  ...over,
})

const fetchMock = vi.fn()
const sent: { method: string; path: string }[] = []
const detailRequests = () => sent.filter((r) => r.method === 'GET' && r.path.startsWith('/meetings/3/occurrences/'))

beforeEach(() => {
  fetchMock.mockReset()
  sent.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-11T09:00:00Z')) // Wed 11 Nov
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  clearAccessToken()
})

type Answer = MeetingOccurrenceDetail | Response | (() => Response | Promise<Response>)

interface Opts {
  viewer?: User
  isLead?: boolean
  viewerZone?: string
  onClose?: () => void
}

const renderDrawer = (answer: Answer, opts: Opts = {}) => {
  const viewer = opts.viewer ?? me(4, 'member')
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(viewer))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    sent.push({ method: req.method, path })
    if (req.method === 'GET' && path === '/meetings/3/occurrences/2026-11-12') {
      const a = typeof answer === 'function' ? await answer() : answer
      return a instanceof Response ? a : json(200, a)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const onClose = opts.onClose ?? vi.fn()
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <OccurrenceDrawer
            occ={{ meetingId: 3, occurrenceDate: '2026-11-12' }}
            open
            onClose={onClose}
            isLead={opts.isLead ?? viewer.role === 'lead'}
            viewerZone={opts.viewerZone ?? 'Asia/Yekaterinburg'}
            now={Date.now()}
          />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { onClose }
}

/** A section by its heading (each is a `section aria-labelledby`). */
const section = (name: string) => screen.getByRole('region', { name })

describe('OccurrenceDrawer', () => {
  it('shows the header, the Join row, Your answer, Agenda, Notes, Meeting page and Who\'s coming, in order', async () => {
    renderDrawer(detail())
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('Weekly sync')).toBeInTheDocument()
    expect(within(dialog).getByText('Sync')).toBeInTheDocument()
    expect(within(dialog).getByText('Thu 12 Nov')).toBeInTheDocument()
    expect(dialog.querySelector('[data-time-line]')?.textContent).toBe(
      'Thu 22:00–23:00 (your time) · 20:00 MSK',
    )
    expect(within(dialog).getByText('Every Thu at 20:00 MSK · 1 h')).toBeInTheDocument()
    expect(within(dialog).getByText('Organized by Lead')).toBeInTheDocument()

    expect(within(dialog).getByRole('link', { name: /Join/ })).toHaveAttribute('href', 'https://meet.example.com/sync')
    expect(within(dialog).getByRole('button', { name: /Copy link/ })).toBeInTheDocument()

    const answer = section('Your answer')
    expect(within(answer).getByRole('radiogroup', { name: 'Your answer for Weekly sync on Thu 12 Nov' })).toBeInTheDocument()

    expect(within(section('Agenda')).getByRole('heading', { name: 'Plan' })).toBeInTheDocument()
    expect(within(section('Agenda')).getByText('the release')).toBeInTheDocument()

    const notes = section('Notes')
    expect(within(notes).getByRole('link', { name: /meetings\/2026-11-12-weekly-sync/ })).toHaveAttribute(
      'href',
      '/docs/meetings/2026-11-12-weekly-sync',
    )
    expect(within(notes).getByRole('link', { name: /project\/sync/ })).toHaveAttribute('href', '/docs/project/sync')
    expect(within(notes).getByText('Meeting page')).toBeInTheDocument()

    const coming = section("Who's coming")
    expect(within(coming).getByText('Going · 1')).toBeInTheDocument()
    expect(within(coming).getByText("Can't · 1")).toBeInTheDocument()
    expect(within(coming).getByText('No answer · 1')).toBeInTheDocument()
    expect(within(coming).queryByText(/^Maybe ·/)).toBeNull()
    expect(within(coming).getByText('Boris')).toBeInTheDocument()
    expect(within(coming).getByText('at work until 21:00')).toBeInTheDocument()

    const order = Array.from(dialog.querySelectorAll('section[aria-labelledby]')).map(
      (s) => document.getElementById(s.getAttribute('aria-labelledby') ?? '')?.textContent,
    )
    expect(order).toEqual(['Your answer', 'Agenda', 'Notes', "Who's coming"])
    expect(detailRequests()).toHaveLength(1)
  })

  it('shows "Your reason: …" under the control only when the viewer gave one', async () => {
    renderDrawer(
      detail({
        my_rsvp: 'cant',
        my_reason: 'on a train',
        attendees: [attendee(LEAD, 'going'), attendee(ALICE, 'cant', 'on a train')],
      }),
    )
    const answer = await screen.findByRole('region', { name: 'Your answer' })
    expect(within(answer).getByText('Your reason: on a train')).toBeInTheDocument()
  })

  it('shows no reason line for an answer without a reason', async () => {
    renderDrawer(detail({ my_rsvp: 'cant', attendees: [attendee(ALICE, 'cant')] }))
    const answer = await screen.findByRole('region', { name: 'Your answer' })
    expect(within(answer).getByRole('radio', { name: "Can't" })).toBeChecked()
    expect(within(answer).queryByText(/Your reason/)).toBeNull()
  })

  it('a Maybe with a reason shows it in Who\'s coming', async () => {
    renderDrawer(detail({ attendees: [attendee(LEAD, 'maybe', 'might be late'), attendee(ALICE, 'maybe')] }))
    const coming = await screen.findByRole('region', { name: "Who's coming" })
    expect(within(coming).getByText('Maybe · 2')).toBeInTheDocument()
    expect(within(coming).getByText('might be late')).toBeInTheDocument()
  })

  it('loading shows a 6-row skeleton', async () => {
    renderDrawer(() => new Promise<Response>(() => {}))
    const dialog = await screen.findByRole('dialog')
    await waitFor(() => expect(dialog.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(6))
  })

  it('a load error shows the reload Alert, and Reload meeting asks again', async () => {
    let calls = 0
    renderDrawer(() => (++calls === 1 ? json(500, { detail: 'boom' }) : json(200, detail())))
    expect(await screen.findByText("Couldn't load this meeting.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload meeting' }))
    expect(await screen.findByText('Organized by Lead')).toBeInTheDocument()
    expect(detailRequests()).toHaveLength(2)
  })

  it('a 404 explains itself in the Drawer (never a toast); Back to meetings closes it', async () => {
    const { onClose } = renderDrawer(json(404, { detail: 'Not found', code: 'not_found' }))
    expect(await screen.findByText("This meeting isn't available.")).toBeInTheDocument()
    expect(screen.getByText("It may have been moved to another date, or you're not invited.")).toBeInTheDocument()
    expect(screen.queryByText("We couldn't find that. It may have been deleted.")).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Back to meetings' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('a lead who is not invited sees "Not invited" in Your answer', async () => {
    renderDrawer(detail({ is_attendee: false, attendees: [attendee(ALICE, 'going')] }), { viewer: me(1, 'lead') })
    const answer = await screen.findByRole('region', { name: 'Your answer' })
    expect(within(answer).getByText('Not invited')).toBeInTheDocument()
    expect(within(answer).queryByRole('radiogroup')).toBeNull()
  })

  it('no agenda and no notes read "No agenda." and "No notes yet."; no Meeting page link without doc_path', async () => {
    renderDrawer(detail({ agenda_md: '  ', notes_path: null, doc_path: null }))
    expect(await within(await screen.findByRole('region', { name: 'Agenda' })).findByText('No agenda.')).toBeInTheDocument()
    const notes = section('Notes')
    expect(within(notes).getByText('No notes yet.')).toBeInTheDocument()
    expect(within(notes).queryByText('Meeting page')).toBeNull()
  })

  it('strips an agenda <script> and renders a title and a reason with markup as text', async () => {
    const markup = '<img src=x onerror=alert(1)>'
    renderDrawer(
      detail({
        title: markup,
        agenda_md: 'Hello <script>alert(1)</script> team',
        attendees: [attendee(person(5, 'Boris'), 'cant', markup)],
      }),
    )
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    expect(document.querySelector('script')).toBeNull()
    expect(dialog.querySelector('img')).toBeNull()
    expect(within(section("Who's coming")).getByText(markup)).toBeInTheDocument()
    expect(within(dialog).getAllByText(markup).length).toBeGreaterThanOrEqual(2)
  })

  it('a moved occurrence says where it moved from (in the viewer zone); the repeat line keeps the series time', async () => {
    renderDrawer(
      detail({
        status: 'moved',
        moved_from: '2026-11-12T17:00:00Z',
        start: '2026-11-13T17:00:00Z',
        end: '2026-11-13T18:00:00Z',
        start_local: '2026-11-13T20:00',
      }),
      { viewerZone: 'Europe/Moscow' },
    )
    expect(await screen.findByText('Moved from Thu 12 Nov 20:00.')).toBeInTheDocument()
    expect(screen.getByText('Fri 13 Nov')).toBeInTheDocument()
    expect(screen.getByText('Every Thu at 20:00 MSK · 1 h')).toBeInTheDocument()
  })

  it('a cancelled meeting shows the Alert and no Join row or answer group', async () => {
    renderDrawer(
      detail({ status: 'cancelled', cancelled_at: '2026-11-05T10:00:00Z', cancelled_by: LEAD }),
    )
    expect(await screen.findByText('This meeting is cancelled.')).toBeInTheDocument()
    expect(screen.getByText('Cancelled on Thu 5 Nov by Lead. Nothing else is planned for it.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Copy link/ })).toBeNull()
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it('a lead gets no Create notes on a cancelled series, only "No notes yet." (409 meeting_cancelled, R1)', async () => {
    renderDrawer(
      detail({ status: 'cancelled', notes_path: null, cancelled_at: '2026-11-05T10:00:00Z', cancelled_by: LEAD }),
      { viewer: me(1, 'lead') },
    )
    expect(await screen.findByText('This meeting is cancelled.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create notes' })).toBeNull()
    expect(within(section('Notes')).getByText('No notes yet.')).toBeInTheDocument()
    expect(screen.queryByText('Manage')).toBeNull()
  })

  it('an occurrence held before its series was cancelled keeps its own status: no cancelled Alert, no lead actions (R1)', async () => {
    renderDrawer(
      detail({ status: 'scheduled', notes_path: null, cancelled_at: '2026-11-12T17:30:00Z', cancelled_by: LEAD }),
      { viewer: me(1, 'lead') },
    )
    await screen.findByText('Organized by Lead')
    expect(screen.queryByText('This meeting is cancelled.')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Create notes' })).toBeNull()
    expect(screen.queryByText('Manage')).toBeNull()
  })

  it('a call under way when its series was cancelled keeps Join but offers no answer, and says so (R2 WR-05, IN-06)', async () => {
    vi.setSystemTime(new Date('2026-11-12T17:20:00Z')) // 20 minutes into the call
    renderDrawer(
      detail({
        status: 'scheduled',
        my_rsvp: 'going',
        series_cancelled: true,
        cancelled_at: '2026-11-12T17:10:00Z',
        cancelled_by: LEAD,
      }),
    )
    expect(
      await screen.findByText('This series was cancelled on Thu 12 Nov; this call took place before that.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Join/ })).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).toBeNull()
    expect(screen.queryByText('Your answer')).toBeNull()
    expect(screen.queryByText('This meeting is cancelled.')).toBeNull()
  })

  it('a live series has no cancelled line', async () => {
    renderDrawer(detail())
    await screen.findByText('Organized by Lead')
    expect(screen.queryByText(/this call took place before that/)).toBeNull()
  })

  it('a skipped occurrence of a cancelled series shows the skipped Alert and no held line (R3 WR-06)', async () => {
    renderDrawer(
      detail({
        status: 'skipped',
        series_cancelled: true,
        cancelled_at: '2026-11-19T10:00:00Z',
        cancelled_by: LEAD,
      }),
      { viewer: me(1, 'lead') },
    )
    expect(await screen.findByText('This occurrence is skipped.')).toBeInTheDocument()
    expect(screen.queryByText(/This series was cancelled on/)).toBeNull()
    expect(screen.queryByText(/this call was already on/)).toBeNull()
  })

  it('a lead sees the skipped Alert on a skipped occurrence', async () => {
    renderDrawer(detail({ status: 'skipped' }), { viewer: me(1, 'lead') })
    expect(await screen.findByText('This occurrence is skipped.')).toBeInTheDocument()
    expect(screen.getByText("Attendees don't see it, and calendars show it as cancelled.")).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it('Copy link copies the call link and toasts; a refused clipboard toasts the fallback', async () => {
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('denied'))
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    renderDrawer(detail())
    const copy = await screen.findByRole('button', { name: /Copy link/ })
    fireEvent.click(copy)
    expect(await screen.findByText('Call link copied.')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('https://meet.example.com/sync')
    fireEvent.click(copy)
    expect(
      await screen.findByText("Couldn't copy. Open the meeting and copy the link from the browser."),
    ).toBeInTheDocument()
  })

  it('no call link: no Join row at all', async () => {
    renderDrawer(detail({ call_url: null }))
    await screen.findByText('Organized by Lead')
    expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Copy link/ })).toBeNull()
  })
})

describe('OccurrenceDrawer: the focus return belongs to the page (R1 WR-04)', () => {
  it('the Drawer never refocuses the element active when it opened, and calls onAfterClose once it has closed', async () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    store.dispatch(setUser(me(4, 'member')))
    fetchMock.mockImplementation(async () => json(200, detail()))
    const onAfterClose = vi.fn()
    const Harness = () => {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>
            Opener
          </button>
          <OccurrenceDrawer
            occ={{ meetingId: 3, occurrenceDate: '2026-11-12' }}
            open={open}
            onClose={() => setOpen(false)}
            onAfterClose={onAfterClose}
            isLead={false}
            viewerZone="Asia/Yekaterinburg"
            now={Date.now()}
          />
        </>
      )
    }
    render(
      <Provider store={store}>
        <MemoryRouter>
          {/* Without motion a close ends at once, as the animation's end does in a browser. */}
          <ConfigProvider theme={{ token: { motion: false } }}>
            <App>
              <Harness />
            </App>
          </ConfigProvider>
        </MemoryRouter>
      </Provider>,
    )
    const opener = screen.getByRole('button', { name: 'Opener' })
    opener.focus()
    fireEvent.click(opener)
    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Organized by Lead')
    expect(onAfterClose).not.toHaveBeenCalled()

    // Focus inside the Drawer (where the trap keeps it in a browser), then close.
    const close = within(dialog).getByRole('button', { name: 'Close' })
    close.focus()
    fireEvent.click(close)
    await waitFor(() => expect(onAfterClose).toHaveBeenCalledTimes(1))
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0))
    })
    expect(document.activeElement).not.toBe(opener)
  })
})
