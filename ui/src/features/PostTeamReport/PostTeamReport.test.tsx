import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import type { ComponentProps } from 'react'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TeamTelegramPost } from '@/entities/Report'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { PostTeamReportButton } from './PostTeamReportButton'

// The report copy is language-aware; these tests assert the English wording.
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
const SHA = 'a'.repeat(64)
const GEN = 7

const preview = (over: Partial<TeamTelegramPost> = {}): TeamTelegramPost => ({
  applied: false,
  cycle_key: CYCLE,
  chat_title: TITLE,
  text_sha256: SHA,
  binding_gen: GEN,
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
  const tree = (p: ButtonProps) => (
    <Provider store={store}>
      <ConfigProvider theme={{ token: { motion: false } }}>
        <App>
          <PostTeamReportButton {...p} />
        </App>
      </ConfigProvider>
    </Provider>
  )
  const { rerender } = render(tree(props))
  return {
    store,
    onPosted: props.onPosted,
    onTeamChatChanged: props.onTeamChatChanged,
    /** The page re-renders with new props (its team report refetched on focus). */
    update: (next: Partial<ButtonProps>) => rerender(tree({ ...props, ...next })),
  }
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
    expect(confirms()[0].body).toEqual({ cycle: CYCLE, text_sha256: SHA, binding_gen: GEN, confirm: true })
    expect(onPosted).toHaveBeenCalledTimes(1)
    expect(onPosted.mock.calls[0][0]).toBe(TITLE)
    expect(Number.isNaN(Date.parse(onPosted.mock.calls[0][1] as string))).toBe(false)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })
})

const toasts = () => document.querySelector('.ant-message')
const expectToast = (text: string) => waitFor(() => expect(toasts()).toHaveTextContent(text))
const okButton = (name: string | RegExp) => screen.getByRole('button', { name })
const wrapper = () => postButton().parentElement as HTMLElement
const POSTED_AT = '2026-11-13T13:05:00Z'

describe('PostTeamReportButton: when it shows and why it is disabled', () => {
  it('is not rendered with Telegram off, nor while the team chat status is unknown', () => {
    renderButton({ teamChat: { ...BOUND, enabled: false, bound: false } })
    expect(screen.queryByRole('button', { name: /Post to team chat/ })).toBeNull()
    renderButton({ teamChat: undefined })
    expect(screen.queryByRole('button', { name: /Post to team chat/ })).toBeNull()
  })

  it.each([
    ['no team chat', { teamChat: { ...BOUND, bound: false, chat_title: null } }, 'Connect the team chat first.'],
    ['a broken chat', { teamChat: { ...BOUND, broken: true } }, 'Connect the team chat again first.'],
    ['nothing submitted', { empty: true }, 'Nothing to post yet.'],
  ] as const)('%s: disabled, and the keyboard reaches the reason', async (_, over, reason) => {
    renderButton({ ...over, primary: false })
    expect(postButton()).toBeDisabled()
    // T23: the wrapper is focusable, and focusing it shows the tooltip.
    expect(wrapper()).toHaveAttribute('tabindex', '0')
    fireEvent.focus(wrapper())
    expect(await screen.findByText(reason)).toBeInTheDocument()
    fireEvent.click(postButton())
    expect(posts()).toHaveLength(0)
  })

  it('an enabled button is a plain tab stop: the wrapper is not focusable', () => {
    renderButton()
    expect(postButton()).toBeEnabled()
    expect(wrapper()).not.toHaveAttribute('tabindex')
  })
})

