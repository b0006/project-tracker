import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { ReadinessTag } from '@/entities/Ticket'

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

// AntD's Tooltip measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const FIVE = ['UL-7', 'UL-8', 'UL-9', 'UL-10', 'UL-11']

const renderTag = (props: Parameters<typeof ReadinessTag>[0]) =>
  render(
    <MemoryRouter>
      <ReadinessTag {...props} />
    </MemoryRouter>,
  )

const keyLinks = () => screen.queryAllByRole('link').map((a) => a.textContent)

describe('ReadinessTag', () => {
  it('reads Ready with the success preset and an aria-hidden icon', () => {
    renderTag({ status: 'TODO', readiness: { ready: true, blocked_by: [], blocks_count: 0 } })
    const tag = screen.getByText('Ready').closest('.ant-tag') as HTMLElement
    expect(tag).toHaveClass('ant-tag-success')
    expect(tag.querySelector('.anticon')).toHaveAttribute('aria-hidden')
  })

  it('reads Blocked by with two key links, then Blocks 3; never the BLOCKED red', () => {
    renderTag({ status: 'TODO', readiness: { ready: false, blocked_by: ['UL-7', 'UL-8'], blocks_count: 3 } })
    const blocked = screen.getByText(/Blocked by/).closest('.ant-tag') as HTMLElement
    expect(blocked).toHaveTextContent(/^Blocked by UL-7, UL-8$/)
    expect(blocked).not.toHaveClass('ant-tag-red')
    expect(blocked).not.toHaveClass('ant-tag-error')
    expect(screen.getByRole('link', { name: 'UL-7' })).toHaveAttribute('href', '/tickets/UL-7')
    expect(screen.getByRole('link', { name: 'UL-8' })).toHaveStyle({ whiteSpace: 'nowrap' })
    const blocks = screen.getByText('Blocks 3').closest('.ant-tag') as HTMLElement
    // Blocks comes after the first tag.
    expect(blocked.compareDocumentPosition(blocks) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    for (const icon of document.querySelectorAll('.anticon')) {
      expect(icon).toHaveAttribute('aria-hidden')
    }
  })

  it('names a key link with its title when the titles are known', () => {
    renderTag({
      status: 'TODO',
      readiness: { ready: false, blocked_by: ['UL-7'], blocks_count: 0 },
      titles: { 'UL-7': 'Login form' },
    })
    expect(screen.getByRole('link', { name: 'UL-7: Login form' })).toHaveTextContent('UL-7')
  })

  it('shows 3 keys and a focusable +2 whose label and tooltip list the rest', async () => {
    renderTag({ status: 'TODO', readiness: { ready: false, blocked_by: FIVE, blocks_count: 0 } })
    expect(keyLinks()).toEqual(['UL-7', 'UL-8', 'UL-9'])
    const more = screen.getByLabelText('2 more: UL-10, UL-11')
    expect(more).toHaveTextContent('+2')
    expect(more).toHaveAttribute('tabindex', '0')
    fireEvent.focus(more)
    expect(await screen.findByRole('tooltip')).toHaveTextContent('UL-10, UL-11')
  })

  it('full lists every key with no overflow', () => {
    renderTag({ status: 'TODO', readiness: { ready: false, blocked_by: FIVE, blocks_count: 0 }, full: true })
    expect(keyLinks()).toEqual(FIVE)
    expect(screen.queryByText(/^\+\d+$/)).not.toBeInTheDocument()
  })

  it('renders nothing for a closed ticket or a row without readiness', () => {
    const { container, rerender } = renderTag({
      status: 'DONE',
      readiness: { ready: false, blocked_by: ['UL-7'], blocks_count: 3 },
    })
    expect(container).toBeEmptyDOMElement()
    rerender(
      <MemoryRouter>
        <ReadinessTag status="TODO" />
      </MemoryRouter>,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
