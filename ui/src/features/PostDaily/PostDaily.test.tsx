import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DailyPost, MyDailyResponse } from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PostDailyForm } from './PostDailyForm'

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

// Wednesday, Nov 11 2026, due 13:00 Moscow (10:00Z).
const DAY = '2026-11-11'
const DUE = '2026-11-11T10:00:00Z'

const post = (over: Partial<DailyPost> = {}): DailyPost => ({
  id: 7,
  user: { id: 4, username: 'max', name: 'Max', avatar_color: null },
  day: DAY,
  progress: 'Прогресс: UL-41 на ревью',
  blocker: '',
  help: '',
  revision: 3,
  posted_at: '2026-11-11T07:42:00Z',
  updated_at: '2026-11-11T07:42:00Z',
  on_time: true,
  tickets: [],
  ...over,
})

const myDaily = (p: DailyPost | null, over: Partial<MyDailyResponse> = {}): MyDailyResponse => ({
  day: DAY,
  tz: 'Europe/Moscow',
  due_at: DUE,
  revision: p?.revision ?? null,
  post: p,
  ...over,
})

type Answer = { status: number; body: unknown }

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  // Only Date is faked, so RTK Query's timers still run.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-11T08:00:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  clearAccessToken()
})

/**
 * `GET /daily/me` answers each of `loads` in turn (the last one repeats); `PUT /daily/me` answers
 * each of `saves` in turn (the last one repeats).
 */
const renderForm = (loads: MyDailyResponse[] | Answer, saves: (DailyPost | Answer)[] = []) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(member))
  let getCount = 0
  let putCount = 0
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    requests.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    if (path === '/daily/me' && req.method === 'GET') {
      if (!Array.isArray(loads)) return json(loads.status, loads.body)
      const answer = loads[Math.min(getCount, loads.length - 1)]
      getCount += 1
      return json(200, answer)
    }
    if (path === '/daily/me' && req.method === 'PUT') {
      const answer = saves[Math.min(putCount, saves.length - 1)]
      putCount += 1
      if (answer && 'status' in answer && 'body' in answer) return json(answer.status, answer.body)
      return json(200, answer)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return {
    store,
    ...render(
      <Provider store={store}>
        <App>
          <PostDailyForm />
        </App>
      </Provider>,
    ),
  }
}

const puts = () => requests.filter((r) => r.method === 'PUT')
const gets = () => requests.filter((r) => r.method === 'GET' && r.path === '/daily/me')

describe('PostDailyForm: times and the saved state', () => {
  it('says Due 13:00. in secondary text before the due time', async () => {
    renderForm([myDaily(null)])
    const line = await screen.findByText('Due 13:00.')
    expect(line).toHaveClass('ant-typography-secondary')
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('says Not posted yet · due 13:00 in warning text past the due time on a weekday', async () => {
    vi.setSystemTime(new Date('2026-11-11T11:00:00Z'))
    renderForm([myDaily(null)])
    const line = await screen.findByText('Not posted yet · due 13:00')
    expect(line).toHaveClass('ant-typography-warning')
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('keeps the not-posted line secondary at the weekend', async () => {
    vi.setSystemTime(new Date('2026-11-14T11:00:00Z'))
    renderForm([myDaily(null, { day: '2026-11-14', due_at: '2026-11-14T10:00:00Z' })])
    const line = await screen.findByText('Not posted yet · due 13:00')
    expect(line).toHaveClass('ant-typography-secondary')
    expect(line).not.toHaveClass('ant-typography-warning')
  })

  it('shows the posted time in team time once Post daily succeeds', async () => {
    renderForm([myDaily(null)], [post({ progress: 'Сделал UL-41', revision: 1 })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Сделал UL-41' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(await screen.findByText('Posted 10:42 · editable until midnight')).toBeInTheDocument()
    expect(screen.queryByText('Due 13:00.')).not.toBeInTheDocument()
  })

  it('adds the edited time when updated_at differs from posted_at', async () => {
    renderForm([myDaily(post({ updated_at: '2026-11-11T08:05:00Z' }))])
    expect(
      await screen.findByText('Posted 10:42 · editable until midnight · edited 11:05'),
    ).toBeInTheDocument()
  })

  it('has no edited part when the two timestamps are equal', async () => {
    renderForm([myDaily(post())])
    expect(await screen.findByText('Posted 10:42 · editable until midnight')).toBeInTheDocument()
    expect(screen.queryByText(/edited/)).not.toBeInTheDocument()
  })

  it('disables Save daily until a field changes and says Unsaved changes while dirty', async () => {
    renderForm([myDaily(post())])
    const help = await screen.findByRole('textbox', { name: 'Help' })
    const save = screen.getByRole('button', { name: 'Save daily' })
    expect(save).toBeDisabled()
    expect(screen.queryByText('Unsaved changes')).not.toBeInTheDocument()
    fireEvent.change(help, { target: { value: 'Нужен ревьюер' } })
    expect(save).toBeEnabled()
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
    // Back to what the server holds: nothing to save again.
    fireEvent.change(help, { target: { value: '' } })
    expect(save).toBeDisabled()
    expect(screen.queryByText('Unsaved changes')).not.toBeInTheDocument()
    expect(puts()).toHaveLength(0)
    expect(gets().length).toBeGreaterThan(0)
  })

  it('keeps Post daily enabled with no post', async () => {
    renderForm([myDaily(null)])
    await screen.findByRole('textbox', { name: 'Progress' })
    expect(screen.getByRole('button', { name: 'Post daily' })).toBeEnabled()
    await waitFor(() => expect(gets()).toHaveLength(1))
  })
})
