import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  RsvpCounts,
  useListMeetingsQuery,
  type MeetingOccurrence,
  type MeetingOccurrenceDetail,
} from '@/entities/Meeting'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { MeetingAnswer, RsvpControl, type RsvpControlProps } from './RsvpControl'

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

// Every case passes explicit zones and a frozen clock (Pitfall 10).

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

const alice = {
  id: 4,
  username: 'alice',
  name: 'Alice',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  timezone: 'Asia/Yekaterinburg',
  timezone_is_default: false,
} as User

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
  call_url: null,
  status: 'scheduled',
  moved_from: null,
  my_rsvp: null,
  my_reason: null,
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 1 },
  notes_path: null,
  doc_path: null,
  is_attendee: true,
  series_cancelled: false,
  ...over,
})

/** The detail the PUT answers with (only `my_rsvp` matters to the control). */
const detail = (occ: MeetingOccurrence, my_rsvp: string | null): MeetingOccurrenceDetail =>
  ({ ...occ, my_rsvp, agenda_md: '', attendees: [], audience: 'team', cancelled_at: null, cancelled_by: null, organizer: { id: 1, name: 'Lead', username: 'lead', avatar_color: null }, revision: 1, until_date: null }) as MeetingOccurrenceDetail

interface Sent {
  method: string
  path: string
  body: unknown
}

const fetchMock = vi.fn()
const sent: Sent[] = []
const writes = () => sent.filter((r) => r.method !== 'GET')
const lists = () => sent.filter((r) => r.method === 'GET' && r.path === '/meetings')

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

type Handler = (req: Sent) => Response | Promise<Response>

/**
 * A list consumer next to the answer: the counts come from `GET /meetings`, so a refetch after the
 * answer (the `Meetings` tag) is what changes them.
 */
const Harness = ({ isLead, now }: { isLead: boolean; now: number }) => {
  const { data } = useListMeetingsQuery({ from: '2026-11-09', to: '2026-11-15' })
  if (!data) return null
  return (
    <>
      {data.map((occ) => (
        <div key={occ.occurrence_date} data-testid="row">
          <RsvpCounts counts={occ.rsvp_counts} />
          <MeetingAnswer occurrence={occ} isLead={isLead} viewerZone="Asia/Yekaterinburg" now={now} />
        </div>
      ))}
    </>
  )
}

const renderRows = (list: () => MeetingOccurrence[], onWrite: Handler, isLead = false) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(alice))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    const entry = { method: req.method, path, body: text ? JSON.parse(text) : null }
    sent.push(entry)
    if (req.method === 'GET' && path === '/meetings') return json(200, list())
    return onWrite(entry)
  })
  return render(
    <Provider store={store}>
      <App>
        <Harness isLead={isLead} now={Date.now()} />
      </App>
    </Provider>,
  )
}

/** A pointer click on an option (the press, then the click), as a mouse or a finger sends it. */
const pointerClick = (el: HTMLElement) => {
  fireEvent.mouseDown(el)
  fireEvent.click(el)
}

