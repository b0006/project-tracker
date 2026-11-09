import { configureStore } from '@reduxjs/toolkit'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTicketQuery } from '@/entities/Ticket'
import type { TzItemRow } from '@/entities/TzItem'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { EditTicketTz } from './EditTicketTz'

// The full suite runs many AntD files in parallel; a Select's popup can take a while to mount.
configure({ asyncUtilTimeout: 4000 })

// AntD's Select measures itself; jsdom has no ResizeObserver.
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
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const tzRow = (code: string, text: string, over: Partial<TzItemRow> = {}): TzItemRow => {
  const section = code.split('-')[1]
  return {
    code,
    optional: false,
    required: true,
    section,
    section_title: section === 'CHAT' ? 'Чат' : 'Фронтенд',
    spec_line: null,
    status: 'NOT_STARTED',
    status_set_at: null,
    suggested_status: 'NOT_STARTED',
    suggestion_differs: false,
    text,
    tickets: [],
    ...over,
  }
}

const ITEMS: TzItemRow[] = [
  tzRow('TZ-CHAT-03', 'Создание каналов и личных сообщений'),
  tzRow('TZ-CHAT-04', 'Поиск по сообщениям'),
  tzRow('TZ-FE-01', 'Адаптивная вёрстка до 320px'),
]

const TICKET = {
  id: 42,
  key: 'UL-42',
  branch_name: 'feat/UL-42-chat',
  title: 'Chat',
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
  tz_refs: [] as string[],
  tz_items: [] as { code: string; section: string; text: string; status: string }[],
}

const withLinks = (codes: string[]) => ({
  ...TICKET,
  tz_refs: codes,
  tz_items: codes.map((code) => {
    const row = ITEMS.find((i) => i.code === code) ?? tzRow(code, `Текст ${code}`)
    return { code, section: row.section, text: row.text, status: row.status }
  }),
})

// The page's wiring: the card gets the cached ticket, which the PATCH answer replaces.
const Host = () => {
  const { currentData } = useGetTicketQuery(42)
  return currentData ? <EditTicketTz ticket={currentData} /> : null
}

const renderCard = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 2,
      username: 'member',
      name: 'Max',
      role: 'member',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <Host />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const picker = () => screen.getByRole('combobox', { name: 'Link a ТЗ item' })

const optionTexts = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)

const openPicker = async () => {
  await waitFor(() => expect(picker()).not.toBeDisabled())
  fireEvent.mouseDown(picker())
  await waitFor(() =>
    expect(document.querySelectorAll('.ant-select-item-option').length).toBeGreaterThan(0),
  )
}

const pick = async (code: string) => {
  await openPicker()
  let option: Element | undefined
  await waitFor(() => {
    option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
      o.textContent?.startsWith(`${code} · `),
    )
    expect(option).toBeDefined()
  })
  fireEvent.click(option as HTMLElement)
}

describe('EditTicketTz: linking (D-10, D-14, U17-U20, Contract 6)', () => {
  const fetchMock = vi.fn()
  let server: ReturnType<typeof withLinks>
  let patches: unknown[]
  let ticketGets: number
  // When set, GET /tickets/42 waits on it: the refetch after a PATCH is still in flight.
  let holdGet: Promise<void> | null

  beforeEach(() => {
    server = withLinks([])
    patches = []
    ticketGets = 0
    holdGet = null
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const url = new URL(urlOf(input))
      const path = url.pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        const body = (await req.json()) as { tz_refs: string[] }
        patches.push(body)
        server = withLinks(body.tz_refs)
        return json(200, server)
      }
      if (path === '/tickets/42') {
        ticketGets += 1
        const answer = server
        if (holdGet) await holdGet
        return json(200, answer)
      }
      if (path === '/tz/items') return json(200, { items: ITEMS })
      return json(200, [])
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('shows the ТЗ card with no count and the no-links line on a ticket with no links', async () => {
    renderCard()
    expect(await screen.findByText('No ТЗ items linked yet.')).toBeInTheDocument()
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('ТЗ')
    expect(screen.queryByRole('link', { name: 'View all on the ТЗ page' })).not.toBeInTheDocument()
  })

  it('lists every item grouped by section, code · text, with the full text as the title', async () => {
    renderCard()
    await openPicker()
    expect(optionTexts()).toEqual([
      'TZ-CHAT-03 · Создание каналов и личных сообщений',
      'TZ-CHAT-04 · Поиск по сообщениям',
      'TZ-FE-01 · Адаптивная вёрстка до 320px',
    ])
    const groups = Array.from(document.querySelectorAll('.ant-select-item-group')).map(
      (g) => g.textContent,
    )
    expect(groups).toEqual(['CHAT · Чат', 'FE · Фронтенд'])
    const option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
      o.textContent?.startsWith('TZ-FE-01'),
    )
    expect(option?.querySelector('[lang="ru"]')).toHaveAttribute(
      'title',
      'Адаптивная вёрстка до 320px',
    )
  })

  it('a pick PATCHes the whole list and the row appears from the answer, with no toast', async () => {
    renderCard()
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-03'] }]))
    const list = await screen.findByRole('list', { name: 'Linked ТЗ items' })
    expect(within(list).getByRole('link', { name: 'TZ-CHAT-03' })).toHaveAttribute(
      'href',
      '/tz?item=TZ-CHAT-03',
    )
    expect(within(list).getByText('Создание каналов и личных сообщений')).toHaveAttribute('lang', 'ru')
    expect(within(list).getByText('Not started')).toBeInTheDocument()
    expect(screen.queryByText('No ТЗ items linked yet.')).not.toBeInTheDocument()
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('ТЗ1')
    expect(screen.getByRole('link', { name: 'View all on the ТЗ page' })).toHaveAttribute(
      'href',
      '/tz',
    )
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  it('a quick second pick, before the ticket refetch lands, sends both codes (T-05.3-30)', async () => {
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    let release: () => void = () => {}
    holdGet = new Promise<void>((r) => {
      release = r
    })
    const getsBefore = ticketGets
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toHaveLength(1))
    // The row comes from the PATCH answer written into the cache, not from the held refetch.
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })
    await waitFor(() => expect(ticketGets).toBeGreaterThan(getsBefore))
    await pick('TZ-FE-01')
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-FE-01'] })
    release()
    holdGet = null
    expect(await screen.findByRole('link', { name: 'TZ-FE-01' })).toBeInTheDocument()
  })

  it('leaves the linked items out of the picker', async () => {
    server = withLinks(['TZ-CHAT-03'])
    renderCard()
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })
    await openPicker()
    expect(optionTexts()).toEqual([
      'TZ-CHAT-04 · Поиск по сообщениям',
      'TZ-FE-01 · Адаптивная вёрстка до 320px',
    ])
  })
})
