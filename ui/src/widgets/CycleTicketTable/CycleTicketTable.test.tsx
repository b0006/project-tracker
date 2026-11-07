import { render, screen, within } from '@testing-library/react'
import { configureStore } from '@reduxjs/toolkit'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { rtkApi } from '@/shared/api'
import { CycleTicketTable } from './CycleTicketTable'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const row = (id: number, over: Record<string, unknown> = {}) => ({
  id,
  key: `UL-${id}`,
  title: `Ticket ${id}`,
  status: 'TODO',
  priority: 'MEDIUM',
  assignees: [],
  cycle_key: '2026-W46',
  added_mid_cycle: false,
  carry_count: 0,
  ...over,
})

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('CycleTicketTable', () => {
  it('shows the Mid-cycle and Carried badges after the title link', () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          <CycleTicketTable
            tickets={[row(1, { added_mid_cycle: true }), row(2, { carry_count: 1 }), row(3)]}
          />
        </MemoryRouter>
      </Provider>,
    )
    const rowOf = (title: string) =>
      screen.getByRole('link', { name: title }).closest('tr') as HTMLElement
    expect(within(rowOf('Ticket 1')).getByLabelText('Added mid-cycle')).toHaveTextContent('Mid-cycle')
    expect(within(rowOf('Ticket 2')).getByLabelText('Carried over 1 time')).toHaveTextContent(
      'Carried ×1',
    )
    expect(within(rowOf('Ticket 3')).queryByText(/Mid-cycle|Carried/)).not.toBeInTheDocument()
  })
})
