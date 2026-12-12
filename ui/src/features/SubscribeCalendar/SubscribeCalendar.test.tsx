import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { SubscribeCalendar } from './index'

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

// AntD measures itself; jsdom has no ResizeObserver.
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

// Each POST answers a new token, so a Regenerate is told apart from the first reveal.
let issued = 0
const tokenOf = (n: number) => `ulcal_SECRET-FEED-TOKEN-${n}`
const urlOf = (n: number) => `https://ulbi.soadap.com/api/v1/calendar/${tokenOf(n)}.ics`
const webcalOf = (n: number) => `webcal://ulbi.soadap.com/api/v1/calendar/${tokenOf(n)}.ics`

type Feed = { active: boolean; created_at: string | null; last_fetched_at: string | null }
const OFF: Feed = { active: false, created_at: null, last_fetched_at: null }
let feed: Feed = OFF
let postAnswer: (() => Response) | null = null
let deleteAnswer: (() => Response) | null = null
const requests: { method: string; path: string }[] = []
const fetchMock = vi.fn()

const serve = () => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push({ method: req.method, path })
    if (path === '/calendar/feed' && req.method === 'GET') return json(200, feed)
    if (path === '/calendar/feed' && req.method === 'POST') {
      if (postAnswer) return postAnswer()
      issued += 1
      feed = { active: true, created_at: '2026-11-12T10:00:00Z', last_fetched_at: null }
      return json(201, { url: urlOf(issued), webcal_url: webcalOf(issued), created_at: feed.created_at })
    }
    if (path === '/calendar/feed' && req.method === 'DELETE') {
      if (deleteAnswer) return deleteAnswer()
      feed = OFF
      return new Response(null, { status: 204 })
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const feedGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/calendar/feed').length

const renderFeed = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  const view = render(
    <Provider store={store}>
      {/* Motion off so the closed reveal really unmounts and afterClose runs in jsdom. */}
      <ConfigProvider theme={{ token: { motion: false } }}>
        <App>
          <SubscribeCalendar />
        </App>
      </ConfigProvider>
    </Provider>,
  )
  return { store, ...view }
}

const toasts = () => document.querySelector('.ant-message')?.textContent ?? ''

/** No `ulcal_` value anywhere the browser keeps state: Redux (the RTK cache too), storage, the DOM. */
const expectNoSecretKept = (store: { getState: () => unknown }) => {
  expect(JSON.stringify(store.getState())).not.toContain('ulcal_')
  const storage = [localStorage, sessionStorage].flatMap((s) =>
    Array.from({ length: s.length }, (_, i) => `${s.key(i)}=${s.getItem(s.key(i) as string)}`),
  )
  expect(storage.join('\n')).not.toContain('ulcal_')
  expect(document.body.innerHTML).not.toContain('ulcal_')
}

const subscribe = async () => {
  fireEvent.click(await screen.findByRole('button', { name: /Subscribe/ }))
  return within(await screen.findByRole('dialog'))
}

const closeReveal = async () => {
  fireEvent.click(screen.getByRole('button', { name: "I've copied the link" }))
  await waitFor(() => expect(screen.queryByText('Your calendar link')).not.toBeInTheDocument())
}

/** Confirms the Popconfirm whose title is `title` with its OK button `ok`. */
const confirmPop = async (title: string, ok: string) => {
  const pop = (await screen.findByText(title)).closest('.ant-popover') as HTMLElement
  fireEvent.click(within(pop).getByRole('button', { name: ok }))
}

beforeEach(() => {
  issued = 0
  feed = OFF
  postAnswer = null
  deleteAnswer = null
  requests.length = 0
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  serve()
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
  localStorage.clear()
  sessionStorage.clear()
})

