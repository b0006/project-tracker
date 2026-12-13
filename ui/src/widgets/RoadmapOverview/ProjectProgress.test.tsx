import { render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { RoadmapResponse } from '@/entities/Phase'
import { ProjectProgress } from './ProjectProgress'
import { shares } from './shares'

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

type Tickets = RoadmapResponse['tickets']

const tickets = (over: Partial<Tickets> = {}): Tickets => ({
  total: 452,
  done: 250,
  in_progress: 50,
  remaining: 152,
  wontfix: 11,
  by_status: { TODO: 152, IN_PROGRESS: 5, IN_REVIEW: 45, DONE: 250, WONTFIX: 11 },
  ...over,
})

describe('shares', () => {
  it('gives whole percents that add up to 100', () => {
    expect(shares([250, 50, 152], 452)).toEqual([55, 11, 34])
    expect(shares([1, 1, 1], 3)).toEqual([34, 33, 33])
    expect(shares([2, 1, 0], 3).reduce((a, b) => a + b, 0)).toBe(100)
  })

  it('is all zeros for an empty project', () => {
    expect(shares([0, 0, 0], 0)).toEqual([0, 0, 0])
  })
})

describe('ProjectProgress', () => {
  it('shows the total and each group with its count and percent', () => {
    render(<ProjectProgress tickets={tickets()} />)
    const card = screen.getByTestId('project-progress')
    expect(within(card).getByText('Project progress')).toBeInTheDocument()
    expect(within(card).getByText('452 tickets')).toBeInTheDocument()

    const done = screen.getByTestId('project-progress-done')
    expect(done).toHaveTextContent('Done25055%')
    const inProgress = screen.getByTestId('project-progress-in_progress')
    expect(inProgress).toHaveTextContent('In progress5011%')
    // The tooltip says which statuses make up the group.
    expect(inProgress).toHaveAttribute('title', 'IN_PROGRESS 5, IN_REVIEW 45')
    expect(screen.getByTestId('project-progress-remaining')).toHaveTextContent('Not started15234%')

    expect(
      screen.getByRole('img', {
        name: 'Project progress, 452 tickets: Done: 250 (55%), In progress: 50 (11%), Not started: 152 (34%)',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText("11 won't-fix tickets not counted")).toBeInTheDocument()
  })

  it('sizes the filled segments by their share of the total', () => {
    render(<ProjectProgress tickets={tickets({ total: 4, done: 1, in_progress: 2, remaining: 1 })} />)
    expect(screen.getByTestId('project-progress-bar-done')).toHaveStyle({ width: '25%' })
    expect(screen.getByTestId('project-progress-bar-in_progress')).toHaveStyle({ width: '50%' })
  })

  it('draws an empty bar and no won’t-fix line for a project with no tickets', () => {
    render(
      <ProjectProgress
        tickets={{ total: 0, done: 0, in_progress: 0, remaining: 0, wontfix: 0, by_status: {} }}
      />,
    )
    expect(screen.getByText('0 tickets')).toBeInTheDocument()
    expect(screen.queryByTestId('project-progress-bar-done')).toBeNull()
    expect(screen.getByTestId('project-progress-done')).toHaveTextContent('Done00%')
    expect(screen.queryByText(/won't-fix/)).toBeNull()
  })
})
