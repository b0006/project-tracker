import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { NotificationsPanel } from './NotificationsPanel'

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

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const USERS = [
  { id: 1, username: 'lena', name: 'Lena', role: 'lead', is_active: true, must_change_password: false, avatar_color: null },
]

const commentEvent = (id: number, ticketId: number, excerpt: string) => ({
  id,
  ticket_id: ticketId,
  ticket_key: `UL-${ticketId}`,
  actor_id: 1,
  kind: 'COMMENT_ADD',
  payload_json: { comment_id: id, excerpt, mentions: ['ivan'] },
  created_at: '2026-11-09T10:00:00Z',
})

const note = (id: number, reason: string | undefined, event: object) => ({
  id,
  user_id: 2,
  event_id: id,
  ...(reason === undefined ? {} : { reason }),
  read_at: null,
  created_at: '2026-11-09T10:00:00Z',
  event,
})

let NOTIFICATIONS: unknown[] = []
let READ_BODIES: unknown[] = []

const BASE_NOTIFICATIONS = [
  {
    id: 7,
    user_id: 2,
    event_id: 3,
    read_at: null,
    created_at: '2026-11-09T10:00:00Z',
    event: {
      id: 3,
      ticket_id: 42,
      ticket_key: 'UL-42',
      actor_id: 1,
      kind: 'CYCLE_CHANGE',
      payload_json: { from: null, to: '2026-W46', reason: 'plan' },
      created_at: '2026-11-09T10:00:00Z',
    },
  },
]

beforeEach(() => {
  NOTIFICATIONS = BASE_NOTIFICATIONS
  READ_BODIES = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const req = input as Request
      const path = new URL(req.url).pathname
      if (req.method === 'POST' && path.endsWith('/notifications/read')) {
        READ_BODIES.push(JSON.parse(await req.clone().text()))
        return new Response(null, { status: 204 })
      }
      if (path.endsWith('/notifications')) return json(NOTIFICATIONS)
      if (path.endsWith('/users')) return json(USERS)
      return json([])
    }),
  )
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

// Shows where a click-through navigated to.
const Where = () => <div data-testid="where">{useLocation().pathname + useLocation().search}</div>

