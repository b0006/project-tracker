import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
import { MeetingAnswer } from './RsvpControl'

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
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 1 },
  notes_path: null,
  doc_path: null,
  is_attendee: true,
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
      body: { response: 'going' },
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

  it('Maybe from a row sends only the response: the list carries no reason to re-send', async () => {
    renderRows(() => [occurrence({ my_rsvp: 'going' })], () => json(200, detail(occurrence(), 'maybe')))
    const group = await screen.findByRole('radiogroup')
    pointerClick(within(group).getByRole('radio', { name: 'Maybe' }))
    expect(await screen.findByText('Marked as maybe')).toBeInTheDocument()
    expect(writes()).toEqual([
      { method: 'PUT', path: '/meetings/3/occurrences/2026-11-12/rsvp', body: { response: 'maybe' } },
    ])
  })

  it('a lead who is not invited sees "Not invited" instead of the group', async () => {
    renderRows(() => [occurrence({ is_attendee: false })], () => json(500, {}), true)
    expect(await screen.findByText('Not invited')).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup')).toBeNull()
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
