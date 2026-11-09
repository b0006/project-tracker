import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TelegramMe } from '@/entities/Telegram'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { ConnectTelegram, WAIT_POLL_MS } from './ConnectTelegram'

// A real store and the real generated endpoints (with the entity's cache tags) over a fetch
// stub: polling, the cache and the one-time link are exercised as they run in the app.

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

type Handler = (method: string, path: string, body: unknown) => Response | undefined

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
    const res = handler(req.method, path, body)
    if (res) return res
    if (req.method === 'GET' && path === '/telegram/me') return json(200, me)
    if (req.method === 'POST' && path === '/telegram/link') {
      return json(200, { url: LINK_URL, expires_at: '2026-11-08T12:30:00Z' })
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
})

const useFakeTimers = () =>
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout'] })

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
