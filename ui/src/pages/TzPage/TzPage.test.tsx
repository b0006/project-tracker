import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { act, fireEvent, render, screen, waitFor, within, configure } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { lazy, Suspense, use } from 'react'
import {
  BrowserRouter,
  Link,
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { TzItemRow, TzOverview, TzSectionRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { Sidebar } from '@/widgets/Sidebar'
import { TzPage } from './TzPage'

vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({ tokens: { colorBgSidebar: 'transparent' } }),
}))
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

// jsdom has no ResizeObserver; AntD's Segmented and Card helpers may ask for one.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

// The page loads the overview, then the items, then renders AntD controls: under the full parallel
// run (8 workers) that still takes longer than Testing Library's 1 s default (15 tests timed out
// at 1 s after the row memoising of ui-core WR-03), so this file waits up to 2 s (was 4 s).
configure({ asyncUtilTimeout: 2000 })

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
type ItemsReply = TzItemRow[] | 'pending' | 500
type WriteReply = { status: number; body?: unknown } | 'pending'
type Write = { method: string; path: string; body: unknown }

/** Every PATCH as method, path and JSON body. */
const writes: Write[] = []

beforeEach(() => {
  writes.length = 0
})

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

/** Answers in turn; the last one repeats. */
const inTurn = <T,>(replies: T[]) => {
  const queue = [...replies]
  return () => (queue.length > 1 ? queue.shift()! : queue[0])
}

interface MockOptions {
  /** Answers GET /tz/items in turn (the last repeats). */
  items?: ItemsReply[]
  /** Answers GET /tz/items/{code}: the row, or a 404 when absent. */
  item?: Record<string, TzItemRow>
  /** Answers PATCH /tz/items/{code} in turn (the last repeats); a 200 answers the patched row. */
  write?: WriteReply[]
  /** Answers POST /tz/import in turn (the last repeats). */
  imports?: { status: number; body: unknown }[]
}

/** Every POST /tz/import body. */
const importPosts: unknown[] = []

beforeEach(() => {
  importPosts.length = 0
})

/** `replies` answer GET /tz in turn; the last one repeats. */
const mockFetch = (
  replies: Reply | Reply[],
  {
    items = [[]],
    item = {},
    write = [{ status: 200 }],
    imports = [{ status: 404, body: { detail: 'nope', code: 'not_found' } }],
  }: MockOptions = {},
) => {
  const nextOverview = inTurn(Array.isArray(replies) ? replies : [replies])
  const nextItems = inTurn(items)
  const nextWrite = inTurn(write)
  const nextImport = inTurn(imports)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (path === '/tz/import' && req.method === 'POST') {
      importPosts.push(await req.clone().json())
      const reply = nextImport()
      return json(reply.status, reply.body)
    }
    if (req.method !== 'GET') {
      const text = await req.clone().text()
      const body = text ? JSON.parse(text) : null
      writes.push({ method: req.method, path, body })
      const reply = nextWrite()
      if (reply === 'pending') return new Promise<Response>(() => {})
      const code = path.replace('/tz/items/', '')
      return json(reply.status, reply.body ?? { ...item[code], ...body })
    }
    // Decoded, so a Cyrillic q reads as typed (`/tz/items?scope=required&q=канал`).
    requests.push(decodeURIComponent(`${path}${url.search}`))
    if (path === '/tz') {
      const reply = nextOverview()
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, reply)
    }
    if (path === '/tz/items') {
      const reply = nextItems()
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, { items: reply })
    }
    const code = path.startsWith('/tz/items/') ? path.replace('/tz/items/', '') : null
    if (code !== null && item[code]) return json(200, item[code])
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

/** The overview requests only (`/tz?scope=…`), without the Items card's. */
const overviewRequests = () => requests.filter((r) => r === '/tz' || r.startsWith('/tz?'))
/** The Items card's list requests (`/tz/items?…`). */
const itemsRequests = () => requests.filter((r) => r.startsWith('/tz/items?'))

const Where = () => {
  const { pathname, search } = useLocation()
  return <output aria-label="location">{`${pathname}${search}`}</output>
}

/** The browser's Back button. */
const BackButton = () => {
  const navigate = useNavigate()
  return (
    <button type="button" onClick={() => void navigate(-1)}>
      Go back
    </button>
  )
}

