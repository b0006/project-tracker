import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  DailyDayResponse,
  DailyHistoryResponse,
  DailyPost,
  DailyUser,
  MyDailyResponse,
} from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DailyDayView } from './DailyDayView'
import { DailyHistory } from './DailyHistory'
import { DayNavigator } from './DayNavigator'

// The feed renders the translated Daily entity copy; pin it to English for the exact assertions.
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

const me = {
  id: 4,
  username: 'max',
  name: 'Max',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const user = (id: number, name: string): DailyUser => ({
  id,
  name,
  username: name.toLowerCase(),
  avatar_color: null,
})

const MAX = user(4, 'Max')
const OLYA = user(5, 'Olya')
const IVAN = user(6, 'Ivan')

const post = (u: DailyUser, over: Partial<DailyPost> = {}): DailyPost => ({
  id: u.id * 10,
  user: u,
  day: '2026-11-10',
  progress: '',
  blocker: '',
  help: '',
  revision: 1,
  posted_at: '2026-11-10T07:42:00Z',
  updated_at: '2026-11-10T07:42:00Z',
  on_time: true,
  tickets: [],
  ...over,
})

const dayResponse = (over: Partial<DailyDayResponse> = {}): DailyDayResponse => ({
  day: '2026-11-10',
  today: '2026-11-10',
  tz: 'Europe/Moscow',
  due_at: '2026-11-10T10:00:00Z',
  posted: 2,
  expected: 3,
  people: [
    {
      user: OLYA,
      post: post(OLYA, {
        progress: 'Сделал UL-1, жду UL-9',
        blocker: 'Жду ревью PR #23',
        tickets: [{ id: 1, key: 'UL-1', title: 'Login', status: 'in_review', section: 'S' }],
        updated_at: '2026-11-10T08:05:00Z',
      }),
    },
    { user: MAX, post: post(MAX, { progress: 'Пишу тесты' }) },
    { user: IVAN, post: null },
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
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  clearAccessToken()
})

type Answer = { status: number; body: unknown }

/** `GET /daily` answers each item of `answers` in turn (the last one repeats). */
const renderView = (
  answers: Answer[] | DailyDayResponse,
  props: { day?: string } = {},
  entry = '/daily',
) => {
  const queue = Array.isArray(answers) ? [...answers] : [{ status: 200, body: answers }]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(me))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(`${path}${url.search}`)
    if (path === '/daily') {
      const next = queue.length > 1 ? queue.shift()! : queue[0]
      return json(next.status, next.body)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[entry]}>
        <App>
          <Routes>
            <Route path="/daily" element={<DailyDayView {...props} />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { ...view, store }
}

describe('DailyDayView: the team day', () => {
  it('shows Today, the team count and the posts in roster order with who has not posted', async () => {
    renderView(dayResponse())
    expect(await screen.findByRole('heading', { level: 5, name: 'Today' })).toBeInTheDocument()
    expect(screen.getByText('2 of 3 posted')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Dailies for Today' })
    const cards = within(list).getAllByRole('article')
    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveAccessibleName('Olya')
    expect(cards[1]).toHaveAccessibleName('Max')
    expect(cards[0]).toHaveAttribute('id', 'daily-5')
    const notPosted = screen.getByText('Not posted yet').closest('.ant-card') as HTMLElement
    expect(within(notPosted).getByRole('link', { name: 'Ivan' })).toHaveAttribute(
      'href',
      '/daily?user=6',
    )
    // Not posted comes after the posts.
    expect(list.compareDocumentPosition(notPosted) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('links a resolved UL-1 to its ticket and leaves the unresolved UL-9 and PR #23 as text', async () => {
    renderView(dayResponse())
    const card = (await screen.findAllByRole('article'))[0]
    const links = within(card).getAllByRole('link')
    // The name and UL-1; UL-9 (deleted, not in `tickets`) and PR #23 are text.
    expect(links.map((l) => l.textContent)).toEqual(['Olya', 'UL-1'])
    expect(within(card).getByRole('link', { name: 'UL-1' })).toHaveAttribute(
      'href',
      '/tickets/UL-1',
    )
    expect(within(card).getByText(/жду UL-9/)).toBeInTheDocument()
    expect(within(card).getByText(/PR #23/)).toBeInTheDocument()
  })

  it('labels each non-blank section and leaves out blank ones', async () => {
    renderView(dayResponse())
    const [olya, max] = await screen.findAllByRole('article')
    expect(within(olya).getByText('Progress')).toBeInTheDocument()
    expect(within(olya).getByText('Blocker').closest('.ant-typography')).toHaveClass(
      'ant-typography-warning',
    )
    expect(within(olya).queryByText('Help')).not.toBeInTheDocument()
    // A post with one section shows only that section.
    expect(within(max).getByText('Progress')).toBeInTheDocument()
    expect(within(max).queryByText('Blocker')).not.toBeInTheDocument()
    expect(within(max).queryByText('Help')).not.toBeInTheDocument()
  })

  it('shows the time in team time, the edited title, the history link and the You tag', async () => {
    renderView(dayResponse())
    const [olya, max] = await screen.findAllByRole('article')
    expect(within(olya).getByText('10:42')).toHaveAttribute('title', 'Posted 10:42, edited 11:05')
    expect(within(max).getByText('10:42')).not.toHaveAttribute('title')
    expect(within(olya).getByRole('link', { name: 'Olya' })).toHaveAttribute(
      'href',
      '/daily?user=5',
    )
    expect(within(max).getByText('You')).toBeInTheDocument()
    expect(within(olya).queryByText('You')).not.toBeInTheDocument()
    // Read-only cards: nothing to edit or delete, and no per-person count.
    expect(within(max).queryByRole('button')).not.toBeInTheDocument()
    expect(within(max).queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('renders untrusted markup in a daily and in a name as text, never as elements', async () => {
    const evil = user(7, '<script>x</script>')
    const { container } = renderView(
      dayResponse({
        posted: 1,
        expected: 1,
        people: [
          {
            user: evil,
            post: post(evil, { progress: '<img src=x onerror=alert(1)>', help: '<b>bold</b>' }),
          },
        ],
      }),
    )
    await screen.findByRole('article')
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('b')).toBeNull()
    expect(screen.getByRole('link', { name: '<script>x</script>' })).toBeInTheDocument()
  })

  it('shows two post skeletons while the day loads', () => {
    fetchMock.mockImplementation(() => new Promise(() => {}))
    const { container } = render(
      <Provider
        store={configureStore({
          reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
          middleware: (gDM) => gDM().concat(rtkApi.middleware),
        })}
      >
        <MemoryRouter>
          <DailyDayView />
        </MemoryRouter>
      </Provider>,
    )
    expect(container.querySelectorAll('.ant-skeleton-avatar')).toHaveLength(2)
  })

  it('asks for the given day', async () => {
    renderView(dayResponse({ day: '2026-11-09' }), { day: '2026-11-09' })
    expect(await screen.findByRole('heading', { level: 5, name: 'Yesterday' })).toBeInTheDocument()
    expect(requests).toContain('/daily?day=2026-11-09')
  })
})

const PAST = { day: '2026-11-10', today: '2026-11-12' }

describe('DailyDayView: empty, past and error states', () => {
  it('says no dailies yet today, with the post-yours line', async () => {
    renderView(
      dayResponse({
        posted: 0,
        people: [
          { user: MAX, post: null },
          { user: IVAN, post: null },
        ],
      }),
    )
    expect(await screen.findByText('No dailies yet today')).toBeInTheDocument()
    expect(
      screen.getByText("Post yours above. Teammates' posts show up here as they come in."),
    ).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.getByText('Not posted yet')).toBeInTheDocument()
  })

  it('says no dailies on a past day, and titles the missing card No post that day', async () => {
    renderView(dayResponse({ ...PAST, posted: 0, people: [{ user: IVAN, post: null }] }), {
      day: PAST.day,
    })
    expect(await screen.findByText('No dailies on Tue, Nov 10.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 5, name: 'Tue, Nov 10' })).toBeInTheDocument()
    expect(screen.getByText('No post that day')).toBeInTheDocument()
    expect(screen.queryByText('Not posted yet')).not.toBeInTheDocument()
    expect(screen.queryByText('No dailies yet today')).not.toBeInTheDocument()
  })

  it('gives a day in another year its year, in the heading and in the empty line alike', async () => {
    const lastYear = { day: '2025-11-03', today: '2026-11-12' }
    renderView(dayResponse({ ...lastYear, posted: 0, people: [{ user: IVAN, post: null }] }), {
      day: lastYear.day,
    })
    expect(await screen.findByText('No dailies on Mon, Nov 3, 2025.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 5, name: 'Mon, Nov 3, 2025' })).toBeInTheDocument()
  })

  it('shows a past day read-only: your own post is a card with nothing to edit', async () => {
    renderView(dayResponse(PAST), { day: PAST.day })
    const mine = await screen.findByRole('article', { name: 'Max' })
    expect(within(mine).getByText('You')).toBeInTheDocument()
    expect(within(mine).queryByRole('button')).not.toBeInTheDocument()
    expect(within(mine).queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('says Everyone has posted. instead of the Not posted card', async () => {
    renderView(
      dayResponse({
        posted: 2,
        expected: 2,
        people: [
          { user: OLYA, post: post(OLYA, { progress: 'A' }) },
          { user: MAX, post: post(MAX, { progress: 'B' }) },
        ],
      }),
    )
    expect(await screen.findByText('Everyone has posted.')).toBeInTheDocument()
    expect(screen.queryByText('Not posted yet')).not.toBeInTheDocument()
  })

  it("says Couldn't load the dailies. and Reload dailies loads them", async () => {
    renderView([
      { status: 500, body: { detail: 'boom' } },
      { status: 200, body: dayResponse() },
    ])
    expect(await screen.findByText("Couldn't load the dailies.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload dailies' }))
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    expect(screen.queryByText("Couldn't load the dailies.")).not.toBeInTheDocument()
  })

  it("keeps the posts when a refetch fails and says Couldn't refresh the dailies.", async () => {
    const { store } = renderView([
      { status: 200, body: dayResponse() },
      { status: 500, body: { detail: 'boom' } },
    ])
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    store.dispatch(rtkApi.internalActions.onFocus())
    expect(await screen.findByText("Couldn't refresh the dailies.")).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(2)
    expect(screen.getByRole('button', { name: 'Reload dailies' })).toBeInTheDocument()
  })

  it('shows the invalid_day line for a 422 invalid_day', async () => {
    renderView([{ status: 422, body: { detail: 'bad day', code: 'invalid_day' } }], {
      day: '2026-11-10',
    })
    expect(await screen.findByText('Pick a day up to today, like 2026-11-10.')).toBeInTheDocument()
  })
})

describe('DailyDayView: not posted tone and deep links', () => {
  const notPostedName = async (name: string) =>
    (await screen.findByText('Not posted yet'))
      .closest('.ant-card')!
      .querySelector(`a[href="/daily?user=${name === 'Ivan' ? 6 : 4}"]`)!
      .closest('.ant-typography') as HTMLElement

  it('shows the not-posted names in warning text after the due time on a weekday', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-10T11:00:00Z'))
    renderView(dayResponse())
    expect(await notPostedName('Ivan')).toHaveClass('ant-typography-warning')
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('keeps them secondary before the due time', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-10T09:00:00Z'))
    renderView(dayResponse())
    const name = await notPostedName('Ivan')
    expect(name).toHaveClass('ant-typography-secondary')
    expect(name).not.toHaveClass('ant-typography-warning')
  })

  it('keeps them secondary at the weekend, even past the due time', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-14T15:00:00Z'))
    renderView(
      dayResponse({ day: '2026-11-14', today: '2026-11-14', due_at: '2026-11-14T10:00:00Z' }),
    )
    const name = await notPostedName('Ivan')
    expect(name).toHaveClass('ant-typography-secondary')
    expect(name).not.toHaveClass('ant-typography-warning')
  })

  it('scrolls the #daily-{id} post into view and focuses it once loaded', async () => {
    const scroll = vi.fn()
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = scroll
    try {
      renderView(dayResponse(), {}, '/daily#daily-4')
      const mine = await screen.findByRole('article', { name: 'Max' })
      await waitFor(() => expect(mine).toHaveFocus())
      expect(mine).toHaveAttribute('tabindex', '-1')
      expect(scroll).toHaveBeenCalledTimes(1)
    } finally {
      Element.prototype.scrollIntoView = original
    }
  })

  it('ignores a hash that is not a post id', async () => {
    renderView(dayResponse(), {}, '/daily#daily-4x')
    await screen.findAllByRole('article')
    expect(document.body).toHaveFocus()
  })
})

describe('DayNavigator', () => {
  const renderNav = (day: string, today = '2026-11-10') => {
    const onChange = vi.fn()
    render(<DayNavigator day={day} today={today} onChange={onChange} />)
    return onChange
  }

  it('on today: Next day disabled, no Back to today, Previous day goes to yesterday', () => {
    const onChange = renderNav('2026-11-10')
    expect(screen.getByRole('button', { name: /Next day/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Back to today' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(onChange).toHaveBeenCalledWith('2026-11-09')
  })

  it('off today: Next day and Back to today move forward', () => {
    const onChange = renderNav('2026-11-08')
    fireEvent.click(screen.getByRole('button', { name: /Next day/ }))
    expect(onChange).toHaveBeenLastCalledWith('2026-11-09')
    fireEvent.click(screen.getByRole('button', { name: 'Back to today' }))
    expect(onChange).toHaveBeenLastCalledWith('2026-11-10')
  })

  it('has a date input labelled Day, min 2000-01-01 and max = today, that commits a picked day at once', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    expect(input).toHaveAttribute('type', 'date')
    expect(input).toHaveAttribute('min', '2000-01-01')
    expect(input).toHaveAttribute('max', '2026-11-10')
    expect(input).toHaveValue('2026-11-10')
    // A day picked from the native calendar: a change, and focus stays on the input (no blur).
    fireEvent.change(input, { target: { value: '2026-11-03' } })
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(onChange).toHaveBeenCalledWith('2026-11-03')
  })

  it('commits a valid day once: blur and Enter after the change push nothing more', () => {
    const onChange = vi.fn()
    const { rerender } = render(
      <DayNavigator day="2026-11-10" today="2026-11-10" onChange={onChange} />,
    )
    const input = screen.getByLabelText('Day')
    fireEvent.change(input, { target: { value: '2026-11-04' } })
    // The page puts the committed day on screen.
    rerender(<DayNavigator day="2026-11-04" today="2026-11-10" onChange={onChange} />)
    fireEvent.keyDown(input, { key: 'Enter' })
    fireEvent.blur(input)
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(onChange).toHaveBeenCalledWith('2026-11-04')
  })

  it('never navigates on the partial years a native picker emits while you type', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    for (const value of ['0002-11-10', '0020-11-10', '0202-11-10', '2026-11-10']) {
      fireEvent.change(input, { target: { value } })
    }
    expect(onChange).not.toHaveBeenCalled()
    // The finished value is the day on screen: nothing to do.
    fireEvent.blur(input)
    expect(onChange).not.toHaveBeenCalled()
  })

  it('waits for blur after keyboard steps: ArrowDown then three changes push nothing, blur once', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    for (const value of ['2026-11-09', '2026-11-08', '2026-11-07']) {
      fireEvent.change(input, { target: { value } })
    }
    expect(onChange).not.toHaveBeenCalled()
    fireEvent.blur(input)
    expect(onChange.mock.calls).toEqual([['2026-11-07']])
  })

  it('commits typed digits on Enter only, once, with no push for the days on the way', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    fireEvent.keyDown(input, { key: '1' })
    fireEvent.change(input, { target: { value: '2026-01-05' } })
    fireEvent.keyDown(input, { key: '0' })
    fireEvent.change(input, { target: { value: '2026-10-05' } })
    expect(onChange).not.toHaveBeenCalled()
    fireEvent.keyDown(input, { key: 'Enter' })
    fireEvent.blur(input)
    expect(onChange.mock.calls).toEqual([['2026-10-05']])
  })

  it('opens a pointer pick at once again after keyboard edits', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    fireEvent.keyDown(input, { key: 'ArrowDown' })
    fireEvent.change(input, { target: { value: '2026-11-09' } })
    expect(onChange).not.toHaveBeenCalled()
    // A press on the input (its calendar button), then a day picked in the native calendar.
    fireEvent.pointerDown(input)
    fireEvent.change(input, { target: { value: '2026-11-02' } })
    expect(onChange.mock.calls).toEqual([['2026-11-02']])
    fireEvent.blur(input)
    expect(onChange).toHaveBeenCalledTimes(1)
  })

  it('moves from the day last sent when the page has not put it on screen yet', () => {
    // The page's navigation may land after the next event: `day` is still the old one here.
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    fireEvent.change(input, { target: { value: '2026-11-05' } })
    fireEvent.blur(input)
    fireEvent.click(screen.getByRole('button', { name: /Previous day/ }))
    expect(onChange.mock.calls).toEqual([['2026-11-05'], ['2026-11-04']])
  })

  it.each(['', '2026-11-11', '1999-12-31', '0202-11-10'])(
    'puts the day on screen back for %j and navigates nowhere',
    (value) => {
      const onChange = renderNav('2026-11-08')
      const input = screen.getByLabelText('Day')
      fireEvent.change(input, { target: { value } })
      expect(onChange).not.toHaveBeenCalled()
      fireEvent.blur(input)
      expect(onChange).not.toHaveBeenCalled()
      expect(input).toHaveValue('2026-11-08')
    },
  )

  it('follows a new day on screen and stops Previous day at 2000-01-01', () => {
    const onChange = vi.fn()
    const { rerender } = render(
      <DayNavigator day="2026-11-08" today="2026-11-10" onChange={onChange} />,
    )
    rerender(<DayNavigator day="2000-01-01" today="2026-11-10" onChange={onChange} />)
    expect(screen.getByLabelText('Day')).toHaveValue('2000-01-01')
    expect(screen.getByRole('button', { name: /Previous day/ })).toBeDisabled()
  })
})

// --- History (05.4-12) -------------------------------------------------------------------------

const myDaily: MyDailyResponse = {
  day: '2026-11-10',
  tz: 'Europe/Moscow',
  due_at: '2026-11-10T10:00:00Z',
  revision: null,
  post: null,
}

const history = (over: Partial<DailyHistoryResponse> = {}): DailyHistoryResponse => ({
  user: OLYA,
  from_day: '2026-10-28',
  to_day: '2026-11-10',
  older: true,
  posts: [
    post(OLYA, { id: 1, day: '2026-11-10', progress: 'Ревью UL-41' }),
    post(OLYA, {
      id: 2,
      day: '2026-11-06',
      progress: 'Старое',
      posted_at: '2026-11-06T08:15:00Z',
      updated_at: '2026-11-06T08:15:00Z',
    }),
  ],
  ...over,
})

// The window before the first one: Oct 14..27, the first post ever on Oct 20.
const olderWindow = history({
  from_day: '2026-10-14',
  to_day: '2026-10-27',
  older: false,
  posts: [post(OLYA, { id: 3, day: '2026-10-20', progress: 'Самый первый' })],
})

/** `GET /daily/history` answers `answer(before)` (`before` null for the newest window). */
const renderHistory = (answer: (before: string | null) => Answer, user = '5') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(me))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(`${path}${url.search}`)
    if (path === '/daily/me') return json(200, myDaily)
    if (path === '/daily/history') {
      const next = answer(url.searchParams.get('before'))
      return json(next.status, next.body)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[`/daily?user=${user}`]}>
        <App>
          <Routes>
            <Route path="/daily" element={<DailyHistory user={user} />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const ok = (body: DailyHistoryResponse): Answer => ({ status: 200, body })
const historyRequests = () => requests.filter((r) => r.startsWith('/daily/history'))

describe('DailyHistory', () => {
  it('gives rows from a past year their year', async () => {
    // myDaily says today is 2026-11-10; this window sits in last year's November.
    renderHistory(() =>
      ok(
        history({
          from_day: '2025-11-03',
          to_day: '2025-11-05',
          posts: [
            post(OLYA, {
              id: 9,
              day: '2025-11-05',
              posted_at: '2025-11-05T07:42:00Z',
              updated_at: '2025-11-05T07:42:00Z',
            }),
          ],
        }),
      ),
    )
    expect(await screen.findByText('Wed, Nov 5, 2025 · posted 10:42')).toBeInTheDocument()
    expect(screen.getByText('Tue, Nov 4, 2025 — no daily')).toBeInTheDocument()
  })

  it('shows post cards newest first, weekday gaps as quiet rows and no weekend gaps', async () => {
    renderHistory(() => ok(history()))
    expect(await screen.findByText('Tue, Nov 10 · posted 10:42')).toBeInTheDocument()
    expect(screen.getByText('Fri, Nov 6 · posted 11:15')).toBeInTheDocument()
    expect(screen.getByText('Ревью UL-41')).toBeInTheDocument()
    expect(screen.getByText('Mon, Nov 9 — no daily')).toBeInTheDocument()
    expect(screen.getByText('Thu, Nov 5 — no daily')).toBeInTheDocument()
    expect(screen.getByText('Wed, Oct 28 — no daily')).toBeInTheDocument()
    expect(
      screen.queryByText(/Sat, Nov 7|Sun, Nov 8|Sat, Oct 31|Sun, Nov 1/),
    ).not.toBeInTheDocument()
    // Newest first: the Nov 10 card, then the Nov 9 gap, then the Nov 6 card.
    const order = [
      'Tue, Nov 10 · posted 10:42',
      'Mon, Nov 9 — no daily',
      'Fri, Nov 6 · posted 11:15',
    ]
    const nodes = order.map((t) => screen.getByText(t))
    for (let i = 1; i < nodes.length; i++) {
      expect(
        nodes[i - 1].compareDocumentPosition(nodes[i]) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy()
    }
    // No counts, streaks or "missed" words.
    expect(screen.queryByText(/missed|streak|late/i)).not.toBeInTheDocument()
    expect(historyRequests()).toEqual(['/daily/history?user=5&limit=14'])
  })

  it('leaves out a gap row for today, which is not missed yet', async () => {
    renderHistory(() => ok(history({ posts: [history().posts[1]] })))
    expect(await screen.findByText('Mon, Nov 9 — no daily')).toBeInTheDocument()
    expect(screen.queryByText('Tue, Nov 10 — no daily')).not.toBeInTheDocument()
  })

  it('Show older dailies asks for before = the oldest loaded day and appends; then No older dailies.', async () => {
    renderHistory((before) => ok(before === '2026-10-28' ? olderWindow : history()))
    fireEvent.click(await screen.findByRole('button', { name: 'Show older dailies' }))
    expect(await screen.findByText('Tue, Oct 20 · posted 10:42')).toBeInTheDocument()
    expect(historyRequests()).toEqual([
      '/daily/history?user=5&limit=14',
      '/daily/history?user=5&before=2026-10-28&limit=14',
    ])
    // The first window stays; the older one is appended after it.
    expect(screen.getByText('Tue, Nov 10 · posted 10:42')).toBeInTheDocument()
    expect(screen.getByText('Tue, Oct 27 — no daily')).toBeInTheDocument()
    expect(screen.getByText('Wed, Oct 21 — no daily')).toBeInTheDocument()
    // Nothing before the first post ever: those days were not missed dailies.
    expect(screen.queryByText('Mon, Oct 19 — no daily')).not.toBeInTheDocument()
    expect(screen.getByText('No older dailies.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Show older dailies' })).not.toBeInTheDocument()
  })

  it('says No older dailies. with no button when the first window is the whole history', async () => {
    renderHistory(() => ok(history({ older: false })))
    expect(await screen.findByText('No older dailies.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Show older dailies' })).not.toBeInTheDocument()
    // Before the first post (Nov 6) there are no gap rows.
    expect(screen.queryByText('Thu, Nov 5 — no daily')).not.toBeInTheDocument()
  })

  it("says {name} hasn't posted a daily yet. for a person with no dailies", async () => {
    renderHistory(() => ok(history({ posts: [], older: false })))
    expect(await screen.findByText("Olya hasn't posted a daily yet.")).toBeInTheDocument()
    expect(screen.queryByText(/— no daily/)).not.toBeInTheDocument()
    expect(screen.queryByText('No older dailies.')).not.toBeInTheDocument()
  })

  it("shows the 404 Result for a server 404: We couldn't find that person. + Back to today", async () => {
    renderHistory(() => ({ status: 404, body: { detail: 'User not found', code: 'not_found' } }))
    expect(await screen.findByText("We couldn't find that person.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Back to today' })).toHaveClass('ant-btn-primary')
  })

  it("says Couldn't load this history. and Reload history loads it", async () => {
    let fail = true
    renderHistory(() =>
      fail ? { status: 500, body: { detail: 'boom', code: 'internal_error' } } : ok(history()),
    )
    expect(await screen.findByText("Couldn't load this history.")).toBeInTheDocument()
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload history' }))
    expect(await screen.findByText('Tue, Nov 10 · posted 10:42')).toBeInTheDocument()
  })

  it("shows Couldn't load this history. for an older window that fails, the newer posts stay", async () => {
    renderHistory((before) =>
      before ? { status: 500, body: { detail: 'boom', code: 'internal_error' } } : ok(history()),
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Show older dailies' }))
    expect(await screen.findByText("Couldn't load this history.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload history' })).toBeInTheDocument()
    expect(screen.getByText('Tue, Nov 10 · posted 10:42')).toBeInTheDocument()
  })

  it('shows a skeleton while the history loads', () => {
    fetchMock.mockImplementation(() => new Promise(() => {}))
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          <DailyHistory user="5" />
        </MemoryRouter>
      </Provider>,
    )
    expect(screen.getByTestId('daily-history-loading')).toBeInTheDocument()
  })

  it('shows your own posts read-only: no form, no edit control', async () => {
    renderHistory(
      () => ok(history({ user: MAX, posts: [post(MAX, { id: 9, progress: 'Моё' })] })),
      'me',
    )
    expect(await screen.findByText('Моё')).toBeInTheDocument()
    expect(screen.queryAllByRole('textbox')).toHaveLength(0)
    expect(
      screen.queryByRole('button', { name: /edit|save|post daily|delete/i }),
    ).not.toBeInTheDocument()
    expect(historyRequests()[0]).toBe('/daily/history?user=me&limit=14')
  })

  it('renders untrusted markup in a history post as text', async () => {
    renderHistory(() =>
      ok(history({ posts: [post(OLYA, { id: 4, progress: '<img src=x onerror=alert(1)>' })] })),
    )
    expect(await screen.findByText('Tue, Nov 10 · posted 10:42')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})
