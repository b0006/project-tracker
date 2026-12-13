import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import type { PhaseRow, RoadmapTrack } from '@/entities/Phase'
import { RoadmapTimeline } from './RoadmapTimeline'
import { attentionLine, overallLine } from './timelineLines'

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

const NO_TRACK = { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null }

const row = (over: Partial<PhaseRow> = {}): PhaseRow =>
  ({
    id: 1,
    num: '1',
    title: 'Фундамент — монорепо, CI',
    theme: 'Фундамент',
    scope: ['монорепо', 'CI'],
    is_backlog: false,
    area: 'INFRA',
    status: 'IN_PROGRESS',
    optional: false,
    schedule: null,
    start_date: null,
    due_date: null,
    track: NO_TRACK,
    spec_labels: [],
    notes_md: null,
    depends_on: [],
    blocks: [],
    ready: true,
    progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
    closed_at: null,
    revision: 1,
    ...over,
  }) as PhaseRow

const progress = (done: number, total: number) => ({
  done,
  total,
  open_tickets: total - done,
  by_status: {},
})

const overall = (over: Partial<RoadmapTrack> = {}): RoadmapTrack => ({
  state: 'behind',
  today: '2026-11-18',
  start_date: '2026-11-09',
  due_date: '2026-12-04',
  done: 12,
  expected_done: 17,
  total: 30,
  phases: { no_dates: 1, upcoming: 1, on_track: 0, behind: 1, overdue: 1, done: 1 },
  ...over,
})

// Today is Wed 2026-11-18. The scale runs Mon Nov 9 .. Sun Dec 6: four weeks.
const PHASES: PhaseRow[] = [
  row({
    id: 1,
    num: '1',
    status: 'DONE',
    start_date: '2026-11-09',
    due_date: '2026-11-13',
    progress: progress(4, 5),
    track: { state: 'done', expected_pct: 100, expected_done: 5, days_left: -5 },
  }),
  row({
    id: 2,
    num: '2',
    title: 'Авторизация — вход, регистрация',
    theme: 'Авторизация',
    start_date: '2026-11-09',
    due_date: '2026-11-20',
    progress: progress(5, 10),
    track: { state: 'behind', expected_pct: 70, expected_done: 7, days_left: 2 },
  }),
  row({
    id: 3,
    num: '3',
    title: 'Чаты — список, переписка',
    theme: 'Чаты',
    start_date: '2026-11-09',
    due_date: '2026-11-17',
    progress: progress(3, 5),
    track: { state: 'overdue', expected_pct: 100, expected_done: 5, days_left: -1 },
  }),
  row({
    id: 4,
    num: '4',
    title: 'Голос ★ — комнаты',
    theme: 'Голос ★',
    status: 'TODO',
    optional: true,
    start_date: '2026-11-23',
    due_date: '2026-12-04',
    progress: progress(0, 10),
    track: { state: 'upcoming', expected_pct: 0, expected_done: 0, days_left: 16 },
  }),
  row({ id: 5, num: '5', title: 'Поиск — индекс', theme: 'Поиск', status: 'TODO' }),
]

const renderTimeline = (
  phases: PhaseRow[] = PHASES,
  track: RoadmapTrack = overall(),
  isLead = false,
) =>
  render(
    <MemoryRouter>
      <RoadmapTimeline phases={phases} track={track} isLead={isLead} />
    </MemoryRouter>,
  )

const bar = (num: string) => within(screen.getByTestId(`timeline-bar-${num}`)).queryByRole('img')
const pct = (value: string) => Number.parseFloat(value)

beforeEach(() => viewport(1280))
afterEach(() => vi.restoreAllMocks())

