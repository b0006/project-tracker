import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, theme } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TzItemRow } from '@/entities/TzItem'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ItemsCard, type ItemsCardProps, type TzFilters } from './ItemsCard'

// The rows render the Phase entity's Optional tag, which reads the language context.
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
            onSearchChange={vi.fn()}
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
    expect(head).toHaveTextContent('Items 3')
    expect(within(head).getByTitle('3 items')).toBeInTheDocument()
    // The jump target is the card's level-2 heading (UI-SPEC §8).
    expect(within(head).getByRole('heading', { level: 2, name: 'Items 3' })).toHaveAttribute(
      'id',
      'tz-items-heading',
    )
  })

  it('renders the rows in the server order with a group heading before each section', async () => {
    renderCard()
    const ul = await list()
    const headings = within(ul).getAllByRole('heading', { level: 3 })
    expect(headings.map((h) => h.textContent)).toEqual([
      'Командное общениеCHAT',
      'Голосовые комнатыVOICE',
    ])
    // The list holds the rows only; each section's heading opens its first row (IN-02).
    const rows = within(ul).getAllByRole('listitem')
    expect(rows).toHaveLength(3)
    const order = rows.map((li) => {
      const heading = li.querySelector('[role="heading"]')
      const code = li.querySelectorAll('code')[heading ? 1 : 0]?.textContent
      return heading ? `# ${heading.textContent} ${code}` : code
    })
    expect(order).toEqual([
      '# Командное общениеCHAT TZ-CHAT-01',
      'TZ-CHAT-03',
      '# Голосовые комнатыVOICE TZ-VOICE-01',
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

describe('ItemsCard: the suggestion line', () => {
  const differs = itemRow({ suggested_status: 'IN_PROGRESS', suggestion_differs: true })

  it('shows Tickets suggest with the suggested tag; the lead also gets Accept suggestion', async () => {
    renderCard([[differs]], { isLead: true })
    await list()
    const row = screen.getByText('Tickets suggest').closest('li') as HTMLElement
    const line = screen.getByText('Tickets suggest').parentElement as HTMLElement
    expect(within(line).getByText('In progress')).toBeInTheDocument()
    expect(line.querySelector('.anticon-bulb')).not.toBeNull()
    expect(
      within(row).getByRole('button', { name: 'Accept suggestion for TZ-CHAT-03: In progress' }),
    ).toBeInTheDocument()
  })

  it('shows a member the line without Accept', async () => {
    renderCard([[differs]])
    await list()
    expect(screen.getByText('Tickets suggest')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull()
  })

  it.each([
    ['a matching suggestion', itemRow({ suggested_status: 'NOT_STARTED' })],
    ['a dropped item', itemRow({ status: 'DROPPED', suggested_status: 'IN_PROGRESS' })],
  ])('has no line for %s (the server flag only)', async (_, row) => {
    renderCard([[row]], { isLead: true })
    await list()
    expect(screen.queryByText('Tickets suggest')).toBeNull()
    expect(screen.queryByRole('button', { name: /Accept suggestion/ })).toBeNull()
  })

  it('shows Dropped on a dropped item', async () => {
    renderCard([[itemRow({ status: 'DROPPED', suggested_status: 'DONE' })]])
    await list()
    expect(screen.getByText('Dropped')).toBeInTheDocument()
  })
})

describe('ItemsCard: a WONTFIX ticket', () => {
  it('keeps its key link and adds a WONTFIX tag after it', async () => {
    renderCard([
      [
        itemRow({
          tickets: [
            { id: 5, key: 'UL-5', title: 'Old idea', status: 'WONTFIX' },
            { id: 9, key: 'UL-9', title: 'New idea', status: 'TODO' },
          ],
        }),
      ],
    ])
    await list()
    const key = screen.getByRole('link', { name: 'UL-5' })
    const tag = screen.getByText('WONTFIX')
    expect(tag.closest('.ant-tag')).not.toBeNull()
    expect(key.compareDocumentPosition(tag) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(
      tag.compareDocumentPosition(screen.getByRole('link', { name: 'UL-9' })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(screen.getAllByText('WONTFIX')).toHaveLength(1)
  })
})

describe('ItemsCard: the lead hint', () => {
  it('says how many statuses differ, and Review them asks for them', async () => {
    const onReviewDiffers = vi.fn()
    renderCard([ROWS], { isLead: true, differsCount: 3, onReviewDiffers })
    const alert = (await screen.findByText('3 statuses differ from what the tickets suggest.'))
      .closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-info')
    // Above the list.
    expect(
      alert.compareDocumentPosition(await list()) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    within(alert).getByRole('button', { name: 'Review them' }).click()
    expect(onReviewDiffers).toHaveBeenCalledTimes(1)
  })

  it('says 1 status differs for one', async () => {
    renderCard([ROWS], { isLead: true, differsCount: 1, onReviewDiffers: vi.fn() })
    expect(
      await screen.findByText('1 status differs from what the tickets suggest.'),
    ).toBeInTheDocument()
  })

  it.each([
    ['a lead with none', true, 0],
    ['a member', false, 3],
  ])('is absent for %s', async (_, isLead, differsCount) => {
    renderCard([ROWS], { isLead, differsCount, onReviewDiffers: vi.fn() })
    await list()
    expect(screen.queryByText(/from what the tickets suggest/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Review them' })).toBeNull()
  })
})

describe('ItemsCard: untrusted text', () => {
  const markup = '<img src=x onerror=alert(1)>'
  const row = itemRow({
    text: markup,
    tickets: [{ id: 4, key: 'UL-4', title: markup, status: 'TODO' }],
  })

  it('renders markup in an item text and a ticket title as literal text in a row', async () => {
    renderCard([[row]])
    await list()
    expect(screen.getByText(markup)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'UL-4' })).toHaveAttribute(
      'title',
      `UL-4 · ${markup} · TODO`,
    )
    expect(document.querySelector('img')).toBeNull()
  })

  it('and in the single-item view', async () => {
    fetchMock.mockReset()
    renderCard([[row]], { item: { raw: 'TZ-CHAT-03', code: 'TZ-CHAT-03' } })
    fetchMock.mockImplementation(async () => json(200, row))
    expect(await screen.findByText(markup)).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})

describe('ItemsCard: typing in search (WR-03)', () => {
  it('re-renders the search box, not the rows, and hands every keystroke to the page', async () => {
    const onSearchChange = vi.fn()
    renderCard([ROWS], { onSearchChange })
    await list()
    // Every row (and every ticket key in it) reads the theme tokens when it renders.
    const tokenReads = vi.spyOn(theme, 'useToken')
    const box = screen.getByRole('textbox', { name: 'Search ТЗ items' })
    for (const value of ['к', 'ка', 'кан']) fireEvent.change(box, { target: { value } })
    expect(box).toHaveValue('кан')
    expect(onSearchChange.mock.calls).toEqual([['к'], ['ка'], ['кан']])
    expect(tokenReads).not.toHaveBeenCalled()
    // The Clear filters link shows for the typed text alone.
    expect(screen.getByRole('button', { name: 'Clear filters' })).toBeInTheDocument()
  })
})
