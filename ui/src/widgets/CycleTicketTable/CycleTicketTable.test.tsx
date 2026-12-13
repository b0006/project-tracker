import { render, screen, within } from '@testing-library/react'
import { configureStore } from '@reduxjs/toolkit'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { rtkApi } from '@/shared/api'
import { CycleTicketTable } from './CycleTicketTable'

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

const renderTable = (props: Partial<Parameters<typeof CycleTicketTable>[0]> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <CycleTicketTable tickets={[row(1, { carry_count: 1 })]} {...props} />
      </MemoryRouter>
    </Provider>,
  )
}

// G-02-14: the geometry the browser lays out, read from the rendered <table> and <col> styles.
// In the fixed layout the width-less Title column gets the table width minus the fixed columns.
const geometry = () => {
  const table = screen.getByRole('table')
  const cols = [...table.querySelectorAll('colgroup > col')] as HTMLElement[]
  const fixed = cols.reduce((sum, c) => sum + (parseFloat(c.style.width) || 0), 0)
  return { table, cols, remainder: parseFloat(table.style.width) - fixed }
}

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

  it('shows Difficulty from the size label after Priority, and a dash without one', () => {
    renderTable({
      tickets: [row(1, { labels: ['spec:login', 'size:M'] }), row(2, { labels: ['bug'] })],
    })
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    expect(headers.indexOf('Difficulty')).toBe(headers.indexOf('Priority') + 1)
    const rowOf = (title: string) =>
      screen.getByRole('link', { name: title }).closest('tr') as HTMLElement
    expect(within(rowOf('Ticket 1')).getByText('M')).toHaveClass('ant-tag-blue')
    const cells = within(rowOf('Ticket 2')).getAllByRole('cell')
    expect(cells[headers.indexOf('Difficulty')]).toHaveTextContent('—')
  })

  it('shows Readiness after Status and before Priority, from each row readiness', () => {
    renderTable({
      tickets: [
        row(1, { title: 'Blocked one', readiness: { ready: false, blocked_by: ['UL-8'], blocks_count: 0 } }),
        row(2, { title: 'Ready one', readiness: { ready: true, blocked_by: [], blocks_count: 0 } }),
        row(3, { title: 'Done one', status: 'DONE', readiness: { ready: true, blocked_by: [], blocks_count: 2 } }),
        row(4, { title: 'Started one', status: 'IN_PROGRESS', readiness: { ready: true, blocked_by: [], blocks_count: 3 } }),
        row(5, { title: 'Old cached row' }),
      ],
    })
    expect(screen.getByRole('columnheader', { name: 'Readiness' })).toBeInTheDocument()
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    expect(headers.indexOf('Readiness')).toBe(headers.indexOf('Status') + 1)
    expect(headers.indexOf('Priority')).toBe(headers.indexOf('Readiness') + 1)
    expect(headers.indexOf('Difficulty')).toBe(headers.indexOf('Priority') + 1)
    const cellOf = (title: string) => {
      const tr = screen.getByRole('link', { name: title }).closest('tr') as HTMLElement
      return within(tr).getAllByRole('cell')[headers.indexOf('Readiness')]
    }
    expect(cellOf('Blocked one')).toHaveTextContent(/^Blocked by UL-8$/)
    expect(within(cellOf('Blocked one')).getByRole('link', { name: 'UL-8' })).toHaveAttribute(
      'href',
      '/tickets/UL-8',
    )
    expect(within(cellOf('Ready one')).getByText('Ready')).toBeInTheDocument()
    expect(cellOf('Done one')).toHaveTextContent(/^—$/)
    expect(cellOf('Started one')).toHaveTextContent(/^Blocks 3$/)
    expect(cellOf('Old cached row')).toHaveTextContent(/^—$/)
  })

  it('reserves 260px for Title: the table is 1112px wide and scrolls on narrow screens', () => {
    renderTable()
    const { table, cols, remainder } = geometry()
    // 260 Title + Key 96, Status 128, Readiness 200, Priority 104, Difficulty 104, Assignees 220.
    expect(table).toHaveStyle({ tableLayout: 'fixed', width: '1112px' })
    expect(remainder).toBe(260)
    expect(cols[1].style.width).toBe('')
  })

  it('in Plan mode the Remove column widens the table to 1224px and Title still keeps 260px', () => {
    renderTable({ onToggleRemove: vi.fn() })
    const { table, cols, remainder } = geometry()
    expect(table).toHaveStyle({ tableLayout: 'fixed', width: '1224px' })
    expect(remainder).toBe(260)
    expect(cols[1].style.width).toBe('')
  })

  it('the title cell wraps, so the badges and "Will remove" drop under the title', () => {
    renderTable({ onToggleRemove: vi.fn(), planRemove: ['UL-1'] })
    const link = screen.getByRole('link', { name: 'Ticket 1' })
    expect(link).toHaveAttribute('title', 'Ticket 1')
    expect(link.parentElement).toHaveClass('ant-flex-wrap-wrap')
    expect(within(link.parentElement as HTMLElement).getByText('Will remove')).toBeInTheDocument()
    expect(within(link.parentElement as HTMLElement).getByLabelText('Carried over 1 time')).toBeInTheDocument()
  })
})
