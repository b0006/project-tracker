import { configureStore } from '@reduxjs/toolkit'
import { render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PhaseLinkRef, PhaseRow, RoadmapResponse } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoadmapOverview } from './RoadmapOverview'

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