describe('PostTeamReportButton: the preview', () => {
  it('one part: no part label and OK reads Post report', async () => {
    onPost = (body) => (body?.confirm ? undefined : json(200, preview({ parts: [{ text: PART_1, chars: 87 }] })))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText('This is exactly what the chat gets, in 1 message.')).toBeInTheDocument()
    expect(modal.queryByText(/^Message 1 of/)).toBeNull()
    expect(modal.getByRole('button', { name: 'Post report' })).toBeEnabled()
  })

  it('five parts: labelled with en-US counts, Post 5 messages, all in one scroll container', async () => {
    const chars = [3912, 4096, 1000, 12, 2500]
    const parts = chars.map((c, i) => ({ text: `part ${i + 1}`, chars: c }))
    onPost = (body) => (body?.confirm ? undefined : json(200, preview({ parts })))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText('This is exactly what the chat gets, in 5 messages.')).toBeInTheDocument()
    expect(modal.getByText('Message 1 of 5 · 3,912 characters')).toBeInTheDocument()
    expect(modal.getByText('Message 2 of 5 · 4,096 characters')).toBeInTheDocument()
    expect(modal.getByText('Message 3 of 5 · 1,000 characters')).toBeInTheDocument()
    expect(modal.getByText('Message 4 of 5 · 12 characters')).toBeInTheDocument()
    expect(modal.getByText('Message 5 of 5 · 2,500 characters')).toBeInTheDocument()
    expect(modal.getByRole('button', { name: 'Post 5 messages' })).toBeEnabled()
    const scroll = screen.getByTestId('post-preview-parts')
    expect(scroll).toHaveStyle({ maxHeight: '60vh', overflow: 'auto' })
    for (let i = 1; i <= 5; i++) {
      const block = within(scroll).getByText(`part ${i}`)
      // No nested scrolls: the parts themselves are not capped.
      expect(block.style.maxHeight).toBe('')
    }
  })

  it('a preview with no parts says there is nothing to post and offers no post', async () => {
    onPost = (body) => (body?.confirm ? undefined : json(200, preview({ parts: [] })))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(
      modal.getByText("Nobody has submitted a report for this week yet, so there's nothing to post."),
    ).toBeInTheDocument()
    expect(modal.queryByText(/0 messages/)).toBeNull()
    expect(modal.getByRole('button', { name: 'Post report' })).toBeDisabled()
  })

  it.each([
    [[2], "Message 2 may already be in the chat from an earlier try, so it isn't sent again."],
    [[1, 3], "Messages 1 and 3 may already be in the chat from an earlier try, so they aren't sent again."],
    [[1, 2, 4], "Messages 1, 2 and 4 may already be in the chat from an earlier try, so they aren't sent again."],
  ])('parts with an unknown outcome %j are named as not sent again', async (unknown, copy) => {
    onPost = (body) => (body?.confirm ? undefined : json(200, preview({ unknown_parts: unknown })))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(copy)).toBeInTheDocument()
  })

  it('posted with only parts of unknown outcome missing: the Alert says "may already be in"', async () => {
    onPost = (body) =>
      body?.confirm
        ? undefined
        : json(200, preview({ posted: { posted_at: POSTED_AT, posted_by: 'lead', chat_title: TITLE }, unknown_parts: [2] }))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(`This exact report may already be in ${TITLE}.`)).toBeInTheDocument()
    expect(modal.getByText(/To post it in full again, connect the team chat again first\./)).toBeInTheDocument()
    expect(modal.getByText("Message 2 may already be in the chat from an earlier try, so it isn't sent again.")).toBeInTheDocument()
    expect(modal.getByRole('button', { name: 'Post 2 messages' })).toBeDisabled()
  })

  it('a 409 already_posted with unknown_parts says "may already be in" and names the parts', async () => {
    onPost = (body) =>
      body?.confirm
        ? json(409, {
            detail: 'x',
            code: 'already_posted',
            posted_at: POSTED_AT,
            posted_by: 'lead',
            chat_title: TITLE,
            unknown_parts: [1],
          })
        : undefined
    renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    const modal = within(screen.getByRole('dialog'))
    expect(await modal.findByText(`This exact report may already be in ${TITLE}.`)).toBeInTheDocument()
    expect(modal.getByText("Message 1 may already be in the chat from an earlier try, so it isn't sent again.")).toBeInTheDocument()
  })

  it('no unknown parts, no note', async () => {
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.queryByText(/may already be in the chat/)).toBeNull()
  })

  it('6 of 8 submitted: says who is left out', async () => {
    onPost = (body) => (body?.confirm ? undefined : json(200, preview({ submitted: 6, expected: 8 })))
    renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText('6 of 8 submitted. Posting now leaves the others out.')).toBeInTheDocument()
  })

  it('a preview the server says is posted: the Alert with who and when, OK disabled, the Posted line', async () => {
    onPost = (body) =>
      body?.confirm
        ? undefined
        : json(200, preview({ posted: { posted_at: POSTED_AT, posted_by: 'Anna Lead', chat_title: TITLE } }))
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(`This exact report is already in ${TITLE}.`)).toBeInTheDocument()
    expect(
      modal.getByText(`Posted at ${formatTimestamp(POSTED_AT)} by Anna Lead. Nothing has changed since.`),
    ).toBeInTheDocument()
    expect(modal.getByRole('button', { name: 'Post 2 messages' })).toBeDisabled()
    expect(onPosted).toHaveBeenCalledWith(TITLE, POSTED_AT)
  })

  it("already posted names the chat the earlier post went to, never the current chat's title", async () => {
    const OLD = 'Старый чат'
    onPost = (body) =>
      body?.confirm
        ? undefined
        : json(200, preview({ posted: { posted_at: POSTED_AT, posted_by: 'Anna Lead', chat_title: OLD } }))
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(`This exact report is already in ${OLD}.`)).toBeInTheDocument()
    expect(modal.queryByText(`This exact report is already in ${TITLE}.`)).toBeNull()
    expect(onPosted).toHaveBeenCalledWith(OLD, POSTED_AT)
  })

  it('already posted without a chat title from the server says "the team chat"', async () => {
    onPost = (body) =>
      body?.confirm ? undefined : json(200, preview({ posted: { posted_at: POSTED_AT, posted_by: 'Anna Lead' } }))
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText('This exact report is already in the team chat.')).toBeInTheDocument()
    expect(onPosted).toHaveBeenCalledWith(null, POSTED_AT)
  })

  it('a network error on the preview toasts and opens no modal', async () => {
    onPost = () => {
      throw new TypeError('Failed to fetch')
    }
    renderButton()
    fireEvent.click(postButton())
    await expectToast("Couldn't load the preview. Check your connection and try again.")
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(postButton()).toBeEnabled()
  })

  it('a double press on Post asks for one preview', async () => {
    renderButton()
    fireEvent.click(postButton())
    fireEvent.click(postButton())
    await dialog()
    expect(posts()).toHaveLength(1)
  })
})

