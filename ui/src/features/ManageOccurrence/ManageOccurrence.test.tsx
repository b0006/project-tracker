import { configureStore } from '@reduxjs/toolkit'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeetingOccurrenceDetail } from '@/entities/Meeting'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CreateNotesButton, ManageOccurrence, RestoreOccurrenceButton } from './index'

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

// AntD Modal and confirm tests take a second or more each once the whole suite runs.
vi.setConfig({ testTimeout: 15_000 })

// Every case passes explicit zones (the lead's `viewerZone`, the meeting's `tz`) and a frozen
// clock; nothing reads the host zone (Pitfall 10).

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

const LEAD = {
  id: 1,
  username: 'lead',
  name: 'Lena Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  timezone: 'Europe/Moscow',
  timezone_is_default: false,
} as User

const NOW = Date.parse('2026-11-09T09:00:00Z') // Mon 9 Nov 2026

const occurrence = (over: Partial<MeetingOccurrenceDetail> = {}): MeetingOccurrenceDetail => ({
  meeting_id: 3,
  occurrence_date: '2026-11-12',
  start: '2026-11-12T17:00:00Z',
  end: '2026-11-12T18:00:00Z',
  start_local: '2026-11-12T20:00',
  tz: 'Europe/Moscow',
  title: 'Weekly sync',
  kind: 'sync',
  recurrence: 'weekly',
  until_date: null,
  duration_min: 60,
  call_url: null,
  status: 'scheduled',
  moved_from: null,
  my_rsvp: null,
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 0 },
  notes_path: null,
  doc_path: null,
  is_attendee: true,
  series_cancelled: false,
  agenda_md: '',
  audience: 'team',
  attendees: [],
  organizer: { id: 1, name: 'Lena Lead', username: 'lead', avatar_color: null },
  revision: 2,
  cancelled_at: null,
  cancelled_by: null,
  ...over,
})

interface Sent {
  method: string
  path: string
  body: unknown
}
const fetchMock = vi.fn()
const sent: Sent[] = []
const writes = () => sent.filter((r) => r.method !== 'GET')
let writeAnswer: (r: Sent) => Response | null = () => null

beforeEach(() => {
  fetchMock.mockReset()
  sent.length = 0
  writeAnswer = () => null
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

const renderWith = (ui: React.ReactNode) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(LEAD))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const record = { method: req.method, path, body: text ? JSON.parse(text) : null }
    sent.push(record)
    const answer = writeAnswer(record)
    if (answer) return answer
    if (req.method === 'DELETE') return new Response(null, { status: 204 })
    return json(200, occurrence())
  })
  const dispatch = vi.spyOn(store, 'dispatch')
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>{ui}</App>
      </MemoryRouter>
    </Provider>,
  )
  return { store, dispatch }
}

const manage = (
  occ: MeetingOccurrenceDetail,
  opts: { viewerZone?: string; now?: number; onEditSeries?: (id: number) => void } = {},
) =>
  renderWith(
    <ManageOccurrence
      occurrence={occ}
      viewerZone={opts.viewerZone ?? 'Europe/Moscow'}
      now={opts.now ?? NOW}
      onEditSeries={opts.onEditSeries}
    />,
  )

/** The first button with this name (the Manage one; a closing confirm may repeat a label). */
const button = (name: string) => screen.getAllByRole('button', { name })[0]
const labels = () => screen.getAllByRole('button').map((b) => b.textContent)
const dialog = () => screen.getByRole('dialog')
const field = (label: string) => within(dialog()).getByLabelText(label)
const fieldError = (label: string) =>
  field(label).closest('.ant-form-item')?.querySelector('.ant-form-item-explain-error')?.textContent ?? null
/** The newest confirm's button (a closing one may still be in the document). */
const confirmButton = async (name: string) => {
  const found = await screen.findAllByRole('button', { name })
  return found[found.length - 1]
}