const renderPage = (
  replies: Reply | Reply[] = overview(),
  {
    role = 'member',
    url = '/tz',
    history,
    sidebar = false,
    ...mock
  }: {
    role?: 'lead' | 'member'
    url?: string
    /** Earlier history entries, before `url` (the current one): the Go back button returns. */
    history?: string[]
    sidebar?: boolean
  } & MockOptions = {},
) => {
  mockFetch(replies, mock)
  const entries = [...(history ?? []), url]
  return render(
    <Provider store={makeStore(role)}>
      <MemoryRouter initialEntries={entries} initialIndex={entries.length - 1}>
        <App>
          {history && <BackButton />}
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
      await screen.findByRole('heading', { level: 1, name: 'ТЗ coverage' }),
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

  it('has one level-1 page title, the card titles at 2 and the Items group headings at 3 (R2 IN-01)', async () => {
    renderPage(overview(), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    const outline = screen.getAllByRole('heading').map((h) => [
      Number(h.getAttribute('aria-level') ?? h.tagName.slice(1)),
      h.textContent,
    ])
    expect(outline[0]).toEqual([1, 'ТЗ coverage'])
    expect(outline.filter(([level]) => level === 1)).toHaveLength(1)
    expect(outline.filter(([level]) => level === 2).map(([, name]) => name)).toEqual([
      'Sections 1',
      'Uncovered 0',
      'Items 2',
    ])
    expect(outline.slice(1).every(([level]) => level === 2 || level === 3)).toBe(true)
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

const itemRow = (over: Partial<TzItemRow> = {}): TzItemRow => ({
  code: 'TZ-CHAT-03',
  section: 'CHAT',
  section_title: 'Каналы и сообщения',
  text: 'Отправка сообщений в канал с упоминаниями',
  optional: false,
  required: true,
  spec_line: 42,
  status: 'NOT_STARTED',
  suggested_status: 'NOT_STARTED',
  suggestion_differs: false,
  status_set_at: null,
  tickets: [{ id: 7, key: 'UL-7', title: 'Send a message', status: 'TODO' }],
  ...over,
})

/** The Items card's row for `code` (its `li`), once the list has it. */
const itemLi = async (code: string) => {
  const ul = await screen.findByRole('list', { name: 'ТЗ items' })
  const chip = await within(ul).findByText(code, { selector: 'code' })
  return chip.closest('li') as HTMLElement
}

const pickOption = async (combobox: HTMLElement, label: string) => {
  fireEvent.mouseDown(combobox)
  const option = await waitFor(() => {
    const found = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.textContent === label,
    )
    expect(found).toBeDefined()
    return found as HTMLElement
  })
  fireEvent.click(option)
}

describe('TzPage: tracer, a lead changes an item status', () => {
  it('lead: In progress on TZ-CHAT-03 PATCHes it, and the refetched list shows it to everyone', async () => {
    renderPage(overview(), {
      role: 'lead',
      items: [[itemRow()], [itemRow({ status: 'IN_PROGRESS', status_set_at: '2026-11-09T10:00:00Z' })]],
      item: { 'TZ-CHAT-03': itemRow() },
    })
    const row = await itemLi('TZ-CHAT-03')
    expect(within(row).getByText('Отправка сообщений в канал с упоминаниями')).toBeInTheDocument()
    expect(within(row).getByRole('link', { name: 'UL-7' })).toHaveAttribute('href', '/tickets/UL-7')
    await pickOption(within(row).getByRole('combobox', { name: 'Status of TZ-CHAT-03' }), 'In progress')

    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0]).toEqual({
      method: 'PATCH',
      path: '/tz/items/TZ-CHAT-03',
      body: { status: 'IN_PROGRESS' },
    })
    expect(await screen.findByText('TZ-CHAT-03 is now In progress.')).toBeInTheDocument()
    // The PATCH invalidates the overview and the item lists: both are fetched again.
    await waitFor(() => expect(itemsRequests()).toHaveLength(2))
    await waitFor(() => expect(overviewRequests()).toHaveLength(2))
    const after = await itemLi('TZ-CHAT-03')
    await waitFor(() =>
      expect(
        within(after).getByRole('combobox', { name: 'Status of TZ-CHAT-03' }).closest('.ant-select'),
      ).toHaveTextContent('In progress'),
    )
  })

  it('member: the same row shows the status as a tag, with no Select', async () => {
    renderPage(overview(), { items: [[itemRow({ status: 'IN_PROGRESS' })]] })
    const row = await itemLi('TZ-CHAT-03')
    expect(within(row).getByText('In progress')).toBeInTheDocument()
    expect(within(row).getByText('Отправка сообщений в канал с упоминаниями')).toBeInTheDocument()
    expect(within(row).getByRole('link', { name: 'UL-7' })).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: /^Status of / })).toBeNull()
    expect(itemsRequests()).toEqual(['/tz/items?scope=required'])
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
    expect(overviewRequests()).toEqual(['/tz?scope=required'])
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
    // Under the level-1 page title (R2 IN-01).
    expect(screen.getByRole('heading', { level: 2, name: 'No ТЗ yet' })).toBeInTheDocument()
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
    expect(rows(titled('Items'))).toBe(8)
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
    expect(overviewRequests()).toEqual(['/tz?scope=required', '/tz?scope=required'])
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
    expect(overviewRequests()).toHaveLength(3)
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

/** The current URL's query, from the location probe. */
const urlParams = () =>
  new URLSearchParams(
    (screen.getByRole('status', { name: 'location' }).textContent ?? '').replace(/^[^?]*/, ''),
  )

const ROWS: TzItemRow[] = [
  itemRow({ code: 'TZ-CHAT-01', text: 'Каналы: создание и список' }),
  itemRow({ code: 'TZ-CHAT-03' }),
]

describe('TzPage: Items filters in the URL', () => {
  const search = () => screen.getByRole('textbox', { name: 'Search ТЗ items' })

  it('sends q 300 ms after the last keystroke, once, and puts it in the URL', async () => {
    renderPage(overview(), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    expect(search()).toHaveAttribute('placeholder', 'Search code or text')
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      for (const value of ['к', 'ка', 'кан', 'кана', 'канал']) {
        fireEvent.change(search(), { target: { value } })
        act(() => {
          vi.advanceTimersByTime(100)
        })
      }
      act(() => {
        vi.advanceTimersByTime(199)
      })
      expect(urlParams().get('q')).toBeNull()
      act(() => {
        vi.advanceTimersByTime(1)
      })
      expect(urlParams().get('q')).toBe('канал')
    } finally {
      vi.useRealTimers()
    }
    await waitFor(() =>
      expect(itemsRequests()).toEqual(['/tz/items?scope=required', '/tz/items?scope=required&q=канал']),
    )
    expect(search()).toHaveValue('канал')
  })

  it('reads q from the URL, and ignores one over 200 characters', async () => {
    renderPage(overview(), { items: [ROWS], url: '/tz?q=канал' })
    await itemLi('TZ-CHAT-01')
    expect(itemsRequests()).toEqual(['/tz/items?scope=required&q=канал'])
    expect(search()).toHaveValue('канал')
  })

  it('ignores a 201-character q', async () => {
    renderPage(overview(), { items: [ROWS], url: `/tz?q=${'a'.repeat(201)}` })
    await itemLi('TZ-CHAT-01')
    expect(itemsRequests()).toEqual(['/tz/items?scope=required'])
    expect(search()).toHaveValue('')
  })

  it('Section, Status and the two checkboxes go to the URL and the request at once', async () => {
    renderPage(overview(), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    const section = screen.getByRole('combobox', { name: 'Section' })
    expect(section.closest('.ant-select')).toHaveTextContent('All sections')
    await pickOption(section, 'CHAT · Каналы и сообщения')
    expect(urlParams().get('section')).toBe('CHAT')
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=required&section=CHAT'))

    const status = screen.getByRole('combobox', { name: 'Status' })
    await pickOption(status, 'Done')
    expect(urlParams().get('status')).toBe('DONE')
    await waitFor(() =>
      expect(itemsRequests()).toContain('/tz/items?scope=required&section=CHAT&status=DONE'),
    )

    fireEvent.click(screen.getByRole('checkbox', { name: 'Uncovered only' }))
    expect(urlParams().get('uncovered')).toBe('1')
    fireEvent.click(screen.getByRole('checkbox', { name: 'Suggestion differs' }))
    expect(urlParams().get('differs')).toBe('1')
    await waitFor(() =>
      expect(itemsRequests()).toContain(
        '/tz/items?scope=required&section=CHAT&status=DONE&uncovered=true&differs=true',
      ),
    )
  })

  it('offers the four statuses and the sections in the overview order', async () => {
    renderPage(overview({ sections: [section(), section({ code: 'VOICE', title: 'Голосовые комнаты' })] }), {
      items: [ROWS],
    })
    await itemLi('TZ-CHAT-01')
    const status = screen.getByRole('combobox', { name: 'Status' })
    expect(status.closest('.ant-select')).toHaveTextContent('Any status')
    fireEvent.mouseDown(status)
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent),
      ).toEqual(['Not started', 'In progress', 'Done', 'Dropped']),
    )
    fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Section' }))
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent),
      ).toEqual(
        expect.arrayContaining(['CHAT · Каналы и сообщения', 'VOICE · Голосовые комнаты']),
      ),
    )
  })

  it('shows Clear filters only with a filter set; it clears them, keeps scope and focuses search', async () => {
    renderPage(overview({ scope: 'all' }), {
      items: [ROWS],
      url: '/tz?scope=all&section=CHAT&status=DONE&uncovered=1&differs=1&q=x',
    })
    await itemLi('TZ-CHAT-01')
    expect(itemsRequests()).toEqual([
      '/tz/items?scope=all&section=CHAT&status=DONE&uncovered=true&differs=true&q=x',
    ])
    expect(screen.getByRole('checkbox', { name: 'Uncovered only' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Suggestion differs' })).toBeChecked()
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(urlParams().toString()).toBe('scope=all')
    expect(search()).toHaveValue('')
    expect(search()).toHaveFocus()
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull()
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=all'))
  })

  it('has no Clear filters with no filter set (scope is not a filter)', async () => {
    renderPage(overview({ scope: 'all' }), { items: [ROWS], url: '/tz?scope=all' })
    await itemLi('TZ-CHAT-01')
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull()
  })

  it('reads ?section=chat as CHAT', async () => {
    renderPage(overview(), { items: [ROWS], url: '/tz?section=chat' })
    await itemLi('TZ-CHAT-01')
    expect(itemsRequests()).toEqual(['/tz/items?scope=required&section=CHAT'])
    expect(screen.getByRole('combobox', { name: 'Section' }).closest('.ant-select')).toHaveTextContent(
      'CHAT · Каналы и сообщения',
    )
  })

  it.each(['/tz?section=ЧАТ', '/tz?status=VERIFYING', '/tz?uncovered=yes', '/tz?differs=true'])(
    'ignores %s',
    async (url) => {
      renderPage(overview(), { items: [ROWS], url })
      await itemLi('TZ-CHAT-01')
      expect(itemsRequests()).toEqual(['/tz/items?scope=required'])
      expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull()
    },
  )
})

// CR-01: typed text waits 300 ms before it reaches the URL. Whatever else changes the URL in that
// window must neither be undone by the waiting write nor lose the typed text when the page made
// the change; a navigation the page did not make (a link, Back) drops the waiting text instead.
describe('TzPage: typing, then another change within 300 ms', () => {
  const search = () => screen.getByRole('textbox', { name: 'Search ТЗ items' })
  const scopeSwitch = () => screen.getByRole('radiogroup', { name: 'Scope' })

  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn() as unknown as Element['scrollIntoView']
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  })

  /** Types `value`, runs `then` 100 ms later, then lets every timer run out. */
  const typeThen = (value: string, then: () => void) => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      fireEvent.change(search(), { target: { value } })
      act(() => {
        vi.advanceTimersByTime(100)
      })
      then()
      act(() => {
        vi.advanceTimersByTime(1000)
      })
    } finally {
      vi.useRealTimers()
    }
  }

  it('Uncovered only ticked meanwhile keeps both q and uncovered=1', async () => {
    renderPage(overview(), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    typeThen('канал', () => {
      fireEvent.click(screen.getByRole('checkbox', { name: 'Uncovered only' }))
      expect(urlParams().get('q')).toBe('канал')
      expect(urlParams().get('uncovered')).toBe('1')
    })
    expect(urlParams().get('q')).toBe('канал')
    expect(urlParams().get('uncovered')).toBe('1')
    expect(screen.getByRole('checkbox', { name: 'Uncovered only' })).toBeChecked()
    expect(search()).toHaveValue('канал')
    await waitFor(() =>
      expect(itemsRequests()).toContain('/tz/items?scope=required&uncovered=true&q=канал'),
    )
    expect(itemsRequests()).not.toContain('/tz/items?scope=required&q=канал')
  })

  it('a section title clicked meanwhile keeps both the section and q', async () => {
    renderPage(overview(), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    typeThen('канал', () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'Show items in CHAT: Каналы и сообщения' }),
      )
    })
    expect(urlParams().get('section')).toBe('CHAT')
    expect(urlParams().get('q')).toBe('канал')
    await waitFor(() =>
      expect(itemsRequests()).toContain('/tz/items?scope=required&section=CHAT&q=канал'),
    )
  })

  it('the scope switched meanwhile stays switched and keeps q', async () => {
    renderPage([overview(), overview({ scope: 'all' })], { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    typeThen('канал', () => {
      fireEvent.click(within(scopeSwitch()).getByRole('radio', { name: 'All items' }))
    })
    expect(urlParams().get('scope')).toBe('all')
    expect(urlParams().get('q')).toBe('канал')
    expect(within(scopeSwitch()).getByRole('radio', { name: 'All items' })).toBeChecked()
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=all&q=канал'))
  })

  it('an Uncovered code link clicked meanwhile opens the item and stays there', async () => {
    renderPage(
      overview({
        uncovered: [
          { code: 'TZ-CHAT-05', section: 'CHAT', text: 'Пункт', optional: false, status: 'NOT_STARTED' },
        ],
      }),
      { items: [ROWS], item: { 'TZ-CHAT-05': itemRow({ code: 'TZ-CHAT-05' }) } },
    )
    await itemLi('TZ-CHAT-01')
    const uncovered = screen.getByRole('list', { name: 'Uncovered items' })
    typeThen('канал', () => {
      fireEvent.click(within(uncovered).getByRole('link', { name: 'TZ-CHAT-05' }))
    })
    expect(urlParams().get('item')).toBe('TZ-CHAT-05')
    expect(urlParams().get('q')).toBeNull()
    expect(await screen.findByText('Showing TZ-CHAT-05 only.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show all items' }))
    expect(urlParams().get('item')).toBeNull()
    expect(await screen.findByRole('textbox', { name: 'Search ТЗ items' })).toHaveValue('')
  })

  it('Back pressed meanwhile goes back, and the waiting text is dropped', async () => {
    renderPage(overview(), { items: [ROWS], history: ['/tz?section=CHAT'] })
    await itemLi('TZ-CHAT-01')
    typeThen('канал', () => {
      fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
    })
    expect(urlParams().toString()).toBe('section=CHAT')
    expect(search()).toHaveValue('')
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=required&section=CHAT'))
    expect(itemsRequests().some((r) => r.includes('q='))).toBe(false)
  })

  it('leaving the page meanwhile never brings it back', async () => {
    renderPage(overview(), { items: [ROWS], history: ['/elsewhere'] })
    await itemLi('TZ-CHAT-01')
    typeThen('канал', () => {
      fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
    })
    expect(screen.getByText('elsewhere')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'location' })).toHaveTextContent(/^\/elsewhere$/)
  })
})

