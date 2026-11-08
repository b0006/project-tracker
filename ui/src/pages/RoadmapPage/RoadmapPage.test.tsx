import { configureStore } from '@reduxjs/toolkit'
import { render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PhaseRow, RoadmapResponse } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoadmapPage } from './RoadmapPage'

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

const renderPage = (body: RoadmapResponse = roadmap()) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(member))
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    if (path === '/roadmap') return json(200, body)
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