describe('ManageOccurrence: what the lead sees', () => {
  it('a future occurrence: Edit series, Move, Skip and Cancel meeting, stacked block below sm', () => {
    manage(occurrence())
    expect(labels()).toEqual(['Edit series', 'Move this occurrence', 'Skip this occurrence', 'Cancel meeting'])
    for (const b of screen.getAllByRole('button')) expect(b).toHaveClass('ant-btn-block')
    expect(button('Skip this occurrence')).toHaveClass('ant-btn-dangerous')
    expect(button('Cancel meeting')).toHaveClass('ant-btn-dangerous')
  })

  it('a skipped occurrence shows Restore instead of Skip; a moved one shows Restore and Skip (R2 WR-04)', () => {
    manage(occurrence({ status: 'skipped' }))
    expect(labels()).toEqual(['Edit series', 'Move this occurrence', 'Restore this occurrence', 'Cancel meeting'])
    cleanup()
    manage(occurrence({ status: 'moved', moved_from: '2026-11-11T17:00:00Z' }))
    expect(labels()).toEqual([
      'Edit series',
      'Move this occurrence',
      'Restore this occurrence',
      'Skip this occurrence',
      'Cancel meeting',
    ])
  })

  it('a started or past occurrence has no Move, Skip or Restore', () => {
    manage(occurrence({ status: 'moved', moved_from: '2026-11-12T17:00:00Z' }), {
      now: Date.parse('2026-11-12T17:30:00Z'),
    })
    expect(labels()).toEqual(['Edit series', 'Cancel meeting'])
  })

  it('a moved occurrence whose original start has passed offers Move and Skip but no Restore (R1, R2 WR-04)', async () => {
    // Moved from Mon 9 Nov 08:00Z (passed at NOW, 09:00Z) to Thu 12 Nov.
    manage(occurrence({ status: 'moved', moved_from: '2026-11-09T08:00:00Z' }))
    expect(labels()).toEqual(['Edit series', 'Move this occurrence', 'Skip this occurrence', 'Cancel meeting'])
    fireEvent.click(button('Skip this occurrence'))
    fireEvent.click(await confirmButton('Skip occurrence'))
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0].body).toEqual({ action: 'skip' })
  })

  it('a skipped move whose original start has passed but whose moved start is ahead offers Move and Restore (R3 WR-01)', () => {
    // The server keeps the moved time on the skip: `start` is the moved Thu 12 Nov, `moved_from`
    // is null on a skipped occurrence, and the original Mon 9 Nov 08:00Z has passed at NOW.
    manage(occurrence({ status: 'skipped' }))
    expect(labels()).toEqual(['Edit series', 'Move this occurrence', 'Restore this occurrence', 'Cancel meeting'])
    cleanup()
    // Once that (moved) start has passed: nothing to change, no Restore.
    manage(occurrence({ status: 'skipped' }), { now: Date.parse('2026-11-12T17:05:00Z') })
    expect(labels()).toEqual(['Edit series', 'Cancel meeting'])
  })

  it('a cancelled series shows nothing here', () => {
    manage(occurrence({ status: 'cancelled', cancelled_at: '2026-11-05T10:00:00Z' }))
    expect(screen.queryAllByRole('button')).toHaveLength(0)
  })

  it('Edit series goes up with the meeting id', () => {
    const onEditSeries = vi.fn()
    manage(occurrence(), { onEditSeries })
    fireEvent.click(button('Edit series'))
    expect(onEditSeries).toHaveBeenCalledWith(3)
  })
})

