import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { assigneesForbidden } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CreateTicketModal } from './CreateTicketModal'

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

// AntD's Select and Modal measure themselves; jsdom has no ResizeObserver.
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

const fetchMock = vi.fn()
const posts: Record<string, unknown>[] = []
const meGets: string[] = []
let createReply: { status: number; body: unknown }

beforeEach(() => {
  fetchMock.mockReset()
  posts.length = 0
  meGets.length = 0
  createReply = { status: 201, body: { id: 43, key: 'UL-43' } }
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (path === '/tickets' && req.method === 'POST') {
      posts.push(await req.clone().json())
      return json(createReply.status, createReply.body)
    }
    if (path === '/auth/me') {
      meGets.push(path)
      return json(200, { ...SIGNED_IN, can_assign: false })
    }
    if (path === '/users') {
      return json(200, [{ id: 5, username: 'bob', name: 'Bob', role: 'member', is_active: true }])
    }
    return json(200, [])
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

// The signed-in user: Max (id 4), a plain member unless a test says otherwise.
const SIGNED_IN = {
  id: 4,
  username: 'max',
  name: 'Max',
  role: 'member',
  can_assign: false,
  is_active: true,
  must_change_password: false,
  avatar_color: null,
}

const setup = (
  initial: { open: boolean; defaultTitle?: string },
  user: Partial<User> = {},
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...SIGNED_IN, ...user } as User))
  const ui = (props: { open: boolean; defaultTitle?: string }) => (
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <CreateTicketModal open={props.open} defaultTitle={props.defaultTitle} onClose={() => {}} />
        </App>
      </MemoryRouter>
    </Provider>
  )
  const view = render(ui(initial))
  return { rerender: (props: { open: boolean; defaultTitle?: string }) => view.rerender(ui(props)) }
}

const titleInput = () => screen.getByPlaceholderText('Short, imperative title')

describe('CreateTicketModal', () => {
  it('prefills the default title when it opens', async () => {
    setup({ open: true, defaultTitle: 'login' })
    await waitFor(() => expect(titleInput()).toHaveValue('login'))
  })

  it('a default title that changes while open keeps what the user typed (WR-UI-04)', async () => {
    const { rerender } = setup({ open: true, defaultTitle: 'foo' })
    await waitFor(() => expect(titleInput()).toHaveValue('foo'))
    fireEvent.change(titleInput(), { target: { value: 'My half-written ticket' } })
    // Quick open's plain New ticket row passes no title while the modal is still open.
    rerender({ open: true, defaultTitle: undefined })
    await waitFor(() => expect(titleInput()).toHaveValue('My half-written ticket'))
    rerender({ open: true, defaultTitle: 'bar' })
    expect(titleInput()).toHaveValue('My half-written ticket')
  })

  it('opening again starts from the defaults', async () => {
    const { rerender } = setup({ open: true, defaultTitle: 'foo' })
    await waitFor(() => expect(titleInput()).toHaveValue('foo'))
    fireEvent.change(titleInput(), { target: { value: 'draft' } })
    rerender({ open: false, defaultTitle: 'foo' })
    rerender({ open: true, defaultTitle: 'bar' })
    await waitFor(() => expect(titleInput()).toHaveValue('bar'))
  })
})

describe('CreateTicketModal: who may assign (SUBLEAD-05, UI-SPEC §4)', () => {
  const assignToMe = () => screen.getByRole('checkbox', { name: 'Assign to me' })
  const create = async (title = 'Fix login') => {
    await waitFor(() => expect(titleInput()).toBeInTheDocument())
    fireEvent.change(titleInput(), { target: { value: title } })
    fireEvent.click(screen.getByRole('button', { name: 'Create' }))
  }

  it('a plain member gets an unchecked Assign to me instead of the picker', async () => {
    setup({ open: true })
    await waitFor(() => expect(assignToMe()).not.toBeChecked())
    expect(screen.queryByRole('combobox', { name: 'Assignees' })).toBeNull()
    expect(screen.getByText('Only a lead or a sub-lead can assign other people.')).toBeInTheDocument()
  })

  it('unchecked, the ticket is created for nobody', async () => {
    setup({ open: true })
    await create()
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].assignees).toEqual([])
  })

  it('checked, the ticket is created for the member alone', async () => {
    setup({ open: true })
    await waitFor(() => expect(assignToMe()).toBeInTheDocument())
    fireEvent.click(assignToMe())
    expect(assignToMe()).toBeChecked()
    await create()
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].assignees).toEqual([4])
  })

  it.each([
    ['a sub-lead', { role: 'member', can_assign: true }],
    ['a lead', { role: 'lead', can_assign: false }],
  ] as const)('%s keeps the Assignees picker and gets no checkbox', async (_, user) => {
    setup({ open: true }, user)
    expect(await screen.findByRole('combobox', { name: 'Assignees' })).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: 'Assign to me' })).toBeNull()
    await create()
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].assignees).toEqual([])
  })

  it('a forbidden answer says why, rereads /auth/me once and keeps the form open', async () => {
    createReply = { status: 403, body: { detail: 'no', code: 'forbidden' } }
    setup({ open: true }, { role: 'member', can_assign: true })
    await create('Keep me')
    expect(await screen.findByText(assigneesForbidden('en'))).toBeInTheDocument()
    expect(screen.queryByText('Only a lead can do that.')).toBeNull()
    await waitFor(() => expect(meGets).toHaveLength(1))
    expect(titleInput()).toHaveValue('Keep me')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    // The refetched flag is off: the picker turns into the member's checkbox.
    await waitFor(() => expect(assignToMe()).toBeInTheDocument())
    expect(meGets).toHaveLength(1)
  })

  it('another failure keeps the mapped copy', async () => {
    createReply = { status: 500, body: { detail: 'boom', code: 'internal_error' } }
    setup({ open: true })
    await create()
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(await screen.findByText(/Something went wrong/)).toBeInTheDocument()
    expect(meGets).toHaveLength(0)
  })
})
