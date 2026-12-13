import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PhaseDetail as PhaseDetailData } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PhaseDetail } from './PhaseDetail'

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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const phase = (over: Partial<PhaseDetailData> = {}): PhaseDetailData => ({
  id: 5,
  num: '5',
  title: 'Каналы и сообщения — каналы и ЛС, отправка со статусом',
  theme: 'Каналы и сообщения',
  scope: ['каналы и ЛС', 'отправка со статусом'],
  is_backlog: false,
  area: 'FULLSTACK',
  status: 'TODO',
  optional: true,
  schedule: 'W3–W4 (демо 1)',
  start_date: null,
  due_date: null,
  track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
  spec_labels: ['spec:messaging'],
  notes_md: null,
  goal: 'Members chat in channels.',
  success_criteria: ['A member sends a message'],
  depends_on: [
    { num: '4', title: 'Profiles — avatars', status: 'IN_PROGRESS' },
    { num: '3', title: 'Auth — login, roles', status: 'DONE' },
  ],
  blocks: [],
  ready: false,
  progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
  closed_at: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  revision: 1,
  tickets: [],
  ...over,
})

const backlog = (over: Partial<PhaseDetailData> = {}) =>
  phase({
    id: 40,
    num: '999.4',
    is_backlog: true,
    theme: null,
    scope: [],
    title: 'Web Push и email как дополнительные каналы уведомлений',
    optional: false,
    depends_on: [],
    notes_md: 'Not before the **mobile** app.',
    ...over,
  })

const user = (role: 'lead' | 'member') =>
  ({
    id: role === 'lead' ? 1 : 4,
    username: role,
    name: role,
    role,
    is_active: true,
    must_change_password: false,
    avatar_color: null,
  }) as User

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => json(404, { detail: 'nope', code: 'not_found' })),
  )
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const renderDetail = (data: PhaseDetailData, role: 'lead' | 'member' = 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user(role)))
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[`/roadmap/${data.num}`]}>
        <App>
          <PhaseDetail phase={data} isLead={role === 'lead'} ticketsSlot={<p>tickets table</p>} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const card = (title: string) =>
  screen.getByText(title, { selector: '.ant-card-head-title, .ant-card-head-title *' }).closest(
    '.ant-card',
  ) as HTMLElement