// BrowserRouter commits every navigation in a transition, and a lazy page that is still loading
// keeps this page mounted meanwhile, so the search timer can fire after the browser history has
// moved but before React commits it (R2 WR-02). MemoryRouter cannot show this: here the real
// history of jsdom is used, and the other page never loads.
describe('TzPage: the search timer while a navigation is still pending (BrowserRouter)', () => {
  const search = () => screen.getByRole('textbox', { name: 'Search ТЗ items' })
  const NeverLoads = lazy(() => new Promise<{ default: () => null }>(() => {}))
  const wait = (ms: number) =>
    act(async () => {
      await new Promise((r) => setTimeout(r, ms))
    })

  // Holds every navigation to a URL with `uncovered=1` until `openGate` runs, the way a slow
  // render would: the page's own navigation stays pending, with this page on screen.
  let openGate: () => void = () => {}
  let gate: Promise<void> = Promise.resolve()
  const Gate = () => {
    const { search: query } = useLocation()
    if (query.includes('uncovered=1')) use(gate)
    return null
  }

  const renderInBrowser = (entries: string[]) => {
    gate = new Promise<void>((r) => {
      openGate = r
    })
    // The entries before the last are history the user can go Back to, as react-router writes it.
    window.history.replaceState({ usr: null, key: 'first', idx: 0 }, '', entries[0])
    entries.slice(1).forEach((url, i) =>
      window.history.pushState({ usr: null, key: `entry-${i + 1}`, idx: i + 1 }, '', url),
    )
    mockFetch(overview(), { items: [ROWS] })
    return render(
      <Provider store={makeStore('member')}>
        <BrowserRouter>
          <App>
            <BackButton />
            <Link to="/roadmap">Roadmap</Link>
            <Suspense fallback={<p>loading the page</p>}>
              <Gate />
              <Routes>
                <Route path="/tz" element={<TzPage />} />
                <Route path="*" element={<NeverLoads />} />
              </Routes>
            </Suspense>
          </App>
        </BrowserRouter>
      </Provider>,
    )
  }

  afterEach(() => {
    window.history.replaceState(null, '', '/')
  })

  it('still writes the typed text when nothing else happens', async () => {
    renderInBrowser(['/tz'])
    await itemLi('TZ-CHAT-01')
    fireEvent.change(search(), { target: { value: 'канал' } })
    await waitFor(() => expect(window.location.search).toBe(`?q=${encodeURIComponent('канал')}`))
    expect(window.location.pathname).toBe('/tz')
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=required&q=канал'))
  })

  it("keeps a keystroke typed while the page's own navigation is pending, in the box and the URL", async () => {
    renderInBrowser(['/tz'])
    await itemLi('TZ-CHAT-01')
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      fireEvent.click(screen.getByRole('checkbox', { name: 'Uncovered only' }))
      // The history has moved; React has not committed the new URL yet.
      expect(window.location.search).toBe('?uncovered=1')
      expect(screen.getByRole('checkbox', { name: 'Uncovered only' })).not.toBeChecked()
      fireEvent.change(search(), { target: { value: 'канал' } })
      await act(async () => {
        openGate()
        await gate
      })
      expect(screen.getByRole('checkbox', { name: 'Uncovered only' })).toBeChecked()
      expect(search()).toHaveValue('канал')
      act(() => {
        vi.advanceTimersByTime(1000)
      })
    } finally {
      vi.useRealTimers()
    }
    expect(new URLSearchParams(window.location.search).get('q')).toBe('канал')
    expect(new URLSearchParams(window.location.search).get('uncovered')).toBe('1')
    expect(search()).toHaveValue('канал')
    await waitFor(() =>
      expect(itemsRequests()).toContain('/tz/items?scope=required&uncovered=true&q=канал'),
    )
  })

  it('leaving for a page that is still loading is not undone when the timer fires', async () => {
    renderInBrowser(['/tz'])
    await itemLi('TZ-CHAT-01')
    fireEvent.change(search(), { target: { value: 'канал' } })
    fireEvent.click(screen.getByRole('link', { name: 'Roadmap' }))
    // The history has moved, and this page is still on screen while the next one loads.
    expect(window.location.pathname).toBe('/roadmap')
    expect(search()).toBeInTheDocument()
    await wait(500)
    expect(`${window.location.pathname}${window.location.search}`).toBe('/roadmap')
    expect(itemsRequests().some((r) => r.includes('q='))).toBe(false)
  })

  it('Back to a page that is still loading keeps that entry when the timer fires', async () => {
    renderInBrowser(['/docs', '/tz'])
    await itemLi('TZ-CHAT-01')
    // Fake time, so the slow jsdom render cannot let the timer fire before the Back has started.
    // jsdom runs the history traversal on (fake) timers of 0 ms as well.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      fireEvent.change(search(), { target: { value: 'канал' } })
      fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
      act(() => {
        vi.advanceTimersByTime(10)
      })
      expect(window.location.pathname).toBe('/docs')
      expect(search()).toBeInTheDocument()
      act(() => {
        vi.advanceTimersByTime(1000)
      })
    } finally {
      vi.useRealTimers()
    }
    expect(`${window.location.pathname}${window.location.search}`).toBe('/docs')
    expect(window.history.state).toMatchObject({ key: 'first', idx: 0 })
    expect(itemsRequests().some((r) => r.includes('q='))).toBe(false)
  })
})