describe('SubscribeCalendar (D-26, U37-U39)', () => {
  it('not active: the body copy and a primary Subscribe with the calendar icon', async () => {
    renderFeed()
    expect(await screen.findByText('Calendar subscription')).toBeInTheDocument()
    expect(
      await screen.findByText(
        'Add your meetings to Google Calendar, Apple Calendar or Outlook. They update by themselves, about once an hour.',
      ),
    ).toBeInTheDocument()
    const button = screen.getByRole('button', { name: /Subscribe/ })
    expect(button).toHaveClass('ant-btn-primary')
    expect(button.querySelector('.anticon-calendar')).not.toBeNull()
    expect(screen.queryByRole('button', { name: 'Revoke link' })).not.toBeInTheDocument()
  })

  it('Subscribe → POST → the reveal with the link once, the two anchors and the instructions', async () => {
    renderFeed()
    const modal = await subscribe()
    expect(requests.filter((r) => r.method === 'POST')).toHaveLength(1)
    expect(modal.getByText('Your calendar link')).toBeInTheDocument()
    expect(modal.getByText("Copy this link now. It's shown only once.")).toBeInTheDocument()
    expect(
      modal.getByText(
        "Anyone with this link can see your meetings' titles, times, agendas and call links. Keep it to yourself.",
      ),
    ).toBeInTheDocument()
    expect(modal.getByLabelText('Calendar link')).toHaveTextContent(urlOf(1))
    expect(modal.getByRole('button', { name: /Copy link/ })).toBeInTheDocument()

    const google = modal.getByRole('link', { name: 'Add to Google Calendar' })
    expect(google.getAttribute('href')).toBe(
      `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalOf(1))}`,
    )
    const apple = modal.getByRole('link', { name: 'Open in Apple Calendar' })
    expect(apple).toHaveAttribute('href', webcalOf(1))
    for (const a of [google, apple]) {
      expect(a).toHaveAttribute('target', '_blank')
      expect(a).toHaveAttribute('rel', 'noopener noreferrer')
      expect(document.getElementById(a.getAttribute('aria-describedby') as string)).toHaveTextContent(
        '(opens in a new tab)',
      )
    }

    // The Collapse: Google open, Apple and Outlook closed.
    expect(modal.getByText(/Next to/)).toBeInTheDocument()
    expect(modal.getByRole('button', { name: /Google Calendar/, expanded: true })).toBeInTheDocument()
    expect(modal.getByRole('button', { name: /Apple Calendar/, expanded: false })).toBeInTheDocument()
    expect(modal.getByRole('button', { name: /Outlook/, expanded: false })).toBeInTheDocument()
    // The only exit.
    expect(modal.getByRole('button', { name: "I've copied the link" })).toHaveClass('ant-btn-primary')
    expect(document.querySelector('.ant-modal-close')).toBeNull()
  })

  it('neither Esc nor the mask closes the reveal; only I\'ve copied the link does, and the status refetches', async () => {
    renderFeed()
    await subscribe()
    fireEvent.keyDown(document.activeElement ?? window, { key: 'Escape' })
    fireEvent.keyDown(window, { key: 'Escape' })
    const wrap = document.querySelector('.ant-modal-wrap') as HTMLElement
    fireEvent.mouseDown(wrap)
    fireEvent.click(wrap)
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.getByText('Your calendar link')).toBeInTheDocument()
    const before = feedGets()
    await closeReveal()
    await waitFor(() => expect(feedGets()).toBeGreaterThan(before))
    expect(await screen.findByText(/^Subscribed since /)).toBeInTheDocument()
  })

  it('active, fetched: the status line, the helper and the two buttons', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: '2026-11-12T08:00:00Z' }
    renderFeed()
    const line = await screen.findByText(/^Subscribed since /)
    expect(line.textContent).toMatch(/^Subscribed since .+ · last fetched .+$/)
    expect(line.textContent).not.toContain('not fetched yet')
    expect(document.querySelector('.anticon-check-circle')).not.toBeNull()
    expect(
      screen.getByText('The link is shown only once. Lost it? Get a new one; the old one stops working.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Regenerate link' })).not.toHaveClass('ant-btn-primary')
    expect(screen.getByRole('button', { name: 'Revoke link' })).toHaveClass('ant-btn-dangerous')
    expect(screen.queryByRole('button', { name: /Subscribe/ })).not.toBeInTheDocument()
  })

  it('active, never fetched: "· not fetched yet"', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: null }
    renderFeed()
    const line = await screen.findByText(/^Subscribed since /)
    expect(line.textContent).toMatch(/ · not fetched yet$/)
  })

  it('Regenerate asks first, then shows a new link in the reveal', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: null }
    issued = 4
    renderFeed()
    fireEvent.click(await screen.findByRole('button', { name: 'Regenerate link' }))
    expect(await screen.findByText('Get a new calendar link?')).toBeInTheDocument()
    expect(
      screen.getByText('The old link stops working. Calendars using it stop updating until you add the new one.'),
    ).toBeInTheDocument()
    expect(requests.filter((r) => r.method === 'POST')).toHaveLength(0)
    await confirmPop('Get a new calendar link?', 'Regenerate link')
    const modal = within(await screen.findByRole('dialog'))
    expect(modal.getByLabelText('Calendar link')).toHaveTextContent(urlOf(5))
  })

  it('two clicks before the Button shows loading still send one POST (R1 IN-01)', async () => {
    renderFeed()
    const button = await screen.findByRole('button', { name: /Subscribe/ })
    // Both clicks land before React re-renders the Button as loading.
    act(() => {
      button.click()
      button.click()
    })
    const modal = within(await screen.findByRole('dialog'))
    expect(modal.getByLabelText('Calendar link')).toHaveTextContent(urlOf(1))
    expect(requests.filter((r) => r.method === 'POST')).toHaveLength(1)
  })

  it('Keep this link sends nothing', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: null }
    renderFeed()
    fireEvent.click(await screen.findByRole('button', { name: 'Regenerate link' }))
    const pop = (await screen.findByText('Get a new calendar link?')).closest('.ant-popover') as HTMLElement
    fireEvent.click(within(pop).getByRole('button', { name: 'Keep this link' }))
    await new Promise((r) => setTimeout(r, 20))
    expect(requests.filter((r) => r.method === 'POST')).toHaveLength(0)
  })

  it('Revoke asks (danger), sends DELETE, toasts and offers Subscribe again', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: null }
    renderFeed()
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke link' }))
    expect(await screen.findByText('Turn off your calendar link?')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Calendars using it stop updating. Meetings already there may stay until you remove the calendar.',
      ),
    ).toBeInTheDocument()
    const pop = screen.getByText('Turn off your calendar link?').closest('.ant-popover') as HTMLElement
    expect(within(pop).getByRole('button', { name: 'Keep it' })).toBeInTheDocument()
    const ok = within(pop).getByRole('button', { name: 'Revoke link' })
    expect(ok).toHaveClass('ant-btn-dangerous')
    fireEvent.click(ok)
    await waitFor(() => expect(toasts()).toContain('Calendar link turned off.'))
    expect(requests.filter((r) => r.method === 'DELETE')).toHaveLength(1)
    expect(await screen.findByRole('button', { name: /Subscribe/ })).toBeInTheDocument()
  })

  it('a refused Subscribe toasts the copy and opens no reveal', async () => {
    postAnswer = () => json(500, { detail: 'boom', code: 'internal_error' })
    renderFeed()
    fireEvent.click(await screen.findByRole('button', { name: /Subscribe/ }))
    await waitFor(() => expect(toasts()).not.toBe(''))
    expect(screen.queryByText('Your calendar link')).not.toBeInTheDocument()
  })

  it('after a lead reset the feed answers active: false and the card offers Subscribe again (07-15)', async () => {
    feed = { active: true, created_at: '2026-11-10T09:00:00Z', last_fetched_at: null }
    const { store } = renderFeed()
    expect(await screen.findByText(/^Subscribed since /)).toBeInTheDocument()
    feed = OFF
    await act(async () => {
      await store.dispatch(rtkApi.util.invalidateTags(['CalendarFeed']))
    })
    expect(await screen.findByRole('button', { name: /Subscribe/ })).toBeInTheDocument()
  })

  it("secret hygiene: after Subscribe, Regenerate, each close and unmount no ulcal_ value is kept (T-07-62)", async () => {
    const { store, unmount } = renderFeed()
    const modal = await subscribe()
    expect(modal.getByLabelText('Calendar link')).toHaveTextContent(tokenOf(1))
    // While shown, only the component holds it: never Redux or the RTK mutation cache.
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain('ulcal_'))
    expect(Object.keys((store.getState() as { api: { mutations: object } }).api.mutations)).toHaveLength(0)
    await closeReveal()
    expectNoSecretKept(store)

    fireEvent.click(await screen.findByRole('button', { name: 'Regenerate link' }))
    await confirmPop('Get a new calendar link?', 'Regenerate link')
    const again = within(await screen.findByRole('dialog'))
    expect(again.getByLabelText('Calendar link')).toHaveTextContent(tokenOf(2))
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain('ulcal_'))
    await closeReveal()
    expectNoSecretKept(store)

    unmount()
    expectNoSecretKept(store)
  })
})
