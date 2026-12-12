import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { Ticket } from '@/entities/Ticket'
import { rtkApi } from '@/shared/api'
import { TicketList } from './TicketList'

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

// A GitHub tag by the text a screen reader reads (its visually hidden meaning, ui1 WR-03).
const tagNamed = (scope: Pick<typeof screen, 'getByText'>, name: string) =>
  scope.getByText(name, { selector: '[data-visually-hidden]' }).closest('.ant-tag') as HTMLElement

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const ticket = (id: number, over: Partial<Ticket> = {}): Ticket =>
  ({
    id,
    key: `UL-${id}`,
    title: `Ticket ${id}`,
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
    cycle_key: '2026-W46',
    added_mid_cycle: false,
    carry_count: 0,
    ...over,
  }) as Ticket

const renderList = (tickets: Ticket[], emptyText?: string, user?: Partial<User>) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  if (user) store.dispatch(setUser(user as User))
  const ui = (rows: Ticket[]) => (
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <TicketList tickets={rows} emptyText={emptyText} />
        </App>
      </MemoryRouter>
    </Provider>
  )
  const view = render(ui(tickets))
  return { rerender: (rows: Ticket[]) => view.rerender(ui(rows)), container: view.container }
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('TicketList', () => {
  it('shows the badges after the title link, and none on a plain row', () => {
    renderList([ticket(1, { added_mid_cycle: true, carry_count: 3 }), ticket(2)])
    const row1 = screen.getByRole('link', { name: 'Ticket 1' }).closest('tr') as HTMLElement
    const link = within(row1).getByRole('link', { name: 'Ticket 1' })
    const carried = within(row1).getByLabelText('Carried over 3 times')
    expect(carried).toHaveTextContent('Carried ×3')
    expect(within(row1).getByLabelText('Added mid-cycle')).toBeInTheDocument()
    expect(link.compareDocumentPosition(carried) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const row2 = screen.getByRole('link', { name: 'Ticket 2' }).closest('tr') as HTMLElement
    expect(within(row2).queryByText('Mid-cycle')).not.toBeInTheDocument()
    expect(within(row2).queryByText(/Carried/)).not.toBeInTheDocument()
  })

  it('bulk actions only ever act on rows that are on screen (WR-GAP-01)', () => {
    const { rerender } = renderList([ticket(1), ticket(2)])
    const row = screen.getByText('Ticket 1').closest('tr') as HTMLElement
    fireEvent.click(within(row).getByRole('checkbox'))
    expect(screen.getByText('selected')).toBeInTheDocument()
    // The query changed (or failed): the rows are gone, so is the selection.
    rerender([])
    expect(screen.queryByText('selected')).not.toBeInTheDocument()
    rerender([ticket(3)])
    expect(screen.queryByText('selected')).not.toBeInTheDocument()
    expect(within(screen.getByText('Ticket 3').closest('tr') as HTMLElement).getByRole('checkbox')).not.toBeChecked()
  })

  it("the bulk bar gets the selected visible rows with their assignees (SUBLEAD-05)", () => {
    // Max (id 4), a plain member, is on ticket 1 only.
    const { rerender } = renderList([ticket(1, { assignees: [4] }), ticket(2, { assignees: [5] })], undefined, {
      id: 4,
      username: 'max',
      name: 'Max',
      role: 'member',
      can_assign: false,
      is_active: true,
      must_change_password: false,
    })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select UL-1' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select UL-2' }))
    expect(screen.getByRole('button', { name: 'Assign me to 1 selected ticket' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Unassign me from 1 selected ticket' })).toBeEnabled()
    // Ticket 1 left the screen: the bar counts only what is still visible (WR-GAP-01).
    rerender([ticket(2, { assignees: [5] })])
    expect(screen.getByRole('button', { name: 'Unassign me from 0 selected tickets' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Assign me to 1 selected ticket' })).toBeEnabled()
  })

  it('names every bulk-selection checkbox after its ticket (G-02-18)', () => {
    renderList([ticket(1), ticket(2)])
    const select1 = screen.getByRole('checkbox', { name: 'Select UL-1' })
    expect(screen.getByRole('checkbox', { name: 'Select UL-2' })).toBeInTheDocument()
    fireEvent.click(select1)
    expect(select1).toBeChecked()
    const boxes = within(screen.getByRole('table')).getAllByRole('checkbox')
    expect(boxes).toHaveLength(3)
    for (const box of boxes) expect(box).toHaveAccessibleName()
  })

  it('the Title cell shows the PR badge after the ticket badges; a row without pr shows none (U9)', () => {
    renderList([
      ticket(1, {
        carry_count: 1,
        pr: { count: 1, state: 'merged', review: 'approved', ci: 'success' },
      }),
      ticket(2),
    ])
    const row1 = screen.getByRole('link', { name: 'Ticket 1' }).closest('tr') as HTMLElement
    const pr = tagNamed(within(row1), 'Pull request: merged')
    expect(pr).toHaveTextContent('Merged')
    const carried = within(row1).getByLabelText('Carried over 1 time')
    expect(carried.compareDocumentPosition(pr) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const row2 = screen.getByRole('link', { name: 'Ticket 2' }).closest('tr') as HTMLElement
    expect(within(row2).queryByLabelText(/^Pull request/)).not.toBeInTheDocument()
  })

  it('scrolls sideways inside its own box, so a 320 px page never does (08-UAT seen in passing)', () => {
    const { container } = renderList([ticket(1)])
    const table = container.querySelector('.ant-table-content table') as HTMLElement
    // The table keeps its columns' width (wider than a phone) and fills wider screens; its own
    // wrapper scrolls, not the page.
    expect(table.style.width).toMatch(/^\d+px$/)
    expect(parseInt(table.style.width, 10)).toBeGreaterThan(320)
    expect(table).toHaveStyle({ minWidth: '100%' })
    expect(table.parentElement).toHaveStyle({ overflowX: 'auto' })
  })

  it('uses the emptyText it is given', () => {
    renderList([], "No tickets in this week's cycle match these filters.")
    expect(screen.getByText("No tickets in this week's cycle match these filters.")).toBeInTheDocument()
  })
})
