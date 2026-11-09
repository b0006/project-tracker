import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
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
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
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

type Reply = TzOverview | 'pending' | 500

const makeStore = (role: 'lead' | 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...member, id: role === 'lead' ? 1 : 4, role } as User))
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
