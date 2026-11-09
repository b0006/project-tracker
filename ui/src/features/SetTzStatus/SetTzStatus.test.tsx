import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { useGetTzItemQuery, type TzItemRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TzStatusSelect } from './index'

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
let writes: Write[] = []

beforeEach(() => {
  fetchMock.mockReset()
  gets = []
  writes = []
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

// Reads `currentData` like the Items card's single view: the row the server has now.
const Harness = ({ code }: { code: string }) => {
  const { currentData: item } = useGetTzItemQuery({ code })
  if (!item) return null
  return (
    <>
      <TzStatusSelect item={item} />
      <output aria-label="server status">{item.status}</output>
    </>
  )
}

/**
 * `rows` answer GET /tz/items/{code} in turn (the last repeats); `write` answers the PATCH, in
 * turn when it is a list (the last repeats). A 200 PATCH answers the next row.
 */
const renderHarness = (rows: TzItemRow | TzItemRow[], write: Reply | Reply[] = { status: 200 }) => {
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
    if (req.method === 'GET') {
      gets.push(path)
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      return json(200, reply)
    }
    const text = await req.clone().text()
    writes.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    const reply = writeQueue.length > 1 ? writeQueue.shift()! : writeQueue[0]
    if (reply === 'pending') return new Promise<Response>(() => {})
    return json(reply.status, reply.body ?? queue[0])
  })
  const first = Array.isArray(rows) ? rows[0] : rows
  return render(
    <Provider store={store}>
      <App>
        <Harness code={first.code} />
      </App>
    </Provider>,
  )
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
