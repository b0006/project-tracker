import type { ReactNode } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DocComment } from '@/entities/Doc'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { DocCommentForm, DocCommentItem } from './DocComments'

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
      json(422, { detail: 'A comment is 1 to 100,000 characters.', code: 'invalid_comment' })
    renderWith(<DocCommentForm pageId={12} />)
    fireEvent.change(screen.getByPlaceholderText(PLACEHOLDER), { target: { value: 'Hi' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(await screen.findByText("Couldn't save the comment. Try again.")).toBeInTheDocument()
    expect(screen.queryByText(/100,000/)).toBeNull()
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
