import { configureStore } from '@reduxjs/toolkit'
import { render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CommentsFeed } from './CommentsFeed'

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

const USERS = [
  { id: 1, username: 'me', name: 'Me', role: 'member', is_active: true, avatar_color: null },
  { id: 2, username: 'bob', name: 'Bob', role: 'member', is_active: true, avatar_color: null },
]
const COMMENTS = [
  { id: 10, ticket_id: 7, author_id: 1, body_md: 'mine', created_at: '2026-11-07T10:00:00Z', updated_at: '2026-11-07T10:00:00Z' },
  { id: 11, ticket_id: 7, author_id: 2, body_md: 'theirs', created_at: '2026-11-07T11:00:00Z', updated_at: '2026-11-07T11:00:00Z' },
]

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
      if (path === '/tickets/7/comments') return json(200, COMMENTS)
      if (path === '/users') return json(200, USERS)
      return json(404, { detail: 'nope', code: 'not_found' })
    }),
  )
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('CommentsFeed', () => {
  // UI-REVIEW fix 2: the icon-only Edit/Delete buttons need an accessible name.
  it('names the icon-only edit and delete buttons after the comment author', async () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    store.dispatch(setUser(USERS[0] as unknown as User))
    render(
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <CommentsFeed ticketId={7} />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    expect(await screen.findByRole('button', { name: 'Edit comment by Me' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete comment by Me' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete comment by Bob' })).toBeInTheDocument()
    // Only the author can edit.
    expect(screen.queryByRole('button', { name: 'Edit comment by Bob' })).toBeNull()
  })
})