describe('PostTeamReportButton: the confirm', () => {
  it('a double click on OK sends one confirm', async () => {
    renderButton()
    fireEvent.click(postButton())
    await dialog()
    const ok = okButton('Post 2 messages')
    fireEvent.click(ok)
    fireEvent.click(ok)
    await expectToast(`Report sent to ${TITLE}. It arrives in a few seconds.`)
    expect(confirms()).toHaveLength(1)
  })

  it('the confirm names the week the preview showed, even when the page moved to the next week', async () => {
    const { update } = renderButton()
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(`Post the ${CYCLE} report to ${TITLE}?`)).toBeInTheDocument()
    // A focus refetch closed the week behind the page: its cycle key moved on.
    update({ cycleKey: '2026-W47' })
    fireEvent.click(modal.getByRole('button', { name: 'Post 2 messages' }))
    await expectToast(`Report sent to ${TITLE}. It arrives in a few seconds.`)
    expect(confirms()).toHaveLength(1)
    expect(confirms()[0].body).toEqual({ cycle: CYCLE, text_sha256: SHA, binding_gen: GEN, confirm: true })
  })

  it('409 already_posted keeps the modal open with the Alert from the error and OK disabled', async () => {
    onPost = (body) =>
      body?.confirm
        ? json(409, {
            detail: 'Already posted.',
            code: 'already_posted',
            posted_at: POSTED_AT,
            posted_by: 'Anna Lead',
            chat_title: TITLE,
          })
        : undefined
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    const modal = within(screen.getByRole('dialog'))
    expect(await modal.findByText(`This exact report is already in ${TITLE}.`)).toBeInTheDocument()
    expect(
      modal.getByText(`Posted at ${formatTimestamp(POSTED_AT)} by Anna Lead. Nothing has changed since.`),
    ).toBeInTheDocument()
    await waitFor(() => expect(modal.getByRole('button', { name: 'Post 2 messages' })).toBeDisabled())
    expect(onPosted).toHaveBeenCalledWith(TITLE, POSTED_AT)
    expect(screen.queryByText(`Report sent to ${TITLE}. It arrives in a few seconds.`)).toBeNull()
  })

  it('409 already_posted names the chat from the error, not the current chat', async () => {
    const OLD = 'Старый чат'
    onPost = (body) =>
      body?.confirm
        ? json(409, { detail: 'x', code: 'already_posted', posted_at: POSTED_AT, posted_by: 'Anna Lead', chat_title: OLD })
        : undefined
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    const modal = within(screen.getByRole('dialog'))
    expect(await modal.findByText(`This exact report is already in ${OLD}.`)).toBeInTheDocument()
    expect(onPosted).toHaveBeenCalledWith(OLD, POSTED_AT)
  })

  it.each([
    ['team_chat_not_bound', 409, 'Connect the team chat first.', true],
    ['telegram_unavailable', 503, "Telegram isn't available on this server right now. Try again later.", true],
    [
      'team_chat_broken',
      409,
      "The bot can't post to the team chat anymore. Connect the team chat again first.",
      true,
    ],
    [
      'nothing_to_post',
      422,
      "Nobody has submitted a report for this week yet, so there's nothing to post.",
      false,
    ],
  ] as const)('%s on confirm closes the modal with its toast', async (code, status, copy, refetch) => {
    onPost = (body) => (body?.confirm ? json(status, { detail: 'refused', code }) : undefined)
    const { onPosted, onTeamChatChanged } = renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    await expectToast(copy)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(onTeamChatChanged).toHaveBeenCalledTimes(refetch ? 1 : 0)
    expect(onPosted).not.toHaveBeenCalled()
  })

  it('409 report_changed keeps the modal open with a fresh preview of the same week to review', async () => {
    const PART_3 = '(3/3)\nОля (@olya)\nЧто сделано:\n- UL-9'
    let previews = 0
    let changed = true
    onPost = (body) => {
      if (body?.confirm) {
        if (!changed) return undefined
        changed = false
        return json(409, { detail: 'The report changed.', code: 'report_changed' })
      }
      previews += 1
      if (previews === 1) return undefined
      return json(
        200,
        preview({
          text_sha256: 'b'.repeat(64),
          parts: [
            { text: PART_1, chars: 3912 },
            { text: PART_2, chars: 41 },
            { text: PART_3, chars: 30 },
          ],
        }),
      )
    }
    const { onPosted, update } = renderButton()
    fireEvent.click(postButton())
    await dialog()
    update({ cycleKey: '2026-W47' })
    fireEvent.click(okButton('Post 2 messages'))
    await expectToast('The report changed since the preview. Review it again.')

    const modal = within(screen.getByRole('dialog'))
    const ok = await modal.findByRole('button', { name: 'Post 3 messages' })
    expect(modal.getByText('Message 3 of 3 · 30 characters')).toBeInTheDocument()
    // The refresh names the week the modal showed, not the page's new one.
    expect(posts().filter((r) => !r.body?.confirm).map((r) => r.body)).toEqual([
      { cycle: CYCLE },
      { cycle: CYCLE },
    ])
    expect(onPosted).not.toHaveBeenCalled()

    fireEvent.click(ok)
    await expectToast(`Report sent to ${TITLE}. It arrives in a few seconds.`)
    expect(confirms().map((r) => r.body?.text_sha256)).toEqual([SHA, 'b'.repeat(64)])
  })

  it('409 team_chat_changed keeps the modal open, names the new chat and posts with its binding_gen', async () => {
    const OTHER = 'Новый чат'
    let previews = 0
    onPost = (body) => {
      if (body?.confirm) {
        if (body.binding_gen === GEN) {
          return json(409, {
            detail: 'The team chat changed since the preview. Review it again.',
            code: 'team_chat_changed',
            binding_gen: GEN + 1,
          })
        }
        return json(200, preview({ chat_title: OTHER, binding_gen: GEN + 1, applied: true, queued: 2 }))
      }
      previews += 1
      if (previews === 1) return undefined
      return json(200, preview({ chat_title: OTHER, binding_gen: GEN + 1 }))
    }
    const { onPosted, onTeamChatChanged } = renderButton()
    fireEvent.click(postButton())
    expect(within(await dialog()).getByText(`Post the ${CYCLE} report to ${TITLE}?`)).toBeInTheDocument()
    fireEvent.click(okButton('Post 2 messages'))
    await expectToast('The team chat changed since the preview. Review it again.')

    // The fresh preview names the chat the post would now go to; the page's Team chat line refetches.
    const modal = within(screen.getByRole('dialog'))
    expect(await modal.findByText(`Post the ${CYCLE} report to ${OTHER}?`)).toBeInTheDocument()
    expect(onTeamChatChanged).toHaveBeenCalledTimes(1)
    expect(onPosted).not.toHaveBeenCalled()
    expect(posts().filter((r) => !r.body?.confirm).map((r) => r.body)).toEqual([{ cycle: CYCLE }, { cycle: CYCLE }])

    // Nothing is posted until a new press, and that press carries the new binding_gen.
    expect(confirms()).toHaveLength(1)
    await waitFor(() => expect(modal.getByRole('button', { name: 'Post 2 messages' })).toBeEnabled())
    fireEvent.click(modal.getByRole('button', { name: 'Post 2 messages' }))
    await expectToast(`Report sent to ${OTHER}. It arrives in a few seconds.`)
    expect(confirms().map((r) => r.body?.binding_gen)).toEqual([GEN, GEN + 1])
  })

  it('after 409 report_changed, OK stays off until the new preview replaces the stale one', async () => {
    let refresh: (r: Response) => void = () => {}
    let previews = 0
    onPost = (body) => {
      if (body?.confirm) return json(409, { detail: 'The report changed.', code: 'report_changed' })
      previews += 1
      if (previews === 1) return undefined
      return new Promise<Response>((resolve) => (refresh = resolve))
    }
    renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    await expectToast('The report changed since the preview. Review it again.')
    await waitFor(() => expect(posts().filter((r) => !r.body?.confirm)).toHaveLength(2))

    // The stale preview's OK is off while the refresh is on the wire: no second 409.
    const stale = within(screen.getByRole('dialog')).getByRole('button', { name: 'Post 2 messages' })
    await waitFor(() => expect(stale).toBeDisabled())
    fireEvent.click(stale)
    expect(confirms()).toHaveLength(1)

    refresh(json(200, preview({ text_sha256: 'b'.repeat(64) })))
    // The re-keyed modal is a new one, with a live OK (the stale button is gone with the old one).
    await waitFor(() =>
      expect(within(screen.getByRole('dialog')).getByRole('button', { name: 'Post 2 messages' })).toBeEnabled(),
    )
    expect(stale).not.toBeInTheDocument()
  })

  it('Cancel while the refresh after 409 report_changed is on the wire keeps the modal closed', async () => {
    let refresh: (r: Response) => void = () => {}
    let previews = 0
    onPost = (body) => {
      if (body?.confirm) return json(409, { detail: 'The report changed.', code: 'report_changed' })
      previews += 1
      if (previews === 1) return undefined
      return new Promise<Response>((resolve) => (refresh = resolve))
    }
    renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    await expectToast('The report changed since the preview. Review it again.')
    await waitFor(() => expect(posts().filter((r) => !r.body?.confirm)).toHaveLength(2))

    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
    refresh(json(200, preview({ text_sha256: 'b'.repeat(64) })))
    // Review round 3 IN-01: the late preview must not reopen a modal the lead closed.
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(confirms()).toHaveLength(1)
  })

  // AntD 6 ignores Esc, the mask and Cancel while `confirmLoading` is set, so the confirm's own
  // end decides (Contract 4: "the confirm's own end applies").
  it('Esc while the confirm is on the wire changes nothing; the post lands, closes and is reported', async () => {
    let answer: (r: Response) => void = () => {}
    onPost = (body) =>
      body?.confirm ? new Promise<Response>((resolve) => (answer = resolve)) : undefined
    const { onPosted } = renderButton()
    fireEvent.click(postButton())
    await dialog()
    fireEvent.click(okButton('Post 2 messages'))
    await waitFor(() => expect(confirms()).toHaveLength(1))
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape', code: 'Escape', keyCode: 27 })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    answer(json(200, preview({ applied: true, queued: 2 })))
    await expectToast(`Report sent to ${TITLE}. It arrives in a few seconds.`)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(onPosted).toHaveBeenCalledTimes(1)
    expect(confirms()).toHaveLength(1)
  })
})

