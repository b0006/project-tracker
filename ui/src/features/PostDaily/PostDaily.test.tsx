import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MINUTE_MS, type DailyPost, type MyDailyResponse } from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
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
/** A PUT answer the test releases itself. */
type Deferred = () => Promise<Response>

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
const renderForm = (
  loads: MyDailyResponse[] | Answer,
  saves: (DailyPost | Answer | Deferred)[] = [],
) => {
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
      if (typeof answer === 'function') return answer()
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

const error = (status: number, code: string, extra: Record<string, unknown> = {}): Answer => ({
  status,
  body: { detail: 'server words', code, ...extra },
})

const field = (name: 'Progress' | 'Blocker' | 'Help') => screen.getByRole('textbox', { name })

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

describe('PostDailyForm: save problems keep the text', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    Reflect.deleteProperty(navigator, 'clipboard')
  })

  it('checks all-blank before any request and focuses Progress', async () => {
    renderForm([myDaily(null)])
    await screen.findByRole('textbox', { name: 'Progress' })
    fireEvent.change(field('Help'), { target: { value: '   ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    const line = await screen.findByRole('alert')
    expect(line).toHaveTextContent('Write at least one of Progress, Blocker or Help.')
    expect(puts()).toHaveLength(0)
    expect(field('Progress')).toHaveFocus()
    expect(field('Help')).toHaveValue('   ')
  })

  it('shows the same line for a 422 daily_empty', async () => {
    renderForm([myDaily(null)], [error(422, 'daily_empty')])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Blocker' }), {
      target: { value: 'x' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(
      await screen.findByText('Write at least one of Progress, Blocker or Help.'),
    ).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    await waitFor(() => expect(field('Progress')).toHaveFocus())
    expect(field('Blocker')).toHaveValue('x')
    // A refused save changed nothing: no refetch of the daily (nor of team or reports).
    await new Promise((r) => setTimeout(r, 50))
    expect(gets()).toHaveLength(1)
  })

  it('sends an over-long section, then shows daily_too_long under that field', async () => {
    const long = 'я'.repeat(2001)
    renderForm([myDaily(null)], [error(422, 'daily_too_long', { field: 'blocker' })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Blocker' }), {
      target: { value: long },
    })
    // The counter is red past 2,000 (AntD's out-of-range state) and nothing blocks the request.
    const counter = screen.getByText('2,001 / 2,000')
    expect(counter.closest('.ant-input-out-of-range')).not.toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    const line = await screen.findByText('Each section of a daily can have up to 2,000 characters.')
    expect(puts()).toHaveLength(1)
    expect((puts()[0].body as Record<string, string>).blocker).toBe(long)
    expect(field('Blocker')).toHaveAccessibleDescription(
      expect.stringContaining('Each section of a daily can have up to 2,000 characters.'),
    )
    expect(field('Blocker')).toHaveAttribute('aria-invalid', 'true')
    expect(field('Progress')).not.toHaveAttribute('aria-invalid')
    expect(line).toHaveAttribute('role', 'alert')
    await waitFor(() => expect(field('Blocker')).toHaveFocus())
    expect(field('Blocker')).toHaveValue(long)
  })

  it('lists unknown ticket keys as chips and marks the fields that hold them', async () => {
    renderForm(
      [myDaily(null)],
      [error(422, 'unknown_ticket_keys', { keys: ['UL-999'] })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Сделал UL-41' },
    })
    fireEvent.change(field('Help'), { target: { value: 'Нужна помощь с ul-999' } })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    const title = await screen.findByText(
      "Some ticket keys in your daily don't exist. Fix or remove them, then post again.",
    )
    const alert = title.closest('[role="alert"]') as HTMLElement
    expect(alert).not.toBeNull()
    expect(within(alert).getByText('UL-999').closest('code')).not.toBeNull()
    // The report's shared line is not used on the daily form.
    expect(screen.queryByText(/in your report/)).not.toBeInTheDocument()
    expect(field('Help')).toHaveAttribute('aria-invalid', 'true')
    expect(field('Help').closest('.ant-input-status-error, .ant-input-affix-wrapper-status-error'))
      .not.toBeNull()
    expect(field('Progress')).not.toHaveAttribute('aria-invalid')
    await waitFor(() => expect(field('Help')).toHaveFocus())
  })

  it('marks a field whose key has leading zeros against the normalised key the server answers', async () => {
    renderForm([myDaily(null)], [error(422, 'unknown_ticket_keys', { keys: ['UL-99'] })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Blocker' }), {
      target: { value: 'Жду UL-0099' },
    })
    fireEvent.change(field('Progress'), { target: { value: 'UL-990 готов' } })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await screen.findByText(
      "Some ticket keys in your daily don't exist. Fix or remove them, then post again.",
    )
    expect(field('Blocker')).toHaveAttribute('aria-invalid', 'true')
    expect(field('Progress')).not.toHaveAttribute('aria-invalid')
    await waitFor(() => expect(field('Blocker')).toHaveFocus())
  })

  it("marks keys outside the id range the server still lists, by the server's key rule", async () => {
    renderForm(
      [myDaily(null)],
      [error(422, 'unknown_ticket_keys', { keys: ['UL-0', 'UL-1234567890', 'UL-1000000000'] })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Готово: ul-00' },
    })
    fireEvent.change(field('Blocker'), { target: { value: 'Жду UL-1234567890' } })
    // Inside a word is no key to the server; 40 digits is its one too-long id.
    fireEvent.change(field('Help'), { target: { value: 'XUL-0 и UL-' + '9'.repeat(40) } })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await screen.findByText(
      "Some ticket keys in your daily don't exist. Fix or remove them, then post again.",
    )
    expect(field('Progress')).toHaveAttribute('aria-invalid', 'true')
    expect(field('Blocker')).toHaveAttribute('aria-invalid', 'true')
    expect(field('Help')).toHaveAttribute('aria-invalid', 'true')
    await waitFor(() => expect(field('Progress')).toHaveFocus())
  })

  it('leaves a key inside a word or a longer number unmarked', async () => {
    renderForm([myDaily(null)], [error(422, 'unknown_ticket_keys', { keys: ['UL-5'] })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'XUL-5 и UL-55' },
    })
    fireEvent.change(field('Blocker'), { target: { value: '(UL-005)' } })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await screen.findByText(
      "Some ticket keys in your daily don't exist. Fix or remove them, then post again.",
    )
    expect(field('Progress')).not.toHaveAttribute('aria-invalid')
    expect(field('Blocker')).toHaveAttribute('aria-invalid', 'true')
  })

  it('offers Copy my text and Reload daily on a 409 stale_daily', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    renderForm(
      [myDaily(post()), myDaily(post({ progress: 'Из MCP', blocker: 'Жду', revision: 5 }))],
      [error(409, 'stale_daily', { revision: 5 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Blocker' }), {
      target: { value: 'Мой блокер' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(
      await screen.findByText(
        'Your daily changed somewhere else, for example in another tab or your AI client. Reload it to see the latest version.',
      ),
    ).toBeInTheDocument()
    expect(field('Blocker')).toHaveValue('Мой блокер')

    fireEvent.click(screen.getByRole('button', { name: 'Copy my text' }))
    expect(await screen.findByText('Copied your text.')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith(
      'Progress: Прогресс: UL-41 на ревью\nBlocker: Мой блокер\nHelp: ',
    )

    fireEvent.click(screen.getByRole('button', { name: 'Reload daily' }))
    await waitFor(() => expect(field('Progress')).toHaveValue('Из MCP'))
    expect(field('Blocker')).toHaveValue('Жду')
    expect(screen.queryByText(/changed somewhere else/)).not.toBeInTheDocument()
    // The next save carries the reloaded revision.
    fireEvent.change(field('Help'), { target: { value: 'Спасибо' } })
    fireEvent.click(screen.getByRole('button', { name: /Save daily$/ }))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect((puts()[1].body as Record<string, unknown>).revision).toBe(5)
  })

  const STALE =
    'Your daily changed somewhere else, for example in another tab or your AI client. Reload it to see the latest version.'

  it('treats a 422 revision_required like stale_daily: the Alert, the text kept, no toast', async () => {
    renderForm([myDaily(null)], [error(422, 'revision_required')])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(await screen.findByText(STALE)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy my text' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload daily' })).toBeInTheDocument()
    expect(screen.queryByText('Reload the page and save again.')).not.toBeInTheDocument()
    expect(field('Help')).toHaveValue('Нужен ревьюер')
  })

  it('shows the stale Alert as soon as a refetch brings a post that appeared while you typed', async () => {
    const { store } = renderForm(
      [myDaily(null), myDaily(post({ progress: 'Из MCP', revision: 1 }))],
      [error(422, 'revision_required')],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Моё' },
    })
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    expect(await screen.findByText(STALE)).toBeInTheDocument()
    expect(field('Progress')).toHaveValue('Моё')
    // Posting anyway (no revision: the form never loaded that post) answers revision_required,
    // and the same Alert stays, the text with it.
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).not.toHaveProperty('revision')
    expect(await screen.findByText(STALE)).toBeInTheDocument()
    expect(field('Progress')).toHaveValue('Моё')
    expect(screen.queryByText('Reload the page and save again.')).not.toBeInTheDocument()
  })

  it("ignores a refetch that lands mid-save with the save's own revision", async () => {
    let release: (() => void) | undefined
    const { store } = renderForm(
      [myDaily(post()), myDaily(post({ help: 'b', revision: 4 }))],
      [
        () =>
          new Promise<Response>((resolve) => {
            release = () => resolve(json(200, post({ help: 'b', revision: 4 })))
          }),
      ],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'b' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    await waitFor(() => expect(release).toBeDefined())
    // The window regains focus: the GET answers after the PUT committed, before its answer.
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    await waitFor(() => expect(gets()).toHaveLength(2))
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText(STALE)).not.toBeInTheDocument()
    release?.()
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText(STALE)).not.toBeInTheDocument()
  })

  it('clears a stale Alert once a save succeeds', async () => {
    const { store } = renderForm(
      [myDaily(post()), myDaily(post({ progress: 'Из MCP', revision: 5 }))],
      [post({ help: 'c', revision: 6 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'c' },
    })
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    expect(await screen.findByText(STALE)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    expect(screen.queryByText(STALE)).not.toBeInTheDocument()
  })

  it('shows no stale Alert when the refetch after its own save lands under new typing', async () => {
    renderForm(
      [myDaily(post()), myDaily(post({ help: 'b', revision: 4 }))],
      [post({ help: 'b', revision: 4 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'b' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    fireEvent.change(field('Help'), { target: { value: 'bc' } })
    await waitFor(() => expect(gets().length).toBeGreaterThanOrEqual(2))
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText(STALE)).not.toBeInTheDocument()
    expect(field('Help')).toHaveValue('bc')
  })
})

describe('PostDailyForm: reloading refreshes every daily read', () => {
  const dayViewGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/daily')

  it('refetches the day view too on Reload daily', async () => {
    const { store } = renderForm(
      [myDaily(post()), myDaily(post({ progress: 'Из MCP', revision: 5 }))],
      [error(409, 'stale_daily', { revision: 5 })],
    )
    // The day view under the form (the Daily page's `GET /daily`).
    act(() => {
      store.dispatch(trackerApi.endpoints.getDailyDay.initiate({}))
    })
    await waitFor(() => expect(dayViewGets()).toHaveLength(1))
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'x' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reload daily' }))
    await waitFor(() => expect(field('Progress')).toHaveValue('Из MCP'))
    await waitFor(() => expect(dayViewGets()).toHaveLength(2))
    // One `GET /daily/me` for the reload: the tag's refetch and the form's are the same request.
    expect(gets()).toHaveLength(2)
  })

  it('sends one GET /daily/me on Reload daily while another request is in flight (R3 IN-01)', async () => {
    const { store } = renderForm(
      [myDaily(post()), myDaily(post({ progress: 'Из MCP', revision: 5 }))],
      [error(409, 'stale_daily', { revision: 5 })],
    )
    const historyGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/daily/history')
    // A history read whose first answer hangs: RTK delays tag invalidations while it is pending.
    const answer = fetchMock.getMockImplementation()!
    let release: (() => void) | undefined
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      if (new URL(req.url).pathname.endsWith('/daily/history') && release === undefined) {
        requests.push({ method: 'GET', path: '/daily/history', body: null })
        return new Promise<Response>((resolve) => {
          release = () => resolve(json(200, { items: [], next_before: null }))
        })
      }
      return answer(input)
    })
    act(() => {
      store.dispatch(trackerApi.endpoints.getDailyHistory.initiate({ user: 'me' }))
    })
    await waitFor(() => expect(release).toBeDefined())
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'x' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Reload daily' }))
    await waitFor(() => expect(field('Progress')).toHaveValue('Из MCP'))
    release?.()
    // The delayed feed invalidation lands: the history refetches, the form does not again.
    await waitFor(() => expect(historyGets()).toHaveLength(2))
    await new Promise((r) => setTimeout(r, 50))
    expect(gets()).toHaveLength(2)
  })

  it('refetches the day view too when the team day turns before a save', async () => {
    const nextDay = myDaily(null, { day: '2026-11-12', due_at: '2026-11-12T10:00:00Z' })
    const { store } = renderForm([myDaily(post()), nextDay])
    act(() => {
      store.dispatch(trackerApi.endpoints.getDailyDay.initiate({}))
    })
    await waitFor(() => expect(dayViewGets()).toHaveLength(1))
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'x' },
    })
    vi.setSystemTime(new Date('2026-11-11T21:30:00Z'))
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('A new day started.')).toBeInTheDocument()
    await waitFor(() => expect(dayViewGets()).toHaveLength(2))
    expect(puts()).toHaveLength(0)
  })
})

