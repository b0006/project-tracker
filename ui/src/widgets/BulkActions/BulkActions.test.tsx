import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ASSIGNEES_FORBIDDEN, type Ticket } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { GENERIC_ERROR, rtkApi } from '@/shared/api'
import { BulkActions } from './BulkActions'

// The bulk request and the /auth/me reread are the bar's two calls; both are spied on.
const bulkPatch = vi.fn()
const fetchMe = vi.fn()

vi.mock('@/entities/Ticket', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/Ticket')>()),
  useBulkPatchTicketsMutation: () => [bulkPatch],
  useDeleteTicketMutation: () => [vi.fn()],
}))

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  useLazyMeQuery: () => [fetchMe],
}))

// AntD's Select and Tooltip measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

// The member signed in is Max (id 4); Bob is id 5.
const ME = 4
const SIGNED_IN = {
  id: ME,
  username: 'max',
  name: 'Max',
  role: 'member',
  can_assign: false,
  is_active: true,
  must_change_password: false,
  avatar_color: null,
}

type Row = Pick<Ticket, 'id' | 'assignees'>

/** A bulk answer, built when the bar unwraps it (so a refusal is never an unhandled rejection). */
const answer = (result: () => Promise<unknown>) => ({ unwrap: result })
const ok = (updated: number) => answer(() => Promise.resolve({ updated, not_found: [] }))
const fail = (status: number, code: string) =>
  answer(() => Promise.reject({ status, data: { detail: 'no', code } }))

let onDone: ReturnType<typeof vi.fn>
let onClear: ReturnType<typeof vi.fn>

