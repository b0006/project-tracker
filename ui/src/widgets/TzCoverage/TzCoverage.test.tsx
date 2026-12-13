import { render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { TzOverview, TzSectionRow, TzUncoveredRow } from '@/entities/TzItem'
import { TzCoverage, TzCoverageSkeleton } from './TzCoverage'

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

// jsdom has no ResizeObserver; AntD's Card and Grid helpers may ask for one.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

/** A viewport `width` px wide: answers AntD's min-width / max-width breakpoint queries. */
const viewport = (width: number) => {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    const matches = (!min || width >= Number(min[1])) && (!max || width <= Number(max[1]))
    return {
      matches,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    } as MediaQueryList
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

const NONE = { NOT_STARTED: 0, IN_PROGRESS: 0, DONE: 0, DROPPED: 0 }

const section = (over: Partial<TzSectionRow> = {}): TzSectionRow => ({
  code: 'CHAT',
  title: 'Каналы и сообщения',
  item_count: 7,
  optional_count: 0,
  total: 6,
  by_status: { NOT_STARTED: 2, IN_PROGRESS: 1, DONE: 3, DROPPED: 1 },
  dropped: 1,
  linked: 4,
  done_pct: 50,
  linked_pct: 66,
  ...over,
})

const uncoveredRow = (n: number, over: Partial<TzUncoveredRow> = {}): TzUncoveredRow => ({
  code: `TZ-CHAT-${String(n).padStart(2, '0')}`,
  section: 'CHAT',
  text: `Пункт ${n}: отправка сообщения со статусом доставки`,
  optional: false,
  status: 'NOT_STARTED',
  ...over,
})

const SECTIONS: TzSectionRow[] = [
  section(),
  // VOICE under Required: every item is optional, so nothing is in scope.
  section({
    code: 'VOICE',
    title: 'Голосовые комнаты',
    item_count: 8,
    optional_count: 8,
    total: 0,
    by_status: NONE,
    dropped: 0,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  }),
  section({
    code: 'FILES',
    title: 'Файлы',
    item_count: 2,
    total: 0,
    by_status: { ...NONE, DROPPED: 2 },
    dropped: 2,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  }),
  // A code the server has no title for: it sends the code as the title.
  section({
    code: 'ZZ',
    title: 'ZZ',
    item_count: 1,
    total: 1,
    by_status: { ...NONE, NOT_STARTED: 1 },
    dropped: 0,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  }),
]

const overview = (over: Partial<TzOverview> = {}): TzOverview => ({
  scope: 'required',
  overall: {
    total: 7,
    by_status: { NOT_STARTED: 3, IN_PROGRESS: 1, DONE: 3, DROPPED: 3 },
    dropped: 3,
    linked: 4,
    done_pct: 42,
    linked_pct: 57,
  },
  sections: SECTIONS,
  uncovered: [uncoveredRow(1), uncoveredRow(2, { optional: true, status: 'IN_PROGRESS' })],
  differs_count: 0,
  ...over,
})

const renderCoverage = (data: TzOverview = overview()) =>
  render(
    <MemoryRouter>
      <App>
        <TzCoverage data={data} isLead={false} />
      </App>
    </MemoryRouter>,
  )

const sectionRows = () =>
  within(screen.getByRole('list', { name: 'Sections' })).getAllByRole('listitem')

const sectionRow = (code: string) =>
  sectionRows().find((li) => within(li).queryByText(code, { selector: 'code' })) as HTMLElement

describe('TzCoverage: Sections card', () => {
  it('lists the sections in the server order with their count in the title', () => {
    renderCoverage()
    expect(sectionRows().map((li) => li.querySelector('code')?.textContent)).toEqual([
      'CHAT',
      'VOICE',
      'FILES',
      'ZZ',
    ])
    const card = screen.getByRole('list', { name: 'Sections' }).closest('.ant-card') as HTMLElement
    expect(card.querySelector('.ant-card-head')).toHaveTextContent('Sections 4')
    // Card titles are headings, one level above the Items group headings (UI-SPEC §8).
    expect(within(card).getByRole('heading', { level: 2, name: 'Sections 4' })).toBeInTheDocument()
  })

  it("shows a section's done %, its bar and its counts, keeping zero parts", () => {
    renderCoverage()
    const chat = sectionRow('CHAT')
    expect(within(chat).getByText('Каналы и сообщения')).toHaveAttribute('lang', 'ru')
    expect(within(chat).getByText('50%')).toBeInTheDocument()
    expect(
      within(chat).getByText('3 / 6 done · 66% linked · 1 in progress · 2 not started · 1 dropped'),
    ).toBeInTheDocument()
    expect(
      within(chat).getByRole('img', {
        name: 'Section CHAT: 3 done, 1 in progress, 2 not started',
      }),
    ).toBeInTheDocument()
  })

  it('leaves the dropped part out when nothing is dropped', () => {
    renderCoverage()
    expect(
      within(sectionRow('ZZ')).getByText(
        '0 / 1 done · 0% linked · 0 in progress · 1 not started',
      ),
    ).toBeInTheDocument()
  })

  it('says a section with only optional items has nothing in scope, with no % and no bar', () => {
    renderCoverage()
    const voice = sectionRow('VOICE')
    expect(
      within(voice).getByText('Optional items only. Choose All items to count them.'),
    ).toBeInTheDocument()
    expect(within(voice).queryByRole('img')).toBeNull()
    expect(within(voice).queryByText(/%/)).toBeNull()
  })

  it('says every item of a section is dropped, with no % and no bar', () => {
    renderCoverage()
    const files = sectionRow('FILES')
    expect(within(files).getByText('All 2 items dropped.')).toBeInTheDocument()
    expect(within(files).queryByRole('img')).toBeNull()
    expect(within(files).queryByText(/%/)).toBeNull()
  })

  it('draws an unknown section with the title the server sends and its code chip', () => {
    renderCoverage()
    expect(within(sectionRow('ZZ')).getAllByText('ZZ')).toHaveLength(2)
  })

  it("shows the server's done_pct even when the counts would round to another number", () => {
    renderCoverage(
      overview({
        sections: [
          section({ total: 199, by_status: { ...NONE, DONE: 85, NOT_STARTED: 114 }, done_pct: 42 }),
        ],
      }),
    )
    expect(within(sectionRow('CHAT')).getByText('42%')).toBeInTheDocument()
    expect(within(sectionRow('CHAT')).queryByText('43%')).toBeNull()
  })
})

describe('TzCoverage: Uncovered card', () => {
  const uncoveredList = () => screen.getByRole('list', { name: 'Uncovered items' })

  it('lists the uncovered items with code link, status, Optional and the clamped text', () => {
    renderCoverage()
    const card = uncoveredList().closest('.ant-card') as HTMLElement
    expect(card.querySelector('.ant-card-head')).toHaveTextContent('Uncovered 2')
    expect(within(card).getByRole('heading', { level: 2, name: 'Uncovered 2' })).toBeInTheDocument()
    expect(
      within(card).getByText(
        'Items in scope with no ticket, in spec order. Link a ticket to one from the ticket page.',
      ),
    ).toBeInTheDocument()
    const rows = within(uncoveredList()).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByRole('link', { name: 'TZ-CHAT-01' })).toHaveAttribute(
      'href',
      '/tz?item=TZ-CHAT-01',
    )
    expect(within(rows[0]).getByText('Not started')).toBeInTheDocument()
    expect(within(rows[0]).queryByText('Optional')).toBeNull()
    expect(within(rows[1]).getByText('In progress')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Optional')).toBeInTheDocument()
    const text = within(rows[0]).getByText('Пункт 1: отправка сообщения со статусом доставки')
    expect(text).toHaveAttribute('title', 'Пункт 1: отправка сообщения со статусом доставки')
    expect(text).toHaveAttribute('lang', 'ru')
  })

  it('shows the first 10 of 12 uncovered items', () => {
    renderCoverage(overview({ uncovered: Array.from({ length: 12 }, (_, i) => uncoveredRow(i + 1)) }))
    const rows = within(uncoveredList()).getAllByRole('listitem')
    expect(rows).toHaveLength(10)
    expect(within(rows[9]).getByRole('link', { name: 'TZ-CHAT-10' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'TZ-CHAT-11' })).toBeNull()
    const card = uncoveredList().closest('.ant-card') as HTMLElement
    expect(card.querySelector('.ant-card-head')).toHaveTextContent('Uncovered 12')
  })

  it('says so when every item in scope has a ticket', () => {
    renderCoverage(overview({ uncovered: [] }))
    expect(screen.getByText('Every item in scope has a ticket.')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Uncovered items' })).toBeNull()
  })
})

describe('TzCoverage: layout', () => {
  const cardOf = (name: string) =>
    screen.getByRole('list', { name }).closest('.ant-card') as HTMLElement

  it('at 320px lays the tiles out 2 x 2 and stacks Sections over Uncovered, with 16px card bodies', () => {
    viewport(320)
    renderCoverage()
    const tiles = [...document.querySelectorAll('.ant-statistic')].map(
      (el) => el.closest('.ant-col') as HTMLElement,
    )
    expect(tiles).toHaveLength(4)
    for (const tile of tiles) expect(tile).toHaveClass('ant-col-xs-12', 'ant-col-md-6')
    const sections = cardOf('Sections')
    const uncovered = cardOf('Uncovered items')
    expect(sections.closest('.ant-col')).toHaveClass('ant-col-xs-24', 'ant-col-xl-16')
    expect(uncovered.closest('.ant-col')).toHaveClass('ant-col-xs-24', 'ant-col-xl-8')
    expect(
      sections.compareDocumentPosition(uncovered) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(sections.querySelector('.ant-card-body')).toHaveStyle({ padding: '16px' })
  })

  it('from md leaves the card bodies at the AntD default padding', () => {
    viewport(1280)
    renderCoverage()
    expect(cardOf('Sections').querySelector('.ant-card-body')).not.toHaveStyle({
      padding: '16px',
    })
  })

  it('renders the skeleton in the same layout', () => {
    viewport(320)
    render(<TzCoverageSkeleton />)
    const cols = [...document.querySelectorAll('.ant-card-small')].map((c) => c.closest('.ant-col'))
    expect(cols).toHaveLength(4)
    for (const col of cols) expect(col).toHaveClass('ant-col-xs-12', 'ant-col-md-6')
  })
})

describe('TzCoverage: no ТЗ yet', () => {
  const empty = overview({ sections: [], uncovered: [] })

  it('shows the lead the empty-state actions the page passes', () => {
    render(
      <MemoryRouter>
        <TzCoverage data={empty} isLead emptyActions={<button type="button">Import ТЗ</button>} />
      </MemoryRouter>,
    )
    expect(screen.getByText('No ТЗ yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Import ТЗ' })).toBeInTheDocument()
  })

  it('shows a member no actions even when given some', () => {
    render(
      <MemoryRouter>
        <TzCoverage
          data={empty}
          isLead={false}
          emptyActions={<button type="button">Import ТЗ</button>}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText('Your lead imports the ТЗ here. Check back later.')).toBeInTheDocument()
    expect(screen.queryByRole('button')).toBeNull()
  })
})
