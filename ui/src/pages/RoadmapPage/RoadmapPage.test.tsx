import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { ImportReport, PhaseRow, RoadmapResponse } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { RoadmapOverview } from '@/widgets/RoadmapOverview'
import { RoadmapPage } from './RoadmapPage'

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

// AntD's Statistic and Tag measure nothing, but Card/Grid helpers may; jsdom has no ResizeObserver.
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

const row = (over: Partial<PhaseRow> = {}): PhaseRow => ({
  id: 5,
  num: '5',
  title: 'Каналы и сообщения — каналы и ЛС, отправка со статусом',
  theme: 'Каналы и сообщения',
  scope: ['каналы и ЛС', 'отправка со статусом'],
  is_backlog: false,
  area: 'FULLSTACK',
  status: 'TODO',
  optional: false,
  schedule: 'W3–W4 (демо 1)',
  start_date: null,
  due_date: null,
  track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
  spec_labels: [],
  notes_md: null,
  depends_on: [],
  blocks: [],
  ready: true,
  progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
  closed_at: null,
  revision: 1,
  ...over,
})

const roadmap = (over: Partial<RoadmapResponse> = {}): RoadmapResponse => ({
  counts: { TODO: 13, IN_PROGRESS: 1, DONE: 2, backlog: 4 },
  open: [
    row(),
    row({
      id: 15,
      num: '15',
      title: 'Голосовые комнаты ★ — комнаты, вход и выход',
      theme: 'Голосовые комнаты ★',
      scope: ['комнаты', 'вход и выход'],
      status: 'IN_PROGRESS',
      optional: true,
    }),
  ],
  recently_closed: [],
  backlog: [],
  track: {
    state: 'no_dates',
    today: '2026-11-18',
    start_date: null,
    due_date: null,
    done: 0,
    expected_done: 0,
    total: 0,
    phases: { no_dates: 0, upcoming: 0, on_track: 0, behind: 0, overdue: 0, done: 0 },
  },
  tickets: { total: 0, done: 0, in_progress: 0, remaining: 0, wontfix: 0, by_status: {} },
  ...over,
})

const member = {
  id: 4,
  username: 'max',
  name: 'Max',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const fetchMock = vi.fn()
const requests: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

type Reply = RoadmapResponse | 'pending' | 500

const EMPTY: RoadmapResponse = {
  counts: { TODO: 0, IN_PROGRESS: 0, DONE: 0, backlog: 0 },
  open: [],
  recently_closed: [],
  backlog: [],
  track: {
    state: 'no_dates',
    today: '2026-11-18',
    start_date: null,
    due_date: null,
    done: 0,
    expected_done: 0,
    total: 0,
    phases: { no_dates: 0, upcoming: 0, on_track: 0, behind: 0, overdue: 0, done: 0 },
  },
  tickets: { total: 0, done: 0, in_progress: 0, remaining: 0, wontfix: 0, by_status: {} },
}

const makeStore = (role: 'lead' | 'member' = 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...member, id: role === 'lead' ? 1 : 4, role } as User))
  return store
}

