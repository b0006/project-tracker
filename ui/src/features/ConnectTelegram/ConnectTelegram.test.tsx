import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TelegramMe } from '@/entities/Telegram'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { ONE_TIME_LINK_TTL_MS } from '@/shared/lib/linkExpiry'
import { commandHint } from './commandHint'
import { ConnectTelegram, WAIT_POLL_MS, WAIT_WINDOW_MS } from './ConnectTelegram'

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

// A real store and the real generated endpoints (with the entity's cache tags) over a fetch
// stub: polling, the cache and the one-time link are exercised as they run in the app.

// AntD's Popconfirm measures itself; jsdom has no ResizeObserver.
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

const LINK_TOKEN = 'k3Y9tOkEn-onCe_30min-abcdefghijkl'
const LINK_URL = `https://t.me/ulbi_tracker_bot?start=${LINK_TOKEN}`
const LINKED_AT = '2026-11-06T13:20:00Z'

const NOT_LINKED: TelegramMe = {
  enabled: true,
  bot_username: 'ulbi_tracker_bot',
  linked: false,
  telegram_username: null,
  linked_at: null,
  notify: true,
  handle_mismatch: false,
  telegram_handle: 'ivan_tg',
  quiet_hours: { start: '22:00', end: '09:00', tz: 'Europe/Moscow', label: '22:00–09:00 Moscow time' },
}

const LINKED: TelegramMe = {
  ...NOT_LINKED,
  linked: true,
  telegram_username: 'ivan_tg',
  linked_at: LINKED_AT,
}

type Handler = (
  method: string,
  path: string,
  body: unknown,
) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []
let me: TelegramMe = NOT_LINKED
let handler: Handler = () => undefined

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  me = NOT_LINKED
  handler = () => undefined
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const body = text ? JSON.parse(text) : undefined
    requests.push({ method: req.method, path, body })
    const res = await handler(req.method, path, body)
    if (res) return res
    if (req.method === 'GET' && path === '/telegram/me') return json(200, me)
    if (req.method === 'POST' && path === '/telegram/link') {
      return json(200, { url: LINK_URL, expires_at: '2026-11-08T12:30:00Z' })
    }
    if (req.method === 'DELETE' && path === '/telegram/link') {
      me = { ...me, linked: false, telegram_username: null, linked_at: null, handle_mismatch: false }
      return new Response(null, { status: 204 })
    }
    if (req.method === 'PUT' && path === '/telegram/notify') {
      me = { ...me, notify: (body as { enabled: boolean }).enabled }
      return json(200, me)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  clearAccessToken()
  Reflect.deleteProperty(navigator, 'clipboard')
  localStorage.clear()
  sessionStorage.clear()
})

const useFakeTimers = () =>
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout'] })

const meGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/telegram/me')
const sent = (method: string, path: string) =>
  requests.filter((r) => r.method === method && r.path === path)

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

// jsdom cannot navigate: clicking the Open Telegram anchor runs its handler, not a navigation.
const noNavigation = (e: MouseEvent) => e.preventDefault()
beforeEach(() => document.addEventListener('click', noNavigation))
afterEach(() => document.removeEventListener('click', noNavigation))

const deferred = () => {
  let resolve!: (r: Response) => void
  const promise = new Promise<Response>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

const renderCard = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  // `rerender` with `card={false}` unmounts only the card; the App (and its toasts) stay.
  const tree = (card = true) => (
    <Provider store={store}>
      <App>{card && <ConnectTelegram />}</App>
    </Provider>
  )
  const { rerender } = render(tree())
  return { store, unmountCard: () => rerender(tree(false)) }
}