describe('ManageOccurrence: Skip, Restore and Cancel', () => {
  it('Skip asks first; Keep it sends nothing; Skip occurrence sends the skip and toasts', async () => {
    manage(occurrence())
    fireEvent.click(button('Skip this occurrence'))
    expect((await screen.findAllByText('Skip Weekly sync on Thu 12 Nov?')).length).toBeGreaterThan(0)
    fireEvent.click(await confirmButton('Keep it'))
    expect(writes()).toHaveLength(0)

    fireEvent.click(button('Skip this occurrence'))
    const ok = await confirmButton('Skip occurrence')
    expect(ok).toHaveClass('ant-btn-dangerous')
    fireEvent.click(ok)
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toEqual({
      method: 'PUT',
      path: '/meetings/3/occurrences/2026-11-12/exception',
      body: { action: 'skip' },
    })
    expect(await screen.findByText('Occurrence skipped. Attendees get a notice in a minute.')).toBeInTheDocument()
  })

  it('the skip confirm of a moved occurrence says Restore brings it back at the moved time (R3 WR-01)', async () => {
    manage(occurrence({ status: 'moved', moved_from: '2026-11-11T17:00:00Z' }))
    fireEvent.click(button('Skip this occurrence'))
    expect(
      (
        await screen.findAllByText(
          'Attendees get a notice that this one is off. The rest of the series stays, and you can restore it before it starts. Restore brings it back at Thu 12 Nov 20:00.',
        )
      ).length,
    ).toBeGreaterThan(0)
    cleanup()
    manage(occurrence())
    fireEvent.click(button('Skip this occurrence'))
    expect(
      (
        await screen.findAllByText(
          'Attendees get a notice that this one is off. The rest of the series stays, and you can restore it before it starts.',
        )
      ).length,
    ).toBeGreaterThan(0)
    expect(screen.queryByText(/Restore brings it back/)).toBeNull()
  })

  it('a refused skip still closes the confirm, toasts and refetches the occurrence', async () => {
    writeAnswer = () => json(409, { detail: 'over', code: 'occurrence_past' })
    const { dispatch } = manage(occurrence())
    fireEvent.click(button('Skip this occurrence'))
    fireEvent.click(await confirmButton('Skip occurrence'))
    expect(await screen.findByText("This meeting has started or its time has passed, so it can't be changed.")).toBeInTheDocument()
    // onOk resolved, so the confirm closed (a rejected one would keep it open).
    await waitFor(() => expect(screen.queryAllByRole('button', { name: 'Skip occurrence' })).toHaveLength(0))
    expect(
      dispatch.mock.calls.some(([action]) => (action as { type?: string }).type?.includes('invalidateTags')),
    ).toBe(true)
  })

  it('Restore sends the DELETE with no confirm and toasts', async () => {
    manage(occurrence({ status: 'skipped' }))
    fireEvent.click(button('Restore this occurrence'))
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toMatchObject({ method: 'DELETE', path: '/meetings/3/occurrences/2026-11-12/exception' })
    expect(await screen.findByText('Occurrence restored.')).toBeInTheDocument()
  })

  it('a Restore refused as a collision says so (no time to pick) and refetches', async () => {
    writeAnswer = () =>
      json(422, { detail: 'taken', code: 'invalid_occurrence_move', reason: 'collision' })
    const { dispatch } = manage(occurrence({ status: 'skipped' }))
    fireEvent.click(button('Restore this occurrence'))
    expect(
      await screen.findByText(
        "Another occurrence now starts at that time, so this one can't be restored. Move it instead.",
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Pick a different time/)).toBeNull()
    expect(
      dispatch.mock.calls.some(([action]) => (action as { type?: string }).type?.includes('invalidateTags')),
    ).toBe(true)
  })

  it('RestoreOccurrenceButton on its own (the skipped Alert) does the same', async () => {
    renderWith(<RestoreOccurrenceButton occurrence={occurrence({ status: 'skipped' })} />)
    fireEvent.click(button('Restore this occurrence'))
    expect(await screen.findByText('Occurrence restored.')).toBeInTheDocument()
    expect(writes()).toHaveLength(1)
  })

  it('Cancel meeting asks with Keep meeting; OK posts the cancel and toasts', async () => {
    manage(occurrence())
    fireEvent.click(button('Cancel meeting'))
    expect((await screen.findAllByText('Cancel Weekly sync?')).length).toBeGreaterThan(0)
    expect(
      screen.getAllByText(
        "Every upcoming occurrence is called off, and attendees get a notice. The meeting stays in history, and calendars show it as cancelled. This can't be undone.",
      ).length,
    ).toBeGreaterThan(0)
    fireEvent.click(await confirmButton('Keep meeting'))
    expect(writes()).toHaveLength(0)

    fireEvent.click(button('Cancel meeting'))
    const ok = await confirmButton('Cancel meeting')
    expect(ok).toHaveClass('ant-btn-dangerous')
    fireEvent.click(ok)
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toMatchObject({ method: 'POST', path: '/meetings/3/cancel' })
    expect(await screen.findByText('Meeting cancelled. Attendees get a notice in a minute.')).toBeInTheDocument()
  })
})

