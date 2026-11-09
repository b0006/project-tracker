import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { TzOverview, TzSectionRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { Sidebar } from '@/widgets/Sidebar'
import { TzPage } from './TzPage'

vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({ tokens: { colorBgSidebar: 'transparent' } }),
}))

// jsdom has no ResizeObserver; AntD's Segmented and Card helpers may ask for one.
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
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.trunc(Date.now() / 1000) + 3600 })}.sig`
}

const section = (over: Partial<TzSectionRow> = {}): TzSectionRow => ({
  code: 'CHAT',
  title: 'Каналы и сообщения',
  item_count: 7,
  optional_count: 0,
  total: 6,
  by_status: { NOT_STARTED: 2, IN_PROGRESS: 1, DONE: 3, DROPPED: 1 },
  dropped: 1,
  linked: 4,
  done_pct: 50,
  linked_pct: 66,
  ...over,
})

// done 42 of 100 and linked 85 of 100: the server's floored percentages are the tiles' values.
const overview = (over: Partial<TzOverview> = {}): TzOverview => ({
  scope: 'required',
  overall: {
    total: 100,
    by_status: { NOT_STARTED: 40, IN_PROGRESS: 18, DONE: 42, DROPPED: 3 },
    dropped: 3,
    linked: 85,
    done_pct: 42,
    linked_pct: 85,
  },
  sections: [section()],
  uncovered: [],
  differs_count: 0,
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
/** Every request as path + query (`/tz?scope=all`). */
const requests: string[] = []

let unsubscribeListeners: (() => void) | undefined

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  unsubscribeListeners?.()
  unsubscribeListeners = undefined
  vi.unstubAllGlobals()
  clearAccessToken()
})

type Reply = TzOverview | 'pending' | 500

const makeStore = (role: 'lead' | 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...member, id: role === 'lead' ? 1 : 4, role } as User))
  // The app's focus and reconnect listeners, so a window focus refetches as in the browser.
  unsubscribeListeners = setupListeners(store.dispatch)
  return store
}

/** `replies` answer GET /tz in turn; the last one repeats. */
const mockFetch = (replies: Reply | Reply[]) => {
  const queue = Array.isArray(replies) ? [...replies] : [replies]
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(`${path}${url.search}`)
    if (path === '/tz') {
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, reply)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="location">{`${pathname}${search}`}</output>
}

const renderPage = (
  replies: Reply | Reply[] = overview(),
  { role = 'member', url = '/tz', sidebar = false }: {
    role?: 'lead' | 'member'
    url?: string
    sidebar?: boolean
  } = {},
) => {
  mockFetch(replies)
  return render(
    <Provider store={makeStore(role)}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          {sidebar && <Sidebar collapsed={false} onToggleCollapse={() => {}} />}
          <Routes>
            <Route path="/tz" element={<TzPage />} />
            <Route path="*" element={<p>elsewhere</p>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

/** The small tile card whose Statistic title is `title`. */
const tile = (title: string) =>
  screen.getByText(title, { selector: '.ant-statistic-title' }).closest('.ant-card') as HTMLElement

describe('TzPage: tracer', () => {
  it('opens from the ТЗ sidebar item and shows the Covered and Planned percentages from the server', async () => {
    renderPage(overview(), { url: '/', sidebar: true })
    expect(screen.getByText('elsewhere')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('menuitem', { name: /ТЗ/ }))

    expect(
      await screen.findByRole('heading', { level: 3, name: 'ТЗ coverage' }),
    ).toBeInTheDocument()
    await screen.findByText('Covered')
    expect(tile('Covered')).toHaveTextContent('Covered42%')
    expect(tile('Covered')).toHaveTextContent('42 of 100 items done')
    expect(tile('Planned')).toHaveTextContent('Planned85%')
    expect(tile('Planned')).toHaveTextContent('85 of 100 linked to tickets')
    expect(tile('Uncovered')).toHaveTextContent('Uncovered15')
    expect(tile('Uncovered')).toHaveTextContent('no ticket yet')
    expect(tile('Dropped')).toHaveTextContent('Dropped3')
    expect(tile('Dropped')).toHaveTextContent('not counted')
    await waitFor(() => expect(requests).toContain('/tz?scope=required'))
  })

  it('sets the document title and the intro line', async () => {
    renderPage()
    await screen.findByText('Covered')
    expect(document.title).toMatch(/^ТЗ · /)
    const intro =
      "The organizer's spec, item by item: what is built, what has tickets and what nobody has picked up yet."
    expect(screen.getByText(intro)).toBeInTheDocument()
  })
})

describe('TzPage: scope', () => {
  const scope = () => screen.getByRole('radiogroup', { name: 'Scope' })
  const hint = 'Optional items (VOICE) are left out.'

  it('defaults to Required, says VOICE is left out and asks for the required scope', async () => {
    renderPage()
    await screen.findByText('Covered')
    expect(within(scope()).getByRole('radio', { name: 'Required' })).toBeChecked()
    expect(screen.getByText(hint)).toBeInTheDocument()
    expect(requests).toContain('/tz?scope=required')
  })

  it('switches to All items: puts scope=all in the URL, refetches with it and drops the hint', async () => {
    renderPage([overview(), overview({ scope: 'all' })])
    await screen.findByText('Covered')
    fireEvent.click(within(scope()).getByRole('radio', { name: 'All items' }))
    await waitFor(() => expect(requests).toContain('/tz?scope=all'))
    expect(screen.getByRole('status', { name: 'location' })).toHaveTextContent('/tz?scope=all')
    expect(within(scope()).getByRole('radio', { name: 'All items' })).toBeChecked()
    expect(screen.queryByText(hint)).toBeNull()

    fireEvent.click(within(scope()).getByRole('radio', { name: 'Required' }))
    expect(screen.getByRole('status', { name: 'location' })).toHaveTextContent(/^\/tz$/)
    expect(screen.getByText(hint)).toBeInTheDocument()
  })

  it('reads ?scope=all from the URL', async () => {
    renderPage(overview({ scope: 'all' }), { url: '/tz?scope=all' })
    await screen.findByText('Covered')
    expect(within(scope()).getByRole('radio', { name: 'All items' })).toBeChecked()
    expect(requests).toContain('/tz?scope=all')
    expect(requests).not.toContain('/tz?scope=required')
  })

  it.each(['/tz?scope=bogus', '/tz?scope=ALL', '/tz?scope='])('treats %s as Required', async (url) => {
    renderPage(overview(), { url })
    await screen.findByText('Covered')
    expect(within(scope()).getByRole('radio', { name: 'Required' })).toBeChecked()
    expect(screen.getByText(hint)).toBeInTheDocument()
    expect(requests).toEqual(['/tz?scope=required'])
  })
})

describe('TzPage: the server owns every percentage', () => {
  it('shows done_pct 42 where 85 of 199 would round to 43', async () => {
    renderPage(
      overview({
        overall: {
          total: 199,
          by_status: { NOT_STARTED: 100, IN_PROGRESS: 14, DONE: 85, DROPPED: 0 },
          dropped: 0,
          linked: 120,
          done_pct: 42,
          linked_pct: 60,
        },
      }),
    )
    await screen.findByText('Covered')
    expect(tile('Covered')).toHaveTextContent('Covered42%')
    expect(tile('Covered')).toHaveTextContent('85 of 199 items done')
    expect(tile('Covered')).not.toHaveTextContent('43')
  })
})

const EMPTY: TzOverview = overview({
  overall: {
    total: 0,
    by_status: { NOT_STARTED: 0, IN_PROGRESS: 0, DONE: 0, DROPPED: 0 },
    dropped: 0,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  },
  sections: [],
  uncovered: [],
})

describe('TzPage: no ТЗ yet', () => {
  it('tells a member the lead imports the ТЗ, with no action and no items request', async () => {
    renderPage(EMPTY)
    expect(await screen.findByText('No ТЗ yet')).toBeInTheDocument()
    expect(screen.getByText('Your lead imports the ТЗ here. Check back later.')).toBeInTheDocument()
    const empty = screen.getByText('No ТЗ yet').closest('.ant-empty') as HTMLElement
    expect(within(empty).queryByRole('button')).toBeNull()
    expect(screen.queryByText('Covered')).toBeNull()
    expect(screen.queryByRole('list', { name: 'Sections' })).toBeNull()
    expect(requests.filter((r) => r.startsWith('/tz/items'))).toEqual([])
  })

  it('tells a lead where the ТЗ comes from', async () => {
    renderPage(EMPTY, { role: 'lead' })
    expect(await screen.findByText('No ТЗ yet')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Import the ТЗ items from the roadmap file. Tickets created by the roadmap import get linked to them.',
      ),
    ).toBeInTheDocument()
    expect(requests.filter((r) => r.startsWith('/tz/items'))).toEqual([])
  })
})

describe('TzPage: loading and errors', () => {
  it('shows 4 tile skeletons, a Sections skeleton and an Uncovered skeleton while it loads', async () => {
    renderPage('pending')
    await waitFor(() => expect(requests).toContain('/tz?scope=required'))
    const rows = (card: Element) => card.querySelectorAll('.ant-skeleton-paragraph > li').length
    const tiles = [...document.querySelectorAll('.ant-card-small')]
    expect(tiles).toHaveLength(4)
    expect(tiles.map(rows)).toEqual([1, 1, 1, 1])
    const titled = (title: string) =>
      [...document.querySelectorAll('.ant-card')].find(
        (c) => c.querySelector('.ant-card-head')?.textContent === title,
      ) as HTMLElement
    expect(rows(titled('Sections'))).toBe(8)
    expect(rows(titled('Uncovered'))).toBe(4)
    expect(screen.queryByText('Covered')).toBeNull()
  })

  it('replaces the coverage with a reload Alert when the first load fails, and reloads', async () => {
    renderPage([500, overview()])
    expect(await screen.findByText("Couldn't load the ТЗ coverage.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    expect(screen.queryByText('Covered')).toBeNull()
    expect(screen.queryByRole('list', { name: 'Sections' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Reload coverage' }))
    expect(await screen.findByText('Covered')).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load the ТЗ coverage.")).toBeNull()
    expect(requests).toEqual(['/tz?scope=required', '/tz?scope=required'])
  })

  it('keeps the coverage under a warning when a focus refetch fails, until a fetch succeeds', async () => {
    renderPage([overview(), 500, overview()])
    expect(await screen.findByText('Covered')).toBeInTheDocument()
    window.dispatchEvent(new Event('focus'))
    expect(await screen.findByText("Couldn't refresh the ТЗ.")).toBeInTheDocument()
    expect(
      screen.getByText('What you see may be out of date. Check your connection and try again.'),
    ).toBeInTheDocument()
    expect(tile('Covered')).toHaveTextContent('Covered42%')
    expect(screen.getByRole('list', { name: 'Sections' })).toBeInTheDocument()
    // The warning sits above the tiles.
    const warning = screen.getByText("Couldn't refresh the ТЗ.").closest('.ant-alert') as HTMLElement
    expect(warning).toHaveClass('ant-alert-warning')
    expect(
      warning.compareDocumentPosition(tile('Covered')) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()

    fireEvent.click(within(warning).getByRole('button', { name: 'Reload coverage' }))
    await waitFor(() => expect(screen.queryByText("Couldn't refresh the ТЗ.")).toBeNull())
    expect(tile('Covered')).toBeInTheDocument()
    expect(requests).toHaveLength(3)
  })
})

describe('TzPage: untrusted text', () => {
  it('renders markup in a section title and an item text as literal text', async () => {
    const markup = '<img src=x onerror=alert(1)>'
    renderPage(
      overview({
        sections: [section({ title: markup })],
        uncovered: [
          { code: 'TZ-CHAT-01', section: 'CHAT', text: markup, optional: false, status: 'NOT_STARTED' },
        ],
      }),
    )
    await screen.findByText('Covered')
    expect(screen.getAllByText(markup)).toHaveLength(2)
    expect(document.querySelector('img')).toBeNull()
  })
})
