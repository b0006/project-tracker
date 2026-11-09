import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { NotificationsPanel } from './NotificationsPanel'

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

const renderPanel = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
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
