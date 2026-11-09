import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DailyDayResponse, DailyPost, MyDailyResponse } from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DailyPage } from './DailyPage'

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

const member = {
  id: 4,
  username: 'max',
  name: 'Max',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const post = (over: Partial<DailyPost> = {}): DailyPost => ({
  id: 7,
  user: { id: 4, username: 'max', name: 'Max', avatar_color: null },
  day: '2026-11-09',
  progress: 'Прогресс: UL-41 на ревью',
  blocker: '',
  help: '',
  revision: 3,
  posted_at: '2026-11-09T07:42:00Z',
  updated_at: '2026-11-09T07:42:00Z',
  on_time: true,
  tickets: [],
  ...over,
})

const myDaily = (p: DailyPost | null): MyDailyResponse => ({
  day: '2026-11-09',
  tz: 'Europe/Moscow',
  due_at: '2026-11-09T10:00:00Z',
  revision: p?.revision ?? null,
  post: p,
})

const dayView = (over: Partial<DailyDayResponse> = {}): DailyDayResponse => ({
  day: '2026-11-09',
  today: '2026-11-09',
  tz: 'Europe/Moscow',
  due_at: '2026-11-09T10:00:00Z',
  posted: 1,
  expected: 2,
  people: [
    {
      user: { id: 5, username: 'olya', name: 'Olya', avatar_color: null },
      post: post({
        id: 8,
        user: { id: 5, username: 'olya', name: 'Olya', avatar_color: null },
        progress: 'Ревью UL-41',
      }),
    },
    { user: { id: 4, username: 'max', name: 'Max', avatar_color: null }, post: null },
  ],
  ...over,
})

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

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

// `GET /daily/me` answers `loaded`; `PUT /daily/me` answers `saved`; `GET /daily` answers `day`.
const renderPage = (
  loaded: MyDailyResponse,
  saved: DailyPost = post(),
  day: DailyDayResponse = dayView(),
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(member))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    requests.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    if (path === '/daily/me' && req.method === 'GET') return json(200, loaded)
    if (path === '/daily/me' && req.method === 'PUT') return json(200, saved)
    if (path === '/daily' && req.method === 'GET') return json(200, day)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/daily']}>
        <App>
          <Routes>
            <Route path="/daily" element={<DailyPage />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const puts = () => requests.filter((r) => r.method === 'PUT')

describe('DailyPage', () => {
  it('shows the title, the intro and the three labelled fields of Your daily', async () => {
    renderPage(myDaily(null))
    expect(screen.getByRole('heading', { level: 3, name: 'Daily' })).toBeInTheDocument()
    expect(
      screen.getByText(
        'Progress, blockers and help, written once a day instead of a meeting. Mention tickets as UL-41.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Your daily')).toBeInTheDocument()
    const progress = await screen.findByRole('textbox', { name: 'Progress' })
    expect(progress).toHaveAttribute('placeholder', 'Прогресс: UL-41 — PR #23 на ревью…')
    expect(progress).toHaveAccessibleDescription('What moved since yesterday.')
    expect(screen.getByRole('textbox', { name: 'Blocker' })).toHaveAttribute(
      'placeholder',
      'Блокер: …',
    )
    expect(screen.getByRole('textbox', { name: 'Help' })).toHaveAttribute('placeholder', 'Помощь: …')
    expect(screen.getAllByText('0 / 2,000')).toHaveLength(3)
    expect(requests.map((r) => r.path)).toContain('/daily/me')
  })

  it('names the team day and the due time in team time in the title row', async () => {
    renderPage({ ...myDaily(null), day: '2026-11-11', due_at: '2026-11-11T10:00:00Z' })
    expect(await screen.findByText('Wed, Nov 11 · due 13:00 Moscow time')).toBeInTheDocument()
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('names the zone from the response tz', async () => {
    renderPage({
      ...myDaily(null),
      day: '2026-11-11',
      tz: 'America/New_York',
      due_at: '2026-11-11T18:00:00Z',
    })
    expect(await screen.findByText('Wed, Nov 11 · due 13:00 New York time')).toBeInTheDocument()
  })

  it('posts a first daily with the three texts and no day, then says Daily posted.', async () => {
    renderPage(myDaily(null), post({ progress: 'Сделал UL-41', revision: 1 }))
    const progress = await screen.findByRole('textbox', { name: 'Progress' })
    fireEvent.change(progress, { target: { value: 'Сделал UL-41' } })
    // Typing alone never saves (no autosave).
    expect(puts()).toHaveLength(0)
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(await screen.findByText('Daily posted.')).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    const body = puts()[0].body as Record<string, unknown>
    expect(body).toEqual({ progress: 'Сделал UL-41', blocker: '', help: '' })
    expect(body).not.toHaveProperty('day')
    // Re-initialised from the answer: the post exists now. (The loading icon's leave motion can
    // still hold its "loading" label, hence the pattern.)
    expect(await screen.findByRole('button', { name: /Save daily$/ })).toBeInTheDocument()
  })

  it('shows the team day under the form: heading, count, posts and who has not posted', async () => {
    renderPage(myDaily(null))
    expect(await screen.findByRole('heading', { level: 5, name: 'Today' })).toBeInTheDocument()
    expect(screen.getByText('1 of 2 posted')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Dailies for Today' })
    expect(screen.getByRole('article', { name: 'Olya' })).toBeInTheDocument()
    expect(screen.getByText('Not posted yet')).toBeInTheDocument()
    // The form comes first, the day view under it.
    const form = screen.getByText('Your daily')
    expect(form.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(requests.map((r) => r.path)).toContain('/daily')
  })

  it("saves today's loaded post with its revision and says Daily saved.", async () => {
    renderPage(myDaily(post()), post({ blocker: 'Жду ревью', revision: 4 }))
    const blocker = await screen.findByRole('textbox', { name: 'Blocker' })
    expect(screen.getByRole('textbox', { name: 'Progress' })).toHaveValue(
      'Прогресс: UL-41 на ревью',
    )
    fireEvent.change(blocker, { target: { value: 'Жду ревью' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).toEqual({
      progress: 'Прогресс: UL-41 на ревью',
      blocker: 'Жду ревью',
      help: '',
      revision: 3,
    })
  })
})
