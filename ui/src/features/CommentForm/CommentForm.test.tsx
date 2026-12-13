import { configureStore } from '@reduxjs/toolkit'
import { render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { rtkApi } from '@/shared/api'
import { CommentForm } from './CommentForm'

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

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('CommentForm', () => {
  it('uses the mentions editor with the new placeholder and the helper line', () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <App>
          <CommentForm ticketId={42} />
        </App>
      </Provider>,
    )
    const box = screen.getByPlaceholderText(
      'Write a comment… Type @ to mention someone, or paste a screenshot to upload it.',
    )
    expect(box.closest('.ant-mentions')).not.toBeNull()
    const helper = screen.getByText("@name notifies that person, even if they don't watch this ticket.")
    expect(box.getAttribute('aria-describedby')).toBe(helper.id)
  })
})
