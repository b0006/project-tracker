import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { IssueApiTokenModal } from './IssueModal'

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

const RAW = 'skut_RAW-API-TOKEN-VALUE'

// AntD's TextArea measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

describe('IssueApiTokenModal against the real store (WR-UI-05)', () => {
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

  it('shows the raw token once without keeping it in the RTK mutation cache', async () => {
    fetchMock.mockImplementation(async (req: Request) =>
      req.method === 'POST'
        ? new Response(JSON.stringify({ id: 1, name: 'laptop', token: RAW, prefix: 'skut_RAW' }), {
            status: 201,
            headers: { 'Content-Type': 'application/json' },
          })
        : new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }),
    )
    const store = configureStore({
      reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <App>
          <IssueApiTokenModal open onClose={() => {}} />
        </App>
      </Provider>,
    )
    fireEvent.change(screen.getByPlaceholderText('Token name'), { target: { value: 'laptop' } })
    fireEvent.click(screen.getByRole('button', { name: 'Issue' }))
    expect(await screen.findByDisplayValue(RAW)).toBeInTheDocument()
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(RAW))
  })
})
