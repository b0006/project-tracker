import type { ReactNode } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DocComment } from '@/entities/Doc'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { DocCommentForm, DocCommentItem } from './DocComments'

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

const PLACEHOLDER = "Write a comment… Markdown works. Comments on docs don't notify anyone."

const docComment = (over: Partial<DocComment> = {}): DocComment => ({
  id: 5,
  page_id: 12,
  author: { id: 4, username: 'max', name: 'Max' },
  body_md: 'Is the **flow** current?',
  created_at: '2026-11-08T13:20:00Z',
  updated_at: '2026-11-08T13:20:00Z',
  edited: false,
  ...over,
})

interface Call {
  method: string
  path: string
  body: unknown
}

const fetchMock = vi.fn()
const calls: Call[] = []
type Handler = (body: unknown) => Response
let routes: Record<string, Handler> = {}

beforeEach(() => {
  fetchMock.mockReset()
  calls.length = 0
  routes = {}
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    calls.push({ method: req.method, path, body: text ? JSON.parse(text) : undefined })
    const handler = routes[`${req.method} ${path}`]
    return handler ? handler(text ? JSON.parse(text) : undefined) : json(404, { code: 'not_found' })
  })
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearAccessToken()
})

const renderWith = (ui: ReactNode, role: 'lead' | 'member' = 'member', userId = 4) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: userId,
      username: 'max',
      name: 'Max',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>{ui}</App>
      </MemoryRouter>
    </Provider>,
  )
}

const writes = () => calls.filter((c) => c.method !== 'GET')