beforeEach(() => {
  bulkPatch.mockReset()
  fetchMe.mockReset()
  fetchMe.mockReturnValue(Promise.resolve())
  onDone = vi.fn()
  onClear = vi.fn()
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

const renderBar = (tickets: Row[], user: Partial<User> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser({ ...SIGNED_IN, ...user } as User))
  return render(
    <Provider store={store}>
      <App>
        <BulkActions tickets={tickets} onClear={onClear} onDone={onDone} />
      </App>
    </Provider>,
  )
}

const assignMe = () => screen.getByRole('button', { name: /^Assign me to/ })
const unassignMe = () => screen.getByRole('button', { name: /^Unassign me from/ })

// A: nobody, B: Bob, C: me.
const A: Row = { id: 1, assignees: [] }
const B: Row = { id: 2, assignees: [5] }
const C: Row = { id: 3, assignees: [5, ME] }

describe('BulkActions: a plain member assigns or unassigns only themselves (ROLE-SUB-05, UI-SPEC §6)', () => {
  it('gets Assign me and Unassign me in place of the assignee picker', () => {
    renderBar([A, B, C])
    expect(assignMe()).toHaveAccessibleName('Assign me to 2 selected tickets')
    expect(unassignMe()).toHaveAccessibleName('Unassign me from 1 selected ticket')
    expect(assignMe()).toHaveTextContent('Assign me')
    expect(unassignMe()).toHaveTextContent('Unassign me')
    // Set status… and Set priority… only.
    expect(screen.getAllByRole('combobox')).toHaveLength(2)
    expect(screen.queryByText('Set assignees…')).toBeNull()
  })

  it('Assign me sends one request with only the tickets they are not on, each with its own list', async () => {
    bulkPatch.mockReturnValue(ok(2))
    renderBar([A, B, C])
    fireEvent.click(assignMe())
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(bulkPatch).toHaveBeenCalledTimes(1)
    expect(bulkPatch).toHaveBeenCalledWith([
      { id: 1, assignees: [ME] },
      { id: 2, assignees: [5, ME] },
    ])
    expect(await screen.findByText('Assigned you to 2 tickets.')).toBeInTheDocument()
  })

  it('Unassign me sends only the tickets they are on, each without them', async () => {
    bulkPatch.mockReturnValue(ok(1))
    renderBar([A, B, C])
    fireEvent.click(unassignMe())
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(bulkPatch).toHaveBeenCalledWith([{ id: 3, assignees: [5] }])
    expect(await screen.findByText('Unassigned you from 1 ticket.')).toBeInTheDocument()
  })

  it('Assign me is disabled with its reason when they are on every selected ticket', async () => {
    renderBar([C, { id: 4, assignees: [ME] }])
    expect(assignMe()).toBeDisabled()
    expect(assignMe()).toHaveAccessibleName('Assign me to 0 selected tickets')
    expect(unassignMe()).toBeEnabled()
    fireEvent.mouseEnter(assignMe().parentElement as HTMLElement)
    expect(await screen.findByText("You're already on all the selected tickets.")).toBeInTheDocument()
    fireEvent.click(assignMe())
    expect(bulkPatch).not.toHaveBeenCalled()
  })

  it('Unassign me is disabled with its reason when they are on none of them', async () => {
    renderBar([A, B])
    expect(unassignMe()).toBeDisabled()
    expect(assignMe()).toBeEnabled()
    fireEvent.mouseEnter(unassignMe().parentElement as HTMLElement)
    expect(await screen.findByText("You're not on any of the selected tickets.")).toBeInTheDocument()
  })

  it('a double click sends one request; both buttons wait while it runs', async () => {
    let settle: (v: unknown) => void = () => {}
    const held = new Promise((r) => (settle = r))
    bulkPatch.mockReturnValue(answer(() => held))
    renderBar([A, B, C])
    fireEvent.click(assignMe())
    fireEvent.click(assignMe())
    expect(bulkPatch).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(unassignMe()).toBeDisabled())
    await act(async () => settle({ updated: 2, not_found: [] }))
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(bulkPatch).toHaveBeenCalledTimes(1)
  })

  it('a forbidden answer says why, rereads /auth/me once and keeps the selection', async () => {
    bulkPatch.mockReturnValue(fail(403, 'forbidden'))
    renderBar([A, B, C])
    fireEvent.click(assignMe())
    expect(await screen.findByText(ASSIGNEES_FORBIDDEN)).toBeInTheDocument()
    expect(screen.queryByText('Only a lead can do that.')).toBeNull()
    expect(fetchMe).toHaveBeenCalledTimes(1)
    expect(onDone).not.toHaveBeenCalled()
    expect(onClear).not.toHaveBeenCalled()
    // The bar is still there for another try.
    expect(assignMe()).toBeEnabled()
  })

  it('a failed status patch now says so and keeps the selection', async () => {
    bulkPatch.mockReturnValue(fail(500, 'internal_error'))
    renderBar([A, B])
    fireEvent.mouseDown(screen.getAllByRole('combobox')[0])
    const option = await waitFor(() => {
      const found = [...document.querySelectorAll('.ant-select-item-option')].find(
        (o) => o.getAttribute('title') === 'DONE',
      )
      if (!found) throw new Error('no option DONE')
      return found as HTMLElement
    })
    fireEvent.click(option)
    expect(await screen.findByText(GENERIC_ERROR)).toBeInTheDocument()
    expect(bulkPatch).toHaveBeenCalledWith([
      { id: 1, status: 'DONE' },
      { id: 2, status: 'DONE' },
    ])
    expect(onDone).not.toHaveBeenCalled()
    expect(fetchMe).not.toHaveBeenCalled()
  })
})

describe('BulkActions: leads and sub-leads keep Set assignees…', () => {
  it.each([
    ['a lead', { role: 'lead' }],
    ['a sub-lead', { role: 'member', can_assign: true }],
  ] as const)('%s gets the picker and no member buttons', (_, user) => {
    renderBar([A, B, C], user)
    expect(screen.getAllByRole('combobox')).toHaveLength(3)
    expect(screen.getByText('Set assignees…')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Assign me|Unassign me/ })).toBeNull()
  })

  it('a successful status patch keeps the Updated toast and clears through onDone', async () => {
    bulkPatch.mockReturnValue(ok(3))
    renderBar([A, B, C], { role: 'lead' })
    fireEvent.mouseDown(screen.getAllByRole('combobox')[1])
    const option = await waitFor(() => {
      const found = [...document.querySelectorAll('.ant-select-item-option')].find(
        (o) => o.getAttribute('title') === 'HIGH',
      )
      if (!found) throw new Error('no option HIGH')
      return found as HTMLElement
    })
    fireEvent.click(option)
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Updated 3 tickets')).toBeInTheDocument()
  })

  it('shows nothing with no selection', () => {
    renderBar([])
    expect(screen.queryByText('selected')).toBeNull()
    expect(screen.queryByRole('button')).toBeNull()
  })
})
