import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useNavigationType } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  DailyDayResponse,
  DailyHistoryResponse,
  DailyPost,
  MyDailyResponse,
} from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DailyPage } from './DailyPage'

// The page renders translated daily copy; pin it to English for the exact assertions.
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
const requests: { method: string; path: string; search: string; body: unknown }[] = []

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

// Where the router is, and whether it got there by a push or a replace.
const LocationProbe = () => {
  const location = useLocation()
  const type = useNavigationType()
  return <output data-testid="location">{`${type} ${location.search}`}</output>
}

const location = () => screen.getByTestId('location').textContent

// `GET /daily/me` answers `loaded`; `PUT /daily/me` answers `saved`; `GET /daily` answers `day`
// (a function of the `day` query value, `null` when absent); `GET /daily/history` answers
// `history` (a function of the `user` query value), 404 `not_found` when absent.
const renderPage = (
  loaded: MyDailyResponse,
  saved: DailyPost = post(),
  day: DailyDayResponse | ((asked: string | null) => DailyDayResponse) = dayView(),
  entry = '/daily',
  history?: (user: string | null) => DailyHistoryResponse,
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(member))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    const body = text ? JSON.parse(text) : null
    requests.push({ method: req.method, path, search: url.search, body })
    if (path === '/daily/me' && req.method === 'GET') return json(200, loaded)
    if (path === '/daily/me' && req.method === 'PUT') return json(200, saved)
    if (path === '/daily' && req.method === 'GET') {
      return json(200, typeof day === 'function' ? day(url.searchParams.get('day')) : day)
    }
    if (path === '/daily/history' && req.method === 'GET' && history) {
      return json(200, history(url.searchParams.get('user')))
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[entry]}>
        <App>
          <Routes>
            <Route
              path="/daily"
              element={
                <>
                  <DailyPage />
                  <LocationProbe />
                </>
              }
            />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { store, ...view }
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
    expect(screen.getByRole('textbox', { name: 'Help' })).toHaveAttribute(
      'placeholder',
      'Помощь: …',
    )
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

// Yesterday (Sun, Nov 8) for the past-day tests: Max posted, Olya did not.
const pastDay = (asked: string | null) =>
  asked === '2026-11-08'
    ? dayView({
        day: '2026-11-08',
        posted: 1,
        people: [
          {
            user: { id: 4, username: 'max', name: 'Max', avatar_color: null },
            post: post({ day: '2026-11-08' }),
          },
          { user: { id: 5, username: 'olya', name: 'Olya', avatar_color: null }, post: null },
        ],
      })
    : dayView()

const dayRequests = () => requests.filter((r) => r.path === '/daily').map((r) => r.search)