const liveRegion = () => document.querySelector('[aria-live="polite"]')
// The toasts render in AntD's message container, apart from the card (and its live region).
const toasts = () => document.querySelector('.ant-message')
const expectToast = (text: string) => waitFor(() => expect(toasts()).toHaveTextContent(text))
const connectButton = () => screen.findByRole('button', { name: /Connect Telegram/ })
const openTelegram = () => screen.findByRole('link', { name: /Open Telegram/ })
const findSwitch = () => screen.findByRole('switch', { name: 'Send me Telegram messages' })
const statusLine = (text: string) =>
  screen.findByText((_, el) => el?.tagName === 'SPAN' && el.textContent === text)
const since = (iso: string) => formatTimestamp(iso)
// The one-time link must never sit in Redux, the RTK cache or storage (T-06-15).
const expectNoLinkStored = (store: { getState: () => unknown }) => {
  const dump = JSON.stringify(store.getState()) + JSON.stringify({ ...localStorage }) +
    JSON.stringify({ ...sessionStorage })
  expect(dump).not.toContain(LINK_TOKEN)
  expect(dump).not.toContain('t.me/')
}

const waitingFor = async () => {
  fireEvent.click(await connectButton())
  return openTelegram()
}

describe('ConnectTelegram: the tracer', () => {
  it('Connect, then Open Telegram, then the card turns to "Connected as @ivan_tg" by itself', async () => {
    useFakeTimers()
    renderCard()

    fireEvent.click(await connectButton())
    const open = await openTelegram()
    expect(open).toHaveAttribute('href', LINK_URL)
    expect(open).toHaveAttribute('target', '_blank')
    expect(open).toHaveAttribute('rel', 'noopener noreferrer')
    await waitFor(() => expect(open).toHaveFocus())
    expect(screen.getByText('Waiting for Telegram…')).toBeInTheDocument()
    expect(liveRegion()).toHaveTextContent('Waiting for Telegram')
    expect(requests.filter((r) => r.method === 'POST' && r.path === '/telegram/link')).toHaveLength(1)

    // The user presses Start in Telegram; the next poll sees the link.
    me = LINKED
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS))

    expect(
      await screen.findByText(
        (_, el) =>
          el?.tagName === 'SPAN' &&
          el.textContent === `Connected as @ivan_tg since ${formatTimestamp(LINKED_AT)}.`,
      ),
    ).toBeInTheDocument()
    await expectToast('Telegram connected')
    expect(liveRegion()).toHaveTextContent('Telegram connected')
    expect(screen.queryByRole('link', { name: /Open Telegram/ })).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('switch')).toHaveFocus())
  })
})

