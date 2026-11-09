import { configureStore } from '@reduxjs/toolkit'
import { render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TzItemRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ItemsCard, type ItemsCardProps, type TzFilters } from './ItemsCard'

const NO_FILTERS: TzFilters = { section: null, status: null, uncovered: false, differs: false, q: '' }

// jsdom has no ResizeObserver; AntD's Select, Tooltip and Card helpers may ask for one.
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

const ROWS: TzItemRow[] = [
  itemRow({
    code: 'TZ-CHAT-01',
    text: 'Каналы: создание и список',
    status: 'DONE',
    tickets: [
      { id: 12, key: 'UL-12', title: 'Channel list', status: 'DONE' },
      { id: 3, key: 'UL-3', title: 'Create a channel', status: 'IN_REVIEW' },
    ],
  }),
  itemRow({ code: 'TZ-CHAT-03' }),
  itemRow({
    code: 'TZ-VOICE-01',
    section: 'VOICE',
    section_title: 'Голосовые комнаты',
    text: 'Голосовая комната на канал',
    optional: true,
    required: false,
  }),
]

const fetchMock = vi.fn()
const requests: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

type Reply = TzItemRow[] | 'pending' | 500

/** `replies` answer GET /tz/items in turn; the last one repeats. */
const mockFetch = (replies: Reply[]) => {
  const queue = [...replies]
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(`${path}${url.search}`)
    const reply = queue.length > 1 ? queue.shift()! : queue[0]
    if (reply === 'pending') return new Promise<Response>(() => {})
    if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
    return json(200, { items: reply })
  })
}

const renderCard = (replies: Reply[] = [ROWS], props: Partial<ItemsCardProps> = {}) => {
  mockFetch(replies)
  const store = configureStore({
    reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <ItemsCard
            scope="required"
            isLead={false}
            filters={NO_FILTERS}
            item={null}
            sections={[]}
            onFiltersChange={vi.fn()}
            onClearFilters={vi.fn()}
            onShowAllItems={vi.fn()}
            {...props}
          />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const list = () => screen.findByRole('list', { name: 'ТЗ items' })

describe('ItemsCard: rows', () => {
  it('asks for the scope and titles the card with the row count', async () => {
    renderCard()
    await list()
    expect(requests).toEqual(['/tz/items?scope=required'])
    const head = document.querySelector('.ant-card-head') as HTMLElement
    expect(head).toHaveTextContent('Items3')
    expect(within(head).getByTitle('3 items')).toBeInTheDocument()
  })

  it('renders the rows in the server order with a group heading before each section', async () => {
    renderCard()
    const ul = await list()
    const headings = within(ul).getAllByRole('heading', { level: 3 })
    expect(headings.map((h) => h.textContent)).toEqual([
      'Командное общениеCHAT',
      'Голосовые комнатыVOICE',
    ])
    const order = [...ul.querySelectorAll('li')].map((li) =>
      li.querySelector('[role="heading"]')
        ? `# ${li.textContent}`
        : li.querySelector('code')?.textContent,
    )
    expect(order).toEqual([
      '# Командное общениеCHAT',
      'TZ-CHAT-01',
      'TZ-CHAT-03',
      '# Голосовые комнатыVOICE',
      'TZ-VOICE-01',
    ])
    expect(screen.getByText('Голосовые комнаты').closest('[lang]')).toHaveAttribute('lang', 'ru')
  })

  it('shows the text in Russian, unclamped, and Optional on an optional item', async () => {
    renderCard()
    await list()
    const text = screen.getByText('Голосовая комната на канал')
    expect(text).toHaveAttribute('lang', 'ru')
    expect(text.style.overflowWrap).toBe('anywhere')
    expect(text.style.webkitLineClamp ?? '').toBe('')
    const voice = text.closest('li') as HTMLElement
    expect(within(voice).getByText('Optional')).toBeInTheDocument()
    const chat = screen.getByText('Каналы: создание и список').closest('li') as HTMLElement
    expect(within(chat).queryByText('Optional')).toBeNull()
  })

  it('lists the linked tickets in key order, each a link titled key · title · status', async () => {
    renderCard()
    await list()
    const row = screen.getByText('Каналы: создание и список').closest('li') as HTMLElement
    expect(within(row).getByText('Tickets:')).toBeInTheDocument()
    const links = within(row).getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['UL-3', 'UL-12'])
    expect(links[0]).toHaveAttribute('href', '/tickets/UL-3')
    expect(links[0]).toHaveAttribute('title', 'UL-3 · Create a channel · IN_REVIEW')
    expect(links[1]).toHaveAttribute('title', 'UL-12 · Channel list · DONE')
  })

  it('says No tickets linked. on an item with no ticket', async () => {
    renderCard()
    await list()
    const row = screen.getByText('Голосовая комната на канал').closest('li') as HTMLElement
    expect(within(row).getByText('No tickets linked.')).toBeInTheDocument()
    expect(within(row).queryByText('Tickets:')).toBeNull()
  })

  it('shows a member the status tag and no Select', async () => {
    renderCard()
    await list()
    const row = screen.getByText('Каналы: создание и список').closest('li') as HTMLElement
    expect(within(row).getByText('Done')).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: /^Status of / })).toBeNull()
  })

  it('gives the lead a status Select per row, named by its code', async () => {
    renderCard([ROWS], { isLead: true })
    await list()
    await waitFor(() =>
      expect(screen.getAllByRole('combobox', { name: /^Status of / })).toHaveLength(3),
    )
    expect(screen.getByRole('combobox', { name: 'Status of TZ-CHAT-03' })).toBeInTheDocument()
  })

  it('draws no Table', async () => {
    renderCard()
    await list()
    expect(document.querySelector('table')).toBeNull()
  })
})