describe('DailyPage: days', () => {
  it('Previous day pushes ?day=, says Yesterday, hides the form and shows your post read-only', async () => {
    renderPage(myDaily(null), post(), pastDay)
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Next day/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Back to today' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(location()).toBe('PUSH ?day=2026-11-08')
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    // Off today the form is hidden (kept mounted, so typed text survives the move).
    expect(screen.getByText('Your daily')).not.toBeVisible()
    expect(screen.queryByRole('textbox', { name: 'Progress' })).not.toBeInTheDocument()
    const mine = screen.getByRole('article', { name: 'Max' })
    expect(mine).toHaveTextContent('You')
    expect(screen.queryByRole('button', { name: /Save daily|Post daily/ })).not.toBeInTheDocument()
    expect(screen.getByText('No post that day')).toBeInTheDocument()
    expect(dayRequests()).toContain('?day=2026-11-08')
  })

  it('keeps unsaved text across Previous day, back on today', async () => {
    renderPage(myDaily(null), post(), pastDay)
    fireEvent.change(await screen.findByRole('textbox', { name: 'Progress' }), {
      target: { value: 'Не потерять' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Back to today' }))
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toHaveValue('Не потерять')
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  })

  it('blurs a focused field when the form hides, and makes the hidden form inert', async () => {
    renderPage(myDaily(null), post(), pastDay)
    const progress = await screen.findByRole('textbox', { name: 'Progress' })
    act(() => progress.focus())
    expect(progress).toHaveFocus()
    // A click on a button does not move focus in jsdom: the field still has it as the form hides.
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    expect(progress).not.toHaveFocus()
    const wrapper = screen.getByText('Your daily').closest('[hidden]')
    expect(wrapper).toHaveAttribute('inert')
    // Ctrl+Enter from it posts nothing.
    fireEvent.keyDown(progress, { key: 'Enter', ctrlKey: true })
    await new Promise((r) => setTimeout(r, 50))
    expect(puts()).toHaveLength(0)
  })

  it('sends no GET /daily/me on window focus while the form is hidden, and does on today', async () => {
    const { store } = renderPage(myDaily(null), post(), pastDay, '/daily?day=2026-11-08')
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    const mine = () => requests.filter((r) => r.path === '/daily/me').length
    await waitFor(() => expect(mine()).toBe(1))
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    await new Promise((r) => setTimeout(r, 50))
    expect(mine()).toBe(1)

    fireEvent.click(screen.getByRole('button', { name: 'Back to today' }))
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toBeInTheDocument()
    act(() => {
      store.dispatch(rtkApi.internalActions.onFocus())
    })
    await waitFor(() => expect(mine()).toBe(2))
  })

  it('Back to today drops ?day= and brings the form back', async () => {
    renderPage(myDaily(null), post(), pastDay, '/daily?day=2026-11-08')
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Back to today' }))
    expect(location()).toBe('PUSH ')
    expect(await screen.findByRole('heading', { level: 5, name: 'Today' })).toBeInTheDocument()
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toBeInTheDocument()
  })

  it('the date input pushes the picked day, so Back works', async () => {
    renderPage(myDaily(null), post(), pastDay)
    const input = await screen.findByLabelText('Day')
    expect(input).toHaveAttribute('max', '2026-11-09')
    // A day picked from the native calendar navigates at once, with no blur.
    fireEvent.change(input, { target: { value: '2026-11-08' } })
    expect(location()).toBe('PUSH ?day=2026-11-08')
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
  })

  it('pushes once per move: a typed day, then blur and Previous day, lands the day before it', async () => {
    renderPage(myDaily(null), post(), pastDay)
    const input = await screen.findByLabelText('Day')
    fireEvent.change(input, { target: { value: '2026-11-05' } })
    expect(location()).toBe('PUSH ?day=2026-11-05')
    // Clicking Previous day blurs the input first.
    fireEvent.blur(input)
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(location()).toBe('PUSH ?day=2026-11-04')
    expect(input).toHaveValue('2026-11-04')
  })

  it.each(['2026-13-40', 'x', '2026-11-20', '0202-11-08', '1999-12-31'])(
    'replaces ?day=%s with today and never asks the server for it',
    async (bad) => {
      renderPage(myDaily(null), post(), pastDay, `/daily?day=${bad}`)
      await waitFor(() => expect(location()).toBe('REPLACE '))
      expect(await screen.findByRole('heading', { level: 5, name: 'Today' })).toBeInTheDocument()
      expect(dayRequests()).not.toContain(`?day=${bad}`)
      expect(dayRequests().every((q) => q === '')).toBe(true)
    },
  )

  it('treats ?day= of today as today: the form shows', async () => {
    renderPage(myDaily(null), post(), pastDay, '/daily?day=2026-11-09')
    expect(await screen.findByRole('textbox', { name: 'Progress' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 5, name: 'Today' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Next day/ })).toBeDisabled()
  })
})

const OLYA = { id: 5, username: 'olya', name: 'Olya', avatar_color: null }
const MAX = { id: 4, username: 'max', name: 'Max', avatar_color: null }

const olyaHistory = (user: string | null): DailyHistoryResponse => ({
  user: user === 'me' ? MAX : OLYA,
  from_day: '2026-10-27',
  to_day: '2026-11-09',
  older: false,
  posts: [
    post({
      id: 30,
      user: user === 'me' ? MAX : OLYA,
      day: '2026-11-06',
      progress: user === 'me' ? 'Моя пятница' : 'Пятница Оли',
      posted_at: '2026-11-06T07:42:00Z',
    }),
  ],
})

const historyRequests = () => requests.filter((r) => r.path === '/daily/history')

describe('DailyPage: person history', () => {
  it('?user=5 shows the breadcrumb, the title and the history, with no form and no navigator', async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily?user=5', olyaHistory)
    expect(
      await screen.findByRole('heading', { level: 3, name: "Olya's dailies" }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Daily' })).toHaveAttribute('href', '/daily')
    expect(screen.getByText('Fri, Nov 6 · posted 10:42')).toBeInTheDocument()
    expect(screen.getByText('Пятница Оли')).toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: 'Progress' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Previous day/ })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Day')).not.toBeInTheDocument()
    expect(historyRequests().map((r) => r.search)).toEqual(['?user=5&limit=14'])
  })

  it('?user=me shows your own history, read-only', async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily?user=me', olyaHistory)
    expect(
      await screen.findByRole('heading', { level: 3, name: "Max's dailies" }),
    ).toBeInTheDocument()
    expect(screen.getByText('Моя пятница')).toBeInTheDocument()
    expect(screen.queryAllByRole('textbox')).toHaveLength(0)
    expect(historyRequests().map((r) => r.search)).toEqual(['?user=me&limit=14'])
  })

  it.each(['abc', '', '5x', '-1'])(
    "?user=%s shows We couldn't find that person. without asking the server",
    async (bad) => {
      renderPage(myDaily(null), post(), dayView(), `/daily?user=${bad}`, olyaHistory)
      expect(await screen.findByText("We couldn't find that person.")).toBeInTheDocument()
      expect(screen.queryByRole('textbox', { name: 'Progress' })).not.toBeInTheDocument()
      await waitFor(() => expect(requests.some((r) => r.path === '/daily/me')).toBe(true))
      expect(historyRequests()).toHaveLength(0)
      fireEvent.click(screen.getByRole('button', { name: 'Back to today' }))
      expect(location()).toBe('PUSH ')
      expect(await screen.findByRole('textbox', { name: 'Progress' })).toBeInTheDocument()
    },
  )

  it("shows the same Result for the server's 404", async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily?user=999')
    expect(await screen.findByText("We couldn't find that person.")).toBeInTheDocument()
    expect(historyRequests().map((r) => r.search)).toEqual(['?user=999&limit=14'])
  })

  it('the Person history Select lists the day view people and pushes ?user=<id>', async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily', olyaHistory)
    const select = await screen.findByLabelText('Person history')
    expect(screen.getByText("Show a person's history")).toBeInTheDocument()
    await screen.findByRole('heading', { level: 5, name: 'Today' })
    fireEvent.mouseDown(select)
    const option = await waitFor(() => {
      const el = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
        (o) => o.textContent === 'Olya',
      )
      expect(el).toBeDefined()
      return el as HTMLElement
    })
    expect(
      Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent),
    ).toEqual(['Olya', 'Max'])
    fireEvent.click(option)
    expect(location()).toBe('PUSH ?user=5')
    expect(
      await screen.findByRole('heading', { level: 3, name: "Olya's dailies" }),
    ).toBeInTheDocument()
  })

  it('keeps unsaved text across a person history opened from a name link', async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily', olyaHistory)
    fireEvent.change(await screen.findByRole('textbox', { name: 'Help' }), {
      target: { value: 'Нужен ревьюер' },
    })
    fireEvent.click(await screen.findByRole('link', { name: 'Olya' }))
    expect(await screen.findByText('Пятница Оли')).toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: 'Help' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Daily' }))
    expect(await screen.findByRole('textbox', { name: 'Help' })).toHaveValue('Нужен ревьюер')
  })

  it('a post name link on the day view opens that history', async () => {
    renderPage(myDaily(null), post(), dayView(), '/daily', olyaHistory)
    const link = await screen.findByRole('link', { name: 'Olya' })
    fireEvent.click(link)
    expect(location()).toBe('PUSH ?user=5')
    expect(await screen.findByText('Пятница Оли')).toBeInTheDocument()
  })
})
