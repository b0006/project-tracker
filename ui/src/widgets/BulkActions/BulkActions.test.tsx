import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { assigneesForbidden, selfAssignStaleBulk, type Ticket } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { GENERIC_ERROR, rtkApi } from '@/shared/api'
import { BulkActions } from './BulkActions'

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

// The bulk request, the /auth/me reread and the member's fresh ticket read are the bar's calls;
// all are spied on. The fresh read answers nothing by default, so the rows' lists are used.
const bulkPatch = vi.fn()
const fetchMe = vi.fn()
const readFresh = vi.fn()

vi.mock('@/entities/Ticket', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/Ticket')>()),
  useBulkPatchTicketsMutation: () => [bulkPatch],
  useDeleteTicketMutation: () => [vi.fn()],
  useReadFreshTickets: () => readFresh,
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
let dispatched: ReturnType<typeof vi.spyOn>
let onClear: ReturnType<typeof vi.fn>

beforeEach(() => {
  bulkPatch.mockReset()
  fetchMe.mockReset()
  fetchMe.mockReturnValue(Promise.resolve())
  readFresh.mockReset()
  readFresh.mockResolvedValue(new Map())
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
  dispatched = vi.spyOn(store, 'dispatch')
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

describe('BulkActions: a plain member assigns or unassigns only themselves (SUBLEAD-05, UI-SPEC §6)', () => {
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
    // The request follows the fresh read; the second click started nothing.
    await waitFor(() => expect(bulkPatch).toHaveBeenCalledTimes(1))
    expect(readFresh).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(unassignMe()).toBeDisabled())
    await act(async () => settle({ updated: 2, not_found: [] }))
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(bulkPatch).toHaveBeenCalledTimes(1)
  })

  it("builds each body from the server's current list, not the row on screen (WR-02)", async () => {
    // Since the list loaded, a sub-lead put Ann (6) on B and took Bob off C.
    readFresh.mockResolvedValue(
      new Map([
        [2, { id: 2, assignees: [5, 6] }],
        [3, { id: 3, assignees: [ME] }],
      ]),
    )
    bulkPatch.mockReturnValue(ok(2))
    renderBar([A, B, C])
    fireEvent.click(assignMe())
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(readFresh).toHaveBeenCalledWith([1, 2])
    // A could not be read: its row's list is used.
    expect(bulkPatch).toHaveBeenCalledWith([
      { id: 1, assignees: [ME] },
      { id: 2, assignees: [5, 6, ME] },
    ])
    bulkPatch.mockReturnValue(ok(1))
    fireEvent.click(unassignMe())
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(2))
    expect(readFresh).toHaveBeenLastCalledWith([3])
    expect(bulkPatch).toHaveBeenLastCalledWith([{ id: 3, assignees: [] }])
  })

  it('a forbidden answer says the tickets changed, reloads them and keeps the selection', async () => {
    bulkPatch.mockReturnValue(fail(403, 'forbidden'))
    renderBar([A, B, C])
    fireEvent.click(assignMe())
    expect(await screen.findByText(selfAssignStaleBulk('en'))).toBeInTheDocument()
    // Not the role line: the member's request only ever changes the member.
    expect(screen.queryByText(assigneesForbidden('en'))).toBeNull()
    expect(screen.queryByText('Only a lead can do that.')).toBeNull()
    expect(fetchMe).not.toHaveBeenCalled()
    const invalidated = dispatched.mock.calls
      .map(([action]) => action as { type?: string; payload?: unknown })
      .filter((a) => a.type?.endsWith('/invalidateTags'))
      .flatMap((a) => a.payload as unknown[])
    expect(invalidated).toEqual(
      expect.arrayContaining([
        { type: 'Ticket', id: 1 },
        { type: 'Ticket', id: 2 },
        { type: 'TicketList', id: 'LIST' },
      ]),
    )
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

  it('a forbidden answer keeps the role line and rereads /auth/me once, no fresh read', async () => {
    bulkPatch.mockReturnValue(fail(403, 'forbidden'))
    renderBar([A, B, C], { role: 'member', can_assign: true })
    fireEvent.mouseDown(screen.getAllByRole('combobox')[1])
    const option = await waitFor(() => {
      const found = [...document.querySelectorAll('.ant-select-item-option')].find(
        (o) => o.getAttribute('title') === 'HIGH',
      )
      if (!found) throw new Error('no option HIGH')
      return found as HTMLElement
    })
    fireEvent.click(option)
    expect(await screen.findByText(assigneesForbidden('en'))).toBeInTheDocument()
    expect(screen.queryByText(selfAssignStaleBulk('en'))).toBeNull()
    expect(fetchMe).toHaveBeenCalledTimes(1)
    expect(readFresh).not.toHaveBeenCalled()
    expect(onDone).not.toHaveBeenCalled()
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

  // IN-07: the picker sends one full list when it closes, never one per chip, and a later list
  // waits for the earlier answer, so two answers cannot land out of order.
  describe('Set assignees… applies once, in order (IN-07)', () => {
    const USERS = [
      { ...SIGNED_IN, id: 5, username: 'bob', name: 'Bob' },
      { ...SIGNED_IN, id: 6, username: 'ann', name: 'Ann' },
    ]

    beforeEach(() => {
      vi.stubGlobal(
        'fetch',
        vi.fn(async (input: unknown) => {
          const url = input instanceof Request ? input.url : String(input)
          const body = new URL(url).pathname.endsWith('/users') ? USERS : []
          return new Response(JSON.stringify(body), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        }),
      )
    })

    const picker = () => screen.getAllByRole('combobox')[2]
    const pick = async (name: string) => {
      const option = await waitFor(() => {
        const found = [...document.querySelectorAll('.ant-select-item-option')].find(
          (o) => o.getAttribute('title') === name,
        )
        if (!found) throw new Error(`no option ${name}`)
        return found as HTMLElement
      })
      fireEvent.click(option)
    }
    const close = () => fireEvent.keyDown(picker(), { key: 'Escape', code: 'Escape', keyCode: 27 })

    it('picking two people sends one request with both, when the list closes', async () => {
      bulkPatch.mockReturnValue(ok(2))
      renderBar([A, B], { role: 'lead' })
      fireEvent.mouseDown(picker())
      await pick('Bob')
      await pick('Ann')
      expect(bulkPatch).not.toHaveBeenCalled()
      close()
      await waitFor(() => expect(bulkPatch).toHaveBeenCalledTimes(1))
      expect(bulkPatch).toHaveBeenCalledWith([
        { id: 1, assignees: [5, 6] },
        { id: 2, assignees: [5, 6] },
      ])
      await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    })

    it('a second list waits for the first answer', async () => {
      let release: (v: unknown) => void = () => {}
      bulkPatch
        .mockReturnValueOnce(answer(() => new Promise((r) => { release = r })))
        .mockReturnValue(ok(1))
      renderBar([A], { role: 'member', can_assign: true })
      fireEvent.mouseDown(picker())
      await pick('Bob')
      close()
      await waitFor(() => expect(bulkPatch).toHaveBeenCalledTimes(1))
      fireEvent.mouseDown(picker())
      await pick('Ann')
      close()
      // The first request is still out: the second one is held back.
      await act(async () => {})
      expect(bulkPatch).toHaveBeenCalledTimes(1)
      await act(async () => {
        release({ updated: 1, not_found: [] })
      })
      await waitFor(() => expect(bulkPatch).toHaveBeenCalledTimes(2))
      expect(bulkPatch).toHaveBeenLastCalledWith([{ id: 1, assignees: [5, 6] }])
    })
  })

  it('shows nothing with no selection', () => {
    renderBar([])
    expect(screen.queryByText('selected')).toBeNull()
    expect(screen.queryByRole('button')).toBeNull()
  })
})