describe('MoveOccurrenceModal', () => {
  it("is prefilled with the occurrence's wall time in the meeting zone and previews both zones", async () => {
    manage(occurrence(), { viewerZone: 'Asia/Yekaterinburg' })
    fireEvent.click(button('Move this occurrence'))
    expect(await screen.findByText('Move Weekly sync on Thu 12 Nov')).toBeInTheDocument()
    expect(screen.getByText('Only this one moves. Attendees get a notice.')).toBeInTheDocument()
    expect(field('Date')).toHaveValue('2026-11-12')
    expect(field('Start time')).toHaveValue('20:00')
    expect(screen.getByText('In Moscow time')).toBeInTheDocument()
    expect(within(dialog()).getByTestId('move-preview')).toHaveTextContent(
      'New time: Thu 12 Nov 20:00 MSK. Your time: Thu 12 Nov 22:00',
    )
    fireEvent.change(field('Date'), { target: { value: '2026-11-13' } })
    await waitFor(() =>
      expect(within(dialog()).getByTestId('move-preview')).toHaveTextContent(
        'New time: Fri 13 Nov 20:00 MSK. Your time: Fri 13 Nov 22:00',
      ),
    )
  })

  it('a lead in the meeting zone gets no Your time sentence', async () => {
    manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    expect(within(dialog()).getByTestId('move-preview')).toHaveTextContent(/^New time: Thu 12 Nov 20:00 MSK\.$/)
  })

  it('a move to 02:30 on a spring-forward night previews the time the server stores (03:30, A1)', async () => {
    const berlin = occurrence({
      tz: 'Europe/Berlin',
      occurrence_date: '2027-03-27',
      start: '2027-03-27T19:00:00Z',
      end: '2027-03-27T20:00:00Z',
      start_local: '2027-03-27T20:00',
    })
    manage(berlin, { viewerZone: 'Europe/Berlin' })
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText(/^Move Weekly sync on Sat 27 Mar 2027$/)
    fireEvent.change(field('Date'), { target: { value: '2027-03-28' } })
    fireEvent.change(field('Start time'), { target: { value: '02:30' } })
    await waitFor(() =>
      expect(within(dialog()).getByTestId('move-preview')).toHaveTextContent('New time: Sun 28 Mar 2027 03:30 Berlin.'),
    )
  })

  it('Keep current time sends nothing; Move occurrence sends the move and toasts', async () => {
    writeAnswer = (r) =>
      r.method === 'PUT'
        ? json(200, occurrence({ status: 'moved', start: '2026-11-13T17:00:00Z', end: '2026-11-13T18:00:00Z' }))
        : null
    manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Keep current time' }))
    await waitFor(() => expect(screen.queryByText('Move Weekly sync on Thu 12 Nov')).toBeNull())
    expect(writes()).toHaveLength(0)

    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.change(field('Date'), { target: { value: '2026-11-13' } })
    const move = within(dialog()).getByRole('button', { name: 'Move occurrence' })
    fireEvent.click(move)
    fireEvent.click(move)
    expect(await screen.findByText('Moved to Fri 13 Nov 20:00. Attendees get a notice in a minute.')).toBeInTheDocument()
    expect(writes()).toEqual([
      {
        method: 'PUT',
        path: '/meetings/3/occurrences/2026-11-12/exception',
        body: { action: 'move', start_local: '2026-11-13T20:00', duration_min: 60 },
      },
    ])
  })

  it('invalid_occurrence_move lands under Start time and keeps the modal', async () => {
    writeAnswer = () => json(422, { detail: 'taken', code: 'invalid_occurrence_move' })
    manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.change(field('Start time'), { target: { value: '21:00' } })
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() =>
      expect(fieldError('Start time')).toBe(
        'Another occurrence of this meeting already starts then. Pick a different time.',
      ),
    )
    expect(screen.getByText('Move Weekly sync on Thu 12 Nov')).toBeInTheDocument()
  })

  it.each([
    ['past', 'That time has passed. Pick a later one.'],
    // R2 IN-04: the server takes dates up to 2100-01-01 inclusive.
    ['malformed', "That date or time can't be used. Pick a date up to 1 Jan 2100 and a time like 20:00."],
    ['collision', 'Another occurrence of this meeting already starts then. Pick a different time.'],
  ])('a refused move with reason %s says why under Start time (R1 WR-04)', async (reason, line) => {
    writeAnswer = () => json(422, { detail: 'no', code: 'invalid_occurrence_move', reason })
    manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() => expect(fieldError('Start time')).toBe(line))
    expect(screen.getByText('Move Weekly sync on Thu 12 Nov')).toBeInTheDocument()
  })

  it('a start before now is refused on the client and nothing is sent (R1 WR-04)', async () => {
    manage(occurrence()) // now: Mon 9 Nov, 12:00 in Moscow
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.change(field('Date'), { target: { value: '2026-11-09' } })
    fireEvent.change(field('Start time'), { target: { value: '11:30' } })
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() => expect(fieldError('Start time')).toBe('That time has passed. Pick a later one.'))
    expect(writes()).toHaveLength(0)
    // Later the same day is fine.
    fireEvent.change(field('Start time'), { target: { value: '12:30' } })
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0].body).toEqual({ action: 'move', start_local: '2026-11-09T12:30', duration_min: 60 })
  })

  it('a zone this browser does not know: a warning, no client past check, and the server decides (R2 WR-02)', async () => {
    const real = Intl.DateTimeFormat.prototype.resolvedOptions
    vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
      this: Intl.DateTimeFormat,
    ) {
      return { ...real.call(this), timeZone: 'Asia/Yekaterinburg' }
    })
    // Now: Mon 9 Nov 09:00Z, 14:00 in a Yekaterinburg browser. 13:00 that day is past in the
    // browser's zone but may be ahead in the organizer's (a zone west of it).
    manage(occurrence({ tz: 'Mars/Olympus' }), { viewerZone: 'Asia/Yekaterinburg' })
    fireEvent.click(button('Move this occurrence'))
    await screen.findByRole('dialog')
    expect(
      within(dialog()).getByText(
        "This browser doesn't know the time zone Mars/Olympus, so the preview shows the time as typed. The server checks the time.",
      ),
    ).toBeInTheDocument()
    fireEvent.change(field('Date'), { target: { value: '2026-11-09' } })
    fireEvent.change(field('Start time'), { target: { value: '13:00' } })
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0].body).toEqual({ action: 'move', start_local: '2026-11-09T13:00', duration_min: 60 })
  })

  it('a zone this browser does not know: the preview repeats the typed time with the meeting zone name, no Your time (R3 IN-04)', async () => {
    const real = Intl.DateTimeFormat.prototype.resolvedOptions
    vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
      this: Intl.DateTimeFormat,
    ) {
      return { ...real.call(this), timeZone: 'Asia/Yekaterinburg' }
    })
    manage(occurrence({ tz: 'Mars/Olympus' }), { viewerZone: 'Asia/Yekaterinburg' })
    fireEvent.click(button('Move this occurrence'))
    await screen.findByRole('dialog')
    fireEvent.change(field('Date'), { target: { value: '2026-11-13' } })
    fireEvent.change(field('Start time'), { target: { value: '13:00' } })
    await waitFor(() =>
      expect(screen.getByTestId('move-preview')).toHaveTextContent('New time: Fri 13 Nov 13:00 (Mars/Olympus, as typed).'),
    )
    expect(screen.getByTestId('move-preview').textContent).not.toMatch(/Your time|YEKT|GMT/)
  })

  it('a zone this browser knows shows no zone warning', async () => {
    manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByRole('dialog')
    expect(within(dialog()).queryByText(/doesn't know the time zone/)).toBeNull()
  })

  it("prefills the server's organizer wall time, even when this browser does not know the zone (R1 WR-03)", async () => {
    const real = Intl.DateTimeFormat.prototype.resolvedOptions
    vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
      this: Intl.DateTimeFormat,
    ) {
      return { ...real.call(this), timeZone: 'Asia/Yekaterinburg' }
    })
    // A zone this browser's Intl cannot format: it would read 17:00Z as Yekaterinburg's 22:00.
    manage(occurrence({ tz: 'Mars/Olympus' }), { viewerZone: 'Asia/Yekaterinburg' })
    fireEvent.click(button('Move this occurrence'))
    await screen.findByRole('dialog')
    expect(field('Date')).toHaveValue('2026-11-12')
    expect(field('Start time')).toHaveValue('20:00')
  })

  it.each([
    ['occurrence_past', "This meeting has started or its time has passed, so it can't be changed."],
    ['meeting_cancelled', "This meeting is cancelled, so it can't be changed."],
    ['unknown_occurrence', "That meeting doesn't happen on that date. Reload to see the current schedule."],
  ])('%s closes the modal with the toast and refetches', async (code, line) => {
    writeAnswer = () => json(code === 'unknown_occurrence' ? 422 : 409, { detail: 'no', code })
    const { dispatch } = manage(occurrence())
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    expect(await screen.findByText(line)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('Move Weekly sync on Thu 12 Nov')).toBeNull())
    expect(
      dispatch.mock.calls.some(([action]) => (action as { type?: string }).type?.includes('invalidateTags')),
    ).toBe(true)
  })

  it('Custom duration is checked: 4 minutes is refused and nothing is sent', async () => {
    manage(occurrence({ duration_min: 75 }))
    fireEvent.click(button('Move this occurrence'))
    await screen.findByText('Move Weekly sync on Thu 12 Nov')
    // 75 is not a preset: the modal opens on Custom with the minutes.
    expect(field('Minutes')).toHaveValue('75')
    fireEvent.change(field('Minutes'), { target: { value: '4' } })
    fireEvent.click(within(dialog()).getByRole('button', { name: 'Move occurrence' }))
    await waitFor(() => expect(fieldError('Minutes')).toBe('Use 5 to 480 minutes.'))
    expect(writes()).toHaveLength(0)
  })
})