describe('ConnectTelegram: loading, errors and the off and not-linked states', () => {
  it('shows a 2-row skeleton while me loads', async () => {
    const pendingMe = deferred()
    handler = (method, path) => (method === 'GET' && path === '/telegram/me' ? pendingMe.promise : undefined)
    renderCard()
    await waitFor(() => expect(document.querySelector('.ant-skeleton')).toBeInTheDocument())
    expect(document.querySelectorAll('.ant-skeleton-paragraph li')).toHaveLength(2)
    pendingMe.resolve(json(200, NOT_LINKED))
    expect(await connectButton()).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeInTheDocument()
  })

  it('a failed me shows the error Alert; Reload Telegram status refetches', async () => {
    handler = (method, path) =>
      method === 'GET' && path === '/telegram/me' ? json(500, { detail: 'x' }) : undefined
    renderCard()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent("Couldn't load your Telegram status.")
    expect(alert).toHaveTextContent('Check your connection and try again.')
    const before = meGets().length
    handler = () => undefined
    fireEvent.click(screen.getByRole('button', { name: 'Reload Telegram status' }))
    expect(await connectButton()).toBeInTheDocument()
    expect(meGets()).toHaveLength(before + 1)
  })

  it('with Telegram off on the server it says so and offers no button (D-26)', async () => {
    me = { ...NOT_LINKED, enabled: false, bot_username: null }
    renderCard()
    expect(
      await screen.findByText("Telegram isn't set up on this server yet. Notifications stay in the bell."),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('not linked: the promise line, what gets sent with the server quiet hours, and Connect', async () => {
    renderCard()
    expect(await screen.findByText('Get Telegram messages when work needs you.')).toBeInTheDocument()
    expect(
      screen.getByText(
        "You'll get a message when you're assigned, mentioned or asked for a review, when a PR on your ticket has changes requested or failing CI, and for the Friday report reminder. Messages that arrive between 22:00 and 09:00 Moscow time wait until the quiet hours end. The bell keeps everything either way.",
      ),
    ).toBeInTheDocument()
    const connect = await connectButton()
    expect(connect).toHaveClass('ant-btn-primary')
    expect(connect.querySelector('.anticon-send')).toBeInTheDocument()
  })

  it('a daytime window in another zone reads from its start, end and zone, not "morning"', async () => {
    me = {
      ...NOT_LINKED,
      quiet_hours: { start: '13:00', end: '15:00', tz: 'America/New_York', label: '13:00–15:00 New York time' },
    }
    renderCard()
    expect(
      await screen.findByText(
        /Messages that arrive between 13:00 and 15:00 New York time wait until the quiet hours end\./,
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/morning/)).not.toBeInTheDocument()
  })

  it('with quiet hours off (quiet_hours: null) the body promises no quiet hours', async () => {
    me = { ...NOT_LINKED, quiet_hours: null }
    renderCard()
    expect(
      await screen.findByText(
        "You'll get a message when you're assigned, mentioned or asked for a review, when a PR on your ticket has changes requested or failing CI, and for the Friday report reminder. The bell keeps everything either way.",
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Moscow time|quiet|wait until/i)).not.toBeInTheDocument()
  })

  it('Connect is loading while the link is issued', async () => {
    const pendingLink = deferred()
    handler = (method, path) => (method === 'POST' && path === '/telegram/link' ? pendingLink.promise : undefined)
    renderCard()
    fireEvent.click(await connectButton())
    await waitFor(() => expect(screen.getByRole('button', { name: /Connect Telegram/ })).toHaveClass('ant-btn-loading'))
    pendingLink.resolve(json(200, { url: LINK_URL, expires_at: '2026-11-08T12:30:00Z' }))
    expect(await openTelegram()).toBeInTheDocument()
  })

  it('telegram_unavailable on Connect toasts its copy and refetches me', async () => {
    handler = (method, path) =>
      method === 'POST' && path === '/telegram/link'
        ? json(503, { detail: "Telegram isn't set up on this server yet.", code: 'telegram_unavailable' })
        : undefined
    renderCard()
    const connect = await connectButton()
    const before = meGets().length
    me = { ...NOT_LINKED, enabled: false }
    fireEvent.click(connect)
    await expectToast("Telegram isn't available on this server right now. Try again later.")
    await waitFor(() => expect(meGets()).toHaveLength(before + 1))
    expect(
      await screen.findByText("Telegram isn't set up on this server yet. Notifications stay in the bell."),
    ).toBeInTheDocument()
  })

  it('rate_limited on Connect toasts the rate-limit copy and stays not linked', async () => {
    handler = (method, path) =>
      method === 'POST' && path === '/telegram/link'
        ? json(429, { detail: 'slow down', code: 'rate_limited' })
        : undefined
    renderCard()
    fireEvent.click(await connectButton())
    await expectToast('Too many attempts. Wait a few minutes and try again.')
    expect(await connectButton()).not.toHaveClass('ant-btn-loading')
    expect(screen.queryByRole('link', { name: /Open Telegram/ })).not.toBeInTheDocument()
  })
})

describe('ConnectTelegram: waiting, the 120 s window and Cancel', () => {
  it('waiting shows the spinner, the body, Open Telegram (new tab), Copy link and Cancel', async () => {
    renderCard()
    const open = await waitingFor()
    expect(screen.getByText('Waiting for Telegram…')).toBeInTheDocument()
    expect(document.querySelector('.ant-spin')).toBeInTheDocument()
    expect(
      screen.getByText((_, el) =>
        el?.tagName === 'SPAN' &&
        el.textContent === 'Open the bot in Telegram and press Start. This page updates by itself.',
      ),
    ).toBeInTheDocument()
    expect(open).toHaveAccessibleDescription('(opens in a new tab)')
    expect(open).toHaveClass('ant-btn-primary')
    expect(screen.getByRole('button', { name: /Copy link/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  })

  it('polls me every 3 s while waiting, then stops after 120 s with the timed-out copy', async () => {
    useFakeTimers()
    renderCard()
    await waitingFor()
    const start = meGets().length
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS * 2))
    expect(meGets().length).toBe(start + 2)

    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    expect(await screen.findByText('Still not connected.')).toBeInTheDocument()
    expect(
      screen.getByText(
        'The link works for 30 minutes. Open it again, or check again after pressing Start in Telegram.',
      ),
    ).toBeInTheDocument()
    expect(liveRegion()).toHaveTextContent('Still not connected')
    expect(document.querySelector('.ant-spin')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Check again' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()

    const stopped = meGets().length
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    expect(meGets()).toHaveLength(stopped)
  })

  it('Check again refetches once and keeps the timed-out state', async () => {
    useFakeTimers()
    renderCard()
    await waitingFor()
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    await screen.findByText('Still not connected.')
    const stopped = meGets().length
    fireEvent.click(screen.getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(meGets()).toHaveLength(stopped + 1))
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS * 3))
    expect(meGets()).toHaveLength(stopped + 1)
    expect(screen.getByText('Still not connected.')).toBeInTheDocument()
  })

  it('Open Telegram after the timeout restarts the 120 s polling window', async () => {
    useFakeTimers()
    renderCard()
    await waitingFor()
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    await screen.findByText('Still not connected.')
    const stopped = meGets().length
    fireEvent.click(await openTelegram())
    expect(await screen.findByText('Waiting for Telegram…')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS))
    expect(meGets()).toHaveLength(stopped + 1)
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    expect(await screen.findByText('Still not connected.')).toBeInTheDocument()
  })

  it('Cancel drops the link, stops polling and puts focus back on Connect Telegram', async () => {
    useFakeTimers()
    const { store } = renderCard()
    await waitingFor()
    expectNoLinkStored(store)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    const connect = await connectButton()
    await waitFor(() => expect(connect).toHaveFocus())
    expect(screen.queryByRole('link', { name: /Open Telegram/ })).not.toBeInTheDocument()
    const stopped = meGets().length
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS * 5))
    expect(meGets()).toHaveLength(stopped)
    expect(sent('DELETE', '/telegram/link')).toHaveLength(0)
    expectNoLinkStored(store)
  })

  it("after the link's 30 minutes it drops the link and offers a new one (WR-04)", async () => {
    useFakeTimers()
    renderCard()
    await waitingFor()
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    expect(await screen.findByText('Still not connected.')).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(ONE_TIME_LINK_TTL_MS))
    expect(await screen.findByText('The link expired.')).toBeInTheDocument()
    expect(
      screen.getByText((_, el) =>
        el?.tagName === 'SPAN' &&
        el.textContent === 'Links work for 30 minutes. Get a new one, then press Start in Telegram.',
      ),
    ).toBeInTheDocument()
    expect(liveRegion()).toHaveTextContent('The link expired')
    expect(screen.queryByRole('link', { name: /Open Telegram/ })).not.toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain(LINK_TOKEN)

    fireEvent.click(screen.getByRole('button', { name: /Get a new link/ }))
    expect(await openTelegram()).toHaveAttribute('href', LINK_URL)
    expect(sent('POST', '/telegram/link')).toHaveLength(2)
    expect(screen.getByText('Waiting for Telegram…')).toBeInTheDocument()
  })

  it('Open Telegram pressed after the deadline opens nothing and offers a new link', async () => {
    renderCard()
    const open = await waitingFor()
    const later = Date.now() + ONE_TIME_LINK_TTL_MS + 1000
    const clock = vi.spyOn(Date, 'now').mockReturnValue(later)
    try {
      fireEvent.click(open)
    } finally {
      clock.mockRestore()
    }
    const renew = await screen.findByRole('button', { name: /Get a new link/ })
    await waitFor(() => expect(renew).toHaveFocus())
    expect(screen.queryByRole('link', { name: /Open Telegram/ })).not.toBeInTheDocument()
  })

  it('leaving the page stops polling', async () => {
    useFakeTimers()
    const { unmountCard } = renderCard()
    await waitingFor()
    unmountCard()
    const stopped = meGets().length
    await act(() => vi.advanceTimersByTimeAsync(WAIT_WINDOW_MS))
    expect(meGets()).toHaveLength(stopped)
  })

  it('Copy link copies the deep link, and says so when the clipboard refuses', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderCard()
    await waitingFor()
    fireEvent.click(screen.getByRole('button', { name: /Copy link/ }))
    await expectToast('Link copied. Open it on the device where you use Telegram.')
    expect(writeText).toHaveBeenCalledWith(LINK_URL)

    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    fireEvent.click(screen.getByRole('button', { name: /Copy link/ }))
    await expectToast("Couldn't copy. Press Open Telegram instead.")
  })

  it('no deep link or token stays in the store or storage after Connect, Cancel, success and unmount', async () => {
    useFakeTimers()
    const { store, unmountCard } = renderCard()
    await waitingFor()
    expectNoLinkStored(store)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await connectButton()
    expectNoLinkStored(store)

    await waitingFor()
    me = LINKED
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS))
    await findSwitch()
    expectNoLinkStored(store)

    unmountCard()
    expectNoLinkStored(store)
  })

  it('below sm the main actions are block-level, the others wrap to the next line (T26)', async () => {
    renderCard()
    expect(await connectButton()).toHaveClass('ant-btn-block')
    const open = await waitingFor()
    expect(open).toHaveClass('ant-btn-block')
    expect(screen.getByRole('button', { name: 'Cancel' })).not.toHaveClass('ant-btn-block')
    expect(open.parentElement).toHaveClass('ant-flex-wrap-wrap')
  })
})

