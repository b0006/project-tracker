import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import type { ComponentProps } from 'react'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TeamTelegramPost } from '@/entities/Report'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PostTeamReportButton } from './PostTeamReportButton'

// A real store and the real generated endpoint (with the entity's cache rule) over a fetch stub:
// the preview, the confirm and the TeamChat refetch run as in the app.

// AntD's Modal and Tooltip measure themselves; jsdom has no ResizeObserver.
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

const TITLE = 'Еженедельные отчёты'
const CYCLE = '2026-W46'
const PART_1 = 'Еженедельный отчёт · 2026-W46 (9–13 ноября)\n\nЛена (@lena)\nЧто сделано:\n- UL-3'
const PART_2 = '(2/2)\nПетя (@petya)\nСложности:\nНет'

const BOUND = { enabled: true, bound: true, broken: false, chat_title: TITLE }

const preview = (over: Partial<TeamTelegramPost> = {}): TeamTelegramPost => ({
  applied: false,
  cycle_key: CYCLE,
  chat_title: TITLE,
  parts: [
    { text: PART_1, chars: 3912 },
    { text: PART_2, chars: 41 },
  ],
  submitted: 8,
  expected: 8,
  posted: null,
  queued: 0,
  ...over,
})

type Handler = (body: Record<string, unknown> | undefined) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: Record<string, unknown> | undefined }[] = []
let onPost: Handler = () => undefined

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  onPost = () => undefined
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const body = text ? (JSON.parse(text) as Record<string, unknown>) : undefined
    requests.push({ method: req.method, path, body })
    if (req.method === 'POST' && path === '/reports/team/telegram') {
      const res = await onPost(body)
      if (res) return res
      return body?.confirm
        ? json(200, preview({ applied: true, queued: 2, posted: null }))
        : json(200, preview())
    }
    if (req.method === 'GET' && path === '/telegram/team-chat') return json(200, BOUND)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const posts = () => requests.filter((r) => r.method === 'POST' && r.path === '/reports/team/telegram')
const confirms = () => posts().filter((r) => r.body?.confirm === true)

type ButtonProps = ComponentProps<typeof PostTeamReportButton>

const renderButton = (over: Partial<ButtonProps> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  const onPosted = vi.fn()
  const onTeamChatChanged = vi.fn()
  const props: ButtonProps = {
    cycleKey: CYCLE,
    empty: false,
    teamChat: BOUND,
    primary: true,
    onPosted,
    onTeamChatChanged,
    ...over,
  }
  // Motion off: jsdom never ends AntD's CSS motion, so a closed modal would linger.
  render(
    <Provider store={store}>
      <ConfigProvider theme={{ token: { motion: false } }}>
        <App>
          <PostTeamReportButton {...props} />
        </App>
      </ConfigProvider>
    </Provider>,
  )
  return { store, onPosted: props.onPosted, onTeamChatChanged: props.onTeamChatChanged }
}

const postButton = () => screen.getByRole('button', { name: /Post to team chat/ })
const dialog = () => screen.findByRole('dialog')

describe('PostTeamReportButton', () => {
  it('previews the two parts, posts them with one confirm and reports where they went', async () => {
    const { onPosted } = renderButton()
    expect(postButton()).toHaveClass('ant-btn-primary')
    fireEvent.click(postButton())

    const modal = within(await dialog())
    expect(posts()[0].body).toEqual({ cycle: CYCLE })
    expect(modal.getByText(`Post the ${CYCLE} report to ${TITLE}?`)).toBeInTheDocument()
    expect(modal.getByText('This is exactly what the chat gets, in 2 messages.')).toBeInTheDocument()
    expect(modal.getByText('Message 1 of 2 · 3,912 characters')).toBeInTheDocument()
    expect(modal.getByText('Message 2 of 2 · 41 characters')).toBeInTheDocument()
    // Each part exactly as the server sent it, in its own block.
    const blocks = Array.from(document.querySelectorAll('[data-testid="post-preview-parts"] .ant-typography'))
      .map((el) => el.textContent)
      .filter((t) => t === PART_1 || t === PART_2)
    expect(blocks).toEqual([PART_1, PART_2])
    expect(modal.queryByText(/submitted\. Posting now leaves the others out\./)).toBeNull()

    fireEvent.click(modal.getByRole('button', { name: 'Post 2 messages' }))
    expect(
      await screen.findByText(`Report sent to ${TITLE}. It arrives in a few seconds.`),
    ).toBeInTheDocument()
    expect(confirms()).toHaveLength(1)
    expect(confirms()[0].body).toEqual({ cycle: CYCLE, confirm: true })
    expect(onPosted).toHaveBeenCalledTimes(1)
    expect(onPosted.mock.calls[0][0]).toBe(TITLE)
    expect(Number.isNaN(Date.parse(onPosted.mock.calls[0][1] as string))).toBe(false)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })
})