// `replies` answer GET /roadmap in turn; the last one repeats. `imports` answer
// POST /roadmap/import the same way.
const renderPage = (
  replies: Reply | Reply[] = roadmap(),
  role: 'lead' | 'member' = 'member',
  imports: ImportReport[] = [],
  // Answers GET /phases?view=all (the timeline's rows); without it the request fails and the
  // timeline falls back to the overview's phases.
  phaseList?: PhaseRow[],
) => {
  const queue = Array.isArray(replies) ? [...replies] : [replies]
  const importQueue = [...imports]
  const store = makeStore(role)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    if (path === '/roadmap/import' && req.method === 'POST' && importQueue.length > 0) {
      const reply = importQueue.length > 1 ? importQueue.shift()! : importQueue[0]
      return json(200, reply)
    }
    if (path === '/roadmap') {
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, reply)
    }
    if (path === '/phases' && phaseList) return json(200, { phases: phaseList })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/roadmap']}>
        <App>
          <Routes>
            <Route path="/roadmap" element={<RoadmapPage />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

// A Statistic tile by its title: the card that holds the title text.
const tile = (title: string) =>
  screen.getByText(title, { selector: '.ant-statistic-title' }).closest('.ant-card') as HTMLElement

describe('RoadmapPage: overview', () => {
  it('draws the timeline from the full phase list and the server track', async () => {
    const dated = (num: string, id: number, over: Partial<PhaseRow> = {}) =>
      row({
        id,
        num,
        start_date: '2026-11-09',
        due_date: '2026-11-20',
        progress: { done: 5, total: 10, open_tickets: 5, by_status: {} },
        track: { state: 'behind', expected_pct: 70, expected_done: 7, days_left: 2 },
        ...over,
      })
    const track = {
      state: 'behind',
      today: '2026-11-18',
      start_date: '2026-11-09',
      due_date: '2026-11-20',
      done: 5,
      expected_done: 7,
      total: 10,
      phases: { no_dates: 1, upcoming: 0, on_track: 0, behind: 1, overdue: 0, done: 1 },
    } as RoadmapResponse['track']
    // The overview holds phase 5 only; the full list adds a closed phase and a backlog item.
    renderPage(roadmap({ open: [dated('5', 5)], track }), 'member', [], [
      row({ id: 1, num: '1', status: 'DONE', track: { ...row().track, state: 'done' } }),
      dated('5', 5),
      row({ id: 90, num: '999.1', is_backlog: true, theme: null, title: 'Потом' }),
    ])
    const list = await screen.findByRole('list', { name: 'Roadmap timeline' })
    await waitFor(() => expect(within(list).getAllByRole('listitem')).toHaveLength(2))
    expect(requests).toContain('/phases')
    expect(within(list).queryByText('Потом')).toBeNull()
    expect(within(list).getByRole('img')).toHaveAccessibleName(
      'Phase 5: Nov 9 – Nov 20, 5 of 10 tickets done, Behind',
    )
    expect(screen.getByTestId('timeline-overall')).toHaveTextContent(
      'By today the plan expects 7 of 10 tickets done; 5 are done.',
    )
  })

  it('says no phase has dates when none does, and still shows the overview', async () => {
    renderPage()
    expect(await screen.findByText(/No phase has dates yet\./)).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Open phases' })).toBeInTheDocument()
  })

  it('fetches the roadmap and shows the four status tiles', async () => {
    renderPage()
    expect(await screen.findByRole('list', { name: 'Open phases' })).toBeInTheDocument()
    expect(requests).toContain('/roadmap')
    expect(screen.getByRole('heading', { level: 3, name: 'Roadmap' })).toBeInTheDocument()
    expect(
      screen.getByText(
        'What the team builds next, phase by phase. Open a phase for its goal, success criteria and tickets.',
      ),
    ).toBeInTheDocument()
    expect(within(tile('To do')).getByText('13')).toBeInTheDocument()
    expect(within(tile('In progress')).getByText('1')).toBeInTheDocument()
    expect(within(tile('Done')).getByText('2')).toBeInTheDocument()
    expect(within(tile('Backlog')).getByText('4')).toBeInTheDocument()
  })

  it('lists one row per open phase with its link, status word and Optional tag', async () => {
    renderPage()
    const list = await screen.findByRole('list', { name: 'Open phases' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows).toHaveLength(2)

    const five = within(rows[0]).getByRole('link', {
      name: 'Phase 5: Каналы и сообщения — каналы и ЛС, отправка со статусом',
    })
    expect(five).toHaveAttribute('href', '/roadmap/5')
    expect(within(rows[0]).getByText('To do')).toBeInTheDocument()
    expect(within(rows[0]).queryByText('Optional')).toBeNull()

    const fifteen = within(rows[1]).getByRole('link', {
      name: 'Phase 15: Голосовые комнаты ★ — комнаты, вход и выход',
    })
    expect(fifteen).toHaveAttribute('href', '/roadmap/15')
    expect(within(rows[1]).getByText('In progress')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Optional')).toBeInTheDocument()
    // The card title carries the open count.
    expect(screen.getByText('Open phases').parentElement).toHaveTextContent('Open phases2')
  })
})

// A card by its title text.
const cardTitled = (title: string) =>
  screen
    .getByText(title, { selector: '.ant-card-head-title, .ant-card-head-title *' })
    .closest('.ant-card') as HTMLElement

describe('RoadmapPage: states', () => {
  it('shows tile, Open phases and Recently closed skeletons while it loads', async () => {
    const { container } = renderPage('pending')
    await waitFor(() => expect(requests).toContain('/roadmap'))
    const tiles = container.querySelectorAll('.ant-card-small')
    expect(tiles).toHaveLength(4)
    tiles.forEach((t) => {
      expect(t.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(1)
    })
    expect(cardTitled('Open phases').querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(
      6,
    )
    expect(
      cardTitled('Recently closed').querySelectorAll('.ant-skeleton-paragraph > li'),
    ).toHaveLength(2)
    expect(screen.queryByRole('list', { name: 'Open phases' })).toBeNull()
  })

  it('replaces tiles and sections with a reload Alert when the roadmap fails', async () => {
    renderPage([500, roadmap()])
    expect(await screen.findByText("Couldn't load the roadmap.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    expect(screen.queryByText('To do', { selector: '.ant-statistic-title' })).toBeNull()
    expect(screen.queryByText('Open phases')).toBeNull()

    const before = requests.filter((p) => p === '/roadmap').length
    fireEvent.click(screen.getByRole('button', { name: 'Reload roadmap' }))
    expect(await screen.findByRole('list', { name: 'Open phases' })).toBeInTheDocument()
    expect(requests.filter((p) => p === '/roadmap').length).toBe(before + 1)
    expect(screen.queryByText("Couldn't load the roadmap.")).toBeNull()
  })

  it('tells a member the roadmap is empty, with no action', async () => {
    renderPage(EMPTY)
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(
      screen.getByText('Your lead adds the phases here. Check back later.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('Import the roadmap file, or add the first phase by hand.'),
    ).toBeNull()
    expect(screen.queryByRole('button')).toBeNull()
    expect(screen.queryByText('To do', { selector: '.ant-statistic-title' })).toBeNull()
  })

  it('tells a lead how to start an empty roadmap', async () => {
    renderPage(EMPTY, 'lead')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(
      screen.getByText('Import the roadmap file, or add the first phase by hand.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Your lead adds the phases here. Check back later.')).toBeNull()
  })

  it('sets the document title while open and restores it on unmount', async () => {
    document.title = 'Before'
    const { unmount } = renderPage()
    await screen.findByRole('list', { name: 'Open phases' })
    expect(document.title).toBe(`Roadmap · ${APP_NAME}`)
    unmount()
    expect(document.title).toBe('Before')
  })

  it('renders markup in a phase title as literal text', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    const { container } = renderPage(
      roadmap({ open: [row({ title: `${evil} — x`, theme: evil, scope: ['x'] })] }),
    )
    const list = await screen.findByRole('list', { name: 'Open phases' })
    expect(within(list).getByText(evil)).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
  })
})

describe('RoadmapPage: New phase (lead)', () => {
  it('shows New phase in the header to a lead and opens the New phase drawer', async () => {
    renderPage(roadmap(), 'lead')
    await screen.findByRole('list', { name: 'Open phases' })
    const buttons = screen.getAllByRole('button', { name: /New phase/ })
    expect(buttons).toHaveLength(1)
    fireEvent.click(buttons[0])
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('New phase')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Create phase' })).toBeInTheDocument()
    // The open rows hold 5 and 15: the default is the next whole number.
    expect(within(dialog).getByLabelText('Number')).toHaveValue('16')
  })

  it('shows New phase in the header and in the empty state of an empty roadmap', async () => {
    renderPage(EMPTY, 'lead')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /New phase/ })).toHaveLength(2)
  })

  it('shows a member no New phase, in the header or the empty state', async () => {
    renderPage(EMPTY, 'member')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /New phase/ })).toBeNull()
    renderPage(roadmap(), 'member')
    await screen.findByRole('list', { name: 'Open phases' })
    expect(screen.queryByRole('button', { name: /New phase/ })).toBeNull()
  })
})

describe('RoadmapOverview: empty slot', () => {
  it('renders the actions the page passes for a lead', () => {
    render(
      <MemoryRouter>
        <RoadmapOverview
          data={EMPTY}
          isLead
          emptyActions={<button type="button">New phase</button>}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText('No roadmap yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /New phase/ })).toBeInTheDocument()
  })

  it('shows no actions to a member even when given some', () => {
    render(
      <MemoryRouter>
        <RoadmapOverview
          data={EMPTY}
          isLead={false}
          emptyActions={<button type="button">New phase</button>}
        />
      </MemoryRouter>,
    )
    expect(
      screen.getByText('Your lead adds the phases here. Check back later.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button')).toBeNull()
  })
})

describe('RoadmapPage: Import roadmap (lead, D-15)', () => {
  it('shows Import roadmap in the header after New phase, not primary, and opens the Modal', async () => {
    renderPage(roadmap(), 'lead')
    await screen.findByRole('list', { name: 'Open phases' })
    const imports = screen.getAllByRole('button', { name: /Import roadmap/ })
    expect(imports).toHaveLength(1)
    expect(imports[0]).not.toHaveClass('ant-btn-primary')
    const header = imports[0].parentElement as HTMLElement
    const names = within(header)
      .getAllByRole('button')
      .map((b) => b.textContent)
    expect(names).toEqual(['New phase', 'Import roadmap'])
    fireEvent.click(imports[0])
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Choose a roadmap file')).toBeInTheDocument()
  })

  it('makes Import roadmap the primary action of an empty roadmap, New phase beside it', async () => {
    renderPage(EMPTY, 'lead')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    const imports = screen.getAllByRole('button', { name: /Import roadmap/ })
    expect(imports).toHaveLength(2)
    const empty = screen.getByText('No roadmap yet').closest('.ant-empty') as HTMLElement
    const inEmpty = within(empty).getByRole('button', { name: /Import roadmap/ })
    expect(inEmpty).toHaveClass('ant-btn-primary')
    expect(within(empty).getByRole('button', { name: /New phase/ })).not.toHaveClass(
      'ant-btn-primary',
    )
    expect(within(empty).getAllByRole('button').map((b) => b.textContent)).toEqual([
      'Import roadmap',
      'New phase',
    ])
  })

  it('keeps the result open when the first import fills an empty roadmap', async () => {
    const counts = (create = 0) => ({ create, unchanged: 0, differs: 0 })
    const preview: ImportReport = {
      applied: false,
      phases: counts(2),
      backlog: counts(0),
      links_add: 0,
      tickets: { create: 3, create_todo: 3, create_backlog: 0, exists: 0, deleted_skipped: 0 },
      phase_rows: [],
      ticket_rows: [],
      warnings: [],
      created_keys: null,
    }
    const applied: ImportReport = {
      ...preview,
      applied: true,
      created_keys: { first: 'UL-1', last: 'UL-3' },
    }
    // Empty at first; the refetch after the apply returns the imported phases.
    renderPage([EMPTY, roadmap()], 'lead', [preview, applied])
    const empty = (await screen.findByText('No roadmap yet')).closest('.ant-empty') as HTMLElement
    fireEvent.click(within(empty).getByRole('button', { name: /Import roadmap/ }))
    const dialog = await screen.findByRole('dialog')

    const content = JSON.stringify({ phases: [{ num: '1', title: 'Основа — вход' }], backlog: [] })
    const file = new File([content], 'slack-analog-roadmap.json', { type: 'application/json' })
    Object.defineProperty(file, 'text', { value: () => Promise.resolve(content) })
    const input = dialog.querySelector('input[type="file"]') as HTMLInputElement
    fireEvent.change(input, { target: { files: [file] } })
    await within(dialog).findByText('Preview')

    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    // The apply invalidates the roadmap: the page leaves its empty state…
    await waitFor(() => expect(screen.queryByText('No roadmap yet')).toBeNull())
    await waitFor(() => expect(requests.filter((p) => p === '/roadmap')).toHaveLength(2))
    // …and the dialog still shows the result with the created key range.
    const open = await screen.findByRole('dialog')
    expect(within(open).getByText('Roadmap imported')).toBeInTheDocument()
    expect(within(open).getByRole('link', { name: 'UL-1' })).toHaveAttribute('href', '/tickets/UL-1')
    expect(within(open).getByRole('link', { name: 'UL-3' })).toHaveAttribute('href', '/tickets/UL-3')
    expect(within(open).getByRole('button', { name: 'Back to roadmap' })).toBeInTheDocument()
  })

  it('shows a member no Import roadmap, in the header or the empty state', async () => {
    renderPage(EMPTY, 'member')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Import roadmap/ })).toBeNull()
  })
})

describe('RoadmapPage: member view (D-12, U26)', () => {
  it('shows a member the same roadmap with no lead control at all', async () => {
    renderPage(roadmap(), 'member')
    const list = await screen.findByRole('list', { name: 'Open phases' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    expect(screen.queryByRole('button', { name: /New phase/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Import roadmap/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Edit phase/ })).toBeNull()
    expect(screen.queryByRole('combobox', { name: 'Phase status' })).toBeNull()
    // Absent, not disabled.
    expect(document.querySelector('button[disabled]')).toBeNull()
  })

  it('shows a member an empty roadmap with no actions', async () => {
    renderPage(EMPTY, 'member')
    expect(await screen.findByText('No roadmap yet')).toBeInTheDocument()
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