const deferred = () => {
  let resolve!: (r: Response) => void
  const promise = new Promise<Response>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

describe('RsvpMeeting', () => {
  it('tracer: Alice answers Going from a row; one PUT, Going shown while saving, a toast, and the counts refetch', async () => {
    let answered = false
    const put = deferred()
    renderRows(
      () => [
        answered
          ? occurrence({ my_rsvp: 'going', rsvp_counts: { going: 1, maybe: 0, cant: 0, none: 0 } })
          : occurrence(),
      ],
      () => {
        answered = true
        return put.promise
      },
    )

    const group = await screen.findByRole('radiogroup', { name: 'Your answer for Weekly sync on Thu 12 Nov' })
    expect(screen.getByText('No answers yet')).toBeInTheDocument()
    const going = within(group).getByRole('radio', { name: 'Going' })
    expect(going).not.toBeChecked()
    expect(lists()).toHaveLength(1)

    pointerClick(going)

    // Saving: Going shows, the whole group is disabled, no toast yet.
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toEqual({
      method: 'PUT',
      path: '/meetings/3/occurrences/2026-11-12/rsvp',
      // Going clears a saved reason explicitly: a missing key keeps it (R1 WR-01).
      body: { response: 'going', reason: null },
    })
    expect(within(group).getByRole('radio', { name: 'Going' })).toBeChecked()
    for (const name of ['Going', 'Maybe', "Can't"]) {
      expect(within(group).getByRole('radio', { name })).toBeDisabled()
    }
    expect(screen.queryByText("You're going")).toBeNull()

    put.resolve(json(200, detail(occurrence(), 'going')))

    expect(await screen.findByText("You're going")).toBeInTheDocument()
    expect(await screen.findByText('1 going')).toBeInTheDocument()
    expect(lists()).toHaveLength(2)
    expect(writes()).toHaveLength(1)
    const after = screen.getByRole('radiogroup', { name: 'Your answer for Weekly sync on Thu 12 Nov' })
    expect(within(after).getByRole('radio', { name: 'Going' })).toBeChecked()
    expect(within(after).getByRole('radio', { name: 'Going' })).not.toBeDisabled()
  })

  it('Maybe from a row sends no reason key, so the server keeps the saved reason (R1 WR-01)', async () => {
    renderRows(
      () => [occurrence({ my_rsvp: 'cant', my_reason: 'at work until 21:00' })],
      () => json(200, detail(occurrence(), 'maybe')),
    )
    const group = await screen.findByRole('radiogroup')
    pointerClick(within(group).getByRole('radio', { name: 'Maybe' }))
    expect(await screen.findByText('Marked as maybe')).toBeInTheDocument()
    expect(writes()).toEqual([
      { method: 'PUT', path: '/meetings/3/occurrences/2026-11-12/rsvp', body: { response: 'maybe' } },
    ])
  })

  it("a row's Can't opens the modal with the saved reason (my_reason) (R1 WR-01)", async () => {
    renderRows(
      () => [occurrence({ my_rsvp: 'maybe', my_reason: 'on a train' })],
      () => json(200, detail(occurrence(), 'cant')),
    )
    const group = await screen.findByRole('radiogroup')
    pointerClick(within(group).getByRole('radio', { name: "Can't" }))
    const dialog = await screen.findByRole('dialog', { name: "Can't make Weekly sync on Thu 12 Nov?" })
    expect(within(dialog).getByLabelText('Let the organizer know why (optional)')).toHaveValue('on a train')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send answer' }))
    await screen.findByText("Marked as can't make it")
    expect(writes()).toEqual([
      {
        method: 'PUT',
        path: '/meetings/3/occurrences/2026-11-12/rsvp',
        body: { response: 'cant', reason: 'on a train' },
      },
    ])
  })

  it('Going from a row with a saved reason sends reason: null (R1 WR-01)', async () => {
    renderRows(
      () => [occurrence({ my_rsvp: 'cant', my_reason: 'on a train' })],
      () => json(200, detail(occurrence(), 'going')),
    )
    const group = await screen.findByRole('radiogroup')
    pointerClick(within(group).getByRole('radio', { name: 'Going' }))
    expect(await screen.findByText("You're going")).toBeInTheDocument()
    expect(writes().map((w) => w.body)).toEqual([{ response: 'going', reason: null }])
  })

  it('a lead who is not invited sees "Not invited" instead of the group', async () => {
    renderRows(() => [occurrence({ is_attendee: false })], () => json(500, {}), true)
    expect(await screen.findByText('Not invited')).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it.each([
    ['a member', false],
    ['a lead', true],
  ])('%s sees no answer group on a cancelled series, even for a call held or not over yet (R2 WR-05)', async (_who, lead) => {
    renderRows(
      () => [occurrence({ series_cancelled: true }), occurrence({ series_cancelled: true, is_attendee: false, occurrence_date: '2026-11-19', start: '2026-11-19T17:00:00Z', end: '2026-11-19T18:00:00Z' })],
      () => json(500, {}),
      lead,
    )
    await screen.findAllByText('No answers yet')
    expect(screen.queryByRole('radiogroup')).toBeNull()
    expect(screen.queryByText('Not invited')).toBeNull()
  })

  it('a past answer still reads on a cancelled series (R2 WR-05)', async () => {
    vi.setSystemTime(new Date('2026-11-12T18:00:00Z')) // the end
    renderRows(() => [occurrence({ series_cancelled: true, my_rsvp: 'going' })], () => json(500, {}))
    expect(await screen.findByText('You went')).toBeInTheDocument()
  })

  it('a member who is not invited sees nothing there', async () => {
    renderRows(() => [occurrence({ is_attendee: false })], () => json(500, {}))
    await screen.findByText('No answers yet')
    expect(screen.queryByRole('radiogroup')).toBeNull()
    expect(screen.queryByText('Not invited')).toBeNull()
  })

  it('a past occurrence shows the past wording of the answer, and no group', async () => {
    vi.setSystemTime(new Date('2026-11-12T18:00:00Z')) // the end
    renderRows(
      () => [
        occurrence({ my_rsvp: 'going' }),
        occurrence({ occurrence_date: '2026-11-05', my_rsvp: 'maybe' }),
        occurrence({ occurrence_date: '2026-10-29', my_rsvp: 'cant' }),
        occurrence({ occurrence_date: '2026-10-22', my_rsvp: null }),
      ],
      () => json(500, {}),
    )
    expect(await screen.findByText('You went')).toBeInTheDocument()
    expect(screen.getByText('You said maybe')).toBeInTheDocument()
    expect(screen.getByText("You couldn't make it")).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it('no group on a skipped or cancelled occurrence', async () => {
    renderRows(
      () => [occurrence({ status: 'cancelled' }), occurrence({ occurrence_date: '2026-11-19', status: 'skipped' })],
      () => json(500, {}),
      true,
    )
    await waitFor(() => expect(screen.getAllByTestId('row')).toHaveLength(2))
    expect(screen.queryByRole('radiogroup')).toBeNull()
    expect(screen.queryByText('Not invited')).toBeNull()
  })

  it('a failed save returns to the saved answer and toasts the fallback', async () => {
    renderRows(() => [occurrence({ my_rsvp: 'maybe' })], () => json(500, { detail: 'boom' }))
    const group = await screen.findByRole('radiogroup')
    pointerClick(within(group).getByRole('radio', { name: 'Going' }))
    expect(
      await screen.findByText("Couldn't save your answer. Check your connection and try again."),
    ).toBeInTheDocument()
    expect(within(group).getByRole('radio', { name: 'Maybe' })).toBeChecked()
    expect(within(group).getByRole('radio', { name: 'Going' })).not.toBeChecked()
    expect(within(group).getByRole('radio', { name: 'Going' })).not.toBeDisabled()
    expect(lists()).toHaveLength(1)
  })
})

interface ControlOpts {
  answer?: string | null
  reason?: string | null
  showExtras?: boolean
}

/** The control alone, as the Drawer composes it (the saved answer and reason as props). */
const renderControl = (opts: ControlOpts, onWrite: Handler) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(alice))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    const entry = { method: req.method, path, body: text ? JSON.parse(text) : null }
    sent.push(entry)
    return onWrite(entry)
  })
  const props: RsvpControlProps = {
    meetingId: 3,
    occurrenceDate: '2026-11-12',
    title: 'Weekly sync',
    dateLabel: 'Thu 12 Nov',
    answer: opts.answer ?? null,
    reason: opts.reason ?? null,
    showExtras: opts.showExtras ?? true,
  }
  render(
    <Provider store={store}>
      <App>
        <RsvpControl {...props} />
      </App>
    </Provider>,
  )
  return screen.getByRole('radiogroup', { name: 'Your answer for Weekly sync on Thu 12 Nov' })
}

/** Let any request the last event started reach the fetch mock, so "nothing sent" means it. */
const settle = () => act(() => new Promise<void>((r) => setTimeout(r, 50)))

const ok = (answer: string | null) => () => json(200, detail(occurrence(), answer))
const radio = (group: HTMLElement, name: string) => within(group).getByRole('radio', { name })
const RSVP = '/meetings/3/occurrences/2026-11-12/rsvp'

describe("RsvpMeeting: Can't, clear, failures and the keyboard", () => {
  it("Can't opens the modal with no request; Send answer sends the trimmed reason", async () => {
    const group = renderControl({ answer: 'going' }, ok('cant'))
    pointerClick(radio(group, "Can't"))
    const dialog = await screen.findByRole('dialog', { name: "Can't make Weekly sync on Thu 12 Nov?" })
    await settle()
    expect(writes()).toHaveLength(0)
    const field = within(dialog).getByLabelText('Let the organizer know why (optional)')
    expect(field).toHaveAttribute('placeholder', 'For example: at work until 21:00')
    expect(within(dialog).getByText('0 / 300')).toBeInTheDocument()
    await waitFor(() => expect(document.activeElement).toBe(field))

    fireEvent.change(field, { target: { value: '  at work  ' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send answer' }))
    expect(await screen.findByText("Marked as can't make it")).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'cant', reason: 'at work' } }])
    expect(radio(group, "Can't")).toBeChecked()
  })

  it("the reason counts code points like the server: 300 emoji fit, the 301st is cut (R1 IN-05)", async () => {
    const group = renderControl({ answer: null }, ok('cant'))
    pointerClick(radio(group, "Can't"))
    const dialog = await screen.findByRole('dialog')
    const field = within(dialog).getByLabelText('Let the organizer know why (optional)')
    fireEvent.change(field, { target: { value: '🙂'.repeat(301) } })
    expect(field).toHaveValue('🙂'.repeat(300))
    expect(within(dialog).getByText('300 / 300')).toBeInTheDocument()
  })

  it("Send answer with only spaces sends Can't and clears the reason", async () => {
    const group = renderControl({ answer: null }, ok('cant'))
    pointerClick(radio(group, "Can't"))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Let the organizer know why (optional)'), {
      target: { value: '   ' },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send answer' }))
    await screen.findByText("Marked as can't make it")
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'cant', reason: null } }])
  })

  it.each([
    ['going', 'Going'],
    [null, null],
  ])('Keep my answer sends nothing and keeps the previous answer (%s)', async (answer, label) => {
    const group = renderControl({ answer }, ok('cant'))
    pointerClick(radio(group, "Can't"))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep my answer' }))
    await waitFor(() => expect(radio(group, "Can't")).not.toBeChecked())
    if (label) expect(radio(group, label)).toBeChecked()
    else for (const name of ['Going', 'Maybe', "Can't"]) expect(radio(group, name)).not.toBeChecked()
    await settle()
    expect(writes()).toHaveLength(0)
  })

  it("Can't again from Can't does nothing; Edit reason reopens the modal with the saved reason", async () => {
    const group = renderControl({ answer: 'cant', reason: 'on a train' }, ok('cant'))
    pointerClick(radio(group, "Can't"))
    await settle()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(writes()).toHaveLength(0)
    expect(screen.getByText('Your reason: on a train')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Edit reason' }))
    const dialog = await screen.findByRole('dialog', { name: "Can't make Weekly sync on Thu 12 Nov?" })
    const field = within(dialog).getByLabelText('Let the organizer know why (optional)')
    expect(field).toHaveValue('on a train')
    fireEvent.change(field, { target: { value: 'on a plane' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send answer' }))
    await screen.findByText("Marked as can't make it")
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'cant', reason: 'on a plane' } }])
  })

  it('Maybe over a saved reason sends no reason key and still shows the reason after the save (R1 WR-01)', async () => {
    const group = renderControl({ answer: 'cant', reason: 'on a train' }, ok('maybe'))
    pointerClick(radio(group, 'Maybe'))
    expect(await screen.findByText('Marked as maybe')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'maybe' } }])
    expect(screen.getByText('Your reason: on a train')).toBeInTheDocument()
  })

  it('Edit reason only on Can\'t, Clear my answer only when answered', () => {
    renderControl({ answer: 'going' }, ok('going'))
    expect(screen.queryByRole('button', { name: 'Edit reason' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Clear my answer' })).toBeInTheDocument()
  })

  it('no extras at all without an answer', () => {
    renderControl({ answer: null }, ok(null))
    expect(screen.queryByRole('button', { name: 'Edit reason' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Clear my answer' })).toBeNull()
  })

  it('Clear my answer sends DELETE and toasts "Answer cleared"', async () => {
    const group = renderControl({ answer: 'maybe' }, ok(null))
    fireEvent.click(screen.getByRole('button', { name: 'Clear my answer' }))
    expect(await screen.findByText('Answer cleared')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'DELETE', path: RSVP, body: null }])
    for (const name of ['Going', 'Maybe', "Can't"]) expect(radio(group, name)).not.toBeChecked()
  })

  it('a 409 occurrence_past reverts to the saved answer and toasts its line', async () => {
    const group = renderControl({ answer: 'maybe' }, () =>
      json(409, { detail: 'raw', code: 'occurrence_past' }),
    )
    pointerClick(radio(group, 'Going'))
    expect(await screen.findByText("This meeting has started or its time has passed, so it can't be changed.")).toBeInTheDocument()
    expect(radio(group, 'Maybe')).toBeChecked()
    expect(radio(group, 'Going')).not.toBeChecked()
  })

  it("a network error on Send answer reverts and toasts the fallback", async () => {
    const group = renderControl({ answer: 'going' }, () => Promise.reject(new TypeError('Failed to fetch')))
    pointerClick(radio(group, "Can't"))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send answer' }))
    expect(
      await screen.findByText("Couldn't save your answer. Check your connection and try again."),
    ).toBeInTheDocument()
    expect(radio(group, 'Going')).toBeChecked()
  })

  // The browser's arrow keys move the focus and select the next radio with a click that no
  // pointer press came before (what React's onChange hears).
  const arrowTo = (from: HTMLElement, to: HTMLElement) => {
    fireEvent.keyDown(from, { key: 'ArrowRight' })
    to.focus()
    fireEvent.click(to)
  }

  it('arrowing through the group sends nothing; Space sends one PUT for the focused option', async () => {
    const group = renderControl({ answer: 'going' }, ok('maybe'))
    radio(group, 'Going').focus()
    arrowTo(radio(group, 'Going'), radio(group, 'Maybe'))
    arrowTo(radio(group, 'Maybe'), radio(group, "Can't"))
    arrowTo(radio(group, "Can't"), radio(group, 'Going'))
    arrowTo(radio(group, 'Going'), radio(group, 'Maybe'))
    await settle()
    expect(writes()).toHaveLength(0)
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(radio(group, 'Maybe')).toBeChecked()

    fireEvent.keyDown(radio(group, 'Maybe'), { key: ' ' })
    expect(await screen.findByText('Marked as maybe')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'maybe' } }])
  })

  it('leaving the group after arrowing sends one PUT', async () => {
    const group = renderControl({ answer: null }, ok('going'))
    radio(group, 'Going').focus()
    arrowTo(radio(group, 'Going'), radio(group, 'Maybe'))
    arrowTo(radio(group, 'Maybe'), radio(group, 'Going'))
    await settle()
    expect(writes()).toHaveLength(0)
    fireEvent.focusOut(radio(group, 'Going'), { relatedTarget: document.body })
    expect(await screen.findByText("You're going")).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'PUT', path: RSVP, body: { response: 'going', reason: null } }])
  })

  it("arrowing onto Can't and pressing Enter opens the modal, still with no request", async () => {
    const group = renderControl({ answer: 'going' }, ok('cant'))
    radio(group, 'Going').focus()
    arrowTo(radio(group, 'Going'), radio(group, 'Maybe'))
    arrowTo(radio(group, 'Maybe'), radio(group, "Can't"))
    fireEvent.keyDown(radio(group, "Can't"), { key: 'Enter' })
    expect(await screen.findByRole('dialog', { name: "Can't make Weekly sync on Thu 12 Nov?" })).toBeInTheDocument()
    await settle()
    expect(writes()).toHaveLength(0)
  })

  it('a click sends exactly one PUT', async () => {
    const group = renderControl({ answer: null }, ok('maybe'))
    pointerClick(radio(group, 'Maybe'))
    expect(await screen.findByText('Marked as maybe')).toBeInTheDocument()
    await settle()
    expect(writes()).toHaveLength(1)
  })
})