describe('TzPage: Items states', () => {
  it('says No items match these filters. with Clear filters when nothing matches', async () => {
    renderPage(overview(), { items: [[], ROWS], url: '/tz?status=DROPPED' })
    expect(await screen.findByText('No items match these filters.')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'ТЗ items' })).toBeNull()
    const empty = screen.getByText('No items match these filters.').closest('.ant-empty') as HTMLElement
    fireEvent.click(within(empty).getByRole('button', { name: 'Clear filters' }))
    expect(urlParams().get('status')).toBeNull()
    await itemLi('TZ-CHAT-01')
  })

  it('keeps the shown rows dimmed and busy while the next answer loads', async () => {
    renderPage(overview(), { items: [ROWS, 'pending'] })
    const ul = await screen.findByRole('list', { name: 'ТЗ items' })
    await itemLi('TZ-CHAT-01')
    expect(ul).not.toHaveAttribute('aria-busy', 'true')
    fireEvent.click(screen.getByRole('checkbox', { name: 'Uncovered only' }))
    await waitFor(() => expect(itemsRequests()).toHaveLength(2))
    const busy = screen.getByRole('list', { name: 'ТЗ items' })
    await waitFor(() => expect(busy).toHaveAttribute('aria-busy', 'true'))
    expect(busy.style.opacity).toBe('0.6')
    expect(within(busy).getByText('TZ-CHAT-01', { selector: 'code' })).toBeInTheDocument()
    // The old count is not this filter's: the title stays bare until the answer lands.
    expect(document.getElementById('tz-items-heading')).toHaveTextContent(/^Items$/)
  })

  it("while the next filter loads after an empty answer, shows the skeleton, not the old 'No items match'", async () => {
    renderPage(overview(), { items: [[], 'pending'], url: '/tz?status=DROPPED' })
    expect(await screen.findByText('No items match these filters.')).toBeInTheDocument()
    expect(document.getElementById('tz-items-heading')).toHaveTextContent(/^Items 0$/)
    const empty = screen.getByText('No items match these filters.').closest('.ant-empty') as HTMLElement
    fireEvent.click(within(empty).getByRole('button', { name: 'Clear filters' }))
    await waitFor(() => expect(itemsRequests()).toHaveLength(2))
    await waitFor(() => expect(screen.queryByText('No items match these filters.')).toBeNull())
    const card = document.getElementById('tz-items') as HTMLElement
    expect(card.querySelector('.ant-skeleton')).not.toBeNull()
    expect(document.getElementById('tz-items-heading')).toHaveTextContent(/^Items$/)
  })

  it('shows Couldn\'t load the ТЗ items. in the card, and Reload items fetches again', async () => {
    renderPage(overview(), { items: [500, ROWS] })
    expect(await screen.findByText("Couldn't load the ТЗ items.")).toBeInTheDocument()
    const alert = screen.getByText("Couldn't load the ТЗ items.").closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-error')
    expect(within(alert).getByText('Check your connection and try again.')).toBeInTheDocument()
    // The tiles and Sections stay: only the Items card failed.
    expect(tile('Covered')).toBeInTheDocument()
    fireEvent.click(within(alert).getByRole('button', { name: 'Reload items' }))
    await itemLi('TZ-CHAT-01')
    expect(screen.queryByText("Couldn't load the ТЗ items.")).toBeNull()
  })
})

