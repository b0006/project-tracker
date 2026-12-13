import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { TicketBadges } from '@/entities/Ticket'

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

// The Tooltip measures its trigger; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const tagOf = (text: string) => screen.getByText(text).closest('.ant-tag') as HTMLElement

describe('TicketBadges', () => {
  it('renders Mid-cycle and Carried ×2 with text, icon, colour and aria-label', async () => {
    render(
      <TicketBadges ticket={{ added_mid_cycle: true, carry_count: 2, cycle_key: '2026-W46' }} />,
    )
    const mid = tagOf('Mid-cycle')
    expect(mid).toHaveAttribute('aria-label', 'Added mid-cycle')
    expect(mid).toHaveClass('ant-tag-cyan')
    expect(mid.querySelector('.anticon-plus-circle')).not.toBeNull()

    const carried = tagOf('Carried ×2')
    expect(carried).toHaveAttribute('aria-label', 'Carried over 2 times')
    expect(carried).toHaveClass('ant-tag-magenta')
    expect(carried.querySelector('.anticon-retweet')).not.toBeNull()

    expect(screen.getByLabelText('Added mid-cycle')).toBe(mid)
    expect(screen.getByLabelText('Carried over 2 times')).toBe(carried)

    fireEvent.mouseEnter(mid)
    expect(await screen.findByText('Added to 2026-W46 after the cycle started.')).toBeInTheDocument()
    fireEvent.mouseEnter(carried)
    expect(await screen.findByText('Carried over from 2 earlier cycles.')).toBeInTheDocument()
  })

  it('Carried ×1 reads "1 time" and "the previous cycle"', async () => {
    render(<TicketBadges ticket={{ added_mid_cycle: false, carry_count: 1, cycle_key: '2026-W46' }} />)
    const carried = tagOf('Carried ×1')
    expect(carried).toHaveAttribute('aria-label', 'Carried over 1 time')
    expect(screen.queryByText('Mid-cycle')).not.toBeInTheDocument()
    fireEvent.mouseEnter(carried)
    expect(await screen.findByText('Carried over from the previous cycle.')).toBeInTheDocument()
  })

  it('renders nothing when neither badge applies', () => {
    const { container } = render(
      <TicketBadges ticket={{ added_mid_cycle: false, carry_count: 0, cycle_key: null }} />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('treats missing fields as no badge', () => {
    const { container } = render(<TicketBadges ticket={{}} />)
    expect(container).toBeEmptyDOMElement()
  })
})
