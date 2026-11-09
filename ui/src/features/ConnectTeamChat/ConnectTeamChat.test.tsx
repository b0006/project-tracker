import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTeamChatQuery, type TeamChat, type TelegramMe } from '@/entities/Telegram'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { TEAM_WAIT_POLL_MS } from './ConnectTeamChatModal'
import { TeamChatLine } from './TeamChatLine'

// A real store and the real generated endpoints (with the entity's cache tags) over a fetch
// stub: the page's team chat query, the modal's polling and the one-time token run as in the app.

// AntD's Popconfirm and Modal measure themselves; jsdom has no ResizeObserver.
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

const BIND_TOKEN = 'tEaMcHaT-oNcE_30min-abcdefghijklm'
const STARTGROUP_URL = `https://t.me/ulbi12_bot?startgroup=${BIND_TOKEN}`
const COMMAND = `/bindchat@ulbi12_bot ${BIND_TOKEN}`
const EXPIRES_AT = '2026-11-08T12:30:00Z'
const TITLE = 'Еженедельные отчёты'
const BOUND_AT = '2026-11-06T13:20:00Z'

const LEAD_ME: TelegramMe = {
  enabled: true,
  bot_username: 'ulbi12_bot',
  linked: true,
  telegram_username: 'lead_tg',
  linked_at: '2026-11-01T10:00:00Z',
  notify: true,
  handle_mismatch: false,
  telegram_handle: 'lead_tg',
  quiet_hours: null,
}

const NOT_BOUND: TeamChat = {
  enabled: true,
  bound: false,
  chat_title: null,
  thread: false,
  bound_by: null,
  bound_at: null,
  broken: false,
  last_error: null,
}

const BOUND: TeamChat = {
  ...NOT_BOUND,
  bound: true,
  chat_title: TITLE,
  bound_by: 'Anna Lead',
  bound_at: BOUND_AT,
}

type Handler = (
  method: string,
  path: string,
  body: unknown,
) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []
let me: TelegramMe = LEAD_ME
let chat: TeamChat = NOT_BOUND
let handler: Handler = () => undefined

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  me = LEAD_ME
  chat = NOT_BOUND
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
    if (req.method === 'GET' && path === '/telegram/team-chat') return json(200, chat)
    if (req.method === 'POST' && path === '/telegram/team-chat/token') {
      return json(200, { startgroup_url: STARTGROUP_URL, command: COMMAND, expires_at: EXPIRES_AT })
    }
    if (req.method === 'DELETE' && path === '/telegram/team-chat') {
      chat = NOT_BOUND
      return new Response(null, { status: 204 })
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

const sent = (method: string, path: string) =>
  requests.filter((r) => r.method === method && r.path === path)
const tokenPosts = () => sent('POST', '/telegram/team-chat/token')

// jsdom cannot navigate: clicking the startgroup anchor runs its handler, not a navigation.
const noNavigation = (e: MouseEvent) => {
  if ((e.target as Element | null)?.closest?.('a[href^="https://t.me/"]')) e.preventDefault()
}
beforeEach(() => document.addEventListener('click', noNavigation))
afterEach(() => document.removeEventListener('click', noNavigation))

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.hash}</div>
}

// Like the page: the team chat is read once and the result passed to the line.
const Host = () => {
  const teamChat = useGetTeamChatQuery(undefined, { refetchOnFocus: true })
  return <TeamChatLine teamChat={teamChat} />
}

const renderLine = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  // `rerender` with `line={false}` unmounts only the line; the App (and its toasts) stay.
  // Motion off: jsdom never ends AntD's CSS motion, so a closed modal would linger and its
  // afterClose would never run.
  const tree = (line = true) => (
    <Provider store={store}>
      <MemoryRouter initialEntries={['/report/team']}>
        <ConfigProvider theme={{ token: { motion: false } }}>
          <App>
            <Routes>
              <Route path="/report/team" element={line ? <Host /> : null} />
              <Route path="/settings" element={<div>Settings page</div>} />
            </Routes>
            <Location />
          </App>
        </ConfigProvider>
      </MemoryRouter>
    </Provider>
  )
  const { rerender } = render(tree())
  return { store, unmountLine: () => rerender(tree(false)) }
}

const toasts = () => document.querySelector('.ant-message')
const expectToast = (text: string) => waitFor(() => expect(toasts()).toHaveTextContent(text))
const dialog = () => screen.findByRole('dialog')
const addBot = () => screen.findByRole('link', { name: /Add the bot to a chat/ })
const textLine = (text: string) =>
  screen.findByText((_, el) => el?.tagName === 'SPAN' && el.textContent === text)

const openModal = async (name = 'Connect team chat') => {
  fireEvent.click(await screen.findByRole('button', { name }))
  return dialog()
}

describe('ConnectTeamChat: the tracer', () => {
  it('Connect team chat, add the bot, and the line turns to "Team chat: Еженедельные отчёты" by itself', async () => {
    useFakeTimers()
    renderLine()

    expect(
      await textLine('Team chat: not connected. Connect it to post the report from here.'),
    ).toBeInTheDocument()
    const modal = await openModal()
    expect(within(modal).getByText('Connect the team chat')).toBeInTheDocument()

    const add = await addBot()
    expect(add).toHaveAttribute('href', STARTGROUP_URL)
    expect(add).toHaveAttribute('target', '_blank')
    expect(add).toHaveAttribute('rel', 'noopener noreferrer')
    expect(within(modal).getByText(COMMAND)).toBeInTheDocument()
    expect(within(modal).getByText('Waiting for the chat…')).toBeInTheDocument()
    expect(
      within(modal).getByText(
        `The link and the command work once, until ${formatTimestamp(EXPIRES_AT)}.`,
      ),
    ).toBeInTheDocument()
    expect(tokenPosts()).toHaveLength(1)

    // The lead adds the bot in Telegram; the next poll sees the binding.
    chat = BOUND
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))

    await expectToast(`Team chat connected: ${TITLE}`)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await textLine(`Team chat: ${TITLE}`)).toBeInTheDocument()
    expect(
      screen.getByText(`Connected by Anna Lead on ${formatTimestamp(BOUND_AT)}.`),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Change' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Disconnect/ })).toBeInTheDocument()
  })
})