describe('CreateNotesButton', () => {
  it('a new page: loading while in flight, then Notes page {path} is ready.', async () => {
    writeAnswer = (r) =>
      r.method === 'POST' ? json(200, { created: true, notes_path: 'meetings/2026-11-12-sync' }) : null
    renderWith(<CreateNotesButton occurrence={occurrence()} />)
    expect(screen.getByText('Makes a Docs page for this meeting from the notes template.')).toBeInTheDocument()
    const create = button('Create notes')
    fireEvent.click(create)
    fireEvent.click(create)
    expect(await screen.findByText('Notes page meetings/2026-11-12-sync is ready.')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'POST', path: '/meetings/3/occurrences/2026-11-12/notes', body: null }])
  })

  it('an existing page is linked: A notes page already existed at {path}.', async () => {
    writeAnswer = (r) =>
      r.method === 'POST' ? json(200, { created: false, notes_path: 'meetings/2026-11-12-sync' }) : null
    renderWith(<CreateNotesButton occurrence={occurrence()} />)
    fireEvent.click(button('Create notes'))
    expect(
      await screen.findByText("A notes page already existed at meetings/2026-11-12-sync. It's linked now."),
    ).toBeInTheDocument()
  })

  it('notes_template_missing toasts the template copy', async () => {
    writeAnswer = () => json(409, { detail: 'missing', code: 'notes_template_missing' })
    renderWith(<CreateNotesButton occurrence={occurrence()} />)
    fireEvent.click(button('Create notes'))
    expect(
      await screen.findByText(
        'The notes template (the Docs page meetings/template) is missing. Create it in Docs, then try again.',
      ),
    ).toBeInTheDocument()
  })
})
