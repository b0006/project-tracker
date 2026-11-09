import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DailyDayResponse, DailyPost, DailyUser } from '@/entities/Daily'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DailyDayView } from './DailyDayView'
import { DayNavigator } from './DayNavigator'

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
    expect(
      list.compareDocumentPosition(notPosted) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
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

  it('has a date input labelled Day with max = today that picks a day', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    expect(input).toHaveAttribute('type', 'date')
    expect(input).toHaveAttribute('max', '2026-11-10')
    expect(input).toHaveValue('2026-11-10')
    fireEvent.change(input, { target: { value: '2026-11-03' } })
    expect(onChange).toHaveBeenCalledWith('2026-11-03')
  })

  it('ignores a cleared or future date in the input', () => {
    const onChange = renderNav('2026-11-10')
    const input = screen.getByLabelText('Day')
    fireEvent.change(input, { target: { value: '' } })
    fireEvent.change(input, { target: { value: '2026-11-11' } })
    expect(onChange).not.toHaveBeenCalled()
  })
})
