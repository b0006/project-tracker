import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import type { MeetingSeries } from '@/entities/Meeting'
import { MeetingFormDrawer, type MeetingFormDrawerProps } from './index'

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
import {
  createDefaults,
  formValuesOf,
  orphanedNotice,
  previewLine,
  rekeyChanged,
  toPatchBody,
  validateMeeting,
  type MeetingFormValues,
} from './meetingForm'

// AntD Drawer, Select and Modal tests take a second or more each once the whole suite runs.
vi.setConfig({ testTimeout: 15_000 })

// Every case passes explicit zones (`me.timezone`, the meeting's `tz`) and a frozen clock; nothing
// reads the host zone (Pitfall 10).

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

const lead = (timezone: string, over: Partial<User> = {}): User =>
  ({
    id: 1,
    username: 'lead',
    name: 'Lena Lead',
    role: 'lead',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone,
    timezone_is_default: false,
    ...over,
  }) as User

const ZONES = {
  team_timezone: 'Europe/Moscow',
  zones: ['America/New_York', 'Asia/Yekaterinburg', 'Europe/Berlin', 'Europe/Moscow', 'UTC'].map(
    (name) => ({ name, utc_offset_minutes: 0 }),
  ),
}

interface Sent {
  method: string
  path: string
  body: unknown
}

const fetchMock = vi.fn()
const sent: Sent[] = []
const writes = () => sent.filter((r) => r.method !== 'GET')
// The answer to a write (`POST /meetings`, `PATCH /meetings/{id}`); null falls to the default.
let writeAnswer: (r: Sent) => Response | Promise<Response> | null = () => null
// The answer to `GET /meetings/{id}` (edit mode); null falls to the 404.
let seriesAnswer: (path: string) => unknown = () => null
let users: unknown[] = []

beforeEach(() => {
  fetchMock.mockReset()
  sent.length = 0
  writeAnswer = () => null
  seriesAnswer = () => null
  users = []
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  clearAccessToken()
})

/** Freeze `Date` only (AntD's own timers stay real). */
const freeze = (iso: string) => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(iso))
}

const renderForm = (user: User, props: Partial<MeetingFormDrawerProps> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const record: Sent = { method: req.method, path, body: text ? JSON.parse(text) : null }
    sent.push(record)
    if (req.method !== 'GET') {
      const answer = await writeAnswer(record)
      if (answer) return answer
      return json(201, { id: 9 })
    }
    if (path === '/meta/timezones') return json(200, ZONES)
    if (path === '/users') return json(200, users)
    const series = seriesAnswer(path)
    if (series) return json(200, series)
    if (path === '/docs/tree') return json(200, { pages: [] })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const onClose = vi.fn()
  const onSaved = vi.fn()
  const view = render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <MeetingFormDrawer open mode="create" onClose={onClose} onSaved={onSaved} {...props} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { ...view, onClose, onSaved, store }
}

const drawer = () => document.querySelector('.ant-drawer') as HTMLElement
const type = (label: string, value: string) =>
  fireEvent.change(within(drawer()).getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(within(drawer()).getByRole('button', { name }))
/** The Form.Item around a field, found by its label. */
const field = (label: string) =>
  within(drawer()).getByLabelText(label).closest('.ant-form-item') as HTMLElement
const fieldError = (label: string) =>
  field(label).querySelector('.ant-form-item-explain-error')?.textContent ?? null
const fieldWarning = (label: string) =>
  field(label).querySelector('.ant-form-item-explain-warning')?.textContent ?? null
/** A single Select's shown value. */
const shown = (label: string) =>
  field(label).querySelector('.ant-select-content')?.getAttribute('title') ?? null
/** Open a Select by its label and click the option with this text. */
const pick = async (label: string, option: string) => {
  fireEvent.mouseDown(within(drawer()).getByLabelText(label))
  let found: Element | undefined
  await waitFor(() => {
    found = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => !o.closest('.ant-select-dropdown-hidden') && o.textContent?.startsWith(option),
    )
    expect(found).toBeDefined()
  })
  fireEvent.click(found as HTMLElement)
}
const radio = (name: string) => within(drawer()).getByRole('radio', { name })
const preview = () => screen.getByTestId('meeting-preview')
/** Fill the three required fields of a weekly sync. */
const fillSync = () => {
  type('Title', 'Weekly sync')
  type('Date', '2026-11-12')
  type('Start time', '20:00')
}

