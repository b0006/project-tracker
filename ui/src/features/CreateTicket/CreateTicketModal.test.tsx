import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CreateTicketModal } from './CreateTicketModal'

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

beforeEach(() => {
  fetchMock.mockReset()
  fetchMock.mockImplementation(async () => json(200, []))
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const setup = (initial: { open: boolean; defaultTitle?: string }) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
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
