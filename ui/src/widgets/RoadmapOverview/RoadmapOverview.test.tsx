import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PhaseLinkRef, PhaseRow, RoadmapResponse } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { RoadmapOverview } from './RoadmapOverview'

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

// jsdom has no ResizeObserver; AntD's Tooltip and Collapse helpers may ask for one.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

/** A viewport `width` px wide: answers AntD's min-width / max-width breakpoint queries. */
const viewport = (width: number) => {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    const matches = (!min || width >= Number(min[1])) && (!max || width <= Number(max[1]))
    return {
      matches,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    } as MediaQueryList
  })
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const dep = (num: string, status: string, title = `Phase ${num} title`): PhaseLinkRef => ({
  num,
  status,
  title,
})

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
  counts: { TODO: 1, IN_PROGRESS: 0, DONE: 0, backlog: 0 },
  open: [row()],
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

const fetchMock = vi.fn()
const requests: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  viewport(1280)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

type DoneReply = PhaseRow[] | 500

/** Renders the widget alone; `done` answers GET /phases?view=done in turn (the last repeats). */
const renderOverview = (data: RoadmapResponse, done: DoneReply[] = [[]]) => {
  const queue = [...done]
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(`${path}${url.search}`)
    if (path === '/phases') {
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, { phases: reply })
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const store = configureStore({
    reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <RoadmapOverview data={data} isLead={false} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const openList = () => screen.getByRole('list', { name: 'Open phases' })
const openRow = (num: string) =>
  within(openList())
    .getAllByRole('listitem')
    // The row's own title link (dependency links in other rows also name the phase).
    .find((li) =>
      li.querySelector('a.phase-title-link')?.getAttribute('aria-label')?.startsWith(`Phase ${num}: `),
    )!

describe('RoadmapOverview open phase rows', () => {
  it('reads Ready for a TODO phase whose dependencies are all done', () => {
    renderOverview(roadmap({ open: [row({ depends_on: [dep('3', 'DONE'), dep('4', 'DONE')] })] }))
    const li = openRow('5')
    expect(within(li).getByText('Ready')).toBeInTheDocument()
    expect(within(li).queryByText(/Waiting on/)).toBeNull()
  })

  it('reads Ready for a TODO phase with no dependencies', () => {
    renderOverview(roadmap())
    expect(within(openRow('5')).getByText('Ready')).toBeInTheDocument()
  })

  it('lists only the unfinished dependencies, in number order, each a link', () => {
    renderOverview(
      roadmap({
        open: [
          row({
            depends_on: [dep('4', 'IN_PROGRESS'), dep('2', 'DONE'), dep('3', 'TODO', 'Файлы — загрузка')],
          }),
        ],
      }),
    )
    const li = openRow('5')
    expect(within(li).queryByText('Ready')).toBeNull()
    const waiting = within(li).getByText(/Waiting on/)
    expect(waiting).toHaveTextContent(/^Waiting on 3, 4$/)
    const links = within(waiting).getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['3', '4'])
    expect(links[0]).toHaveAttribute('href', '/roadmap/3')
    expect(links[0]).toHaveAttribute('title', '3 · Файлы — загрузка · To do')
    expect(links[0]).toHaveAccessibleName('Phase 3: Файлы — загрузка, To do')
    expect(links[1]).toHaveAccessibleName('Phase 4: Phase 4 title, In progress')
  })

  it('shows neither Ready nor Waiting on for an IN_PROGRESS phase whose dependencies are done', () => {
    renderOverview(
      roadmap({ open: [row({ status: 'IN_PROGRESS', depends_on: [dep('3', 'DONE')] })] }),
    )
    const li = openRow('5')
    expect(within(li).queryByText('Ready')).toBeNull()
    expect(within(li).queryByText(/Waiting on/)).toBeNull()
  })

  it('shows Waiting on for an IN_PROGRESS phase while a dependency is unfinished', () => {
    renderOverview(
      roadmap({ open: [row({ status: 'IN_PROGRESS', depends_on: [dep('3', 'TODO')] })] }),
    )
    expect(within(openRow('5')).getByText(/Waiting on/)).toHaveTextContent('Waiting on 3')
  })

  it('lists every blocked phase in number order as links, and omits Blocks when none', () => {
    renderOverview(
      roadmap({
        open: [
          row({ blocks: [dep('10', 'TODO'), dep('6', 'TODO'), dep('7', 'IN_PROGRESS')] }),
          row({ id: 6, num: '6', title: 'Шестая — x', theme: 'Шестая', scope: ['x'] }),
        ],
      }),
    )
    const blocks = within(openRow('5')).getByText(/^Blocks/)
    expect(blocks).toHaveTextContent(/^Blocks 6, 7, 10$/)
    expect(within(blocks).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
      '/roadmap/6',
      '/roadmap/7',
      '/roadmap/10',
    ])
    expect(within(openRow('6')).queryByText(/^Blocks/)).toBeNull()
  })

  it('shows the area tag and the schedule, and leaves the schedule out when empty', () => {
    renderOverview(
      roadmap({
        open: [row(), row({ id: 6, num: '6', title: 'Шестая — x', theme: 'Шестая', scope: ['x'], schedule: null, area: 'BACKEND' })],
      }),
    )
    expect(within(openRow('5')).getByText('FULLSTACK')).toBeInTheDocument()
    expect(within(openRow('5')).getByText('W3–W4 (демо 1)')).toBeInTheDocument()
    expect(within(openRow('6')).getByText('BACKEND')).toBeInTheDocument()
    expect(openRow('6').querySelector('.anticon-calendar')).toBeNull()
  })

  it('reads No tickets yet with no bar when the phase has no tickets', () => {
    renderOverview(roadmap())
    const li = openRow('5')
    expect(within(li).getByText('No tickets yet')).toBeInTheDocument()
    expect(within(li).queryByRole('progressbar')).toBeNull()
  })

  it('draws the ticket bar with the count words, never a percentage', () => {
    renderOverview(
      roadmap({ open: [row({ progress: { done: 3, total: 10, open_tickets: 7, by_status: {} } })] }),
    )
    const li = openRow('5')
    const bar = within(li).getByRole('progressbar', { name: 'Phase 5 tickets' })
    expect(bar).toHaveAttribute('aria-valuetext', '3 of 10 done')
    expect(within(li).getByText('3 / 10 done')).toBeInTheDocument()
    expect(li).not.toHaveTextContent('%')
  })

  it('shows the Optional tag and keeps the imported title untouched', () => {
    renderOverview(
      roadmap({
        open: [
          row({
            id: 15,
            num: '15',
            title: 'Голосовые комнаты ★ — комнаты, вход и выход',
            theme: 'Голосовые комнаты ★',
            scope: ['комнаты', 'вход и выход'],
            optional: true,
          }),
        ],
      }),
    )
    const li = openRow('15')
    expect(within(li).getByText('Optional')).toBeInTheDocument()
    expect(within(li).getByText('Голосовые комнаты ★')).toBeInTheDocument()
  })

  it('renders dependency titles as text, never as markup', () => {
    renderOverview(
      roadmap({ open: [row({ depends_on: [dep('3', 'TODO', '<img src=x onerror=alert(1)>')] })] }),
    )
    const link = within(openRow('5')).getByRole('link', { name: /^Phase 3:/ })
    expect(link).toHaveAttribute('title', '3 · <img src=x onerror=alert(1)> · To do')
    expect(document.querySelector('img')).toBeNull()
  })

  it('indents lines 2 and 3 under the title from md, and not below md', () => {
    renderOverview(roadmap())
    const wideLine2 = within(openRow('5')).getByText('FULLSTACK').parentElement!
    expect(wideLine2).toHaveStyle({ paddingInlineStart: '64px' })
  })

  it('puts the title on its own line below md', () => {
    viewport(375)
    renderOverview(roadmap())
    const li = openRow('5')
    const line2 = within(li).getByText('FULLSTACK').parentElement!
    expect(line2.style.paddingInlineStart).toBe('')
    const chipLine = li.querySelector('code')!.closest('.ant-flex')!
    expect(chipLine).not.toContainElement(within(li).getByRole('link', { name: /^Phase 5: / }))
  })
})

/** A Done phase closed `daysAgo` days before 2026-11-08 noon UTC. */
const done = (num: string, daysAgo: number, over: Partial<PhaseRow> = {}): PhaseRow =>
  row({
    id: 100 + Number(num),
    num,
    title: `Тема ${num} — объём ${num}`,
    theme: `Тема ${num}`,
    scope: [`объём ${num}`],
    status: 'DONE',
    closed_at: new Date(Date.UTC(2026, 10, 8, 12) - daysAgo * 86_400_000).toISOString(),
    ...over,
  })

/** Done phases 1..n, phase n closed most recently (so the newest first order is n, n-1, …). */
const doneRange = (n: number) => Array.from({ length: n }, (_, i) => done(String(i + 1), n - i))

const closedList = () => screen.getByRole('list', { name: 'Recently closed' })
const closedNums = () =>
  within(closedList())
    .getAllByRole('listitem')
    .map((li) => li.querySelector('a')!.getAttribute('href')!.replace('/roadmap/', ''))

const backlogItem = (num: string, over: Partial<PhaseRow> = {}): PhaseRow =>
  row({
    id: 900 + Number(num.split('.')[1]),
    num,
    title: `Идея ${num}`,
    theme: null,
    scope: [],
    is_backlog: true,
    schedule: null,
    start_date: null,
    due_date: null,
    track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
    ...over,
  })

describe('RoadmapOverview recently closed', () => {
  it('lists the closed phases newest first with their closed date', () => {
    const rows = [done('3', 1), done('1', 9), done('2', 4)]
    renderOverview(roadmap({ counts: { TODO: 1, IN_PROGRESS: 0, DONE: 3, backlog: 0 }, recently_closed: rows }))
    expect(closedNums()).toEqual(['3', '2', '1'])
    const first = within(closedList()).getAllByRole('listitem')[0]
    expect(within(first).getByText(`Closed ${formatTimestamp(rows[0].closed_at!)}`)).toBeInTheDocument()
    const link = within(first).getByRole('link', { name: 'Phase 3: Тема 3 — объём 3' })
    expect(link).toHaveAttribute('title', 'Тема 3 — объём 3')
  })

  it('says so when no phase is closed yet', () => {
    renderOverview(roadmap())
    expect(screen.getByText('No phases closed yet.')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Recently closed' })).toBeNull()
  })

  it('has no Show all button with exactly 8 done phases', () => {
    renderOverview(
      roadmap({ counts: { TODO: 1, IN_PROGRESS: 0, DONE: 8, backlog: 0 }, recently_closed: doneRange(8).reverse() }),
    )
    expect(closedNums()).toHaveLength(8)
    expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull()
  })

  it('loads every done phase once on Show all, newest closed first, and Show fewer goes back to 8', async () => {
    const all = doneRange(12)
    const recent = [...all].reverse().slice(0, 8)
    renderOverview(
      roadmap({ counts: { TODO: 1, IN_PROGRESS: 0, DONE: 12, backlog: 0 }, recently_closed: recent }),
      // The server lists by number; the card sorts by closed date.
      [all],
    )
    expect(closedNums()).toHaveLength(8)
    expect(requests).toEqual([])

    fireEvent.click(screen.getByRole('button', { name: 'Show all 12 done phases' }))
    await waitFor(() => expect(closedNums()).toHaveLength(12))
    expect(closedNums()).toEqual(['12', '11', '10', '9', '8', '7', '6', '5', '4', '3', '2', '1'])
    expect(requests).toEqual(['/phases?view=done'])

    fireEvent.click(screen.getByRole('button', { name: 'Show fewer' }))
    expect(closedNums()).toEqual(['12', '11', '10', '9', '8', '7', '6', '5'])

    fireEvent.click(screen.getByRole('button', { name: 'Show all 12 done phases' }))
    await waitFor(() => expect(closedNums()).toHaveLength(12))
    expect(requests).toEqual(['/phases?view=done'])
  })

  it('shows the failure inside the card and reloads the done phases', async () => {
    const all = doneRange(12)
    renderOverview(
      roadmap({
        counts: { TODO: 1, IN_PROGRESS: 0, DONE: 12, backlog: 0 },
        recently_closed: [...all].reverse().slice(0, 8),
      }),
      [500, all],
    )
    fireEvent.click(screen.getByRole('button', { name: 'Show all 12 done phases' }))
    const card = closedList().closest('.ant-card') as HTMLElement
    expect(await within(card).findByText("Couldn't load the done phases.")).toBeInTheDocument()

    fireEvent.click(within(card).getByRole('button', { name: 'Reload done phases' }))
    await waitFor(() => expect(closedNums()).toHaveLength(12))
    expect(screen.queryByText("Couldn't load the done phases.")).toBeNull()
  })
})

describe('RoadmapOverview backlog', () => {
  const items = [
    backlogItem('999.10', { area: 'INFRA' }),
    backlogItem('999.2', {
      area: 'FRONTEND',
      notes_md: '**Позже:** нужен *PWA*.\nВторая строка <b>не</b> разметка.',
    }),
  ]

  it('starts collapsed, with the count and the hint in its header', () => {
    renderOverview(roadmap({ counts: { TODO: 1, IN_PROGRESS: 0, DONE: 0, backlog: 2 }, backlog: items }))
    const header = screen.getByRole('button', { name: /Backlog/ })
    expect(header).toHaveAttribute('aria-expanded', 'false')
    expect(header).toHaveTextContent('Backlog')
    expect(header).toHaveTextContent('2')
    expect(header).toHaveTextContent('Ideas parked for later (999.x).')
    expect(screen.queryByRole('list', { name: 'Backlog' })).toBeNull()
  })

  it('lists the items in 999.N order with the area tag and the notes as plain text', () => {
    renderOverview(roadmap({ counts: { TODO: 1, IN_PROGRESS: 0, DONE: 0, backlog: 2 }, backlog: items }))
    fireEvent.click(screen.getByRole('button', { name: /Backlog/ }))
    const list = screen.getByRole('list', { name: 'Backlog' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows.map((li) => li.querySelector('a.phase-title-link')!.getAttribute('href'))).toEqual([
      '/roadmap/999.2',
      '/roadmap/999.10',
    ])
    expect(within(rows[0]).getByText('FRONTEND')).toBeInTheDocument()
    const notes = within(rows[0]).getByText(/Позже/)
    expect(notes.textContent).toBe('**Позже:** нужен *PWA*.\nВторая строка <b>не</b> разметка.')
    expect(notes).toHaveAttribute('title', notes.textContent)
    expect(list.querySelector('strong, b, em')).toBeNull()
    expect(within(rows[1]).getByText('INFRA')).toBeInTheDocument()
  })

  it('says how to park an idea when the backlog is empty', () => {
    renderOverview(roadmap())
    fireEvent.click(screen.getByRole('button', { name: /Backlog/ }))
    expect(
      screen.getByText('The backlog is empty. Number a phase 999.1 or higher to park an idea here.'),
    ).toBeInTheDocument()
  })
})

describe('RoadmapOverview sections', () => {
  it('reads the empty Open phases line when nothing is open', () => {
    renderOverview(
      roadmap({ counts: { TODO: 0, IN_PROGRESS: 0, DONE: 2, backlog: 0 }, open: [], recently_closed: doneRange(2) }),
    )
    expect(
      screen.getByText('No open phases. Every numbered phase is done, or the rest wait in the backlog.'),
    ).toBeInTheDocument()
  })

  it('puts Open phases in a 16-wide column and Recently closed then Backlog in an 8-wide one from xl', () => {
    renderOverview(roadmap({ recently_closed: doneRange(1) }))
    const open = openList().closest('.ant-col') as HTMLElement
    const right = closedList().closest('.ant-col') as HTMLElement
    expect(open).toHaveClass('ant-col-xl-16', 'ant-col-xs-24')
    expect(right).toHaveClass('ant-col-xl-8', 'ant-col-xs-24')
    expect(right).toContainElement(screen.getByRole('button', { name: /Backlog/ }))
    // Below xl the columns stack in DOM order: Open, Recently closed, Backlog.
    expect(open.compareDocumentPosition(right) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const closedCard = closedList().closest('.ant-card') as HTMLElement
    expect(
      closedCard.compareDocumentPosition(screen.getByRole('button', { name: /Backlog/ })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('lays the tiles out 2 x 2 below md and 4 in a row from md', () => {
    viewport(375)
    renderOverview(roadmap())
    const tile = document.querySelector('.ant-statistic')!.closest('.ant-col') as HTMLElement
    expect(tile).toHaveTextContent('To do')
    expect(tile).toHaveClass('ant-col-xs-12', 'ant-col-md-6')
  })
})

describe('RoadmapOverview project progress', () => {
  it('puts the project progress bar first, above the status tiles', () => {
    renderOverview(
      roadmap({
        tickets: {
          total: 10,
          done: 6,
          in_progress: 3,
          remaining: 1,
          wontfix: 0,
          by_status: { DONE: 6, IN_REVIEW: 3, TODO: 1 },
        },
      }),
    )
    const bar = screen.getByTestId('project-progress')
    expect(bar).toHaveTextContent('10 tickets')
    expect(screen.getByTestId('project-progress-done')).toHaveTextContent('Done660%')
    // Nothing of the overview comes before it.
    const tiles = screen.getAllByText('To do')[0]
    expect(bar.compareDocumentPosition(tiles) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
