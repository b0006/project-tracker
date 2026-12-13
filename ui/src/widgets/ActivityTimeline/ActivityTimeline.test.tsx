import { configureStore } from '@reduxjs/toolkit'
import { render, screen, waitFor } from '@testing-library/react'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import type { ActivityEvent } from '@/entities/Notification'
import { rtkApi } from '@/shared/api'
import { ActivityTimeline } from './ActivityTimeline'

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

const USERS = [
  { id: 1, username: 'lena', name: 'Lena', role: 'lead', is_active: true, must_change_password: false, avatar_color: null },
]

const ev = (id: number, actor_id: number | null, kind: string, payload: Record<string, unknown>) =>
  ({ id, ticket_id: 42, ticket_key: 'UL-42', actor_id, kind, payload_json: payload, created_at: '2026-11-09T10:00:00Z' }) as ActivityEvent

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(USERS), { status: 200, headers: { 'Content-Type': 'application/json' } })),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('ActivityTimeline', () => {
  it('explains cycle moves, credits system moves to Tracker and keeps older kinds', async () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <ActivityTimeline
          events={[
            ev(1, null, 'CYCLE_CHANGE', { from: '2026-W45', to: '2026-W46', reason: 'carry_over' }),
            ev(2, 1, 'CYCLE_CHANGE', { from: null, to: '2026-W46', reason: 'auto_add' }),
            ev(3, 1, 'STATUS_CHANGE', { from: 'TODO', to: 'IN_PROGRESS' }),
          ]}
        />
      </Provider>,
    )
    expect(screen.getByText('Tracker')).toBeInTheDocument()
    expect(screen.getByText('carried it over from 2026-W45 to 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('added it to 2026-W46 on moving to IN_PROGRESS')).toBeInTheDocument()
    expect(screen.getByText('status TODO → IN_PROGRESS')).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('Lena')).toHaveLength(2))
  })
})