describe('PostDailyForm: saving, keyboard and loading', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('makes the fields read-only while saving and ignores a second submit', async () => {
    let release: (r: Response) => void = () => {}
    const held: Deferred = () =>
      new Promise<Response>((resolve) => {
        release = resolve
      })
    renderForm([myDaily(null)], [held])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Сделал UL-41' },
    })
    fireEvent.keyDown(field('Progress'), { key: 'Enter', ctrlKey: true })
    await waitFor(() => expect(puts()).toHaveLength(1))
    await waitFor(() => expect(field('Progress')).toHaveAttribute('readonly'))
    expect(field('Blocker')).toHaveAttribute('readonly')
    expect(screen.getByRole('button', { name: /Post daily/ })).toHaveClass('ant-btn-loading')
    fireEvent.keyDown(field('Blocker'), { key: 'Enter', ctrlKey: true })
    fireEvent.click(screen.getByRole('button', { name: /Post daily/ }))
    await act(async () => {
      release(json(200, post({ progress: 'Сделал UL-41', revision: 1 })))
    })
    expect(await screen.findByText('Daily posted.')).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    expect(field('Progress')).not.toHaveAttribute('readonly')
  })

  it('submits with Ctrl+Enter and with Cmd+Enter from any field', async () => {
    renderForm(
      [myDaily(null)],
      [post({ progress: 'a', revision: 1 }), post({ progress: 'a', help: 'b', revision: 2 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'a' },
    })
    // A plain Enter is a new line, not a submit.
    fireEvent.keyDown(field('Progress'), { key: 'Enter' })
    expect(puts()).toHaveLength(0)
    fireEvent.keyDown(field('Progress'), { key: 'Enter', ctrlKey: true })
    expect(await screen.findByText('Daily posted.')).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    fireEvent.change(field('Help'), { target: { value: 'b' } })
    fireEvent.keyDown(field('Help'), { key: 'Enter', metaKey: true })
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    expect(puts()).toHaveLength(2)
  })

  it('keeps focus on the button after a successful save', async () => {
    renderForm([myDaily(post())], [post({ help: 'b', revision: 4 })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'b' },
    })
    const save = screen.getByRole('button', { name: 'Save daily' })
    save.focus()
    fireEvent.click(save)
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Save daily$/ })).toHaveFocus()
  })

  it('shows the shortcut hint from md only', async () => {
    viewport(1024)
    const { unmount } = renderForm([myDaily(null)])
    expect(await screen.findByText('Ctrl+Enter to post (⌘+Enter on a Mac)')).toBeInTheDocument()
    unmount()
    viewport(375)
    renderForm([myDaily(null)])
    await screen.findByRole('textbox', { name: 'Progress' })
    expect(screen.queryByText('Ctrl+Enter to post (⌘+Enter on a Mac)')).not.toBeInTheDocument()
  })

  it('shows a 4-row skeleton while GET /daily/me loads', async () => {
    const { container } = renderForm([myDaily(null)])
    expect(container.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
    await screen.findByRole('textbox', { name: 'Progress' })
    expect(container.querySelector('.ant-skeleton')).toBeNull()
  })

  it('hides the form on a load error and offers Reload your daily', async () => {
    renderForm(error(500, 'boom'))
    expect(await screen.findByText("Couldn't load your daily.")).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /daily$/ })).toHaveTextContent('Reload your daily')
    // The server is back: Reload brings the form.
    fetchMock.mockImplementation(async () => json(200, myDaily(post())))
    fireEvent.click(screen.getByRole('button', { name: 'Reload your daily' }))
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toHaveValue(
      'Прогресс: UL-41 на ревью',
    )
  })
})