describe('PhaseDetail', () => {
  it('shows the meta row: status, area, optional, schedule and spec labels linking to the board', () => {
    renderDetail(phase())
    expect(screen.getByText('To do')).toBeInTheDocument()
    expect(screen.getByText('FULLSTACK')).toBeInTheDocument()
    expect(screen.getByText('Optional')).toBeInTheDocument()
    expect(screen.getByText('W3–W4 (демо 1)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Board filtered by spec:messaging' })).toHaveAttribute(
      'href',
      '/board?label=spec%3Amessaging',
    )
  })

  it('shows the planned dates with the on-track state and what the plan expects', () => {
    renderDetail(
      phase({
        start_date: '2026-11-09',
        due_date: '2026-11-20',
        progress: { done: 5, total: 10, open_tickets: 5, by_status: {} },
        track: { state: 'behind', expected_pct: 70, expected_done: 7, days_left: 2 },
      }),
    )
    expect(screen.getByText('Nov 9 – Nov 20')).toBeInTheDocument()
    expect(screen.getByText('Behind')).toBeInTheDocument()
    expect(screen.getByText('plan: 7 of 10 done by today · 2 days left')).toBeInTheDocument()
  })

  it('shows no dates and no on-track tag for a phase without dates', () => {
    renderDetail(phase())
    expect(document.querySelector('[data-track]')).toBeNull()
  })

  it('lists only unfinished dependencies in the readiness line, and every one under Depends on', () => {
    renderDetail(phase())
    const deps = card('Dependencies')
    expect(within(deps).getByText(/Waiting on/)).toBeInTheDocument()
    const list = within(deps).getByRole('list', { name: 'Depends on' })
    const rows = within(list).getAllByRole('listitem')
    // Number order: 3 before 4.
    expect(rows[0]).toHaveTextContent('Auth — login, roles')
    expect(within(rows[0]).getByText('Done')).toBeInTheDocument()
    expect(rows[1]).toHaveTextContent('Profiles — avatars')
    expect(within(deps).getByText('No phase waits for this one.')).toBeInTheDocument()
  })

  it('says nothing waits and nothing blocks when a phase has no dependencies', () => {
    renderDetail(phase({ depends_on: [], blocks: [] }))
    const deps = card('Dependencies')
    expect(within(deps).getByText('Nothing. This phase can start any time.')).toBeInTheDocument()
    expect(within(deps).getByText('No phase waits for this one.')).toBeInTheDocument()
    expect(within(deps).getByText('Ready')).toBeInTheDocument()
  })

  it('reads the empty goal and criteria lines with no hint for a member', () => {
    renderDetail(phase({ goal: '', success_criteria: [] }))
    expect(screen.getByText('No goal written yet.')).toBeInTheDocument()
    expect(screen.getByText('No success criteria yet.')).toBeInTheDocument()
    expect(screen.queryByText(/in Edit phase/)).toBeNull()
  })

  it('adds the Edit phase hints for a lead', () => {
    renderDetail(phase({ goal: '  ', success_criteria: [] }), 'lead')
    expect(screen.getByText('No goal written yet. Add one in Edit phase.')).toBeInTheDocument()
    expect(screen.getByText('No success criteria yet. Add them in Edit phase.')).toBeInTheDocument()
  })

  it('shows a backlog phase with the Backlog crumb, no scope line and a Why deferred card', () => {
    renderDetail(backlog())
    const crumbs = document.querySelector('.ant-breadcrumb') as HTMLElement
    expect(within(crumbs).getByText('Backlog')).toBeInTheDocument()
    expect(within(crumbs).getByText('999.4')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', {
        level: 3,
        name: '999.4 · Web Push и email как дополнительные каналы уведомлений',
      }),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('phase-scope')).toBeNull()
    expect(screen.getByText('To do')).toBeInTheDocument()
    const why = card('Why deferred')
    expect(within(why).getByText('mobile').tagName).toBe('STRONG')
    expect(screen.queryByText('Notes')).toBeNull()
  })

  it('titles the notes card Notes on a numbered phase and hides it when empty', () => {
    const { unmount } = renderDetail(phase({ notes_md: 'Check the **load** test.' }))
    expect(within(card('Notes')).getByText('load').tagName).toBe('STRONG')
    unmount()
    renderDetail(phase({ notes_md: '   ' }))
    expect(screen.queryByText('Notes')).toBeNull()
    expect(screen.queryByText('Why deferred')).toBeNull()
  })

  it('renders no img element for an inline HTML image tag in the goal (sanitised)', () => {
    renderDetail(phase({ goal: 'Before <img src=x onerror="alert(1)"> after' }))
    const goal = card('Goal')
    expect(goal.querySelector('img')).toBeNull()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  it('renders criteria, titles and the scope as text, never markup', () => {
    renderDetail(
      phase({
        theme: '<b>Bold</b>',
        scope: ['<img src=x onerror=alert(1)>'],
        success_criteria: ['**not bold** <i>x</i>'],
        depends_on: [{ num: '3', title: '<img src=y>', status: 'DONE' }],
      }),
    )
    expect(screen.getByRole('heading', { level: 3, name: '5 · <b>Bold</b>' })).toBeInTheDocument()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(screen.getByText('**not bold** <i>x</i>')).toBeInTheDocument()
    expect(document.querySelector('img, b, i')).toBeNull()
  })

  it('puts the tickets slot in the Tickets card with the count, or the empty line', () => {
    const { unmount } = renderDetail(
      phase({
        tickets: [{ id: 1 } as PhaseDetailData['tickets'][number]],
        progress: { done: 0, total: 1, open_tickets: 1, by_status: {} },
      }),
    )
    const tickets = card('Tickets')
    expect(within(tickets).getByText('tickets table')).toBeInTheDocument()
    expect(within(tickets).getByText('1')).toBeInTheDocument()
    expect(screen.getByText('0 / 1 done · 1 open ticket')).toBeInTheDocument()
    unmount()
    renderDetail(phase())
    expect(screen.queryByText('tickets table')).toBeNull()
    expect(
      screen.getByText('No tickets in this phase yet. Set the Phase field on a ticket to add it here.'),
    ).toBeInTheDocument()
  })

  it('gives a lead the status Select and the More menu on a numbered phase', async () => {
    renderDetail(phase(), 'lead')
    expect(await screen.findByRole('combobox', { name: 'Phase status' })).toBeInTheDocument()
    expect(screen.queryByText('To do', { selector: '.ant-tag, .ant-tag *' })).toBeNull()
    expect(screen.getByRole('button', { name: 'More actions for phase 5' })).toBeInTheDocument()
  })

  it('shows a lead the To do tag and no Select on a backlog phase, and keeps More', () => {
    renderDetail(backlog(), 'lead')
    expect(screen.queryByRole('combobox', { name: 'Phase status' })).toBeNull()
    expect(screen.getByText('To do')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'More actions for phase 999.4' })).toBeInTheDocument()
  })

  it('shows a member no status Select, no More menu and no Edit phase hints (absent, not disabled)', () => {
    renderDetail(phase({ goal: '', success_criteria: [] }), 'member')
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull()
    expect(screen.queryByText(/in Edit phase/)).toBeNull()
    expect(screen.queryByRole('button', { name: /Edit phase/ })).toBeNull()
    expect(screen.getByText('To do')).toBeInTheDocument()
  })

  it('gives a lead Edit phase next to More, opening the editor on the loaded phase', async () => {
    renderDetail(phase(), 'lead')
    const edit = screen.getByRole('button', { name: /Edit phase/ })
    const more = screen.getByRole('button', { name: 'More actions for phase 5' })
    const actions = screen.getByTestId('phase-lead-actions')
    expect(actions).toContainElement(edit)
    expect(actions).toContainElement(more)
    fireEvent.click(edit)
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Edit phase 5')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Theme')).toHaveValue('Каналы и сообщения')
    expect(within(dialog).getByRole('button', { name: 'Save phase' })).toBeInTheDocument()
  })

  it('gives a lead Edit phase on a backlog phase too', () => {
    renderDetail(backlog(), 'lead')
    expect(screen.getByRole('button', { name: /Edit phase/ })).toBeInTheDocument()
  })
})