const renderPanel = (zone?: string) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  if (zone) {
    store.dispatch(
      setUser({
        id: 2,
        username: 'ivan',
        name: 'Ivan',
        role: 'member',
        is_active: true,
        must_change_password: false,
        avatar_color: null,
        timezone: zone,
      } as User),
    )
  }
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <NotificationsPanel open onClose={() => {}} />
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('NotificationsPanel', () => {
  it('shows the UL-42 tag, the actor and the shared CYCLE_CHANGE summary', async () => {
    renderPanel()
    expect(await screen.findByText('added it to 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(await screen.findByText('Lena')).toBeInTheDocument()
  })

  it('renders a mention as "{Actor} mentioned you" with the excerpt on a second line', async () => {
    NOTIFICATIONS = [note(8, 'mention', commentEvent(8, 7, 'can you look at the login bug @ivan'))]
    renderPanel()
    expect(await screen.findByText('mentioned you')).toBeInTheDocument()
    expect(screen.getByText('can you look at the login bug @ivan')).toBeInTheDocument()
    expect(screen.getByText('UL-7')).toBeInTheDocument()
    expect(screen.queryByText(/^commented/)).not.toBeInTheDocument()
  })

  it('keeps the describeEvent summary for watching, unknown and missing reasons', async () => {
    NOTIFICATIONS = [
      note(9, 'watching', commentEvent(9, 9, 'first')),
      note(10, 'something_new', commentEvent(10, 10, 'second')),
      note(11, undefined, commentEvent(11, 11, 'third')),
    ]
    renderPanel()
    expect(await screen.findByText('UL-9')).toBeInTheDocument()
    expect(screen.getByText('UL-10')).toBeInTheDocument()
    expect(screen.getByText('UL-11')).toBeInTheDocument()
    expect(screen.queryByText('mentioned you')).not.toBeInTheDocument()
    expect(screen.getByText('commented: "first"')).toBeInTheDocument()
    expect(screen.getByText('commented: "second"')).toBeInTheDocument()
    expect(screen.getByText('commented: "third"')).toBeInTheDocument()
  })

  it('renders an HTML excerpt as literal text and creates no img element', async () => {
    const payload = '<img src=x onerror=alert(1)>'
    NOTIFICATIONS = [note(12, 'mention', commentEvent(12, 12, payload))]
    const { container } = renderPanel()
    expect(await screen.findByText(payload)).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(document.querySelector('img')).toBeNull()
  })

  it('the GitHub system user (not in the users list) is credited as GitHub', async () => {
    NOTIFICATIONS = [
      note(13, 'watching', {
        id: 13,
        ticket_id: 42,
        ticket_key: 'UL-42',
        actor_id: 99,
        kind: 'GIT_LINK',
        payload_json: { change: 'ci_changed', kind: 'pr', pr: 12, ci: 'failure', source: 'github' },
        created_at: '2026-11-09T10:00:00Z',
      }),
    ]
    renderPanel()
    expect(await screen.findByText('PR #12: CI failing')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('GitHub')).toBeInTheDocument())
    // A watching row carries no reason tag: only the key tag (UI-SPEC Bell).
    expect(screen.queryByText('Blocked on you')).not.toBeInTheDocument()
    expect(screen.queryByText('Review requested')).not.toBeInTheDocument()
    expect(document.querySelectorAll('.ant-tag')).toHaveLength(1)
  })
})

describe('NotificationsPanel: GitHub reason tags (Phase 6 D-07, T18, T19)', () => {
  const gitLink = (id: number, ticketId: number, payload: Record<string, unknown>) => ({
    id,
    ticket_id: ticketId,
    ticket_key: `UL-${ticketId}`,
    actor_id: 99,
    kind: 'GIT_LINK',
    payload_json: { kind: 'pr', source: 'github', ...payload },
    created_at: '2026-11-09T10:00:00Z',
  })

  it('a blocked_on_you row shows the key tag, a neutral "Blocked on you" tag and the summary', async () => {
    NOTIFICATIONS = [note(30, 'blocked_on_you', gitLink(30, 42, { change: 'ci_changed', pr: 12, ci: 'failure' }))]
    renderPanel()
    expect(await screen.findByText('PR #12: CI failing')).toBeInTheDocument()
    const key = screen.getByText('UL-42').closest('.ant-tag')
    const reason = screen.getByText('Blocked on you').closest('.ant-tag')
    expect(key).not.toBeNull()
    expect(reason).not.toBeNull()
    // Neutral (no color preset), with the WarningOutlined icon, right after the key tag.
    expect(reason?.className).not.toMatch(/ant-tag-(blue|red|orange|gold|green)/)
    expect(reason?.querySelector('.anticon-warning')).not.toBeNull()
    expect(key?.nextElementSibling).toBe(reason)
    await waitFor(() => expect(screen.getByText('GitHub')).toBeInTheDocument())
  })

  it('a review_requested row shows a neutral "Review requested" tag and "PR #12: review requested"', async () => {
    NOTIFICATIONS = [note(32, 'review_requested', gitLink(32, 43, { change: 'review_requested', pr: 12 }))]
    renderPanel()
    expect(await screen.findByText('PR #12: review requested')).toBeInTheDocument()
    const key = screen.getByText('UL-43').closest('.ant-tag')
    const reason = screen.getByText('Review requested').closest('.ant-tag')
    expect(reason).not.toBeNull()
    expect(reason?.querySelector('.anticon-eye')).not.toBeNull()
    expect(key?.nextElementSibling).toBe(reason)
    expect(screen.queryByText('Blocked on you')).not.toBeInTheDocument()
  })

  it('the click target of a tagged row stays the ticket', async () => {
    NOTIFICATIONS = [note(31, 'blocked_on_you', gitLink(31, 42, { change: 'review_changed', pr: 12, review: 'changes_requested' }))]
    renderPanel()
    fireEvent.click(await screen.findByText('Blocked on you'))
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/tickets/UL-42'))
  })
})

describe('NotificationsPanel: the Friday report reminder (D-06, U27)', () => {
  const reminder = (id: number, link: string | null) => ({
    id,
    user_id: 2,
    event_id: null,
    reason: 'report_reminder',
    read_at: null,
    created_at: '2026-11-13T13:00:00Z',
    event: null,
    link,
  })

  it('renders the Report tag and the D-06 sentence; a click opens the report and marks it read', async () => {
    NOTIFICATIONS = [reminder(20, '/report?cycle=2026-W46'), ...BASE_NOTIFICATIONS]
    renderPanel()
    const sentence = await screen.findByText(
      'Your weekly report draft is ready — review and submit it.',
    )
    expect(screen.getByText('Report').closest('.ant-tag')).not.toBeNull()
    // The mention / ticket rows are unchanged next to it.
    expect(screen.getByText('added it to 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('UL-42')).toBeInTheDocument()

    fireEvent.click(sentence)
    await waitFor(() =>
      expect(screen.getByTestId('where')).toHaveTextContent('/report?cycle=2026-W46'),
    )
    expect(READ_BODIES).toEqual([{ ids: [20] }])
  })

  it.each([['/report'], ['/report?cycle=current'], ['/report?cycle=previous']])(
    'opens the report link %s as given',
    async (link) => {
      NOTIFICATIONS = [reminder(23, link)]
      renderPanel()
      fireEvent.click(
        await screen.findByText('Your weekly report draft is ready — review and submit it.'),
      )
      await waitFor(() => expect(screen.getByTestId('where').textContent).toBe(link))
    },
  )

  it.each([
    ['https://evil.example/report'],
    ['/tickets/UL-1'],
    ['/reporting'],
    // ui2 IN-02: only the report itself, with an optional cycle key.
    ['/report/team'],
    ['/report/../users'],
    ['/report?cycle=2026-W46&next=/users'],
    ['/report?cycle=nope'],
    ['/report#x'],
    [null],
  ])('a link %s that is not a /report link falls back to /report', async (link) => {
    NOTIFICATIONS = [reminder(21, link)]
    renderPanel()
    fireEvent.click(
      await screen.findByText('Your weekly report draft is ready — review and submit it.'),
    )
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(/^\/report$/))
  })

  it('an event-less row of an unknown reason is skipped, not mislabelled as the reminder', async () => {
    NOTIFICATIONS = [{ ...reminder(22, '/report'), reason: 'something_new' }, ...BASE_NOTIFICATIONS]
    renderPanel()
    expect(await screen.findByText('added it to 2026-W46')).toBeInTheDocument()
    expect(
      screen.queryByText('Your weekly report draft is ready — review and submit it.'),
    ).not.toBeInTheDocument()
  })
})

describe('NotificationsPanel: the leads\' new-member notice (D-21, D-32, U34)', () => {
  const IVAN = { id: 7, username: 'ivan', name: 'Ivan Petrov', github_login: 'ivan-p' }
  const joined = (id: number, link: string | null, subject: object | null = IVAN) => ({
    id,
    user_id: 1,
    event_id: null,
    reason: 'member_joined',
    read_at: null,
    created_at: '2026-11-13T13:00:00Z',
    event: null,
    link,
    subject_user: subject,
  })

  it('renders the New member tag and the D-32 sentence; a click marks it read and opens the row', async () => {
    NOTIFICATIONS = [joined(30, '/users?user=7'), ...BASE_NOTIFICATIONS]
    renderPanel()
    const sentence = await screen.findByText('(@ivan, GitHub @ivan-p) registered themselves')
    expect(screen.getByText('Ivan Petrov')).toBeInTheDocument()
    expect(screen.getByText('New member').closest('.ant-tag')).not.toBeNull()
    expect(screen.getByRole('img', { name: 'user-add' })).toBeInTheDocument()
    // The ticket row is unchanged next to it.
    expect(screen.getByText('added it to 2026-W46')).toBeInTheDocument()

    fireEvent.click(sentence)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/users?user=7'))
    expect(READ_BODIES).toEqual([{ ids: [30] }])
  })

  it('a notice whose new member is gone says "A new member registered themselves"', async () => {
    NOTIFICATIONS = [joined(31, '/users?user=7', null)]
    renderPanel()
    const line = await screen.findByText('A new member registered themselves')
    expect(screen.getByText('New member').closest('.ant-tag')).not.toBeNull()
    expect(screen.queryByText(/@/)).not.toBeInTheDocument()
    expect(screen.queryByText(/undefined|null/)).not.toBeInTheDocument()
    fireEvent.click(line)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/users?user=7'))
  })

  it('a member with no GitHub login drops ", GitHub @…" and never shows @null', async () => {
    NOTIFICATIONS = [joined(32, '/users?user=7', { ...IVAN, github_login: null })]
    renderPanel()
    expect(await screen.findByText('(@ivan) registered themselves')).toBeInTheDocument()
    expect(screen.getByText('Ivan Petrov')).toBeInTheDocument()
    expect(screen.queryByText(/GitHub/)).not.toBeInTheDocument()
    expect(screen.queryByText(/@null/)).not.toBeInTheDocument()
  })

  it.each([
    ['/users?user=7&x=1'],
    ['/users/../report'],
    ['https://evil.example/users?user=7'],
    ['/users?user=abc'],
    ['/users?user=7#x'],
    ['/report'],
    [null],
  ])('a link %s that is not exactly /users?user=<id> opens /users', async (link) => {
    NOTIFICATIONS = [joined(33, link)]
    renderPanel()
    fireEvent.click(await screen.findByText('(@ivan, GitHub @ivan-p) registered themselves'))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/users'))
  })

  it('a 200-character name with no spaces wraps inside the row', async () => {
    const long = 'N'.repeat(200)
    NOTIFICATIONS = [joined(35, '/users?user=7', { ...IVAN, name: long })]
    renderPanel()
    const name = await screen.findByText(long)
    expect(name.closest('span[style]')).toHaveStyle({ overflowWrap: 'anywhere' })
  })

  it('a hostile name, username or login renders as literal text and creates no img element', async () => {
    const payload = '<img src=x onerror=alert(1)>'
    NOTIFICATIONS = [
      joined(34, '/users?user=7', { id: 7, username: payload, name: payload, github_login: payload }),
    ]
    const { container } = renderPanel()
    expect(await screen.findByText(payload)).toBeInTheDocument()
    expect(
      screen.getByText(`(@${payload}, GitHub @${payload}) registered themselves`),
    ).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(document.querySelector('img')).toBeNull()
  })
})

describe('NotificationsPanel: the 13:00 daily reminder (D-16, U32)', () => {
  const DAILY_TEXT = "Post your daily — it's past the due time."
  const daily = (id: number, link: string | null) => ({
    id,
    user_id: 2,
    event_id: null,
    reason: 'daily_reminder',
    read_at: null,
    created_at: '2026-11-10T10:01:00Z',
    event: null,
    link,
  })

  it('renders the Daily tag and the U32 sentence; a click marks it read and opens /daily', async () => {
    NOTIFICATIONS = [daily(40, '/daily'), ...BASE_NOTIFICATIONS]
    renderPanel()
    const sentence = await screen.findByText(DAILY_TEXT)
    expect(screen.getByText('Daily').closest('.ant-tag')).not.toBeNull()
    // The icon is there but hidden from screen readers (UI-SPEC §12).
    const icon = document.querySelector('.anticon-carry-out') as HTMLElement
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
    expect(screen.queryByRole('img', { name: 'carry-out' })).not.toBeInTheDocument()
    // The ticket row is unchanged next to it.
    expect(screen.getByText('added it to 2026-W46')).toBeInTheDocument()

    fireEvent.click(sentence)
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/daily'))
    expect(READ_BODIES).toEqual([{ ids: [40] }])
  })

  it.each([['/evil'], ['https://x'], ['/daily?day=2026-11-09'], ['/daily/../users'], [null]])(
    'a link %s other than exactly /daily still opens /daily',
    async (link) => {
      NOTIFICATIONS = [daily(41, link)]
      renderPanel()
      fireEvent.click(await screen.findByText(DAILY_TEXT))
      await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/daily'))
    },
  )

  it('keeps the report reminder and the new-member rows unchanged beside it', async () => {
    NOTIFICATIONS = [
      daily(42, '/daily'),
      {
        id: 43,
        user_id: 2,
        event_id: null,
        reason: 'report_reminder',
        read_at: null,
        created_at: '2026-11-13T13:00:00Z',
        event: null,
        link: '/report',
      },
      {
        id: 44,
        user_id: 2,
        event_id: null,
        reason: 'member_joined',
        read_at: null,
        created_at: '2026-11-13T13:00:00Z',
        event: null,
        link: '/users?user=7',
        subject_user: { id: 7, username: 'ivan', name: 'Ivan Petrov', github_login: null },
      },
    ]
    renderPanel()
    expect(await screen.findByText(DAILY_TEXT)).toBeInTheDocument()
    expect(
      screen.getByText('Your weekly report draft is ready — review and submit it.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Report').closest('.ant-tag')).not.toBeNull()
    expect(screen.getByText('(@ivan) registered themselves')).toBeInTheDocument()
    expect(screen.getByText('New member').closest('.ant-tag')).not.toBeNull()
  })
})

// --- Meeting notices (07-19, D-17, D-21, U34-U36) -------------------------------------------------

describe('NotificationsPanel: meeting notices in the reader\'s zone (D-21, U34-U36)', () => {
  const SYNC = {
    id: 3,
    title: 'Weekly sync',
    call_url: 'https://meet.example.com/sync',
    tz: 'Europe/Moscow',
    recurrence: 'weekly',
    duration_min: 60,
    cancelled: false,
    occurrence: null,
  }
  // Thu 12 Nov 2026 20:00 Moscow.
  const START = '2026-11-12T17:00:00Z'
  const meetingNote = (
    id: number,
    reason: string,
    payload: Record<string, unknown> | null,
    over: Record<string, unknown> = {},
  ) => ({
    id,
    user_id: 2,
    event_id: null,
    reason,
    read_at: null,
    created_at: '2026-11-11T10:00:00Z',
    event: null,
    link: '/meetings?occ=3:2026-11-12',
    meeting: SYNC,
    payload,
    ...over,
  })
  const occ = (p: Record<string, unknown> = {}) => ({
    scope: 'occurrence',
    occurrence_date: '2026-11-12',
    start: START,
    old_start: null,
    title: 'Weekly sync',
    recurrence: 'weekly',
    ...p,
  })

  /** The text of the meeting row (the part inside the row's button, without the timestamp). */
  const rowText = async (lead: string | RegExp) => {
    const el = await screen.findByText((_, node) => {
      if (!node || node.tagName !== 'SPAN' || !node.hasAttribute('data-meeting-text')) return false
      const text = node.textContent ?? ''
      return typeof lead === 'string' ? text.includes(lead) : lead.test(text)
    })
    return el.textContent
  }

  beforeEach(() => {
    // Only Date is faked: Wed 11 Nov 2026 13:00 Moscow.
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-11T10:00:00Z'))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('meeting_created, weekly: the Meeting tag and "every Thu at 20:00, first on Thu 12 Nov."', async () => {
    NOTIFICATIONS = [meetingNote(40, 'meeting_created', occ({ scope: 'series', old_start: null }))]
    renderPanel('Europe/Moscow')
    expect(await rowText('New meeting')).toBe('MeetingNew meeting: Weekly sync, every Thu at 20:00, first on Thu 12 Nov.')
    const tag = screen.getByText('Meeting').closest('.ant-tag') as HTMLElement
    expect(tag.querySelector('.anticon-calendar')).not.toBeNull()
    expect(screen.getByText('Weekly sync').tagName).toBe('STRONG')
  })

  it('meeting_created, every 2 weeks and one-off', async () => {
    NOTIFICATIONS = [
      meetingNote(41, 'meeting_created', occ({ scope: 'series', recurrence: 'biweekly' })),
      meetingNote(42, 'meeting_created', occ({ scope: 'series', recurrence: 'once' }), {
        meeting: { ...SYNC, id: 4, title: 'Retro', recurrence: 'once' },
        link: '/meetings?occ=4:2026-11-12',
      }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText('every 2 weeks')).toBe(
      'MeetingNew meeting: Weekly sync, every 2 weeks on Thu at 20:00, first on Thu 12 Nov.',
    )
    expect(await rowText('Retro')).toBe('MeetingNew meeting: Retro, Thu 12 Nov 20:00.')
  })

  it('says (your time) only when the organizer\'s wall time differs', async () => {
    NOTIFICATIONS = [meetingNote(43, 'meeting_created', occ({ recurrence: 'once' }), { meeting: { ...SYNC, recurrence: 'once' } })]
    renderPanel('Asia/Yekaterinburg')
    expect(await rowText('New meeting')).toBe('MeetingNew meeting: Weekly sync, Thu 12 Nov 22:00 (your time).')
  })

  it('meeting_changed: one occurrence moved, and the series retimed', async () => {
    NOTIFICATIONS = [
      meetingNote(44, 'meeting_changed', occ({ old_start: START, start: '2026-11-13T17:00:00Z' })),
      meetingNote(45, 'meeting_changed', occ({ scope: 'series', occurrence_date: '2026-11-19', start: '2026-11-19T17:00:00Z', old_start: START }), {
        link: '/meetings?occ=3:2026-11-19',
      }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText('moved to')).toBe('MeetingWeekly sync on Thu 12 Nov moved to Fri 13 Nov 20:00.')
    expect(await rowText('now starts')).toBe('MeetingWeekly sync now starts at Thu 20:00, from Thu 19 Nov.')
  })

  it('meeting_changed back on: by its change, and an older notice with old_start null (R1 api-notify WR-05)', async () => {
    NOTIFICATIONS = [
      meetingNote(60, 'meeting_changed', occ({ change: 'back_on', old_start: null })),
      // Written before R1: no `change`, an occurrence with `old_start: null` is a restore.
      meetingNote(61, 'meeting_changed', occ({ occurrence_date: '2026-11-19', start: '2026-11-19T17:00:00Z', old_start: null }), {
        link: '/meetings?occ=3:2026-11-19',
      }),
      // `change` wins over the shape: a moved notice still reads moved.
      meetingNote(62, 'meeting_changed', occ({ change: 'moved', old_start: START, start: '2026-11-13T17:00:00Z' })),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText('back on, Thu 12')).toBe('MeetingWeekly sync is back on, Thu 12 Nov 20:00.')
    expect(await rowText('back on, Thu 19')).toBe('MeetingWeekly sync is back on, Thu 19 Nov 20:00.')
    expect(await rowText('moved to')).toBe('MeetingWeekly sync on Thu 12 Nov moved to Fri 13 Nov 20:00.')
  })

  it('meeting_cancelled: one occurrence, the series, and taken off the attendees', async () => {
    NOTIFICATIONS = [
      meetingNote(46, 'meeting_cancelled', occ()),
      meetingNote(47, 'meeting_cancelled', occ({ scope: 'series' })),
      // A removed reader may no longer see a selected meeting: `meeting` is null, the payload keeps the title.
      meetingNote(48, 'meeting_cancelled', occ({ scope: 'removed', lost_dates: ['2026-11-12'] }), { meeting: null }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText('is off')).toBe('MeetingWeekly sync on Thu 12 Nov is off.')
    expect(await rowText('is cancelled')).toBe('MeetingWeekly sync is cancelled.')
    expect(await rowText('no longer invited')).toBe("MeetingYou're no longer invited to Weekly sync.")
  })

  it.each([
    // [now, start, text]: Wed 20:00 MSK → Thu 20:00; Wed 11:00 → Wed 12:00; Wed 20:00 → Sat 20:00.
    ['2026-11-11T17:00:00Z', START, 'Weekly sync tomorrow at 20:00'],
    ['2026-11-11T08:00:00Z', '2026-11-11T09:00:00Z', 'Weekly sync today at 12:00'],
    ['2026-11-11T17:00:00Z', '2026-11-14T17:00:00Z', 'Weekly sync on Sat 14 Nov at 20:00'],
  ])('meeting_reminder 24h, now %s, start %s: "%s" with the Reminder tag', async (now, start, text) => {
    vi.setSystemTime(new Date(now))
    NOTIFICATIONS = [
      meetingNote(49, 'meeting_reminder', {
        scope: 'occurrence',
        occurrence_date: start.slice(0, 10),
        start,
        lead: '24h',
        title: 'Weekly sync',
      }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText('Weekly sync')).toBe(`Reminder${text}`)
    const tag = screen.getByText('Reminder').closest('.ant-tag') as HTMLElement
    expect(tag.querySelector('.anticon-clock-circle')).not.toBeNull()
  })

  it('meeting_reminder 24h for a Vladivostok reader: tomorrow at 03:00 (your time)', async () => {
    vi.setSystemTime(new Date('2026-11-11T17:00:00Z'))
    NOTIFICATIONS = [meetingNote(50, 'meeting_reminder', { scope: 'occurrence', occurrence_date: '2026-11-12', start: START, lead: '24h', title: 'Weekly sync' })]
    renderPanel('Asia/Vladivostok')
    // 17:00Z on the 11th is the 12th 03:00 in Vladivostok, and the meeting is 03:00 on the 13th.
    expect(await rowText('Weekly sync')).toBe('ReminderWeekly sync tomorrow at 03:00 (your time)')
  })

  describe('meeting_reminder: the time as the occurrence stands now (R2 WR-06)', () => {
    const later = (iso: string, minutes: number) => new Date(Date.parse(iso) + minutes * 60_000).toISOString()
    const reminderOf = (lead: string, occurrence: Record<string, unknown> | null) =>
      meetingNote(
        53,
        'meeting_reminder',
        { scope: 'occurrence', occurrence_date: '2026-11-12', start: START, lead, title: 'Weekly sync' },
        { meeting: { ...SYNC, occurrence } },
      )

    it('a 24 h reminder of an occurrence moved since reads its new time', async () => {
      vi.setSystemTime(new Date('2026-11-11T17:00:00Z'))
      NOTIFICATIONS = [reminderOf('24h', { status: 'moved', start: later(START, 90), end: later(START, 150) })]
      renderPanel('Europe/Moscow')
      expect(await rowText('Weekly sync')).toBe('ReminderWeekly sync tomorrow at 21:30')
    })

    it('a 15-minute reminder of an occurrence moved since reads its new time, with no Join', async () => {
      vi.setSystemTime(new Date('2026-11-12T16:45:00Z'))
      NOTIFICATIONS = [reminderOf('15m', { status: 'moved', start: later(START, 90), end: later(START, 150) })]
      renderPanel('Europe/Moscow')
      expect(await rowText('Weekly sync')).toBe('ReminderWeekly sync today at 21:30')
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })

    it.each([['skipped'], ['cancelled']])('a reminder of an occurrence %s since reads as off, with no Join', async (status) => {
      vi.setSystemTime(new Date('2026-11-12T16:45:00Z'))
      NOTIFICATIONS = [reminderOf('15m', { status, start: START, end: later(START, 60) })]
      renderPanel('Europe/Moscow')
      expect(await rowText('Weekly sync')).toBe('ReminderWeekly sync on Thu 12 Nov is off.')
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })
  })

  describe('meeting_reminder 15m and its Join', () => {
    const ON = { status: 'scheduled', start: START, end: '2026-11-12T18:00:00Z' }
    const fifteen = (over: Record<string, unknown> = {}) =>
      meetingNote(
        51,
        'meeting_reminder',
        { scope: 'occurrence', occurrence_date: '2026-11-12', start: START, lead: '15m', title: 'Weekly sync' },
        { meeting: { ...SYNC, occurrence: ON }, ...over },
      )

    it('reads "in 15 minutes." with a Join anchor after the row button, never inside it', async () => {
      vi.setSystemTime(new Date('2026-11-12T16:45:00Z'))
      NOTIFICATIONS = [fifteen()]
      renderPanel('Europe/Moscow')
      expect(await rowText('in 15 minutes')).toBe('ReminderWeekly sync in 15 minutes.')
      const join = screen.getByRole('link', { name: /Join/ })
      expect(join).toHaveAttribute('href', 'https://meet.example.com/sync')
      expect(join).toHaveAttribute('target', '_blank')
      expect(join).toHaveAttribute('rel', 'noopener noreferrer')
      const button = screen.getByText('in 15 minutes.', { exact: false }).closest('[role="button"]') as HTMLElement
      expect(button.contains(join)).toBe(false)
      expect(within(button).queryByRole('link')).toBeNull()
      // A click on Join opens neither the Drawer nor marks the notice read.
      fireEvent.click(join)
      await new Promise((r) => setTimeout(r, 20))
      expect(screen.getByTestId('where').textContent).toBe('/')
      expect(READ_BODIES).toEqual([])
    })

    it('no Join once the meeting is over, nor for a link that is not https', async () => {
      vi.setSystemTime(new Date('2026-11-12T19:00:00Z'))
      NOTIFICATIONS = [fifteen(), { ...fifteen({ meeting: { ...SYNC, occurrence: ON, id: 5, call_url: 'http://meet.example.com/x' } }), id: 52 }]
      renderPanel('Europe/Moscow')
      expect(await screen.findAllByText('in 15 minutes.', { exact: false })).toHaveLength(2)
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })

    const at = (iso: string, minutes: number) => new Date(Date.parse(iso) + minutes * 60_000).toISOString()
    const withOcc = (occurrence: Record<string, unknown> | null, over: Record<string, unknown> = {}) =>
      fifteen({ meeting: { ...SYNC, occurrence, ...over } })

    it.each([
      // [what, meeting fields, minutes after the start, Join shown]
      ['a 90-minute retro, 75 minutes in', { status: 'scheduled', start: START, end: at(START, 90) }, 75, true],
      ['a 15-minute 1:1, 30 minutes in', { status: 'scheduled', start: START, end: at(START, 15) }, 30, false],
      ['a skipped occurrence, before the start', { status: 'skipped', start: START, end: at(START, 60) }, -10, false],
      ['a cancelled occurrence, before the start', { status: 'cancelled', start: START, end: at(START, 60) }, -10, false],
      ['an occurrence moved since the reminder', { status: 'moved', start: at(START, 120), end: at(START, 180) }, -10, false],
      ['an occurrence moved before the reminder', { status: 'moved', start: START, end: at(START, 60) }, -10, true],
    ])('Join follows the occurrence now: %s (R1 WR-05)', async (_what, occurrence, minutes, shown) => {
      vi.setSystemTime(new Date(at(START, minutes)))
      NOTIFICATIONS = [withOcc(occurrence)]
      renderPanel('Europe/Moscow')
      await rowText('Weekly sync') // skipped, cancelled or moved since: worded as now (R2 WR-06)
      expect(screen.queryByRole('link', { name: /Join/ }) !== null).toBe(shown)
    })

    it('a call held when its series was cancelled keeps Join; a cancelled series with no occurrence has none (R1 WR-05)', async () => {
      vi.setSystemTime(new Date(at(START, 10)))
      NOTIFICATIONS = [withOcc({ status: 'scheduled', start: START, end: at(START, 60) }, { cancelled: true })]
      const { unmount } = renderPanel('Europe/Moscow')
      await screen.findByText('in 15 minutes.', { exact: false })
      expect(screen.getByRole('link', { name: /Join/ })).toBeInTheDocument()
      unmount()
      NOTIFICATIONS = [withOcc(null, { cancelled: true })]
      renderPanel('Europe/Moscow')
      await screen.findByText('in 15 minutes.', { exact: false })
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })

    it('with no occurrence (a date the series no longer has), there is no Join, even before the start (R2 WR-01)', async () => {
      vi.setSystemTime(new Date(at(START, -10)))
      NOTIFICATIONS = [withOcc(null, { duration_min: 90 })]
      renderPanel('Europe/Moscow')
      await screen.findByText('in 15 minutes.', { exact: false })
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })

    it('no Join for an http link even before the start', async () => {
      vi.setSystemTime(new Date('2026-11-12T16:45:00Z'))
      NOTIFICATIONS = [fifteen({ meeting: { ...SYNC, occurrence: ON, call_url: 'javascript:alert(1)' } })]
      renderPanel('Europe/Moscow')
      await screen.findByText('in 15 minutes.', { exact: false })
      expect(screen.queryByRole('link', { name: /Join/ })).toBeNull()
    })
  })

  it("meeting_rsvp: \"{name} can't make {title} on Thu 12 Nov.\" with the reason as a second line", async () => {
    NOTIFICATIONS = [
      meetingNote(53, 'meeting_rsvp', { ...occ(), response: 'cant', reason: 'At work until 21:00' }, {
        subject_user: { id: 9, username: 'olya', name: 'Olya', github_login: null },
      }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText("can't make")).toBe("MeetingOlya can't make Weekly sync on Thu 12 Nov.")
    const reason = screen.getByText('At work until 21:00')
    expect(reason).toHaveClass('ant-typography-secondary')
    expect(reason).toHaveClass('ant-typography-ellipsis')
  })

  it('a notice whose meeting is gone reads "A meeting notice." and opens /meetings', async () => {
    NOTIFICATIONS = [meetingNote(54, 'meeting_changed', occ(), { meeting: null })]
    renderPanel('Europe/Moscow')
    fireEvent.click(await screen.findByText('A meeting notice.'))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/meetings'))
    expect(READ_BODIES).toEqual([{ ids: [54] }])
  })

  it('a matching link opens that occurrence (the Drawer route) and marks it read', async () => {
    NOTIFICATIONS = [meetingNote(55, 'meeting_cancelled', occ())]
    renderPanel('Europe/Moscow')
    fireEvent.click(await screen.findByText('is off.', { exact: false }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/meetings?occ=3:2026-11-12'))
    expect(READ_BODIES).toEqual([{ ids: [55] }])
  })

  it.each([
    ['https://evil.example/meetings?occ=3:2026-11-12'],
    ['/meetings?occ=3:2026-11-12&next=/users'],
    ['/meetings?occ=3'],
    // More digits than a safe integer holds (R1 IN-04).
    ['/meetings?occ=1234567890123456:2026-11-12'],
    ['/meetings/../users'],
    ['/users'],
    [null],
  ])('a link %s that is not an occ link opens /meetings', async (link) => {
    NOTIFICATIONS = [meetingNote(56, 'meeting_cancelled', occ(), { link })]
    renderPanel('Europe/Moscow')
    fireEvent.click(await screen.findByText('is off.', { exact: false }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/meetings'))
  })

  it('renders a markup title, name and reason as text and lets them wrap anywhere', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    NOTIFICATIONS = [
      meetingNote(57, 'meeting_rsvp', { ...occ(), response: 'cant', reason: evil }, {
        meeting: { ...SYNC, title: evil },
        subject_user: { id: 9, username: 'olya', name: evil, github_login: null },
      }),
    ]
    renderPanel('Europe/Moscow')
    expect(await rowText("can't make")).toBe(`Meeting${evil} can't make ${evil} on Thu 12 Nov.`)
    expect(document.querySelector('img')).toBeNull()
    const text = document.querySelector('[data-meeting-text]') as HTMLElement
    expect(text).toHaveStyle({ overflowWrap: 'anywhere' })
  })

  it('keeps the timestamp line and the ticket rows beside the meeting rows', async () => {
    NOTIFICATIONS = [meetingNote(58, 'meeting_cancelled', occ()), ...BASE_NOTIFICATIONS]
    renderPanel('Europe/Moscow')
    expect(await screen.findByText('added it to 2026-W46')).toBeInTheDocument()
    const row = screen.getByText('is off.', { exact: false }).closest('[role="button"]') as HTMLElement
    expect(row.textContent).toContain(new Date('2026-11-11T10:00:00Z').toLocaleString())
  })
})