const person = (id: number, name: string, username: string, over: Record<string, unknown> = {}) => ({
  id,
  name,
  username,
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  timezone: 'Europe/Moscow',
  timezone_is_default: true,
  ...over,
})
const TEAM = [
  person(1, 'Lena Lead', 'lead', { role: 'lead' }),
  person(4, 'Max', 'max'),
  person(5, 'Olga Gone', 'olga', { is_active: false }),
]

const SERIES: MeetingSeries = {
  id: 7,
  title: 'Weekly sync',
  kind: 'sync',
  tz: 'Europe/Moscow',
  start_local: '2026-11-12T20:00',
  duration_min: 60,
  recurrence: 'weekly',
  until_date: null,
  audience: 'team',
  attendees: [],
  call_url: 'https://meet.example.com/sync',
  agenda_md: '',
  doc_path: null,
  organizer: { id: 1, name: 'Lena Lead', username: 'lead', avatar_color: null },
  revision: 4,
  cancelled_at: null,
  cancelled_by: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  next_occurrences: [],
}

describe('MeetingFormDrawer', () => {
  it('tracer: a Moscow lead creates a weekly sync with one POST of the wall time as typed', async () => {
    freeze('2026-11-09T09:00:00Z')
    const { onClose, onSaved } = renderForm(lead('Europe/Moscow'))

    expect(await screen.findByText('New meeting')).toBeInTheDocument()
    type('Title', '  Weekly sync ')
    type('Date', '2026-11-12')
    type('Start time', '20:00')
    press('Create meeting')

    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toEqual({
      method: 'POST',
      path: '/meetings',
      body: {
        title: 'Weekly sync',
        kind: 'sync',
        tz: 'Europe/Moscow',
        start_local: '2026-11-12T20:00',
        duration_min: 60,
        recurrence: 'weekly',
        audience: 'team',
      },
    })
    expect(
      await screen.findByText('Meeting created. Attendees get a notice in a minute.'),
    ).toBeInTheDocument()
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

const NOW = Date.parse('2026-11-09T09:00:00Z') // Mon 9 Nov 2026
const weekly = (over: Partial<MeetingFormValues> = {}): MeetingFormValues => ({
  ...createDefaults('Europe/Moscow'),
  title: 'Weekly sync',
  date: '2026-11-12',
  time: '20:00',
  ...over,
})

describe('meetingForm: previewLine (D-17, U24)', () => {
  const moscow = { leadZone: 'Europe/Moscow', now: NOW }
  it.each<[string, Partial<MeetingFormValues>, string]>([
    ['weekly', {}, 'Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov'],
    ['every 2 weeks', { recurrence: 'biweekly' }, 'Every 2 weeks on Thu 20:00 MSK · next: Thu 12 Nov, Thu 26 Nov'],
    ['once', { recurrence: 'once' }, 'Once · Thu 12 Nov 20:00 MSK'],
    ['an end', { until_date: '2026-12-17' }, 'Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov · until Thu 17 Dec'],
    ['the last one', { until_date: '2026-11-15' }, 'Every Thu 20:00 MSK · next: Thu 12 Nov (last one)'],
    ['a past start (the next dates from today)', { date: '2026-11-05' }, 'Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov'],
    ['next year', { date: '2027-01-07' }, 'Every Thu 20:00 MSK · next: Thu 7 Jan 2027, Thu 14 Jan 2027'],
    ['no date', { date: '' }, 'Pick a date and a start time to see when it happens.'],
    // R1 IN-03: a series that is over says so instead of listing nothing.
    ['an end already behind', { date: '2026-09-03', until_date: '2026-10-01' }, 'Every Thu 20:00 MSK · until Thu 1 Oct (ended)'],
    // R2 IN-05: an Ends before the first date is the field's error, not a series that ended.
    ['an end before the first date', { date: '2026-11-19', until_date: '2026-11-12' }, 'Every Thu 20:00 MSK · until Thu 12 Nov'],
    ['no time', { time: '' }, 'Pick a date and a start time to see when it happens.'],
  ])('%s', (_name, over, line) => {
    expect(previewLine(weekly(over), moscow)).toBe(line)
  })

  it("today's date whose time has passed is not next (R1 IN-03)", () => {
    // Thu 12 Nov, 23:00 in Moscow: today's 20:00 is over.
    const late = { leadZone: 'Europe/Moscow', now: Date.parse('2026-11-12T20:00:00Z') }
    expect(previewLine(weekly(), late)).toBe('Every Thu 20:00 MSK · next: Thu 19 Nov, Thu 26 Nov')
    expect(previewLine(weekly({ date: '2026-11-05' }), late)).toBe('Every Thu 20:00 MSK · next: Thu 19 Nov, Thu 26 Nov')
    // Ten minutes before the start, today still is.
    const early = { leadZone: 'Europe/Moscow', now: Date.parse('2026-11-12T16:50:00Z') }
    expect(previewLine(weekly(), early)).toBe('Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov')
    // The last date is today and already over: ended.
    expect(previewLine(weekly({ until_date: '2026-11-12' }), late)).toBe('Every Thu 20:00 MSK · until Thu 12 Nov (ended)')
  })

  it("adds For you when the lead's zone differs (Yekaterinburg lead, Moscow meeting)", () => {
    expect(previewLine(weekly(), { leadZone: 'Asia/Yekaterinburg', now: NOW })).toBe(
      'Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov. For you: Thu 22:00.',
    )
    // Minsk has Moscow's offset: the same wall clock, no second sentence (U5).
    expect(previewLine(weekly(), { leadZone: 'Europe/Minsk', now: NOW })).toBe(
      'Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov',
    )
  })

  it('a weekly 20:00 Berlin series reads Thu 20:00 Berlin on both sides of 2026-10-25', () => {
    const berlin = weekly({ tz: 'Europe/Berlin', date: '2026-10-22' })
    const before = { leadZone: 'Europe/Moscow', now: Date.parse('2026-10-20T09:00:00Z') }
    const after = { leadZone: 'Europe/Moscow', now: Date.parse('2026-10-27T09:00:00Z') }
    expect(previewLine(berlin, before)).toBe(
      'Every Thu 20:00 Berlin · next: Thu 22 Oct, Thu 29 Oct. For you: Thu 21:00.',
    )
    expect(previewLine(berlin, after)).toBe(
      'Every Thu 20:00 Berlin · next: Thu 29 Oct, Thu 5 Nov. For you: Thu 22:00.',
    )
  })

  it('a one-off at 02:30 on a spring-forward night previews the time the server stores (03:30, A1)', () => {
    const gap = weekly({ tz: 'Europe/Berlin', date: '2027-03-28', time: '02:30', recurrence: 'once' })
    expect(previewLine(gap, { leadZone: 'Europe/Berlin', now: NOW })).toBe('Once · Sun 28 Mar 2027 03:30 Berlin')
  })
})

describe('meetingForm: checks, patch bodies and the re-key rule', () => {
  it('validateMeeting mirrors the server limits', () => {
    expect(validateMeeting(weekly())).toEqual({})
    expect(validateMeeting(weekly({ title: '   ' })).title).toBe('Give the meeting a title.')
    expect(validateMeeting(weekly({ duration: 'custom', custom_min: 4 })).custom_min).toBe('Use 5 to 480 minutes.')
    expect(validateMeeting(weekly({ duration: 'custom', custom_min: 481 })).custom_min).toBe('Use 5 to 480 minutes.')
    expect(validateMeeting(weekly({ duration: 'custom', custom_min: 480 }))).toEqual({})
    expect(validateMeeting(weekly({ until_date: '2026-11-11' })).until_date).toBe(
      "The end date can't be before the first meeting.",
    )
    expect(validateMeeting(weekly({ audience: 'selected' })).attendee_ids).toBe('Pick at least one person.')
    const many = Array.from({ length: 51 }, (_, i) => i + 1)
    expect(validateMeeting(weekly({ audience: 'selected', attendee_ids: many })).attendee_ids).toBe(
      'Pick at most 50 people.',
    )
    expect(validateMeeting(weekly({ call_url: 'http://x' })).call_url).toBe(
      'Use a link that starts with https://, up to 500 characters.',
    )
    expect(validateMeeting(weekly({ call_url: `https://x.example/${'a'.repeat(490)}` })).call_url).toBeDefined()
    expect(validateMeeting(weekly({ agenda_md: 'a'.repeat(10_001) })).agenda_md).toBe(
      'The agenda can have up to 10,000 characters.',
    )
  })

  it('counts code points like the server, so emoji are one character each (R1 IN-05)', () => {
    // 120 emoji are 240 UTF-16 units: the server takes them.
    expect(validateMeeting(weekly({ title: '🙂'.repeat(120) })).title).toBeUndefined()
    expect(validateMeeting(weekly({ title: '🙂'.repeat(121) })).title).toBe(
      'Give the meeting a title of up to 120 characters.',
    )
    expect(validateMeeting(weekly({ agenda_md: '🙂'.repeat(10_000) })).agenda_md).toBeUndefined()
    expect(validateMeeting(weekly({ agenda_md: '🙂'.repeat(10_001) })).agenda_md).toBeDefined()
  })

  it('a title with a hidden character is refused like the server does, emoji flags and soft hyphens are not (R3 WR-05)', () => {
    const hidden = 'This title has a hidden character, often from pasted text. Retype the title to remove it.'
    for (const ch of [
      '\t',
      '\u2028',
      '\u061c',
      '\u200b',
      '\u200e',
      '\u200f',
      '\u202a',
      '\u202e',
      '\u2060',
      '\u2064',
      '\u2066',
      '\u2069',
      '\ufeff',
      '\ud800',
    ]) {
      expect(validateMeeting(weekly({ title: `Sy${ch}nc` })).title).toBe(hidden)
    }
    const england = '\u{1f3f4}\u{e0067}\u{e0062}\u{e0065}\u{e006e}\u{e0067}\u{e007f}'
    for (const title of [
      `Sync ${england}`,
      'co\u00adop',
      '\u{1f468}\u200d\u{1f469}\u200d\u{1f467} family',
      '\u0915\u200c\u0937',
      '\u2764\ufe0f',
    ]) {
      expect(validateMeeting(weekly({ title })).title).toBeUndefined()
    }
    // A BOM at either end is trimmed before sending, so only an inner one is refused.
    expect(validateMeeting(weekly({ title: '\ufeffSync' })).title).toBeUndefined()
  })

  it('toPatchBody sends only the changed fields plus the revision', () => {
    const loaded = formValuesOf(SERIES)
    expect(toPatchBody(loaded, SERIES)).toEqual({})
    expect(toPatchBody({ ...loaded, title: 'Sync' }, SERIES)).toEqual({ title: 'Sync', revision: 4 })
    expect(toPatchBody({ ...loaded, time: '21:00' }, SERIES)).toEqual({ start_local: '2026-11-12T21:00', revision: 4 })
    expect(toPatchBody({ ...loaded, call_url: '' }, SERIES)).toEqual({ call_url: null, revision: 4 })
    expect(toPatchBody({ ...loaded, audience: 'selected', attendee_ids: [4, 1] }, SERIES)).toEqual({
      audience: 'selected',
      attendee_ids: [1, 4],
      revision: 4,
    })
    expect(toPatchBody({ ...loaded, duration: 'custom', custom_min: 75 }, SERIES)).toEqual({
      duration_min: 75,
      revision: 4,
    })
    // Once over a stored end date sends until_date: null in the same PATCH (07-07).
    const ending = { ...SERIES, until_date: '2026-12-17' }
    expect(toPatchBody({ ...formValuesOf(ending), recurrence: 'once' }, ending)).toEqual({
      recurrence: 'once',
      until_date: null,
      revision: 4,
    })
    expect(toPatchBody({ ...formValuesOf(ending), until_date: '' }, ending)).toEqual({ until_date: null, revision: 4 })
  })

  it('rekeyChanged is true for the date, start time, zone or repeat only', () => {
    const loaded = formValuesOf(SERIES)
    expect(rekeyChanged(loaded, SERIES)).toBe(false)
    expect(rekeyChanged({ ...loaded, title: 'x', duration: 30 }, SERIES)).toBe(false)
    expect(rekeyChanged({ ...loaded, date: '2026-11-13' }, SERIES)).toBe(true)
    expect(rekeyChanged({ ...loaded, time: '19:00' }, SERIES)).toBe(true)
    expect(rekeyChanged({ ...loaded, tz: 'Europe/Berlin' }, SERIES)).toBe(true)
    expect(rekeyChanged({ ...loaded, recurrence: 'biweekly' }, SERIES)).toBe(true)
  })

  it('orphanedNotice leaves out zero parts', () => {
    expect(orphanedNotice({ rsvps: 2, exceptions: 1 })).toBe(
      "2 answers and 1 one-off change no longer match a date, so they're hidden.",
    )
    expect(orphanedNotice({ rsvps: 0, exceptions: 3 })).toBe(
      "3 one-off changes no longer match a date, so they're hidden.",
    )
    expect(orphanedNotice({ rsvps: 1, exceptions: 0 })).toBe("1 answer no longer matches a date, so it's hidden.")
    expect(orphanedNotice({ rsvps: 0, exceptions: 0 })).toBeNull()
  })
})

describe('MeetingFormDrawer: presets, preview and checks', () => {
  it('the Title field keeps 120 emoji and counts them as 120 (R1 IN-05)', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    type('Title', '🙂'.repeat(125))
    expect(within(drawer()).getByLabelText('Title')).toHaveValue('🙂'.repeat(120))
    expect(within(field('Title')).getByText('120 / 120')).toBeInTheDocument()
  })

  it('the preview line is a polite live region that follows the fields', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Asia/Yekaterinburg'))
    await screen.findByText('New meeting')
    expect(preview()).toHaveAttribute('aria-live', 'polite')
    expect(preview()).toHaveTextContent('Pick a date and a start time to see when it happens.')
    await pick('Time zone', 'Europe/Moscow')
    type('Date', '2026-11-12')
    type('Start time', '20:00')
    await waitFor(() =>
      expect(preview()).toHaveTextContent('Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov. For you: Thu 22:00.'),
    )
    fireEvent.click(radio('Once'))
    await waitFor(() => expect(preview()).toHaveTextContent('Once · Thu 12 Nov 20:00 MSK. For you: Thu 22:00.'))
  })

  it('Retro fills 1 h 30 min and Every 2 weeks; after the lead changed Duration, Demo changes only Repeat', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    expect(shown('Duration')).toBe('1 h')
    expect(radio('Weekly')).toBeChecked()
    await pick('Type', 'Retro')
    await waitFor(() => expect(shown('Duration')).toBe('1 h 30 min'))
    expect(radio('Every 2 weeks')).toBeChecked()

    await pick('Duration', '30 min')
    await pick('Type', 'Demo')
    await waitFor(() => expect(radio('Once')).toBeChecked())
    expect(shown('Duration')).toBe('30 min')
  })

  it('1:1 sets 15 min, Once and Selected people with the lead prefilled; inactive people are not offered', async () => {
    freeze('2026-11-09T09:00:00Z')
    users = TEAM
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    await pick('Type', '1:1')
    await waitFor(() => expect(radio('Selected people')).toBeChecked())
    expect(shown('Duration')).toBe('15 min')
    expect(radio('Once')).toBeChecked()
    await waitFor(() => expect(within(field('People')).getByText('Lena Lead')).toBeInTheDocument())

    fireEvent.mouseDown(within(drawer()).getByLabelText('People'))
    await waitFor(() => expect(document.querySelectorAll('.ant-select-item-option').length).toBeGreaterThan(0))
    const offered = Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)
    expect(offered.some((t) => t?.includes('Max'))).toBe(true)
    expect(offered.some((t) => t?.includes('Olga Gone'))).toBe(false)
  })

  it('Custom shows the minutes field; 4 is refused under it and nothing is sent', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    fillSync()
    await pick('Duration', 'Custom…')
    const minutes = await within(drawer()).findByLabelText('Minutes')
    fireEvent.change(minutes, { target: { value: '4' } })
    press('Create meeting')
    await waitFor(() => expect(fieldError('Minutes')).toBe('Use 5 to 480 minutes.'))
    expect(writes()).toHaveLength(0)
  })

  it('an end before the date and an http call link are refused under their fields', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    fillSync()
    type('Ends', '2026-11-05')
    type('Call link', 'http://x')
    press('Create meeting')
    await waitFor(() => expect(fieldError('Ends')).toBe("The end date can't be before the first meeting."))
    expect(fieldError('Call link')).toBe('Use a link that starts with https://, up to 500 characters.')
    expect(writes()).toHaveLength(0)
  })

  it('a past date is a warning line, not an error: the meeting is still created', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    type('Title', 'Weekly sync')
    type('Date', '2026-11-02')
    type('Start time', '20:00')
    await waitFor(() =>
      expect(fieldWarning('Date')).toBe('That date has passed. The first meeting will be the next one after today.'),
    )
    fireEvent.click(radio('Once'))
    await waitFor(() => expect(fieldWarning('Date')).toBe("That time has passed. Attendees won't get reminders."))
    press('Create meeting')
    await waitFor(() => expect(writes()).toHaveLength(1))
  })

  it('the agenda counter shows from 9,000 characters', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    expect(screen.queryByTestId('agenda-counter')).toBeNull()
    type('Agenda', 'a'.repeat(9_000))
    expect(await screen.findByTestId('agenda-counter')).toHaveTextContent('9,000 / 10,000')
  })

  it.each<[string, Record<string, unknown>, string, string]>([
    ['invalid_meeting_title', {}, 'Title', 'Give the meeting a title of up to 120 characters, on one line, with no hidden characters.'],
    ['invalid_meeting_title', { reason: 'length' }, 'Title', 'Give the meeting a title of up to 120 characters.'],
    [
      'invalid_meeting_title',
      { reason: 'characters' },
      'Title',
      'This title has a hidden character, often from pasted text. Retype the title to remove it.',
    ],
    ['invalid_meeting_kind', {}, 'Type', 'Pick a meeting type from the list.'],
    ['invalid_meeting_duration', {}, 'Duration', 'Use a length from 5 minutes to 8 hours.'],
    ['invalid_recurrence', {}, 'Ends', 'Pick Once, Weekly or Every 2 weeks, with an end date on or after the first meeting.'],
    ['invalid_call_url', {}, 'Call link', 'Use a call link that starts with https://, up to 500 characters.'],
    ['meeting_too_long', { field: 'agenda_md' }, 'Agenda', 'The agenda can have up to 10,000 characters.'],
    ['unknown_doc', {}, 'Meeting page', "That Docs page doesn't exist, or you can't see it. Pick another one."],
    ['invalid_timezone', {}, 'Time zone', 'Pick a time zone from the list.'],
  ])('the server code %s lands under its field', async (code, extra, label, line) => {
    freeze('2026-11-09T09:00:00Z')
    writeAnswer = () => json(422, { detail: 'refused', code, ...extra })
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    fillSync()
    press('Create meeting')
    await waitFor(() => expect(fieldError(label)).toBe(line))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('invalid_attendees shows its line under People and removes nobody; another code toasts', async () => {
    freeze('2026-11-09T09:00:00Z')
    users = TEAM
    writeAnswer = () => json(422, { detail: 'refused', code: 'invalid_attendees', ids: [1] })
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    fillSync()
    await pick('Type', '1:1')
    await waitFor(() => expect(within(field('People')).getByText('Lena Lead')).toBeInTheDocument())
    press('Create meeting')
    await waitFor(() =>
      expect(fieldError('People')).toBe(
        "Some of the people picked can't be invited. Pick 1 to 50 active teammates.",
      ),
    )
    expect(within(field('People')).getByText('Lena Lead')).toBeInTheDocument()

    writeAnswer = () => json(500, { detail: 'boom', code: 'internal' })
    press('Create meeting')
    expect(
      await screen.findByText("Couldn't save the meeting. Check your connection and try again."),
    ).toBeInTheDocument()
  })

  it('a double click on Create meeting sends one request', async () => {
    freeze('2026-11-09T09:00:00Z')
    renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    fillSync()
    press('Create meeting')
    press('Create meeting')
    await screen.findByText('Meeting created. Attendees get a notice in a minute.')
    expect(writes()).toHaveLength(1)
  })

  it('closing a dirty form asks Discard your changes?; Keep editing keeps it; a clean form just closes', async () => {
    freeze('2026-11-09T09:00:00Z')
    const { onClose } = renderForm(lead('Europe/Moscow'))
    await screen.findByText('New meeting')
    press('Discard draft')
    expect(onClose).toHaveBeenCalledTimes(1)

    type('Title', 'Weekly sync')
    press('Discard draft')
    // AntD's confirm repeats its title for screen readers.
    expect((await screen.findAllByText('Discard your changes?')).length).toBeGreaterThan(0)
    expect(screen.getAllByText('Nothing you typed here is saved.').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Keep editing' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    press('Discard draft')
    // The first confirm may still be leaving: the newest one is the last in the document.
    const discard = await screen.findAllByRole('button', { name: 'Discard changes' })
    fireEvent.click(discard[discard.length - 1])
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(2))
  })
})