describe('DocCommentForm', () => {
  it('uses a plain 3-row editor with the no-notify placeholder and no Attach file', () => {
    renderWith(<DocCommentForm pageId={12} />)
    const box = screen.getByPlaceholderText(PLACEHOLDER)
    expect(box.tagName).toBe('TEXTAREA')
    expect(box).toHaveAttribute('rows', '3')
    expect(screen.queryByText(/Attach file/)).toBeNull()
  })

  it('keeps Add comment disabled until the text is more than whitespace', () => {
    renderWith(<DocCommentForm pageId={12} />)
    const button = screen.getByRole('button', { name: 'Add comment' })
    expect(button).toBeDisabled()
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: '   \n ' } })
    expect(button).toBeDisabled()
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: 'Hi' } })
    expect(button).toBeEnabled()
  })

  it('posts the body, toasts Comment added and clears the form', async () => {
    routes['POST /docs/pages/12/comments'] = (body) =>
      json(201, docComment({ body_md: (body as { body_md: string }).body_md }))
    renderWith(<DocCommentForm pageId={12} />)
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), {
      target: { value: 'Is this current?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(await screen.findByText('Comment added')).toBeInTheDocument()
    expect(writes()).toEqual([
      { method: 'POST', path: '/docs/pages/12/comments', body: { body_md: 'Is this current?' } },
    ])
    expect(screen.getByPlaceholderText(PLACEHOLDER)).toHaveValue('')
  })

  it('shows the mapped copy for a known code and keeps the text', async () => {
    routes['POST /docs/pages/12/comments'] = () => json(404, { detail: 'x', code: 'not_found' })
    renderWith(<DocCommentForm pageId={12} />)
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(
      await screen.findByText("We couldn't find that. It may have been deleted."),
    ).toBeInTheDocument()
    expect(screen.getByPlaceholderText(PLACEHOLDER)).toHaveValue('Hi')
  })

  it('shows the comment fallback for an unmapped code, never the raw detail', async () => {
    routes['POST /docs/pages/12/comments'] = () =>
      json(500, { detail: 'Internal: db locked', code: 'internal_error' })
    renderWith(<DocCommentForm pageId={12} />)
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(await screen.findByText("Couldn't save the comment. Try again.")).toBeInTheDocument()
    expect(screen.queryByText(/db locked/)).toBeNull()
  })

  it('shows the invalid_comment copy from the error map, never the raw detail', async () => {
    routes['POST /docs/pages/12/comments'] = () =>
      json(422, { detail: 'A comment is 1 to 100,000 characters.', code: 'invalid_comment' })
    renderWith(<DocCommentForm pageId={12} />)
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(
      await screen.findByText('A comment needs some text, up to 100,000 characters.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('A comment is 1 to 100,000 characters.')).toBeNull()
    expect(screen.getByPlaceholderText(PLACEHOLDER)).toHaveValue('Hi')
  })
})

describe('DocCommentItem', () => {
  it('shows the author, the time and the body through Markdown', () => {
    renderWith(<DocCommentItem comment={docComment()} />)
    expect(screen.getByText('Max')).toBeInTheDocument()
    expect(screen.getByText(formatTimestamp('2026-11-08T13:20:00Z'))).toBeInTheDocument()
    expect(screen.getByText('flow').tagName).toBe('STRONG')
    expect(screen.queryByText(/· edited/)).toBeNull()
  })

  it('marks an edited comment', () => {
    renderWith(<DocCommentItem comment={docComment({ edited: true })} />)
    expect(screen.getByText(/· edited/)).toBeInTheDocument()
  })

  it('never renders raw HTML from a body or a name', async () => {
    renderWith(
      <DocCommentItem
        comment={docComment({
          body_md: 'Hi <img src=x onerror="alert(1)"> <script>alert(2)</script>',
          author: { id: 4, username: 'max', name: '<b>Max</b>' },
        })}
      />,
    )
    await waitFor(() => expect(screen.getByText('<b>Max</b>')).toBeInTheDocument())
    expect(document.querySelector('script')).toBeNull()
    expect(document.querySelector('img[onerror]')).toBeNull()
  })
})

// ── Edit and delete (Task 2) ──────────────────────────────────────────────────

const openDialogs = () =>
  screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

const LENA = { id: 1, username: 'lena', name: 'Lena' }

describe('DocCommentItem actions', () => {
  it('the author gets Edit and Delete with their tooltips', async () => {
    renderWith(<DocCommentItem comment={docComment()} />)
    const edit = screen.getByRole('button', { name: 'Edit comment by Max' })
    const del = screen.getByRole('button', { name: 'Delete comment by Max' })
    fireEvent.mouseEnter(edit)
    expect(await screen.findByText('Edit comment')).toBeInTheDocument()
    fireEvent.mouseEnter(del)
    expect(await screen.findByText('Delete comment')).toBeInTheDocument()
  })

  it("another member gets no actions on someone else's comment", () => {
    renderWith(<DocCommentItem comment={docComment({ author: LENA })} />)
    expect(screen.queryByRole('button', { name: /comment by Lena/ })).toBeNull()
  })

  it("a lead gets Delete, never Edit, on someone else's comment", () => {
    renderWith(<DocCommentItem comment={docComment({ author: LENA })} />, 'lead')
    expect(screen.getByRole('button', { name: 'Delete comment by Lena' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit comment by Lena' })).toBeNull()
  })

  it('edits inline: Save comment sends the new body and closes the editor', async () => {
    routes['PATCH /docs/comments/5'] = (body) =>
      json(200, docComment({ body_md: (body as { body_md: string }).body_md, edited: true }))
    renderWith(<DocCommentItem comment={docComment()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Edit comment by Max' }))
    const box = screen.getByDisplayValue('Is the **flow** current?')
    expect(box.tagName).toBe('TEXTAREA')
    expect(screen.queryByText(/Attach file/)).toBeNull()
    fireEvent.change(box, { target: { value: 'Fixed: the flow is current.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save comment' }))
    await waitFor(() =>
      expect(writes()).toEqual([
        {
          method: 'PATCH',
          path: '/docs/comments/5',
          body: { body_md: 'Fixed: the flow is current.' },
        },
      ]),
    )
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Save comment' })).toBeNull())
  })

  it('Keep original closes the editor and restores the text, with no request', () => {
    renderWith(<DocCommentItem comment={docComment()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Edit comment by Max' }))
    fireEvent.change(screen.getByDisplayValue('Is the **flow** current?'), {
      target: { value: 'Scratch' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Keep original' }))
    expect(screen.queryByDisplayValue('Scratch')).toBeNull()
    expect(screen.getByText('flow').tagName).toBe('STRONG')
    fireEvent.click(screen.getByRole('button', { name: 'Edit comment by Max' }))
    expect(screen.getByDisplayValue('Is the **flow** current?')).toBeInTheDocument()
    expect(writes()).toEqual([])
  })

  it('a failed save keeps the editor open and shows the mapped copy', async () => {
    routes['PATCH /docs/comments/5'] = () => json(422, { detail: 'x', code: 'invalid_comment' })
    renderWith(<DocCommentItem comment={docComment()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Edit comment by Max' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save comment' }))
    expect(
      await screen.findByText('A comment needs some text, up to 100,000 characters.'),
    ).toBeInTheDocument()
    // The editor stays open with the text (jsdom keeps the leaving loading icon in the name).
    expect(screen.getByRole('button', { name: /Save comment/ })).toBeEnabled()
    expect(screen.getByDisplayValue('Is the **flow** current?')).toBeInTheDocument()
  })

  it('the author deletes after the confirm and gets Comment deleted', async () => {
    routes['DELETE /docs/comments/5'] = () => new Response(null, { status: 204 })
    renderWith(<DocCommentItem comment={docComment()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Delete comment by Max' }))
    const [dialog] = await waitFor(() => {
      const open = openDialogs()
      expect(open).toHaveLength(1)
      return open
    })
    expect(dialog).toHaveTextContent('Delete this comment?')
    expect(dialog).toHaveTextContent("It disappears for everyone. This can't be undone.")
    const ok = within(dialog).getByRole('button', { name: 'Delete comment' })
    expect(ok.className).toContain('dangerous')
    fireEvent.click(ok)
    expect(await screen.findByText('Comment deleted')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'DELETE', path: '/docs/comments/5', body: undefined }])
  })

  it("a lead's confirm names the author, and Keep comment sends nothing", async () => {
    renderWith(<DocCommentItem comment={docComment({ author: LENA })} />, 'lead')
    fireEvent.click(screen.getByRole('button', { name: 'Delete comment by Lena' }))
    const [dialog] = await waitFor(() => {
      const open = openDialogs()
      expect(open).toHaveLength(1)
      return open
    })
    expect(dialog).toHaveTextContent("Delete Lena's comment?")
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep comment' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(writes()).toEqual([])
  })

  it('a failed delete shows the mapped copy', async () => {
    routes['DELETE /docs/comments/5'] = () => json(404, { detail: 'x', code: 'not_found' })
    renderWith(<DocCommentItem comment={docComment()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Delete comment by Max' }))
    const [dialog] = await waitFor(() => {
      const open = openDialogs()
      expect(open).toHaveLength(1)
      return open
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete comment' }))
    expect(
      await screen.findByText("We couldn't find that. It may have been deleted."),
    ).toBeInTheDocument()
  })
})
