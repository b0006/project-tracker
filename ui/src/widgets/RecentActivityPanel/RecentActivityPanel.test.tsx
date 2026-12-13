import { configureStore } from '@reduxjs/toolkit'
import { render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import type { ActivityEvent } from '@/entities/Notification'
import { rtkApi } from '@/shared/api'
import { RecentActivityPanel } from './RecentActivityPanel'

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

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('RecentActivityPanel', () => {
  it('shows the key tag and the shared CYCLE_CHANGE summary, with Tracker for a system move', () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const events = [
      {
        id: 1,
        ticket_id: 42,
        ticket_key: 'UL-42',
        actor_id: null,
        kind: 'CYCLE_CHANGE',
        payload_json: { from: '2026-W45', to: '2026-W46', reason: 'carry_over' },
        created_at: '2026-11-09T10:00:00Z',
      },
    ] as ActivityEvent[]
    render(
      <Provider store={store}>
        <MemoryRouter>
          <RecentActivityPanel title="Updates on tickets I watch" events={events} emptyText="None." />
        </MemoryRouter>
      </Provider>,
    )
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(screen.getByText('Tracker')).toBeInTheDocument()
    expect(screen.getByText('carried it over from 2026-W45 to 2026-W46')).toBeInTheDocument()
  })
})
