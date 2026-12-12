import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTeamChatQuery, type TeamChat, type TelegramMe } from '@/entities/Telegram'
import { authReducer } from '@/entities/User'
import { clearAccessToken, errorMessage, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { ONE_TIME_LINK_TTL_MS } from '@/shared/lib/linkExpiry'
import { TEAM_WAIT_POLL_MS, TEAM_WAIT_WINDOW_MS } from './ConnectTeamChatModal'
import { TeamChatLine } from './TeamChatLine'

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
const chatGets = () => sent('GET', '/telegram/team-chat')

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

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

const renderLine = ({ motion = false }: { motion?: boolean } = {}) => {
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
        <ConfigProvider theme={{ token: { motion } }}>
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

const XSS = '<img src=x onerror=alert(1)>'
const LONG_TITLE = 'Ж'.repeat(128)

// The polite live regions: one inside the modal while it waits, one beside it for the outcome.
const liveRegions = () =>
  Array.from(document.querySelectorAll('[data-visually-hidden][aria-live="polite"]'))
const expectAnnounced = (text: string) =>
  waitFor(() => expect(liveRegions().map((el) => el.textContent)).toContain(text))

// The one-time startgroup URL and command never sit in Redux, the RTK cache or storage (T-06-28).
const expectNoTokenStored = (store: { getState: () => unknown }) => {
  const dump =
    JSON.stringify(store.getState()) +
    JSON.stringify({ ...localStorage }) +
    JSON.stringify({ ...sessionStorage })
  expect(dump).not.toContain(BIND_TOKEN)
  expect(dump).not.toContain('startgroup=')
  expect(dump).not.toContain('/bindchat')
}

// The footer's Close (the header's x is also named "Close").
const footerClose = (modal: HTMLElement) =>
  within(modal.querySelector('.ant-modal-footer') as HTMLElement).getByRole('button', {
    name: 'Close',
  })

const waitingModal = async (name = 'Connect team chat') => {
  const modal = await openModal(name)
  await addBot()
  return modal
}

describe('ConnectTeamChat: the Team chat line', () => {
  it('renders nothing while the status loads', async () => {
    handler = (method, path) =>
      method === 'GET' && path === '/telegram/team-chat' ? new Promise<Response>(() => {}) : undefined
    renderLine()
    await waitFor(() => expect(chatGets()).toHaveLength(1))
    expect(screen.queryByText(/Team chat/)).toBeNull()
    expect(screen.queryByText(/Couldn't load/)).toBeNull()
  })

  it('a failed load shows the Reload line, whose click refetches', async () => {
    let fail = true
    handler = (method, path) =>
      method === 'GET' && path === '/telegram/team-chat' && fail
        ? json(500, { detail: 'boom', code: 'internal' })
        : undefined
    renderLine()
    expect(await screen.findByText(/Couldn't load the team chat status\./)).toBeInTheDocument()
    const before = chatGets().length
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload' }))
    expect(
      await textLine('Team chat: not connected. Connect it to post the report from here.'),
    ).toBeInTheDocument()
    expect(chatGets()).toHaveLength(before + 1)
  })

  it('Telegram off on the server shows the off line and no Connect link (D-26)', async () => {
    chat = { ...NOT_BOUND, enabled: false }
    renderLine()
    expect(
      await screen.findByText(
        "Telegram isn't set up on this server yet, so the report can only be copied.",
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Connect team chat/ })).toBeNull()
  })

  it('connected in a topic reads "Team chat: TITLE, in a topic" and "Connected by Anna Lead on …"', async () => {
    chat = { ...BOUND, thread: true }
    renderLine()
    expect(await textLine(`Team chat: ${TITLE}, in a topic`)).toBeInTheDocument()
    expect(
      screen.getByText(`Connected by Anna Lead on ${formatTimestamp(BOUND_AT)}.`),
    ).toBeInTheDocument()
    expect(document.querySelector('.anticon-check-circle')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Disconnect/ })).toHaveClass('ant-btn-dangerous')
  })

  it('a binding whose lead account is gone reads "Connected on …"', async () => {
    chat = { ...BOUND, bound_by: null }
    renderLine()
    expect(await screen.findByText(`Connected on ${formatTimestamp(BOUND_AT)}.`)).toBeInTheDocument()
  })

  it('broken shows the warning Alert with the title; its Connect team chat opens the modal', async () => {
    chat = { ...BOUND, broken: true, last_error: 'bot_removed' }
    renderLine()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveClass('ant-alert-warning')
    expect(alert).toHaveTextContent(`The bot can't post to ${TITLE} anymore.`)
    expect(alert).toHaveTextContent(
      'It was removed from the chat or lost access. Connect the chat again to keep posting.',
    )
    expect(screen.queryByRole('button', { name: 'Change' })).toBeNull()
    const modal = await openModal()
    expect(within(modal).getByText('Connect the team chat')).toBeInTheDocument()
    expect(await addBot()).toHaveAttribute('href', STARTGROUP_URL)
  })

  it('a broken chat comes back once the bot is bound again', async () => {
    useFakeTimers()
    chat = { ...BOUND, broken: true, last_error: 'bot_removed' }
    renderLine()
    await waitingModal()
    // Still the broken binding: the modal stays open.
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    chat = { ...BOUND, bound_at: '2026-11-08T11:00:00Z' }
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await expectToast(`Team chat connected: ${TITLE}`)
    expect(await textLine(`Team chat: ${TITLE}`)).toBeInTheDocument()
  })

  it('Disconnect asks first; OK calls DELETE, refetches and toasts', async () => {
    chat = BOUND
    renderLine()
    fireEvent.click(await screen.findByRole('button', { name: /Disconnect/ }))
    const pop = await screen.findByRole('tooltip')
    expect(pop).toHaveTextContent('Disconnect the team chat?')
    expect(pop).toHaveTextContent(
      `The tracker stops posting to ${TITLE}. The bot stays in the chat until someone removes it.`,
    )
    const ok = within(pop).getByRole('button', { name: 'Disconnect' })
    expect(ok).toHaveClass('ant-btn-dangerous')
    const before = chatGets().length
    fireEvent.click(ok)
    await expectToast('Team chat disconnected')
    expect(sent('DELETE', '/telegram/team-chat')).toHaveLength(1)
    expect(
      await textLine('Team chat: not connected. Connect it to post the report from here.'),
    ).toBeInTheDocument()
    expect(chatGets().length).toBeGreaterThan(before)
  })

  it('a Disconnect after connecting here clears "Team chat connected" from the live region', async () => {
    useFakeTimers()
    renderLine()
    await waitingModal()
    chat = BOUND
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await expectAnnounced('Team chat connected')

    fireEvent.click(await screen.findByRole('button', { name: /Disconnect/ }))
    fireEvent.click(within(await screen.findByRole('tooltip')).getByRole('button', { name: 'Disconnect' }))
    await expectToast('Team chat disconnected')
    await waitFor(() =>
      expect(liveRegions().map((el) => el.textContent)).not.toContain('Team chat connected'),
    )
  })

  it('"Keep it" sends nothing and keeps the chat', async () => {
    chat = BOUND
    renderLine()
    fireEvent.click(await screen.findByRole('button', { name: /Disconnect/ }))
    const pop = await screen.findByRole('tooltip')
    fireEvent.click(within(pop).getByRole('button', { name: 'Keep it' }))
    expect(sent('DELETE', '/telegram/team-chat')).toHaveLength(0)
    expect(await textLine(`Team chat: ${TITLE}`)).toBeInTheDocument()
  })

  it('below sm the actions move to their own line (UI-SPEC Responsive layout)', async () => {
    chat = BOUND
    renderLine()
    const change = await screen.findByRole('button', { name: 'Change' })
    expect(change.parentElement?.parentElement).toHaveClass('ant-flex-vertical')
  })
})

describe('ConnectTeamChat: the modal', () => {
  it('focuses Add the bot to a chat, says it opens a new tab, and announces the wait', async () => {
    renderLine()
    const modal = await openModal()
    const add = await addBot()
    await waitFor(() => expect(add).toHaveFocus())
    const describedBy = add.getAttribute('aria-describedby')
    expect(describedBy).toBeTruthy()
    expect(document.getElementById(describedBy as string)).toHaveTextContent('(opens in a new tab)')
    // Text code puts the command in a <code> inside the styled Typography span.
    expect(within(modal).getByText(COMMAND).closest('.ant-typography')).toHaveStyle({
      overflowWrap: 'anywhere',
    })
    await expectAnnounced('Waiting for the chat')
    // Close is the only footer button.
    const footer = modal.querySelector('.ant-modal-footer') as HTMLElement
    expect(within(footer).getAllByRole('button').map((b) => b.textContent)).toEqual(['Close'])
  })

  it("with the lead's own Telegram unlinked it requests no token and sends them to Settings", async () => {
    me = { ...LEAD_ME, linked: false, telegram_username: null, linked_at: null }
    renderLine()
    const modal = await openModal()
    expect(await within(modal).findByText('Connect your own Telegram first.')).toBeInTheDocument()
    expect(
      within(modal).getByText(
        'The bot accepts the chat only from your Telegram account, so link it in Settings, then come back.',
      ),
    ).toBeInTheDocument()
    const settings = within(modal).getByRole('button', { name: 'Open Telegram settings' })
    expect(settings).toHaveClass('ant-btn-primary')
    await waitFor(() => expect(settings).toHaveFocus())
    expect(tokenPosts()).toHaveLength(0)
    fireEvent.click(settings)
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/settings#telegram'))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(tokenPosts()).toHaveLength(0)
  })

  it('a refused token shows "Couldn\'t prepare the link." with the mapped copy; Try again asks again', async () => {
    let refuse = true
    handler = (method, path) =>
      method === 'POST' && path === '/telegram/team-chat/token' && refuse
        ? json(429, { detail: 'slow down', code: 'rate_limited' })
        : undefined
    renderLine()
    const modal = await openModal()
    expect(await within(modal).findByText("Couldn't prepare the link.")).toBeInTheDocument()
    expect(within(modal).getByText(errorMessage('rate_limited'))).toBeInTheDocument()
    refuse = false
    fireEvent.click(within(modal).getByRole('button', { name: 'Try again' }))
    expect(await addBot()).toHaveAttribute('href', STARTGROUP_URL)
    expect(tokenPosts()).toHaveLength(2)
  })

  it('Copy command copies the command and toasts; a refused clipboard toasts the fallback', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderLine()
    const modal = await waitingModal()
    fireEvent.click(within(modal).getByRole('button', { name: /Copy command/ }))
    await expectToast('Command copied. Paste it in the team chat.')
    expect(writeText).toHaveBeenCalledWith(COMMAND)

    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    fireEvent.click(within(modal).getByRole('button', { name: /Copy command/ }))
    await expectToast("Couldn't copy. Select the command and copy it by hand.")
  })

  it('after 120 s it says "Still waiting for the chat." and stops; Check again refetches once', async () => {
    useFakeTimers()
    renderLine()
    const modal = await waitingModal()
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_WINDOW_MS))
    expect(
      await within(modal).findByText(/Still waiting for the chat\. Send the command again, or/),
    ).toBeInTheDocument()
    await expectAnnounced('Still waiting for the chat')
    const after = chatGets().length
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 10))
    expect(chatGets()).toHaveLength(after)

    fireEvent.click(within(modal).getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(chatGets()).toHaveLength(after + 1))
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 3))
    expect(chatGets()).toHaveLength(after + 1)
  })

  it('polls every 3 s while waiting; Close stops it', async () => {
    useFakeTimers()
    renderLine()
    const modal = await waitingModal()
    const start = chatGets().length
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 2))
    expect(chatGets().length).toBeGreaterThanOrEqual(start + 2)
    fireEvent.click(footerClose(modal))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    const closed = chatGets().length
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 10))
    expect(chatGets()).toHaveLength(closed)
  })

  it('unmounting stops polling', async () => {
    useFakeTimers()
    const { unmountLine } = renderLine()
    await waitingModal()
    unmountLine()
    const gone = chatGets().length
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 10))
    expect(chatGets()).toHaveLength(gone)
  })

  it('opened from Change, the old binding keeps it open; a newer bound_at closes it', async () => {
    useFakeTimers()
    chat = BOUND
    renderLine()
    const modal = await waitingModal('Change')
    expect(within(modal).getByText('Connect a different team chat')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS * 2))
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    chat = { ...BOUND, chat_title: 'Новый чат', bound_at: '2026-11-08T11:00:00Z' }
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await expectToast('Team chat connected: Новый чат')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await expectAnnounced('Team chat connected')
    expect(await textLine('Team chat: Новый чат')).toBeInTheDocument()
  })

  it("after the token's 30 minutes it drops the link and the command and offers a new pair (WR-04)", async () => {
    useFakeTimers()
    renderLine()
    const modal = await waitingModal()
    await act(() => vi.advanceTimersByTimeAsync(ONE_TIME_LINK_TTL_MS))
    expect(
      await within(modal).findByText(
        'The link and the command have expired. Get a new pair to connect the chat.',
      ),
    ).toBeInTheDocument()
    await expectAnnounced('The link expired')
    expect(screen.queryByRole('link', { name: /Add the bot to a chat/ })).toBeNull()
    expect(document.body.innerHTML).not.toContain(BIND_TOKEN)
    const renew = within(modal).getByRole('button', { name: /Get a new link/ })
    await waitFor(() => expect(renew).toHaveFocus())

    fireEvent.click(renew)
    expect(await addBot()).toHaveAttribute('href', STARTGROUP_URL)
    expect(tokenPosts()).toHaveLength(2)
  })

  it('Add the bot pressed after the deadline opens nothing and offers a new pair', async () => {
    renderLine()
    const modal = await waitingModal()
    const later = Date.now() + ONE_TIME_LINK_TTL_MS + 1000
    const clock = vi.spyOn(Date, 'now').mockReturnValue(later)
    try {
      fireEvent.click(await addBot())
    } finally {
      clock.mockRestore()
    }
    expect(await within(modal).findByRole('button', { name: /Get a new link/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Add the bot to a chat/ })).toBeNull()
    expect(tokenPosts()).toHaveLength(1)
  })

  it("each opening checks the lead's own link again: a /stop since the last opening gets no token", async () => {
    renderLine()
    const modal = await waitingModal()
    fireEvent.click(footerClose(modal))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    // The lead sent /stop to the bot in the meantime; the cached `me` still says linked.
    me = { ...LEAD_ME, linked: false, telegram_username: null, linked_at: null }
    const again = await openModal()
    expect(await within(again).findByText('Connect your own Telegram first.')).toBeInTheDocument()
    expect(tokenPosts()).toHaveLength(1)
  })

  it('closed while the token is on the wire and reopened inside the close motion, it asks again', async () => {
    // Motion on: jsdom never ends it, so afterClose never runs, as on a reopen inside the motion.
    const answers: ((r: Response) => void)[] = []
    handler = (method, path) =>
      method === 'POST' && path === '/telegram/team-chat/token'
        ? new Promise<Response>((resolve) => answers.push(resolve))
        : undefined
    renderLine({ motion: true })
    const modal = await openModal()
    await waitFor(() => expect(tokenPosts()).toHaveLength(1))
    fireEvent.click(footerClose(modal))
    fireEvent.click(await screen.findByRole('button', { name: 'Connect team chat' }))
    await waitFor(() => expect(tokenPosts()).toHaveLength(2))
    const token = () => json(200, { startgroup_url: STARTGROUP_URL, command: COMMAND, expires_at: EXPIRES_AT })
    answers[0](token())
    answers[1](token())
    expect(await addBot()).toHaveAttribute('href', STARTGROUP_URL)
  })

  it('reopening issues a fresh token', async () => {
    renderLine()
    const modal = await waitingModal()
    fireEvent.click(footerClose(modal))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await waitingModal()
    expect(tokenPosts()).toHaveLength(2)
  })
})