describe('ConnectTelegram: linked, the switch, Disconnect and the handle hint', () => {
  it('linked without a Telegram username says "Connected since …"', async () => {
    me = { ...LINKED, telegram_username: null }
    renderCard()
    expect(await statusLine(`Connected since ${since(LINKED_AT)}.`)).toBeInTheDocument()
    expect(document.querySelector('.anticon-check-circle')).toBeInTheDocument()
  })

  it('a Telegram username with markup renders as literal text', async () => {
    me = { ...LINKED, telegram_username: '<img src=x onerror=alert(1)>' }
    renderCard()
    expect(
      await statusLine(`Connected as @<img src=x onerror=alert(1)> since ${since(LINKED_AT)}.`),
    ).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('the switch is labelled, described by the on helper with the quiet hours, and checked', async () => {
    me = LINKED
    renderCard()
    const sw = await findSwitch()
    expect(sw).toBeChecked()
    expect(sw).toHaveAccessibleDescription(
      'For assignments, mentions, review requests, blocked PRs and the Friday reminder. Quiet from 22:00 to 09:00 Moscow time.',
    )
  })

  it('with quiet hours off (quiet_hours: null) the on helper names no quiet hours', async () => {
    me = { ...LINKED, quiet_hours: null }
    renderCard()
    expect(await findSwitch()).toHaveAccessibleDescription(
      'For assignments, mentions, review requests, blocked PRs and the Friday reminder.',
    )
    expect(screen.queryByText(/Moscow time|Quiet/)).not.toBeInTheDocument()
  })

  it('turning the switch off sends PUT /telegram/notify, is loading in flight and never optimistic', async () => {
    me = LINKED
    const pendingPut = deferred()
    handler = (method, path) => (method === 'PUT' && path === '/telegram/notify' ? pendingPut.promise : undefined)
    renderCard()
    const sw = await findSwitch()
    fireEvent.click(sw)
    await waitFor(() => expect(sw).toHaveClass('ant-switch-loading'))
    expect(sw).toBeChecked()
    expect(sent('PUT', '/telegram/notify')[0].body).toEqual({ enabled: false })

    me = { ...LINKED, notify: false }
    pendingPut.resolve(json(200, me))
    await expectToast('Telegram messages off')
    await waitFor(() => expect(sw).not.toBeChecked())
    expect(sw).not.toHaveClass('ant-switch-loading')
    expect(sw).toHaveAccessibleDescription('Telegram messages are off. You still get everything in the bell.')
  })

  it('turning it back on toasts "Telegram messages on"', async () => {
    me = { ...LINKED, notify: false }
    renderCard()
    const sw = await findSwitch()
    fireEvent.click(sw)
    await expectToast('Telegram messages on')
    await waitFor(() => expect(sw).toBeChecked())
    expect(sent('PUT', '/telegram/notify')[0].body).toEqual({ enabled: true })
  })

  it('a failed save leaves the switch at the saved value and toasts the fallback copy', async () => {
    me = LINKED
    handler = (method, path) =>
      method === 'PUT' && path === '/telegram/notify' ? json(500, { detail: 'boom' }) : undefined
    renderCard()
    const sw = await findSwitch()
    fireEvent.click(sw)
    await expectToast("Couldn't save. Check your connection and try again.")
    expect(sw).toBeChecked()
    await waitFor(() => expect(sw).not.toHaveClass('ant-switch-loading'))
    expect(sw).toBeChecked()
  })

  it('a failed save with a known code toasts its copy', async () => {
    me = LINKED
    handler = (method, path) =>
      method === 'PUT' && path === '/telegram/notify'
        ? json(503, { detail: 'x', code: 'telegram_unavailable' })
        : undefined
    renderCard()
    fireEvent.click(await findSwitch())
    await expectToast("Telegram isn't available on this server right now. Try again later.")
  })

  it('handle_mismatch shows the neutral hint with the saved handle; otherwise nothing', async () => {
    me = { ...LINKED, telegram_handle: 'ivan_old', handle_mismatch: true }
    renderCard()
    const hint = await screen.findByText(
      'Your profile says @ivan_old, but Telegram says @ivan_tg. If your username changed, update it in Profile above.',
    )
    expect(hint.closest('.ant-space')?.querySelector('.anticon-info-circle')).toBeTruthy()
  })

  it('no hint without handle_mismatch', async () => {
    me = LINKED
    renderCard()
    await findSwitch()
    expect(screen.queryByText(/Your profile says/)).not.toBeInTheDocument()
  })

  it('Disconnect asks first; Keep connected changes nothing', async () => {
    me = LINKED
    renderCard()
    await findSwitch()
    const trigger = screen.getByRole('button', { name: /Disconnect/ })
    expect(trigger).toHaveClass('ant-btn-dangerous')
    fireEvent.click(trigger)
    const pop = await screen.findByRole('tooltip')
    expect(pop).toHaveTextContent('Disconnect Telegram?')
    expect(pop).toHaveTextContent(
      "You'll stop getting Telegram messages. The bell keeps everything, and you can connect again any time.",
    )
    fireEvent.click(within(pop).getByRole('button', { name: 'Keep connected' }))
    await waitFor(() => expect(sent('DELETE', '/telegram/link')).toHaveLength(0))
    expect(await findSwitch()).toBeInTheDocument()
  })

  it('confirming Disconnect deletes the link, toasts and puts focus on Connect Telegram', async () => {
    me = LINKED
    renderCard()
    await findSwitch()
    fireEvent.click(screen.getByRole('button', { name: /Disconnect/ }))
    const pop = await screen.findByRole('tooltip')
    const ok = within(pop).getByRole('button', { name: 'Disconnect' })
    expect(ok).toHaveClass('ant-btn-dangerous')
    fireEvent.click(ok)
    await expectToast('Telegram disconnected')
    expect(sent('DELETE', '/telegram/link')).toHaveLength(1)
    const connect = await connectButton()
    await waitFor(() => expect(connect).toHaveFocus())
  })

  it('a Disconnect after connecting here clears "Telegram connected" from the live region', async () => {
    useFakeTimers()
    renderCard()
    await waitingFor()
    me = LINKED
    await act(() => vi.advanceTimersByTimeAsync(WAIT_POLL_MS))
    await findSwitch()
    expect(liveRegion()).toHaveTextContent('Telegram connected')

    fireEvent.click(screen.getByRole('button', { name: /Disconnect/ }))
    fireEvent.click(within(await screen.findByRole('tooltip')).getByRole('button', { name: 'Disconnect' }))
    await connectButton()
    await waitFor(() => expect(liveRegion()).toBeEmptyDOMElement())
  })

  it('a link removed from Telegram (/stop, blocked bot) shows plain not-linked on the next load (T8)', async () => {
    me = { ...NOT_LINKED, telegram_username: null }
    renderCard()
    expect(await connectButton()).toBeInTheDocument()
    expect(screen.queryByText(/Connected/)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('ConnectTelegram: the bot command hint (Phase 10, D-16)', () => {
  // Review IN-08: privacy mode delivers a bare command in a group only when the bot posted last,
  // so the hint names the bot.
  const HINT =
    'In the team chat: /t@ulbi_tracker_bot UL-123, /who@ulbi_tracker_bot, /week@ulbi_tracker_bot… — /help@ulbi_tracker_bot for all, or pick one from the / menu.'
  const NAMELESS =
    "In the team chat, pick a command from the bot's / menu: /t UL-123, /who, /week… — /help for all."
  const hints = () => screen.queryAllByText(HINT)

  it('not linked with Telegram on: the hint is shown once, as secondary text', async () => {
    renderCard()
    await connectButton()
    expect(hints()).toHaveLength(1)
    expect(hints()[0]).toHaveClass('ant-typography-secondary')
  })

  it('linked: the same hint is shown once', async () => {
    me = LINKED
    renderCard()
    await findSwitch()
    expect(hints()).toHaveLength(1)
    expect(hints()[0]).toHaveClass('ant-typography-secondary')
  })

  it('without a cached bot name the hint points to the bot\'s / menu instead', async () => {
    me = { ...NOT_LINKED, bot_username: null }
    renderCard()
    await screen.findByText(NAMELESS)
    expect(hints()).toHaveLength(0)
  })

  it('commandHint teaches the @bot form, never a bare command, when the name is known', () => {
    expect(commandHint('ulbi_tracker_bot')).toBe(HINT)
    expect(commandHint('ulbi_tracker_bot')).not.toMatch(/\/(t|who|week|help)[ ,…]/)
    expect(commandHint(null)).toBe(NAMELESS)
  })

  it('with Telegram off on the server there is no hint', async () => {
    me = { ...NOT_LINKED, enabled: false, bot_username: null }
    renderCard()
    await screen.findByText("Telegram isn't set up on this server yet. Notifications stay in the bell.")
    expect(hints()).toHaveLength(0)
  })

  it('while me loads, and when it fails, there is no hint', async () => {
    handler = (method, path) =>
      method === 'GET' && path === '/telegram/me' ? json(500, { detail: 'x' }) : undefined
    renderCard()
    expect(hints()).toHaveLength(0)
    await screen.findByRole('alert')
    expect(hints()).toHaveLength(0)
  })
})
