import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CreateMissingDraftsButton } from './CreateMissingDraftsButton'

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

// AntD's Tooltip measures itself; jsdom has no ResizeObserver.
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
const posts = () =>
  fetchMock.mock.calls.filter(([input]) => {
    const req = input as Request
    return req.method === 'POST' && new URL(req.url).pathname.endsWith('/reports/team/drafts')
  })

const renderButton = (disabled = false, cycle = 'previous') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <App>
        <CreateMissingDraftsButton cycle={cycle} disabled={disabled} />
      </App>
    </Provider>,
  )
}

const button = () => screen.getByRole('button', { name: /Create missing drafts/ })

describe('CreateMissingDraftsButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('sends one POST with the cycle on a double click and toasts the count', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (release = resolve)))
    renderButton()
    fireEvent.click(button())
    fireEvent.click(button())
    await waitFor(() => expect(posts()).toHaveLength(1))
    const body = await (posts()[0][0] as Request).clone().json()
    expect(body).toEqual({ cycle: 'previous' })
    release(json(200, { created: 2 }))
    expect(await screen.findByText('Created drafts for 2 people.')).toBeInTheDocument()
    expect(posts()).toHaveLength(1)
  })

  it('says everyone already had a draft when it created none', async () => {
    fetchMock.mockResolvedValue(json(200, { created: 0 }))
    renderButton()
    fireEvent.click(button())
    expect(await screen.findByText('Everyone already had a draft.')).toBeInTheDocument()
  })

  it('says 1 person in the singular', async () => {
    fetchMock.mockResolvedValue(json(200, { created: 1 }))
    renderButton()
    fireEvent.click(button())
    expect(await screen.findByText('Created drafts for 1 person.')).toBeInTheDocument()
  })

  it('maps a server error to its copy', async () => {
    fetchMock.mockResolvedValue(json(409, { detail: 'x', code: 'cycle_read_only' }))
    renderButton()
    fireEvent.click(button())
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(await screen.findByText("Past cycles can't be changed.")).toBeInTheDocument()
  })

  it('is disabled with the reason and sends nothing', async () => {
    renderButton(true)
    expect(button()).toBeDisabled()
    fireEvent.click(button())
    expect(posts()).toHaveLength(0)
    fireEvent.mouseEnter(button().parentElement as HTMLElement)
    expect(await screen.findByText('Everyone missing already has a draft.')).toBeInTheDocument()
  })
})
