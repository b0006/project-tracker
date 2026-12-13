import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { useGetTicketQuery } from '@/entities/Ticket'
import { useGetTzItemQuery, useListTzItemsQuery, type TzItemRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import { AcceptSuggestionButton, TzStatusSelect } from './index'

// The Select, the button and their toasts read the language context; English keeps the assertions.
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

// AntD's Select and Tooltip measure themselves; jsdom has no ResizeObserver.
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
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.trunc(Date.now() / 1000) + 3600 })}.sig`
}

const itemRow = (over: Partial<TzItemRow> = {}): TzItemRow => ({
  code: 'TZ-CHAT-03',
  section: 'CHAT',
  section_title: 'Командное общение',
  text: 'Отправка сообщений в канал с упоминаниями',
  optional: false,
  required: true,
  spec_line: 42,
  status: 'NOT_STARTED',
  suggested_status: 'NOT_STARTED',
  suggestion_differs: false,
  status_set_at: null,
  tickets: [],
  ...over,
})

const lead = {
  id: 1,
  username: 'lead',
  name: 'Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

type Write = { method: string; path: string; body: unknown }
type Reply = { status: number; body?: unknown } | 'pending'

const fetchMock = vi.fn()
let gets: string[] = []
/** GET /tickets/{id} of the two open ticket pages, apart from the item's own reads. */
let ticketGets: string[] = []
let writes: Write[] = []

beforeEach(() => {
  fetchMock.mockReset()
  gets = []
  ticketGets = []
  writes = []
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

// Reads `currentData` like the Items card's single view: the row the server has now. The pending
// state is shared through the parent, as on an item row.
const Harness = ({ code }: { code: string }) => {
  const { currentData: item } = useGetTzItemQuery({ code })
  // Two open ticket pages: UL-7 links the item, UL-8 does not.
  useGetTicketQuery(7)
  useGetTicketQuery(8)
  const [pending, setPending] = useState(false)
  if (!item) return null
  return (
    <>
      <TzStatusSelect item={item} disabled={pending} onPendingChange={setPending} />
      <AcceptSuggestionButton item={item} disabled={pending} onPendingChange={setPending} />
      <output aria-label="server status">{item.status}</output>
    </>
  )
}

/**
 * `rows` answer GET /tz/items/{code} in turn (the last repeats); `write` answers the PATCH, in
 * turn when it is a list (the last repeats). A 200 PATCH answers the next row.
 */
const renderHarness = (
  rows: TzItemRow | (TzItemRow | 'pending')[],
  write: Reply | Reply[] = { status: 200 },
) => {
  const queue = Array.isArray(rows) ? [...rows] : [rows]
  const writeQueue = Array.isArray(write) ? [...write] : [write]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(lead))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'GET' && path.startsWith('/tickets/')) {
      ticketGets.push(path)
      return json(200, { id: Number(path.split('/')[2]) })
    }
    if (req.method === 'GET') {
      gets.push(path)
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      return json(200, reply)
    }
    const text = await req.clone().text()
    writes.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    const reply = writeQueue.length > 1 ? writeQueue.shift()! : writeQueue[0]
    if (reply === 'pending') return new Promise<Response>(() => {})
    return json(reply.status, reply.body ?? queue[0])
  })
  const first = (Array.isArray(rows) ? rows[0] : rows) as TzItemRow
  const rendered = render(
    <Provider store={store}>
      <App>
        <Harness code={first.code} />
      </App>
    </Provider>,
  )
  return { ...rendered, store }
}

const statusSelect = (code = 'TZ-CHAT-03') =>
  screen.findByRole('combobox', { name: `Status of ${code}` })

const pickStatus = async (label: string, code?: string) => {
  fireEvent.mouseDown(await statusSelect(code))
  const option = await waitFor(() => {
    const found = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.textContent === label,
    )
    expect(found).toBeDefined()
    return found as HTMLElement
  })
  fireEvent.click(option)
}

// The selected label renders inside the Select's root; the options live in a portal.
const shownStatus = (code = 'TZ-CHAT-03') =>
  screen.queryByRole('combobox', { name: `Status of ${code}` })?.closest('.ant-select')
    ?.textContent

const selectRoot = (code = 'TZ-CHAT-03') =>
  screen.getByRole('combobox', { name: `Status of ${code}` }).closest('.ant-select') as HTMLElement

describe('TzStatusSelect', () => {
  it('names its code, is 160px wide and offers the four statuses in order', async () => {
    renderHarness(itemRow())
    fireEvent.mouseDown(await statusSelect())
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent),
      ).toEqual(['Not started', 'In progress', 'Done', 'Dropped']),
    )
    expect(shownStatus()).toBe('Not started')
    expect(selectRoot().style.width).toBe('160px')
  })

  it('PATCHes {status} at once, toasts the change and shows the refetched status', async () => {
    renderHarness([itemRow(), itemRow({ status: 'IN_PROGRESS' })])
    await pickStatus('In progress')
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0]).toEqual({
      method: 'PATCH',
      path: '/tz/items/TZ-CHAT-03',
      body: { status: 'IN_PROGRESS' },
    })
    expect(await screen.findByText('TZ-CHAT-03 is now In progress.')).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('IN_PROGRESS'),
    )
    expect(shownStatus()).toBe('In progress')
    // The PATCH invalidates the item lists: the row was fetched again.
    expect(gets).toEqual(['/tz/items/TZ-CHAT-03', '/tz/items/TZ-CHAT-03'])
  })

  it('shows the status being sent, loading and disabled, while the PATCH runs', async () => {
    renderHarness(itemRow(), 'pending')
    await pickStatus('Done')
    await waitFor(() => expect(writes).toHaveLength(1))
    await waitFor(() => expect(selectRoot()).toHaveClass('ant-select-disabled'))
    expect(shownStatus()).toBe('Done')
    expect(selectRoot().querySelector('.ant-select-arrow-loading, .anticon-loading')).not.toBeNull()
    expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('NOT_STARTED')
  })
})

describe("TzStatusSelect: the server's status after the PATCH (IN-01)", () => {
  it('shows the PATCH answer at once, before the refetch lands', async () => {
    const sent = itemRow({ status: 'DONE', status_set_at: '2026-11-09T10:00:00Z' })
    renderHarness([itemRow(), 'pending'], { status: 200, body: sent })
    await pickStatus('Done')
    expect(await screen.findByText('TZ-CHAT-03 is now Done.')).toBeInTheDocument()
    await waitFor(() => expect(gets).toHaveLength(2))
    expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('DONE')
    expect(shownStatus()).toBe('Done')
    expect(selectRoot()).not.toHaveClass('ant-select-disabled')
  })

  it('shows the old status again when someone set it back before the refetch read it', async () => {
    const sent = itemRow({ status: 'DONE', status_set_at: '2026-11-09T10:00:00Z' })
    const reverted = itemRow({ status: 'NOT_STARTED', status_set_at: '2026-11-09T10:00:05Z' })
    renderHarness([itemRow(), reverted], { status: 200, body: sent })
    await pickStatus('Done')
    expect(await screen.findByText('TZ-CHAT-03 is now Done.')).toBeInTheDocument()
    await waitFor(() => expect(gets).toHaveLength(2))
    await waitFor(() =>
      expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('NOT_STARTED'),
    )
    expect(shownStatus()).toBe('Not started')
  })
})

describe('TzStatusSelect: a read already in flight when the answer arrived (R2 IN-02)', () => {
  it('keeps the newer answer when a refetch read before that change lands after it', async () => {
    const { store } = renderHarness(itemRow())
    await statusSelect()
    // From here every read of the item answers what the server held when it arrived, once it is
    // released, as on a slow link.
    let server = itemRow()
    const held: (() => void)[] = []
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (path.startsWith('/tickets/')) return json(200, { id: Number(path.split('/')[2]) })
      if (req.method === 'PATCH') {
        const body = (await req.clone().json()) as { status: TzItemRow['status'] }
        writes.push({ method: 'PATCH', path, body })
        server = { ...server, status: body.status }
        return json(200, server)
      }
      gets.push(path)
      const answer = server
      await new Promise<void>((r) => held.push(r))
      return json(200, answer)
    })
    try {
      await pickStatus('In progress')
      // The first change's refetch reads IN_PROGRESS and is held.
      await waitFor(() => expect(held).toHaveLength(1))
      await waitFor(() => expect(selectRoot()).not.toHaveClass('ant-select-disabled'))
      await pickStatus('Done')
      await waitFor(() => expect(writes).toHaveLength(2))
      await waitFor(() =>
        expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('DONE'),
      )
      // That refetch lands with IN_PROGRESS, read before Done; the second change's own refetch
      // (delayed until then) is held, so only the older read could change the row now.
      await act(async () => {
        held[0]()
      })
      // The next read starts only once the older one has landed in the cache (RTK's delayed
      // refetch in that same dispatch, or the write-back's fresh read right after it), so from
      // here the older read has been consumed; one more flush renders whatever it left.
      await waitFor(() => expect(held).toHaveLength(2))
      await act(async () => {})
      const cached = trackerApi.endpoints.getTzItem.select({ code: 'TZ-CHAT-03' })(store.getState())
      expect(cached.data?.status).toBe('DONE')
      expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('DONE')
      expect(shownStatus()).toBe('Done')
      expect(held).toHaveLength(2)
    } finally {
      held.forEach((r) => r())
    }
  })
})

type View = 'item' | 'list'

// A second reader of the same view mounting later, as another card on the page does.
const AlsoReads = ({ view }: { view: View }) => {
  useGetTzItemQuery({ code: 'TZ-CHAT-03' }, { skip: view !== 'item' })
  useListTzItemsQuery({}, { skip: view !== 'list' })
  return null
}

// One view of the item, the single item or the Items list. Reload is a focus refetch.
const RaceHarness = ({ view }: { view: View }) => {
  const item = useGetTzItemQuery({ code: 'TZ-CHAT-03' }, { skip: view !== 'item' })
  const list = useListTzItemsQuery({}, { skip: view !== 'list' })
  const [second, setSecond] = useState(false)
  const row = view === 'item' ? item.currentData : list.currentData?.items[0]
  if (!row) return null
  return (
    <>
      <TzStatusSelect item={row} />
      <output aria-label="server status">{row.status}</output>
      <button type="button" onClick={() => void (view === 'item' ? item : list).refetch()}>
        Reload
      </button>
      <button type="button" onClick={() => setSecond(true)}>
        Mount another reader
      </button>
      {second && <AlsoReads view={view} />}
    </>
  )
}

describe('TzStatusSelect: a fresh read after the answer goes back (R3 WR-01)', () => {
  it.each<View>(['item', 'list'])(
    "the %s view ends on a teammate lead's status read by the read the answer went back over",
    async (view) => {
      let server = itemRow()
      let hold = false
      const held: (() => void)[] = []
      const store = configureStore({
        reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
        middleware: (gDM) => gDM().concat(rtkApi.middleware),
      })
      store.dispatch(setUser(lead))
      fetchMock.mockImplementation(async (input: unknown) => {
        const req = input as Request
        const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
        if (req.method === 'PATCH') {
          const body = (await req.clone().json()) as { status: TzItemRow['status'] }
          writes.push({ method: 'PATCH', path, body })
          server = { ...server, status: body.status }
          const answer = server
          // A teammate lead sets IN_PROGRESS right after this change commits.
          server = { ...server, status: 'IN_PROGRESS' }
          return json(200, answer)
        }
        gets.push(path)
        // A held read reaches the server only when it is released.
        if (hold) await new Promise<void>((r) => held.push(r))
        return json(200, path === '/tz/items' ? { items: [server] } : server)
      })
      render(
        <Provider store={store}>
          <App>
            <RaceHarness view={view} />
          </App>
        </Provider>,
      )
      const status = () => screen.getByRole('status', { name: 'server status' })
      try {
        await statusSelect()
        expect(gets).toHaveLength(1)
        hold = true
        fireEvent.click(screen.getByRole('button', { name: 'Reload' }))
        await waitFor(() => expect(held).toHaveLength(1))
        // Its thunk is refused (the read is pending) and lowers RTK's pending counter, so the
        // change below flushes its invalidation at once, and the refetch of the view is refused.
        fireEvent.click(screen.getByRole('button', { name: 'Mount another reader' }))
        await pickStatus('Done')
        expect(await screen.findByText('TZ-CHAT-03 is now Done.')).toBeInTheDocument()
        expect(status()).toHaveTextContent('DONE')
        expect(gets).toHaveLength(2)
        // The read lands with IN_PROGRESS; the answer (DONE) goes back over it, and the view is
        // read once more: it ends on the server's status.
        hold = false
        held[0]()
        await waitFor(() => expect(status()).toHaveTextContent('IN_PROGRESS'))
        expect(gets).toHaveLength(3)
        await act(async () => {})
        expect(gets).toHaveLength(3)
        expect(status()).toHaveTextContent('IN_PROGRESS')
      } finally {
        held.forEach((r) => r())
      }
    },
  )
})

describe('TzStatusSelect: what a change refetches (ui-core IN-01)', () => {
  it("refetches the item's tickets only", async () => {
    const linked = { tickets: [{ id: 7, key: 'UL-7', title: 'Chat', status: 'TODO' }] }
    renderHarness([itemRow(linked), itemRow({ ...linked, status: 'DONE' })])
    await statusSelect()
    await waitFor(() =>
      expect(ticketGets).toEqual(expect.arrayContaining(['/tickets/7', '/tickets/8'])),
    )
    const before = ticketGets.length
    await pickStatus('Done')
    expect(await screen.findByText('TZ-CHAT-03 is now Done.')).toBeInTheDocument()
    await waitFor(() => expect(gets).toEqual(['/tz/items/TZ-CHAT-03', '/tz/items/TZ-CHAT-03']))
    await waitFor(() => expect(ticketGets.slice(before)).toEqual(['/tickets/7']))
    await act(async () => {})
    expect(ticketGets.slice(before)).toEqual(['/tickets/7'])
  })
})

describe('TzStatusSelect: a failed change', () => {
  it.each([
    [403, 'forbidden', 'Only a lead can do that.'],
    [404, 'not_found', "That ТЗ item doesn't exist anymore. Reload the page."],
    [500, 'internal_error', "Couldn't change the status. Try again."],
  ])('a %i %s toasts its line and shows the server status again', async (status, code, line) => {
    renderHarness(itemRow(), { status, body: { detail: 'no', code } })
    await pickStatus('Done')
    expect(await screen.findByText(line)).toBeInTheDocument()
    await waitFor(() => expect(shownStatus()).toBe('Not started'))
    expect(selectRoot()).not.toHaveClass('ant-select-disabled')
  })
})

const differing = (over: Partial<TzItemRow> = {}) =>
  itemRow({ suggested_status: 'IN_PROGRESS', suggestion_differs: true, ...over })

describe('AcceptSuggestionButton', () => {
  const accept = () =>
    screen.findByRole('button', { name: 'Accept suggestion for TZ-CHAT-03: In progress' })

  it('is absent when the suggestion does not differ', async () => {
    renderHarness(itemRow({ suggested_status: 'IN_PROGRESS' }))
    await statusSelect()
    expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull()
  })

  it('names the code and the word, PATCHes the suggested status and toasts it', async () => {
    renderHarness([differing(), differing({ status: 'IN_PROGRESS', suggestion_differs: false })])
    const button = await accept()
    expect(button).toHaveTextContent('Accept suggestion')
    fireEvent.click(button)
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0]).toEqual({
      method: 'PATCH',
      path: '/tz/items/TZ-CHAT-03',
      body: { status: 'IN_PROGRESS' },
    })
    expect(await screen.findByText('TZ-CHAT-03 is now In progress.')).toBeInTheDocument()
    // The refetched row no longer differs: the button goes.
    await waitFor(() => expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull())
    expect(shownStatus()).toBe('In progress')
  })

  it('shows the accepted status in the Select and drops the button before the refetch lands (IN-02)', async () => {
    const accepted = differing({ status: 'IN_PROGRESS', suggestion_differs: false })
    renderHarness([differing(), 'pending'], { status: 200, body: accepted })
    fireEvent.click(await accept())
    expect(await screen.findByText('TZ-CHAT-03 is now In progress.')).toBeInTheDocument()
    await waitFor(() => expect(gets).toHaveLength(2))
    expect(shownStatus()).toBe('In progress')
    expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull()
    expect(selectRoot()).not.toHaveClass('ant-select-disabled')
  })

  it('shows loading and disables the Select while the PATCH runs', async () => {
    renderHarness(differing(), 'pending')
    fireEvent.click(await accept())
    await waitFor(() => expect(writes).toHaveLength(1))
    await waitFor(() => expect(selectRoot()).toHaveClass('ant-select-disabled'))
    expect(await accept()).toHaveClass('ant-btn-loading')
  })

  it('a failed Accept toasts the line and leaves the status as it was', async () => {
    renderHarness(differing(), { status: 404, body: { detail: 'no', code: 'not_found' } })
    fireEvent.click(await accept())
    expect(
      await screen.findByText("That ТЗ item doesn't exist anymore. Reload the page."),
    ).toBeInTheDocument()
    await waitFor(() => expect(selectRoot()).not.toHaveClass('ant-select-disabled'))
    expect(shownStatus()).toBe('Not started')
  })
})