describe('TzPage: ?item= single view', () => {
  it('?item=tz-chat-03 asks for that item only, says so, and focuses the row once', async () => {
    renderPage(overview(), {
      items: [ROWS],
      item: { 'TZ-CHAT-03': itemRow() },
      url: '/tz?item=tz-chat-03&section=CHAT&status=DONE',
    })
    expect(await screen.findByText('Showing TZ-CHAT-03 only.')).toBeInTheDocument()
    const row = await itemLi('TZ-CHAT-03')
    expect(requests.filter((r) => r.startsWith('/tz/items'))).toEqual(['/tz/items/TZ-CHAT-03'])
    expect(screen.queryByText('TZ-CHAT-01', { selector: 'code' })).toBeNull()
    // The filters are replaced by the Alert.
    expect(screen.queryByRole('textbox', { name: 'Search ТЗ items' })).toBeNull()
    const focusTarget = row.closest('[tabindex="-1"]') as HTMLElement
    await waitFor(() => expect(focusTarget).toHaveFocus())

    fireEvent.click(screen.getByRole('button', { name: 'Show all items' }))
    expect(urlParams().get('item')).toBeNull()
    expect(urlParams().get('section')).toBe('CHAT')
    expect(urlParams().get('status')).toBe('DONE')
    await waitFor(() =>
      expect(itemsRequests()).toEqual(['/tz/items?scope=required&section=CHAT&status=DONE']),
    )
    await itemLi('TZ-CHAT-01')
    expect(screen.queryByText('Showing TZ-CHAT-03 only.')).toBeNull()
  })

  it('an unknown code answered 404 says there is no such item', async () => {
    renderPage(overview(), { items: [ROWS], url: '/tz?item=TZ-ZZ-99' })
    expect(await screen.findByText("There's no ТЗ item TZ-ZZ-99.")).toBeInTheDocument()
    const alert = screen.getByText("There's no ТЗ item TZ-ZZ-99.").closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-warning')
    expect(requests.filter((r) => r.startsWith('/tz/items'))).toEqual(['/tz/items/TZ-ZZ-99'])
    fireEvent.click(within(alert).getByRole('button', { name: 'Show all items' }))
    await itemLi('TZ-CHAT-01')
  })

  it('a malformed code shows the raw text and sends no request', async () => {
    renderPage(overview(), { items: [ROWS], url: '/tz?item=../x' })
    expect(await screen.findByText("There's no ТЗ item ../x.")).toBeInTheDocument()
    await waitFor(() => expect(overviewRequests()).toHaveLength(1))
    await act(async () => {})
    expect(requests.filter((r) => r.startsWith('/tz/items'))).toEqual([])
  })

  it('renders markup in the raw ?item= value as text', async () => {
    const markup = '<img src=x onerror=alert(1)>'
    renderPage(overview(), { items: [ROWS], url: `/tz?item=${encodeURIComponent(markup)}` })
    expect(await screen.findByText(`There's no ТЗ item ${markup}.`)).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})

describe('TzPage: jumps into Items', () => {
  let scroll: ReturnType<typeof vi.fn>

  beforeEach(() => {
    scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll as unknown as Element['scrollIntoView']
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  })

  const anchor = () => document.getElementById('tz-items') as HTMLElement

  it('a section title filters Items to it, drops item, scrolls there and focuses the heading', async () => {
    renderPage(overview(), {
      items: [ROWS],
      item: { 'TZ-CHAT-03': itemRow() },
      url: '/tz?item=TZ-CHAT-03&status=DONE',
    })
    await screen.findByText('Showing TZ-CHAT-03 only.')
    const sections = screen.getByRole('list', { name: 'Sections' })
    const title = within(sections).getByRole('button', {
      name: 'Show items in CHAT: Каналы и сообщения',
    })
    // `lang="ru"` on the Russian title only, not on the whole (partly English) name (IN-03).
    expect(title).not.toHaveAttribute('lang')
    expect(title).not.toHaveAttribute('aria-label')
    expect(within(title).getByText('Каналы и сообщения')).toHaveAttribute('lang', 'ru')
    fireEvent.click(title)
    expect(urlParams().get('section')).toBe('CHAT')
    expect(urlParams().get('item')).toBeNull()
    expect(urlParams().get('status')).toBe('DONE')
    expect(scroll).toHaveBeenCalledWith({ block: 'start' })
    expect(scroll.mock.contexts).toContain(anchor())
    expect(anchor().style.scrollMarginTop).toBe('80px')
    expect(document.getElementById('tz-items-heading')).toHaveFocus()
    expect(document.getElementById('tz-items-heading')).toHaveAttribute('role', 'heading')
    expect(document.getElementById('tz-items-heading')).toHaveAttribute('aria-level', '2')
    await waitFor(() =>
      expect(itemsRequests()).toEqual(['/tz/items?scope=required&section=CHAT&status=DONE']),
    )
  })

  const uncovered = (n: number) =>
    Array.from({ length: n }, (_, i) => ({
      code: `TZ-CHAT-${String(i + 1).padStart(2, '0')}`,
      section: 'CHAT',
      text: `Пункт ${i + 1}`,
      optional: false,
      status: 'NOT_STARTED',
    }))

  it('with 12 uncovered, Show all 12 uncovered items sets uncovered=1 and scrolls to Items', async () => {
    renderPage(overview({ uncovered: uncovered(12) }), { items: [ROWS] })
    const link = await screen.findByRole('button', { name: 'Show all 12 uncovered items' })
    fireEvent.click(link)
    expect(urlParams().get('uncovered')).toBe('1')
    expect(scroll.mock.contexts).toContain(anchor())
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=required&uncovered=true'))
  })

  it('an Uncovered code link keeps the scope and the filters; Show all items returns to them', async () => {
    renderPage(overview({ scope: 'all', uncovered: uncovered(2) }), {
      items: [ROWS],
      item: { 'TZ-CHAT-02': itemRow({ code: 'TZ-CHAT-02' }) },
      url: '/tz?scope=all&status=DONE&q=x',
    })
    await itemLi('TZ-CHAT-01')
    const list = screen.getByRole('list', { name: 'Uncovered items' })
    const link = within(list).getByRole('link', { name: 'TZ-CHAT-02' })
    expect(link).toHaveAttribute('href', '/tz?scope=all&status=DONE&q=x&item=TZ-CHAT-02')
    fireEvent.click(link)
    expect(await screen.findByText('Showing TZ-CHAT-02 only.')).toBeInTheDocument()
    const scope = screen.getByRole('radiogroup', { name: 'Scope' })
    expect(within(scope).getByRole('radio', { name: 'All items' })).toBeChecked()
    fireEvent.click(screen.getByRole('button', { name: 'Show all items' }))
    expect(urlParams().toString()).toBe('scope=all&status=DONE&q=x')
    await itemLi('TZ-CHAT-01')
    // The list comes back for the same scope and filters (refetched, as on every visit).
    expect(new Set(itemsRequests())).toEqual(new Set(['/tz/items?scope=all&status=DONE&q=x']))
  })

  it('with 10 uncovered there is no Show all link', async () => {
    renderPage(overview({ uncovered: uncovered(10) }), { items: [ROWS] })
    await itemLi('TZ-CHAT-01')
    expect(screen.queryByRole('button', { name: /^Show all \d+ uncovered items$/ })).toBeNull()
  })
})

describe('TzPage: the lead hint and the member view', () => {
  let scroll: ReturnType<typeof vi.fn>

  beforeEach(() => {
    scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll as unknown as Element['scrollIntoView']
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  })

  const differs = itemRow({ suggested_status: 'IN_PROGRESS', suggestion_differs: true })

  it('lead: Review them sets differs=1, asks for those items and scrolls to Items', async () => {
    renderPage(overview({ differs_count: 3 }), { role: 'lead', items: [ROWS, [differs]] })
    const review = await screen.findByRole('button', { name: 'Review them' })
    expect(screen.getByText('3 statuses differ from what the tickets suggest.')).toBeInTheDocument()
    fireEvent.click(review)
    expect(urlParams().get('differs')).toBe('1')
    expect(screen.getByRole('checkbox', { name: 'Suggestion differs' })).toBeChecked()
    expect(scroll.mock.contexts).toContain(document.getElementById('tz-items'))
    await waitFor(() => expect(itemsRequests()).toContain('/tz/items?scope=required&differs=true'))
    expect(await screen.findByText('Tickets suggest')).toBeInTheDocument()
  })

  it('lead: Accept suggestion on the row PATCHes it, and with Suggestion differs on it leaves the list', async () => {
    renderPage(overview({ differs_count: 1 }), {
      role: 'lead',
      url: '/tz?differs=1',
      items: [[differs], []],
      item: { 'TZ-CHAT-03': differs },
    })
    const row = await itemLi('TZ-CHAT-03')
    fireEvent.click(
      within(row).getByRole('button', { name: 'Accept suggestion for TZ-CHAT-03: In progress' }),
    )
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0].body).toEqual({ status: 'IN_PROGRESS' })
    expect(await screen.findByText('TZ-CHAT-03 is now In progress.')).toBeInTheDocument()
    expect(await screen.findByText('No items match these filters.')).toBeInTheDocument()
  })

  it('member: no Select, no Accept and no hint anywhere; the suggestion line and tags stay', async () => {
    renderPage(overview({ differs_count: 3 }), { items: [[differs]] })
    const row = await itemLi('TZ-CHAT-03')
    expect(within(row).getByText('Tickets suggest')).toBeInTheDocument()
    expect(within(row).getByText('Not started')).toBeInTheDocument()
    expect(within(row).getByText('In progress')).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: /^Status of / })).toBeNull()
    expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull()
    expect(screen.queryByText(/from what the tickets suggest/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Review them' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Import ТЗ/ })).toBeNull()
  })

  it('renders markup in an item text and a ticket title as text in the list and the single view', async () => {
    const markup = '<img src=x onerror=alert(1)>'
    const row = itemRow({ text: markup, tickets: [{ id: 4, key: 'UL-4', title: markup, status: 'TODO' }] })
    renderPage(overview(), { items: [[row]], item: { 'TZ-CHAT-03': row } })
    await itemLi('TZ-CHAT-03')
    expect(screen.getByText(markup)).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})

// The real file's first preview after the roadmap import (05.3-05), and its apply.
const tzImportReport = (applied: boolean) => ({
  applied,
  items: { create: 191, unchanged: 0, differs: 0 },
  item_rows: [],
  links: { add: 283, already: 0, skipped_removed: 0 },
  link_skips: [],
  tickets_touched: 110,
  warnings: [],
})

const TZ_DOCUMENT = { tz_requirements: [] }

/** A picked roadmap file whose `text()` jsdom can read. */
const roadmapFile = () => {
  const content = JSON.stringify(TZ_DOCUMENT)
  const file = new File([content], 'slack-analog-roadmap.json', { type: 'application/json' })
  Object.defineProperty(file, 'text', { value: () => Promise.resolve(content) })
  return file
}

/** The open Import ТЗ dialog, after a file was picked and previewed. */
const previewImport = async (button: HTMLElement) => {
  fireEvent.click(button)
  const dialog = await screen.findByRole('dialog')
  const input = dialog.querySelector('input[type="file"]') as HTMLInputElement
  fireEvent.change(input, { target: { files: [roadmapFile()] } })
  await within(dialog).findByText('Preview')
  return dialog
}

describe('TzPage: tracer, the lead imports the ТЗ', () => {
  it('lead: Import ТЗ after the Segmented → preview → Apply import → the page refetches', async () => {
    renderPage([EMPTY, overview()], {
      role: 'lead',
      imports: [
        { status: 200, body: tzImportReport(false) },
        { status: 200, body: tzImportReport(true) },
      ],
    })
    expect(await screen.findByText('No ТЗ yet')).toBeInTheDocument()
    const header = screen
      .getByRole('heading', { level: 1, name: 'ТЗ coverage' })
      .closest('.ant-flex') as HTMLElement
    const headerButton = within(header).getByRole('button', { name: /Import ТЗ/ })
    expect(headerButton).not.toHaveClass('ant-btn-primary')
    // After the scope switch in the header's reading order.
    const scope = within(header).getByRole('radiogroup', { name: 'Scope' })
    expect(
      scope.compareDocumentPosition(headerButton) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()

    const dialog = await previewImport(headerButton)
    expect(importPosts).toEqual([{ document: TZ_DOCUMENT, apply: false }])
    const summary = [...dialog.querySelectorAll('[data-part="summary-line"]')].map(
      (el) => el.textContent,
    )
    expect(summary).toEqual(['Items: 191 to create', 'Links: 283 to add', 'Tickets: 110 get links'])
    const before = overviewRequests().length
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    expect(importPosts).toEqual([
      { document: TZ_DOCUMENT, apply: false },
      { document: TZ_DOCUMENT, apply: true },
    ])
    expect(
      within(dialog).getByText('Created 191 items and 283 links on 110 tickets.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(overviewRequests().length).toBeGreaterThan(before))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Back to ТЗ' }))
    // The page shows the coverage at once, without a reload.
    expect(await screen.findByText('Covered')).toBeInTheDocument()
    expect(screen.queryByText('No ТЗ yet')).toBeNull()
  })

  it("lead: applying from the empty page's own Import ТЗ keeps the dialog on ТЗ imported (CR-02)", async () => {
    renderPage([EMPTY, overview()], {
      role: 'lead',
      imports: [
        { status: 200, body: tzImportReport(false) },
        { status: 200, body: tzImportReport(true) },
      ],
    })
    expect(await screen.findByText('No ТЗ yet')).toBeInTheDocument()
    const empty = screen.getByText('No ТЗ yet').closest('.ant-empty') as HTMLElement
    const dialog = await previewImport(within(empty).getByRole('button', { name: /Import ТЗ/ }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    // The overview refetch lands and the empty page (with the button that opened the dialog) goes.
    expect(await screen.findByText('Covered')).toBeInTheDocument()
    expect(screen.queryByText('No ТЗ yet')).toBeNull()
    await act(async () => {})
    const open = screen.getByRole('dialog')
    expect(within(open).getByText('ТЗ imported')).toBeInTheDocument()
    expect(
      within(open).getByText('Created 191 items and 283 links on 110 tickets.'),
    ).toBeInTheDocument()
    fireEvent.click(within(open).getByRole('button', { name: 'Back to ТЗ' }))
    await waitFor(() => {
      const dialogNow = screen.queryByRole('dialog')
      const modal = dialogNow?.closest('.ant-modal')
      const wrap = dialogNow?.closest('.ant-modal-wrap') as HTMLElement | null | undefined
      expect(
        dialogNow === null ||
          modal?.classList.contains('ant-zoom-leave') === true ||
          wrap?.style.display === 'none',
      ).toBe(true)
    })
  })

  it('lead: the picked file and its document stay out of browser storage and the URL', async () => {
    localStorage.clear()
    sessionStorage.clear()
    renderPage(overview(), {
      role: 'lead',
      imports: [{ status: 200, body: tzImportReport(false) }],
    })
    await screen.findByText('Covered')
    await previewImport(screen.getByRole('button', { name: /Import ТЗ/ }))
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
    expect(screen.getByRole('status', { name: 'location' })).toHaveTextContent(/^\/tz$/)
  })

  it('lead: the empty page offers Import ТЗ as its primary action', async () => {
    renderPage(EMPTY, { role: 'lead' })
    expect(await screen.findByText('No ТЗ yet')).toBeInTheDocument()
    const empty = screen.getByText('No ТЗ yet').closest('.ant-empty') as HTMLElement
    const action = within(empty).getByRole('button', { name: /Import ТЗ/ })
    expect(action).toHaveClass('ant-btn-primary')
    fireEvent.click(action)
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Choose a roadmap file')).toBeInTheDocument()
  })

  it('lead: the populated page has Import ТЗ in the header and no primary button', async () => {
    renderPage(overview(), { role: 'lead' })
    await screen.findByText('Covered')
    expect(screen.getAllByRole('button', { name: /Import ТЗ/ })).toHaveLength(1)
    expect(document.querySelector('.ant-btn-primary')).toBeNull()
  })

  it.each([
    ['the populated page', overview()],
    ['the empty page', EMPTY],
  ])('member: no Import ТЗ anywhere on %s', async (_name, reply) => {
    renderPage(reply)
    await screen.findByRole('heading', { level: 1, name: 'ТЗ coverage' })
    await waitFor(() => expect(overviewRequests()).toHaveLength(1))
    await screen.findByText(reply === EMPTY ? 'No ТЗ yet' : 'Covered')
    expect(screen.queryByRole('button', { name: /Import ТЗ/ })).toBeNull()
    expect(screen.queryByText('Import ТЗ')).toBeNull()
  })
})