describe('PostDailyForm: the day rolls over while the form is open', () => {
  const nextDay = myDaily(null, { day: '2026-11-12', due_at: '2026-11-12T10:00:00Z' })

  it('keeps dirty text, drops the loaded revision and says a new day started', async () => {
    const { store } = renderForm(
      [myDaily(post()), nextDay],
      [post({ day: '2026-11-12', progress: 'Моё', revision: 1 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Моё' },
    })
    vi.setSystemTime(new Date('2026-11-11T21:30:00Z'))
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    const started = await screen.findByText('A new day started.')
    // The bold first sentence is the Alert title, the rest its description.
    expect(started.closest('[role="alert"]')).toHaveTextContent(
      "A new day started.Posting now saves this text as today's daily (Thu, Nov 12).",
    )
    expect(started.closest('.ant-alert-info')).not.toBeNull()
    expect(field('Progress')).toHaveValue('Моё')
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(await screen.findByText('Daily posted.')).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    expect(puts()[0].body).toEqual({ progress: 'Моё', blocker: '', help: '' })
    expect(puts()[0].body).not.toHaveProperty('day')
    expect(screen.queryByText(/A new day started/)).not.toBeInTheDocument()
  })

  it('re-initialises silently when the form is not dirty', async () => {
    const { store } = renderForm([myDaily(post()), nextDay])
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toHaveValue(
      'Прогресс: UL-41 на ревью',
    )
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    await waitFor(() => expect(field('Progress')).toHaveValue(''))
    expect(screen.getByRole('button', { name: 'Post daily' })).toBeEnabled()
    expect(screen.queryByText(/A new day started/)).not.toBeInTheDocument()
  })

  it('shows only the stale Alert when the new day already has a post, never a promise to post', async () => {
    const posted = post({ day: '2026-11-12', progress: 'Из MCP', revision: 1 })
    const { store } = renderForm(
      [myDaily(post()), myDaily(posted, { day: '2026-11-12', due_at: '2026-11-12T10:00:00Z' })],
      [error(422, 'revision_required')],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Моё' },
    })
    vi.setSystemTime(new Date('2026-11-11T21:30:00Z'))
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    const title = "A new day started, and today's daily was already posted elsewhere."
    const alert = (await screen.findByText(title)).closest('[role="alert"]') as HTMLElement
    expect(alert.closest('.ant-alert-warning')).not.toBeNull()
    expect(within(alert).getByRole('button', { name: 'Copy my text' })).toBeInTheDocument()
    expect(within(alert).getByRole('button', { name: 'Reload daily' })).toBeInTheDocument()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(screen.queryByText('A new day started.')).not.toBeInTheDocument()
    expect(screen.queryByText(/Posting now saves/)).not.toBeInTheDocument()
    expect(field('Progress')).toHaveValue('Моё')

    // Posting anyway is refused (revision_required): the same Alert stays, the text with it.
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(await screen.findByText(title)).toBeInTheDocument()
    expect(screen.queryByText(/Posting now saves/)).not.toBeInTheDocument()
    expect(field('Progress')).toHaveValue('Моё')

    // Reload daily loads today's post; its revision goes with the next save.
    fireEvent.click(screen.getByRole('button', { name: 'Reload daily' }))
    await waitFor(() => expect(field('Progress')).toHaveValue('Из MCP'))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('PostDailyForm: the team clock, without window focus (U20)', () => {
  const nextDay = myDaily(null, { day: '2026-11-12', due_at: '2026-11-12T10:00:00Z' })
  // 00:30 Moscow on Thursday, Nov 12.
  const afterMidnight = new Date('2026-11-11T21:30:00Z')

  // The form's one-minute tick, caught so a test can step it. Faking setInterval itself would
  // also stop Testing Library's own polling in findBy/waitFor.
  let tick: (() => void) | undefined
  beforeEach(() => {
    tick = undefined
    const real = globalThis.setInterval
    vi.spyOn(globalThis, 'setInterval').mockImplementation(((
      fn: () => void,
      ms?: number,
      ...rest: unknown[]
    ) => {
      if (ms !== MINUTE_MS) return real(fn, ms, ...rest)
      tick = fn
      return 0
    }) as unknown as typeof setInterval)
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })
  const tickingClock = (at: Date) => vi.setSystemTime(at)
  const advanceAMinute = () =>
    act(() => {
      tick?.()
    })

  it('turns the day once a minute, keeps the text and posts it as the new day', async () => {
    tickingClock(new Date('2026-11-11T08:00:00Z'))
    renderForm(
      [myDaily(post()), nextDay],
      [post({ day: '2026-11-12', progress: 'Моё', revision: 1 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Моё' },
    })
    vi.setSystemTime(afterMidnight)
    advanceAMinute()
    expect(await screen.findByText('A new day started.')).toBeInTheDocument()
    expect(gets()).toHaveLength(2)
    expect(field('Progress')).toHaveValue('Моё')
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    expect(await screen.findByText('Daily posted.')).toBeInTheDocument()
    expect(puts()[0].body).toEqual({ progress: 'Моё', blocker: '', help: '' })
  })

  it('turns the due line to warning text on the tick, with no refetch', async () => {
    tickingClock(new Date('2026-11-11T09:59:00Z'))
    renderForm([myDaily(null)])
    expect(await screen.findByText('Due 13:00.')).toBeInTheDocument()
    vi.setSystemTime(new Date('2026-11-11T10:01:00Z'))
    advanceAMinute()
    expect(await screen.findByText('Not posted yet · due 13:00')).toHaveClass(
      'ant-typography-warning',
    )
    expect(gets()).toHaveLength(1)
  })

  it('asks once per local team day when the device clock disagrees with the server', async () => {
    // The device clock says Thursday morning; the server is still on Wednesday.
    tickingClock(new Date('2026-11-12T06:00:00Z'))
    renderForm([myDaily(post())], [post({ help: 'x', revision: 4 })])
    expect(await screen.findByRole('textbox', { name: 'Help' })).toBeInTheDocument()
    // The load itself was the answer for Thursday: no tick asks again.
    for (let i = 0; i < 5; i += 1) advanceAMinute()
    await new Promise((r) => setTimeout(r, 50))
    expect(gets()).toHaveLength(1)
    // Nor does the save.
    fireEvent.change(field('Help'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('Daily saved.')).toBeInTheDocument()
    expect(puts()).toHaveLength(1)
    const afterSave = gets().length

    // The local day turns again (Friday): one check, answered Wednesday, then quiet.
    vi.setSystemTime(new Date('2026-11-13T06:00:00Z'))
    advanceAMinute()
    await waitFor(() => expect(gets()).toHaveLength(afterSave + 1))
    for (let i = 0; i < 5; i += 1) advanceAMinute()
    await new Promise((r) => setTimeout(r, 50))
    expect(gets()).toHaveLength(afterSave + 1)
  })

  it('checks the team day right before the save: refetches instead of saving yesterday', async () => {
    renderForm([myDaily(post()), nextDay], [post({ day: '2026-11-12', revision: 1 })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    vi.setSystemTime(afterMidnight)
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText('A new day started.')).toBeInTheDocument()
    expect(puts()).toHaveLength(0)
    expect(field('Help')).toHaveValue('Нужен ревьюер')
    // Now it is today's first post: no revision.
    fireEvent.click(screen.getByRole('button', { name: 'Post daily' }))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).not.toHaveProperty('revision')
  })

  it("reads the server's 409 stale_daily with revision null as a new day, never silently", async () => {
    // The browser clock is still on Wednesday; the server has already turned.
    renderForm(
      [myDaily(post()), nextDay],
      [error(409, 'stale_daily', { revision: null }), post({ day: '2026-11-12', revision: 1 })],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    const started = await screen.findByText('A new day started.')
    await waitFor(() =>
      expect(started.closest('[role="alert"]')).toHaveTextContent('(Thu, Nov 12)'),
    )
    expect(screen.queryByText(/changed somewhere else/)).not.toBeInTheDocument()
    expect(screen.queryByText('Daily saved.')).not.toBeInTheDocument()
    expect(field('Help')).toHaveValue('Нужен ревьюер')
    fireEvent.click(screen.getByRole('button', { name: /Post daily$/ }))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).not.toHaveProperty('revision')
  })

  it('says a new day started at once on revision null when the team clock is past the loaded day', async () => {
    // The clock turned between the pre-save check's reload and the answer.
    let release: (() => void) | undefined
    renderForm(
      [myDaily(post()), nextDay],
      [
        () =>
          new Promise<Response>((resolve) => {
            release = () => resolve(json(409, { detail: 'x', code: 'stale_daily', revision: null }))
          }),
      ],
    )
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    await waitFor(() => expect(release).toBeDefined())
    vi.setSystemTime(afterMidnight)
    release?.()
    const started = await screen.findByText('A new day started.')
    expect(started.closest('[role="alert"]')).toHaveTextContent('(Thu, Nov 12)')
    expect(screen.queryByText(/changed somewhere else/)).not.toBeInTheDocument()
    expect(field('Help')).toHaveValue('Нужен ревьюер')
  })

  it('shows the stale Alert on revision null when the reload answers the same day', async () => {
    // Same team day on both clocks, and the loaded post is gone: no new day to announce.
    renderForm([myDaily(post()), myDaily(null)], [error(409, 'stale_daily', { revision: null })])
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save daily' }))
    expect(await screen.findByText(/changed somewhere else/)).toBeInTheDocument()
    expect(gets()).toHaveLength(2)
    expect(screen.queryByText(/A new day started/)).not.toBeInTheDocument()
    expect(field('Help')).toHaveValue('Нужен ревьюер')
    expect(screen.getByRole('button', { name: /Post daily$/ })).toBeEnabled()
  })
})
