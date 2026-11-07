import { configureStore } from '@reduxjs/toolkit'
import { render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { TicketPage } from './TicketPage'

// AntD's Select and Typography ellipsis measure themselves; jsdom has no ResizeObserver.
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

const TICKET = {
  id: 42,
  key: 'UL-42',
  branch_name: 'feat/UL-42-fix-login',
  title: 'Fix login',
  body_md: '',
  area: 'FRONTEND',
  status: 'TODO',
  priority: 'MEDIUM',
  type: 'TASK',
  assignees: [],
  reporter_id: 1,
  labels: [],
  due_date: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  closed_at: null,
}

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const Location = () => <div data-testid="location">{useLocation().pathname}</div>

const renderAt = (path: string) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route path={RoutePaths.ticket} element={<TicketPage />} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('TicketPage /tickets/:ref', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('/tickets/42 loads the ticket, shows "UL-42 — title" and rewrites the URL to /tickets/UL-42', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, TICKET)
      return json(200, [])
    })
    renderAt('/tickets/42')

    expect(await screen.findByText('UL-42 — Fix login')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-42'))
    expect(screen.getByRole('button', { name: /Copy branch/ })).toBeInTheDocument()
    expect(screen.getByTitle('feat/UL-42-fix-login')).toBeInTheDocument()
  })

  it('/tickets/abc shows the invalid-ref copy without calling fetch', async () => {
    renderAt('/tickets/abc')
    expect(screen.getByText("There's no ticket “abc”. Ticket keys look like UL-42.")).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 20))
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('a 404 shows the not-found copy', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/7')) return json(404, { detail: 'Ticket not found', code: 'not_found' })
      return json(200, [])
    })
    renderAt('/tickets/UL-7')
    expect(await screen.findByText("UL-7 doesn't exist. It may have been deleted.")).toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-7')
  })
})
