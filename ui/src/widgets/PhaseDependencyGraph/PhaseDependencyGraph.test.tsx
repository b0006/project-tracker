import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PhaseGraph, PhaseGraphOutside, PhaseGraphTicket } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PhaseDependencyGraph } from './PhaseDependencyGraph'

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

/**
 * A viewport `width` px wide: answers AntD's min-width / max-width breakpoint queries, and the
 * reduced-motion query with `reducedMotion`.
 */
const viewport = (width: number, reducedMotion = false) => {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    const matches = query.includes('prefers-reduced-motion')
      ? reducedMotion
      : (!min || width >= Number(min[1])) && (!max || width <= Number(max[1]))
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

const card = (over: Partial<PhaseGraphTicket> & Pick<PhaseGraphTicket, 'key'>): PhaseGraphTicket => ({
  id: Number(over.key.slice(3)),
  title: `Ticket ${over.key}`,
  status: 'TODO',
  depth: 0,
  needs: [],
  needs_outside: [],
  readiness: { ready: true, blocked_by: [], blocks_count: 0 },
  ...over,
})

const outsider = (over: Partial<PhaseGraphOutside> & Pick<PhaseGraphOutside, 'key'>): PhaseGraphOutside => ({
  id: Number(over.key.slice(3)),
  title: `Outside ${over.key}`,
  status: 'TODO',
  closed: false,
  needed_by: [],
  needs: [],
  ...over,
})

// UL-10 (DONE) → UL-11 → UL-12; UL-12 also needs UL-50 outside; UL-60 outside needs UL-12.
const graph = (over: Partial<PhaseGraph> = {}): PhaseGraph => ({
  num: '3',
  levels: [['UL-13', 'UL-10'], ['UL-11'], ['UL-12']],
  tickets: [
    card({ key: 'UL-10', status: 'DONE', readiness: { ready: false, blocked_by: [], blocks_count: 0 } }),
    card({ key: 'UL-13' }),
    card({ key: 'UL-11', depth: 1, needs: ['UL-10'], readiness: { ready: true, blocked_by: [], blocks_count: 1 } }),
    card({
      key: 'UL-12',
      depth: 2,
      needs: ['UL-11'],
      needs_outside: ['UL-50'],
      readiness: { ready: false, blocked_by: ['UL-11', 'UL-50'], blocks_count: 1 },
    }),
  ],
  outside: [
    outsider({ key: 'UL-50', needed_by: ['UL-12'] }),
    outsider({ key: 'UL-60', status: 'IN_PROGRESS', needs: ['UL-12'] }),
  ],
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
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

type Reply = PhaseGraph | 'pending' | 500

// `replies` answer GET /phases/3/graph in turn; the last one repeats.
const renderGraph = (replies: Reply | Reply[] = graph()) => {
  const queue = Array.isArray(replies) ? [...replies] : [replies]
  const store = configureStore({
    reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    if (path === '/phases/3/graph') {
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, reply)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <PhaseDependencyGraph num="3" />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const cardOf = (key: string) => document.getElementById(`graph-${key}`) as HTMLElement

describe('PhaseDependencyGraph', () => {
  it('lays the levels out in order, cards by key number, with the intro line', async () => {
    renderGraph()
    const levels = await screen.findAllByRole('list', { name: /^Level/ })
    expect(levels.map((l) => l.getAttribute('aria-label'))).toEqual(['Level 0', 'Level 1', 'Level 2'])
    expect(within(levels[0]).getAllByRole('listitem').map((c) => c.id)).toEqual(['graph-UL-10', 'graph-UL-13'])
    expect(screen.getByText('2 tickets')).toBeInTheDocument()
    expect(screen.getAllByText('1 ticket')).toHaveLength(2)
    expect(
      screen.getByText(
        'Each ticket sits one level after the last ticket it needs in this phase. Level 0 needs nothing in this phase.',
      ),
    ).toBeInTheDocument()
    expect(cardOf('UL-12')).toHaveAttribute('tabindex', '-1')
  })

  it('shows readiness and the Needs chips: in-phase buttons and outside links', async () => {
    renderGraph()
    await screen.findAllByRole('list', { name: /^Level/ })
    const ul12 = cardOf('UL-12')
    expect(within(ul12).getByText(/Blocked by/).textContent).toMatch(/Blocked by UL-11, UL-50/)
    expect(within(ul12).getByText('Needs')).toBeInTheDocument()
    expect(within(ul12).getByRole('button', { name: 'Go to UL-11 in the graph' })).toBeInTheDocument()
    expect(within(ul12).getByRole('link', { name: 'UL-50, outside this phase' })).toHaveAttribute(
      'href',
      '/tickets/UL-50',
    )
    expect(within(cardOf('UL-11')).getByText('Ready')).toBeInTheDocument()
    // Nothing needed: no Needs line.
    expect(within(cardOf('UL-13')).queryByText('Needs')).toBeNull()
  })

  it('keeps a closed ticket in its level with its status tag and no readiness tag', async () => {
    renderGraph()
    await screen.findAllByRole('list', { name: /^Level/ })
    const ul10 = cardOf('UL-10')
    expect(within(screen.getByRole('list', { name: 'Level 0' })).getAllByRole('listitem')).toContain(ul10)
    expect(within(ul10).getByText('DONE')).toBeInTheDocument()
    expect(within(ul10).queryByText('Ready')).toBeNull()
    expect(within(ul10).queryByText(/Blocked by|Blocks/)).toBeNull()
  })

  it('jumps to the needed card: scrolls it into view, focuses it and outlines it for 2 s', async () => {
    renderGraph()
    await screen.findAllByRole('list', { name: /^Level/ })
    const target = cardOf('UL-11')
    const scroll = vi.spyOn(target, 'scrollIntoView')
    vi.useFakeTimers()
    fireEvent.click(screen.getByRole('button', { name: 'Go to UL-11 in the graph' }))
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
    expect(document.activeElement).toBe(target)
    expect(target.style.outline).toMatch(/^2px solid/)
    act(() => {
      vi.advanceTimersByTime(1999)
    })
    expect(target.style.outline).toMatch(/^2px solid/)
    act(() => {
      vi.advanceTimersByTime(1)
    })
    expect(target.style.outline).toBe('')
  })

  it('jumps without smooth scrolling under prefers-reduced-motion', async () => {
    viewport(1280, true)
    renderGraph()
    await screen.findAllByRole('list', { name: /^Level/ })
    const target = cardOf('UL-11')
    const scroll = vi.spyOn(target, 'scrollIntoView')
    fireEvent.click(screen.getByRole('button', { name: 'Go to UL-11 in the graph' }))
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest', inline: 'nearest', behavior: 'auto' })
  })

  it('lists the outside tickets by direction', async () => {
    renderGraph()
    expect(await screen.findByRole('heading', { name: 'Outside this phase' })).toBeInTheDocument()
    const neededBy = screen.getByRole('list', { name: 'Needed by tickets here' })
    const row50 = within(neededBy).getByRole('listitem')
    expect(within(row50).getByRole('img', { name: 'Open' })).toBeInTheDocument()
    expect(within(row50).getByText('UL-50')).toBeInTheDocument()
    expect(within(row50).getByRole('link', { name: 'Outside UL-50' })).toHaveAttribute('href', '/tickets/UL-50')
    expect(within(row50).getByText('for UL-12')).toBeInTheDocument()
    const waiting = screen.getByRole('list', { name: 'Waiting on tickets here' })
    const row60 = within(waiting).getByRole('listitem')
    expect(within(row60).getByText('IN_PROGRESS')).toBeInTheDocument()
    expect(within(row60).getByText('needs UL-12')).toBeInTheDocument()
  })

  it('shows won\'t fix in place of the status on a closed outside need', async () => {
    renderGraph(
      graph({
        outside: [outsider({ key: 'UL-51', status: 'WONTFIX', closed: true, needed_by: ['UL-11', 'UL-12'] })],
      }),
    )
    const neededBy = await screen.findByRole('list', { name: 'Needed by tickets here' })
    expect(within(neededBy).getByRole('img', { name: "Closed, won't fix" })).toBeInTheDocument()
    expect(within(neededBy).getByText("won't fix")).toBeInTheDocument()
    expect(within(neededBy).queryByText('WONTFIX')).toBeNull()
    expect(within(neededBy).getByText('for UL-11, UL-12')).toBeInTheDocument()
    // The empty sub-group is left out.
    expect(screen.queryByRole('list', { name: 'Waiting on tickets here' })).toBeNull()
  })

  it('leaves out the outside section when nothing outside is named', async () => {
    renderGraph(graph({ outside: [] }))
    await screen.findAllByRole('list', { name: /^Level/ })
    expect(screen.queryByRole('heading', { name: 'Outside this phase' })).toBeNull()
  })

  it('puts the levels in a sideways-scrolling region from md', async () => {
    renderGraph()
    const region = await screen.findByRole('region', { name: 'Dependency graph of phase 3' })
    expect(region).toHaveAttribute('tabindex', '0')
    expect(region.style.overflowX).toBe('auto')
    expect(within(region).getAllByRole('list', { name: /^Level/ })).toHaveLength(3)
  })

  it('stacks the levels below md with no scrolling region', async () => {
    viewport(375)
    renderGraph()
    expect(await screen.findAllByRole('list', { name: /^Level/ })).toHaveLength(3)
    expect(screen.queryByRole('region', { name: 'Dependency graph of phase 3' })).toBeNull()
  })

  it('says no ticket needs another when every ticket is on level 0 and nothing is outside', async () => {
    renderGraph(
      graph({ levels: [['UL-10', 'UL-13']], tickets: [card({ key: 'UL-10' }), card({ key: 'UL-13' })], outside: [] }),
    )
    expect(await screen.findByText('No ticket in this phase needs another one yet.')).toBeInTheDocument()
    expect(screen.queryByText(/Each ticket sits one level after/)).toBeNull()
    expect(screen.getByRole('list', { name: 'Level 0' })).toBeInTheDocument()
  })

  describe('loading and failure', () => {
    it('shows a 4-row skeleton while the graph loads', async () => {
      renderGraph('pending')
      await new Promise((r) => setTimeout(r, 20))
      const skeleton = document.querySelector('.ant-skeleton') as HTMLElement
      expect(skeleton).not.toBeNull()
      expect(skeleton.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
      expect(screen.queryByRole('list', { name: /^Level/ })).toBeNull()
    })

    it('shows the error Alert and Reload graph fetches it again', async () => {
      renderGraph([500, graph()])
      expect(await screen.findByText("Couldn't load the graph.")).toBeInTheDocument()
      expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
      expect(requests).toEqual(['/phases/3/graph'])
      fireEvent.click(screen.getByRole('button', { name: 'Reload graph' }))
      expect(await screen.findAllByRole('list', { name: /^Level/ })).toHaveLength(3)
      expect(screen.queryByText("Couldn't load the graph.")).toBeNull()
      expect(requests).toEqual(['/phases/3/graph', '/phases/3/graph'])
    })

    it('renders a partial answer: tickets with no readiness or needs, no outside list', async () => {
      const bare = { id: 10, key: 'UL-10', title: 'Ticket UL-10', status: 'TODO', depth: 0 }
      renderGraph({ num: '3', levels: [['UL-10']], tickets: [bare] } as unknown as PhaseGraph)
      const level = await screen.findByRole('list', { name: 'Level 0' })
      const ul10 = within(level).getByRole('listitem')
      expect(within(ul10).getByRole('link', { name: 'Ticket UL-10' })).toBeInTheDocument()
      expect(within(ul10).queryByText(/Ready|Blocked by|Blocks/)).toBeNull()
      expect(within(ul10).queryByText('Needs')).toBeNull()
      expect(screen.queryByRole('heading', { name: 'Outside this phase' })).toBeNull()
    })
  })
})