describe('PostTeamReportButton: untrusted text', () => {
  const MARKUP = '<img src=x onerror=alert(1)>'

  it('a chat title with markup is literal text in the title, the Alert and the toast', async () => {
    const next: { confirm?: Response } = {}
    onPost = (body) => {
      if (!body?.confirm) {
        return json(200, preview({ chat_title: MARKUP, posted: null, parts: [{ text: MARKUP, chars: 28 }] }))
      }
      return next.confirm ?? json(200, preview({ chat_title: MARKUP, applied: true, queued: 1 }))
    }
    renderButton({ teamChat: { ...BOUND, chat_title: MARKUP } })
    fireEvent.click(postButton())
    const modal = within(await dialog())
    expect(modal.getByText(`Post the ${CYCLE} report to ${MARKUP}?`)).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()

    fireEvent.click(okButton('Post report'))
    await expectToast(`Report sent to ${MARKUP}. It arrives in a few seconds.`)
    expect(document.querySelector('img')).toBeNull()

    // The Already posted Alert, from a 409.
    next.confirm = json(409, {
      detail: 'x',
      code: 'already_posted',
      posted_at: POSTED_AT,
      posted_by: MARKUP,
      chat_title: MARKUP,
    })
    fireEvent.click(postButton())
    await waitFor(() => expect(posts().filter((r) => !r.body?.confirm)).toHaveLength(2))
    const again = within(await dialog())
    fireEvent.click(again.getByRole('button', { name: 'Post report' }))
    expect(await again.findByText(`This exact report is already in ${MARKUP}.`)).toBeInTheDocument()
    expect(again.getByText(new RegExp(`by ${MARKUP.replace(/[()]/g, '\\$&')}\\.`))).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})