describe('ConnectTeamChat: backstops', () => {
  it('no startgroup URL or command stays in the store, storage or the page after Close, Esc and a bind', async () => {
    useFakeTimers()
    const { store } = renderLine()

    // Close
    let modal = await waitingModal()
    expectNoTokenStored(store)
    fireEvent.click(footerClose(modal))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expectNoTokenStored(store)
    await waitFor(() => expect(document.body.innerHTML).not.toContain(BIND_TOKEN))

    // Esc
    modal = await waitingModal()
    fireEvent.keyDown(modal, { key: 'Escape', code: 'Escape', keyCode: 27 })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expectNoTokenStored(store)
    await waitFor(() => expect(document.body.innerHTML).not.toContain(BIND_TOKEN))

    // Bound
    await waitingModal()
    chat = BOUND
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expectNoTokenStored(store)
    await waitFor(() => expect(document.body.innerHTML).not.toContain(BIND_TOKEN))
    expect(tokenPosts()).toHaveLength(3)
  })

  it('a 128-character chat title wraps in the line and the toast', async () => {
    useFakeTimers()
    renderLine()
    await waitingModal()
    chat = { ...BOUND, chat_title: LONG_TITLE }
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await expectToast(`Team chat connected: ${LONG_TITLE}`)
    const strong = await screen.findByText(LONG_TITLE, { selector: 'strong' })
    expect(strong.closest('[style*="overflow-wrap"]')).toHaveStyle({ overflowWrap: 'anywhere' })
    const toast = screen.getByText(`Team chat connected: ${LONG_TITLE}`)
    expect(toast).toHaveStyle({ overflowWrap: 'anywhere' })
  })

  it('a chat title with markup stays literal text in the line, the Popconfirm, the Alert and the toast', async () => {
    useFakeTimers()
    renderLine()
    await waitingModal()
    chat = { ...BOUND, chat_title: XSS }
    await act(() => vi.advanceTimersByTimeAsync(TEAM_WAIT_POLL_MS))
    await expectToast(`Team chat connected: ${XSS}`)
    expect(await textLine(`Team chat: ${XSS}`)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Disconnect/ }))
    expect(await screen.findByRole('tooltip')).toHaveTextContent(`The tracker stops posting to ${XSS}.`)
    expect(document.querySelector('img')).toBeNull()
  })

  it('a broken chat with a markup title stays literal text in the Alert', async () => {
    chat = { ...BOUND, chat_title: XSS, broken: true, last_error: 'bot_removed' }
    renderLine()
    expect(await screen.findByRole('alert')).toHaveTextContent(`The bot can't post to ${XSS} anymore.`)
    expect(document.querySelector('img')).toBeNull()
  })
})
