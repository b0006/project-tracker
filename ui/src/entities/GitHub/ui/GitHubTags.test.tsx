import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CiTag, PrStateTag, ReviewTag } from './GitHubTags'

describe('GitHub tags', () => {
  it.each([
    [{ state: 'open' as const }, 'Pull request: open', 'PR open'],
    [{ state: 'open' as const, compact: true }, 'Pull request: open', 'Open'],
    [{ state: 'open' as const, draft: true }, 'Pull request: draft', 'Draft PR'],
    [{ state: 'draft' as const, compact: true }, 'Pull request: draft', 'Draft'],
    [{ state: 'merged' as const }, 'Pull request: merged', 'Merged'],
    [{ state: 'merged' as const, mergedInto: 'develop' }, 'Pull request: merged into develop', 'Merged into develop'],
    [{ state: 'closed' as const }, 'Pull request: closed without merging', 'Closed'],
    [{ state: 'unknown' as const }, 'Pull request: state not known yet', 'PR'],
  ])('PrStateTag %o reads "%s"', (props, label, text) => {
    render(<PrStateTag {...props} />)
    const tag = screen.getByLabelText(label)
    expect(tag).toHaveTextContent(text)
    expect(tag.className).toContain('ant-tag-outlined')
  })

  it('ReviewTag and CiTag render nothing for none', () => {
    const { container } = render(
      <>
        <ReviewTag state="none" />
        <CiTag state="none" />
      </>,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it.each([
    ['review_required' as const, 'Review needed'],
    ['approved' as const, 'Approved'],
    ['changes_requested' as const, 'Changes requested'],
  ])('ReviewTag %s reads "%s"', (state, text) => {
    render(<ReviewTag state={state} />)
    expect(screen.getByText(text)).toBeInTheDocument()
  })

  it.each([
    ['pending' as const, 'CI running'],
    ['success' as const, 'CI passed'],
    ['failure' as const, 'CI failing'],
  ])('CiTag %s reads "%s"', (state, text) => {
    render(<CiTag state={state} />)
    expect(screen.getByLabelText(text)).toHaveTextContent(text)
  })
})
