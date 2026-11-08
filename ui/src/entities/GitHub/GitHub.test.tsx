import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PrBadge, type PrSummary } from '@/entities/GitHub'

// AntD's Tooltip measures its popup; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const summary = (over: Partial<PrSummary> = {}): PrSummary => ({
  count: 1,
  state: 'open',
  review: 'review_required',
  ci: 'none',
  ...over,
})

describe('PrBadge (D-25, UI-SPEC U8)', () => {
  it('an open PR with approval and passing CI is one calm tag; the details live in the tooltip', async () => {
    render(<PrBadge pr={summary({ count: 2, review: 'approved', ci: 'success' })} />)
    const tag = screen.getByLabelText('Pull request: open, approved')
    expect(tag).toHaveTextContent('PR open')
    expect(tag.className).toContain('ant-tag-outlined')
    // Approved / passed are tooltip-only: no extra tags on the card.
    expect(screen.queryByText('Approved')).not.toBeInTheDocument()
    expect(screen.queryByText('CI passed')).not.toBeInTheDocument()

    fireEvent.mouseEnter(tag)
    await waitFor(() =>
      expect(
        screen.getByText('2 pull requests. Most advanced: open. Review: approved. CI: passed.'),
      ).toBeInTheDocument(),
    )
  })

  it('changes requested and CI failing add their compact tags and the aria-label says both', () => {
    render(<PrBadge pr={summary({ review: 'changes_requested', ci: 'failure' })} />)
    expect(
      screen.getByLabelText('Pull request: open, changes requested, CI failing'),
    ).toHaveTextContent('PR open')
    expect(screen.getByText('Changes requested')).toBeInTheDocument()
    expect(screen.getByText('CI failing')).toBeInTheDocument()
  })

  it('review needed is spelled out in the aria-label of an open PR', () => {
    render(<PrBadge pr={summary({ ci: 'failure' })} />)
    expect(screen.getByLabelText('Pull request: open, review needed, CI failing')).toBeInTheDocument()
  })

  it.each([
    ['draft' as const, 'Pull request: draft', 'Draft PR'],
    ['merged' as const, 'Pull request: merged', 'Merged'],
    ['closed' as const, 'Pull request: closed without merging', 'PR closed'],
  ])('state %s reads "%s"', (state, label, text) => {
    render(<PrBadge pr={summary({ state, review: 'none' })} />)
    expect(screen.getByLabelText(label)).toHaveTextContent(text)
  })

  it('the tooltip says none for a missing review or CI and pluralizes one PR', async () => {
    render(<PrBadge pr={summary({ state: 'draft', review: 'none', ci: 'pending' })} />)
    fireEvent.mouseEnter(screen.getByLabelText('Pull request: draft'))
    await waitFor(() =>
      expect(
        screen.getByText('1 pull request. Most advanced: draft. Review: none. CI: running.'),
      ).toBeInTheDocument(),
    )
  })

  it.each([[null], [undefined]])('pr %s renders nothing', (pr) => {
    const { container } = render(<PrBadge pr={pr} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('shows only the summary fields: a title-like markup string never reaches the badge', () => {
    // A malicious API row could carry extra fields; the badge reads only count/state/review/ci.
    const pr = { ...summary(), title: '<img src=x onerror=alert(1)>' } as PrSummary
    const { container } = render(<PrBadge pr={pr} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).not.toContain('onerror')
  })

  it('the tags are not focusable and are plain (non-link) elements', () => {
    const { container } = render(<PrBadge pr={summary({ review: 'changes_requested', ci: 'failure' })} />)
    expect(container.querySelector('[tabindex]')).toBeNull()
    expect(container.querySelector('a, button')).toBeNull()
  })
})
