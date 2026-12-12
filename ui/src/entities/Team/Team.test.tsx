import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { CycleProgressCard, StuckTag, type CycleProgress } from './index'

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

// AntD's Card and Progress measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const progress = (over: Partial<CycleProgress> = {}): CycleProgress => ({
  key: '2026-W46',
  first_day: '2026-11-09',
  last_day: '2026-11-13',
  done: 12,
  total: 30,
  ...over,
})

describe('CycleProgressCard', () => {
  it('shows the week, a labelled bar and "12 of 30 tickets done", with no percentage', () => {
    render(
      <MemoryRouter>
        <CycleProgressCard progress={progress()} />
      </MemoryRouter>,
    )
    expect(screen.getByText('This week')).toBeInTheDocument()
    expect(screen.getByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    expect(screen.getByLabelText('This week: 12 of 30 tickets done')).toBeInTheDocument()
    expect(screen.getByText('12 of 30 tickets done')).toBeInTheDocument()
    expect(document.body.textContent).not.toContain('%')
  })

  // UI2-WR-05: AntD puts the percent in aria-valuenow; the spoken value must be "X of Y", never "40%".
  it('announces the bar as "12 of 30 tickets done", not a percentage', () => {
    render(
      <MemoryRouter>
        <CycleProgressCard progress={progress()} />
      </MemoryRouter>,
    )
    const bar = screen.getByRole('progressbar')
    expect(bar).toHaveAttribute('aria-valuetext', '12 of 30 tickets done')
  })

  it('says "1 of 1 ticket done" in the singular', () => {
    render(
      <MemoryRouter>
        <CycleProgressCard progress={progress({ done: 1, total: 1 })} />
      </MemoryRouter>,
    )
    expect(screen.getByText('1 of 1 ticket done')).toBeInTheDocument()
  })

  it('points an empty week to the Cycles page', () => {
    render(
      <MemoryRouter>
        <CycleProgressCard progress={progress({ done: 0, total: 0 })} />
      </MemoryRouter>,
    )
    expect(screen.getByText("Nothing in this week's cycle yet.")).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open this week' })).toHaveAttribute('href', '/cycles')
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('shows a skeleton until the progress arrives', () => {
    const { container } = render(
      <MemoryRouter>
        <CycleProgressCard progress={undefined} />
      </MemoryRouter>,
    )
    expect(container.querySelector('.ant-skeleton')).not.toBeNull()
  })
})

describe('StuckTag', () => {
  it('reads "Stuck · 5 days" in outlined volcano with an hourglass and its meaning as the label', () => {
    render(<StuckTag days={5} />)
    const tag = screen.getByLabelText('No status change for 5 days')
    expect(tag).toHaveTextContent('Stuck · 5 days')
    expect(tag).toHaveClass('ant-tag-volcano')
    expect(tag).toHaveClass('ant-tag-outlined')
    expect(tag.querySelector('.anticon-hourglass')).not.toBeNull()
    expect(tag).not.toHaveAttribute('tabindex')
  })

  // UI2-WR-04: an aria-label on a plain span is ignored by screen readers; the tag is an image role.
  it('exposes its meaning to assistive tech through a role that takes a label', () => {
    render(<StuckTag days={5} />)
    expect(screen.getByRole('img', { name: 'No status change for 5 days' })).toBeInTheDocument()
  })

  it('uses the singular for one day', () => {
    render(<StuckTag days={1} />)
    expect(screen.getByLabelText('No status change for 1 day')).toHaveTextContent('Stuck · 1 day')
  })
})