describe('MeetingFormDrawer: edit mode', () => {
  const editProps = { mode: 'edit' as const, meetingId: 7 }
  const patches = () => writes().filter((w) => w.method === 'PATCH')

  it('waits behind a Skeleton for the series, then shows Edit {title} with its values', async () => {
    freeze('2026-11-09T09:00:00Z')
    seriesAnswer = (path) => (path === '/meetings/7' ? SERIES : null)
    renderForm(lead('Europe/Moscow'), editProps)
    expect(document.querySelector('.ant-drawer .ant-skeleton')).not.toBeNull()
    expect(await screen.findByText('Edit Weekly sync')).toBeInTheDocument()
    expect(within(drawer()).getByLabelText('Title')).toHaveValue('Weekly sync')
    expect(within(drawer()).getByLabelText('Date')).toHaveValue('2026-11-12')
    expect(within(drawer()).getByLabelText('Start time')).toHaveValue('20:00')
    expect(within(drawer()).getByRole('button', { name: 'Stop editing' })).toBeInTheDocument()
    expect(screen.queryByText('This changes when every occurrence happens.')).toBeNull()
  })

  it('a new start time shows the re-key Alert; Save sends start_local and the revision; orphaned counts toast', async () => {
    freeze('2026-11-09T09:00:00Z')
    seriesAnswer = (path) => (path === '/meetings/7' ? SERIES : null)
    writeAnswer = (r) =>
      r.method === 'PATCH'
        ? json(200, { meeting: { ...SERIES, start_local: '2026-11-12T21:00', revision: 5 }, orphaned: { rsvps: 2, exceptions: 1 } })
        : null
    const { onClose } = renderForm(lead('Europe/Moscow'), editProps)
    await screen.findByText('Edit Weekly sync')
    type('Start time', '21:00')
    expect(await screen.findByText('This changes when every occurrence happens.')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Attendees get a notice about the new time. Answers and one-off changes for dates that no longer occur are hidden.',
      ),
    ).toBeInTheDocument()
    press('Save changes')
    await waitFor(() => expect(patches()).toHaveLength(1))
    expect(patches()[0]).toEqual({
      method: 'PATCH',
      path: '/meetings/7',
      body: { start_local: '2026-11-12T21:00', revision: 4 },
    })
    expect(await screen.findByText('Meeting saved. Attendees get a notice about the new time.')).toBeInTheDocument()
    expect(
      await screen.findByText("2 answers and 1 one-off change no longer match a date, so they're hidden."),
    ).toBeInTheDocument()
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('a title edit sends only the title; zero orphaned counts give no second toast', async () => {
    freeze('2026-11-09T09:00:00Z')
    seriesAnswer = (path) => (path === '/meetings/7' ? SERIES : null)
    writeAnswer = (r) =>
      r.method === 'PATCH' ? json(200, { meeting: { ...SERIES, revision: 5 }, orphaned: { rsvps: 0, exceptions: 0 } }) : null
    renderForm(lead('Europe/Moscow'), editProps)
    await screen.findByText('Edit Weekly sync')
    type('Title', 'Team sync')
    press('Save changes')
    expect(await screen.findByText('Meeting saved.')).toBeInTheDocument()
    expect(patches()[0].body).toEqual({ title: 'Team sync', revision: 4 })
    expect(screen.queryByText(/no longer match/)).toBeNull()
  })

  it('stale_meeting keeps the Drawer and the edits; Reload meeting asks to discard, then resets to the new version', async () => {
    freeze('2026-11-09T09:00:00Z')
    let version = SERIES
    seriesAnswer = (path) => (path === '/meetings/7' ? version : null)
    writeAnswer = (r) =>
      r.method === 'PATCH' ? json(409, { detail: 'stale', code: 'stale_meeting', revision: 5 }) : null
    const { onClose } = renderForm(lead('Europe/Moscow'), editProps)
    await screen.findByText('Edit Weekly sync')
    type('Title', 'My title')
    press('Save changes')
    expect(await screen.findByText('Someone else changed this meeting.')).toBeInTheDocument()
    expect(within(drawer()).getByLabelText('Title')).toHaveValue('My title')
    expect(onClose).not.toHaveBeenCalled()

    version = { ...SERIES, title: 'Their title', revision: 5 }
    press('Reload meeting')
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }))
    await waitFor(() => expect(within(drawer()).getByLabelText('Title')).toHaveValue('Their title'))
    await waitFor(() => expect(screen.queryByText('Someone else changed this meeting.')).toBeNull())

    writeAnswer = (r) =>
      r.method === 'PATCH' ? json(200, { meeting: version, orphaned: { rsvps: 0, exceptions: 0 } }) : null
    type('Title', 'Our title')
    press('Save changes')
    await waitFor(() => expect(patches()).toHaveLength(2))
    expect(patches()[1].body).toEqual({ title: 'Our title', revision: 5 })
  })
})