describe('RoadmapTimeline', () => {
  it('lists every phase in number order with its state in words', () => {
    renderTimeline([...PHASES].reverse())
    const rows = within(screen.getByRole('list', { name: 'Roadmap timeline' })).getAllByRole(
      'listitem',
    )
    expect(rows.map((r) => within(r).getByRole('link').textContent)).toEqual([
      'Фундамент',
      'Авторизация',
      'Чаты',
      'Голос ★',
      'Поиск',
    ])
    expect(rows.map((r) => r.querySelector('[data-track]')?.getAttribute('data-track'))).toEqual([
      'done',
      'behind',
      'overdue',
      'upcoming',
      'no_dates',
    ])
    expect(within(rows[1]).getByText('Behind')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Overdue')).toBeInTheDocument()
    expect(within(rows[3]).getByText('Not started')).toBeInTheDocument()
    expect(within(rows[4]).getByText('No dates')).toBeInTheDocument()
    expect(within(rows[1]).getByRole('link')).toHaveAttribute('href', '/roadmap/2')
  })

  it('draws each bar from its start date to its due date on the week scale', () => {
    renderTimeline()
    // 28 days: phase 2 covers days 0..11 (12 days), phase 4 days 14..25.
    const two = bar('2')!
    expect(pct(two.style.left)).toBe(0)
    expect(pct(two.style.width)).toBeCloseTo((12 / 28) * 100)
    const four = bar('4')!
    expect(pct(four.style.left)).toBe(50)
    expect(pct(four.style.width)).toBeCloseTo((12 / 28) * 100)
    expect(two).toHaveAccessibleName('Phase 2: Nov 9 – Nov 20, 5 of 10 tickets done, Behind')
  })

  it('fills a bar by the tickets done and a closed phase in full', () => {
    renderTimeline()
    expect(screen.getByTestId('timeline-fill-2').style.width).toBe('50%')
    expect(screen.getByTestId('timeline-fill-4').style.width).toBe('0%')
    // Closed with 4 of 5 done (one dropped later): still drawn done.
    expect(screen.getByTestId('timeline-fill-1').style.width).toBe('100%')
    expect(bar('1')).toHaveAttribute('data-track', 'done')
  })

  it('marks an optional phase with a dashed bar and the Optional tag', () => {
    renderTimeline()
    expect(bar('4')!.style.borderStyle).toBe('dashed')
    expect(bar('2')!.style.borderStyle).toBe('solid')
    expect(screen.getAllByText('Optional')).toHaveLength(1)
  })

  it('lists a phase without dates with no bar', () => {
    renderTimeline()
    expect(bar('5')).toBeNull()
    expect(screen.getByRole('link', { name: 'Phase 5: Поиск — индекс' })).toBeInTheDocument()
  })

  it('shows today and the weeks', () => {
    renderTimeline()
    expect(screen.getByText('Today')).toBeInTheDocument()
    for (const label of ['Nov 9', '16', '23', '30']) {
      expect(screen.getByText(label)).toBeInTheDocument()
    }
  })

  it('says what the plan expects against what is done, and what needs attention', () => {
    renderTimeline()
    expect(screen.getByTestId('timeline-overall')).toHaveTextContent(
      'By today the plan expects 17 of 30 tickets done; 12 are done.',
    )
    expect(screen.getByTestId('timeline-attention')).toHaveTextContent(
      'Phases: 1 overdue · 1 behind · 1 without dates',
    )
    // The overall state is the tag in the card title.
    expect(
      screen.getByText('Timeline').parentElement?.querySelector('[data-track]'),
    ).toHaveAttribute('data-track', 'behind')
    expect(screen.getByText('plan: 7 of 10 done by today · 2 days left', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('1 day late', { exact: false })).toBeInTheDocument()
  })

  it('stacks each row and drops the empty bar on a phone', () => {
    viewport(375)
    renderTimeline()
    expect(bar('2')).not.toBeNull()
    expect(screen.queryByTestId('timeline-bar-5')).toBeNull()
    expect(screen.getByText('No dates')).toBeInTheDocument()
    expect(screen.getByText(/5 \/ 10 done/)).toBeInTheDocument()
  })

  it('says so when no phase has dates, with the next step for a lead only', () => {
    const none = overall({ state: 'no_dates', start_date: null, due_date: null, total: 0 })
    const { unmount } = renderTimeline([row()], none, false)
    expect(screen.getByText(/No phase has dates yet\./)).toHaveTextContent('Your lead sets them')
    expect(screen.queryByRole('list')).toBeNull()
    unmount()
    renderTimeline([row()], none, true)
    expect(screen.getByText(/No phase has dates yet\./)).toHaveTextContent('Edit phase')
  })
})

describe('timeline lines', () => {
  it('words the overall line in tickets', () => {
    expect(overallLine(overall({ done: 1, expected_done: 3, total: 9 }))).toBe(
      'By today the plan expects 3 of 9 tickets done; 1 is done.',
    )
    expect(overallLine(overall({ done: 0, expected_done: 0, total: 0 }))).toBe(
      'The dated phases have no tickets yet.',
    )
  })

  it('names only the phases that need attention', () => {
    const quiet = { no_dates: 0, upcoming: 2, on_track: 3, behind: 0, overdue: 0, done: 4 }
    expect(attentionLine(overall({ phases: quiet }))).toBeNull()
    expect(attentionLine(overall({ phases: { ...quiet, behind: 2 } }))).toBe('Phases: 2 behind')
  })
})
