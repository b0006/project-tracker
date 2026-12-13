import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { CiTag, LinkedOnlyTag, PrStateTag, ReviewTag, RevertTag } from './GitHubTags'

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

// AntD's Tooltip measures its popup; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

/** What a screen reader reads from an element: its text without the `aria-hidden` subtrees. */
const spoken = (node: Node): string => {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? ''
  if (node instanceof Element && node.getAttribute('aria-hidden') === 'true') return ''
  return [...node.childNodes].map(spoken).join('')
}

const onlyTag = (container: HTMLElement) => container.querySelector('.ant-tag') as HTMLElement

describe('GitHub tags', () => {
  it.each([
    [{ state: 'open' as const }, 'Pull request: open', 'PR open'],
    [{ state: 'open' as const, compact: true }, 'Pull request: open', 'Open'],
    [{ state: 'open' as const, draft: true }, 'Pull request: draft', 'Draft PR'],
    [{ state: 'draft' as const, compact: true }, 'Pull request: draft', 'Draft'],
    [{ state: 'merged' as const }, 'Pull request: merged', 'Merged'],
    [{ state: 'closed' as const }, 'Pull request: closed without merging', 'Closed'],
    [{ state: 'unknown' as const }, 'Pull request: state not known yet', 'PR'],
  ])('PrStateTag %o reads "%s" to a screen reader and shows "%s"', (props, label, text) => {
    const { container } = render(<PrStateTag {...props} />)
    const tag = onlyTag(container)
    // ui1 WR-03: the meaning is real text, never an aria-label on the role-less tag span.
    expect(spoken(tag)).toBe(label)
    expect(tag).not.toHaveAttribute('aria-label')
    expect(screen.getByText(text)).toHaveAttribute('aria-hidden', 'true')
    expect(tag.className).toContain('ant-tag-outlined')
  })

  it('a merge elsewhere reads its reason and opens its tooltip on keyboard focus', async () => {
    const why = 'Merged into develop, not main, so the ticket stays in review.'
    const { container } = render(
      <PrStateTag state="merged" mergedInto="develop" defaultBranch="main" />,
    )
    expect(spoken(onlyTag(container))).toBe(
      'Pull request: merged into develop, not main, so the ticket stays in review.',
    )
    expect(screen.getByText('Merged into develop')).toHaveAttribute('aria-hidden', 'true')
    const wrapper = onlyTag(container).parentElement as HTMLElement
    expect(wrapper).toHaveAttribute('tabindex', '0')
    fireEvent.focus(wrapper)
    await waitFor(() => expect(screen.getByRole('tooltip')).toHaveTextContent(why))
    // R2 ui WR-02: the open tooltip never becomes the focused span's description, or the
    // sentence already in the hidden text would be read twice.
    expect(wrapper).not.toHaveAttribute('aria-describedby')
  })

  it.each([
    [
      <LinkedOnlyTag key="pr" ticketKey="UL-42" />,
      "Linked only. UL-42 is only mentioned in this PR's description or commits, so it doesn't move the ticket. Put UL-42 in the branch name or the PR title to let it move the ticket.",
    ],
    [
      <LinkedOnlyTag key="branch" ticketKey="UL-42" kind="branch" />,
      "Linked only. UL-42 is only mentioned in this branch's commits, so it doesn't move the ticket. Put UL-42 in the branch name to let it move the ticket.",
    ],
    [
      <RevertTag key="revert" />,
      "Revert. This PR reverts earlier work. It's linked and flagged here, but it never moves the ticket.",
    ],
  ])('explained tag %# reads its whole explanation once and is keyboard-focusable', async (el, label) => {
    const { container } = render(el)
    expect(spoken(onlyTag(container))).toBe(label)
    const wrapper = onlyTag(container).parentElement as HTMLElement
    expect(wrapper).toHaveAttribute('tabindex', '0')
    // R2 ui WR-02: focus opens the tooltip, but it never adds a description repeating the text.
    fireEvent.focus(wrapper)
    await waitFor(() => expect(screen.getByRole('tooltip')).toBeInTheDocument())
    expect(wrapper).not.toHaveAttribute('aria-describedby')
  })

  /**
   * Whether a tooltip is showing. A closing one is gone, hidden, or in its leave motion (jsdom never
   * ends the motion, so a closed popup stays in the DOM with the `-leave` class).
   */
  const tooltipShown = () => {
    const popup = screen.queryByRole('tooltip')?.closest('.ant-tooltip')
    return !!popup && !/(^|\s)ant-tooltip-hidden(\s|$)|-leave(\s|$)/.test(popup.className)
  }

  // WCAG 1.4.13 (UI audit fix 1, IN-03): Esc hides the explanation without moving focus or the
  // pointer. AntD 6's trigger already does it (a window Esc stack in @rc-component/portal that
  // closes only the topmost popup); these tests pin that, so an AntD upgrade or a controlled
  // `open` in `Explained` cannot quietly lose it. (No modal or drawer hosts these tags: they live in
  // the Development panel on the ticket page.)
  it.each([
    ['Linked only', <LinkedOnlyTag key="pr" ticketKey="UL-42" />],
    ['Revert', <RevertTag key="revert" />],
    ['Merged into', <PrStateTag key="m" state="merged" mergedInto="develop" defaultBranch="main" />],
  ])('Esc on the focused %s tag closes its tooltip and keeps focus', async (_, el) => {
    const { container } = render(el)
    const wrapper = onlyTag(container).parentElement as HTMLElement
    wrapper.focus()
    fireEvent.focus(wrapper)
    await waitFor(() => expect(tooltipShown()).toBe(true))

    fireEvent.keyDown(wrapper, { key: 'Escape' })
    await waitFor(() => expect(tooltipShown()).toBe(false))
    expect(document.activeElement).toBe(wrapper)
    // R2 ui WR-02 still holds: no description on the wrapper, and the sentence stays in the text.
    expect(wrapper).not.toHaveAttribute('aria-describedby')
    expect(spoken(onlyTag(container))).toMatch(/^(Linked only|Revert|Pull request: merged into)/)

    // The next focus shows it again.
    fireEvent.blur(wrapper)
    fireEvent.focus(wrapper)
    await waitFor(() => expect(tooltipShown()).toBe(true))
  })

  it('Esc closes a tooltip opened by hover while focus is elsewhere', async () => {
    const { container } = render(<RevertTag />)
    const wrapper = onlyTag(container).parentElement as HTMLElement
    fireEvent.mouseEnter(wrapper)
    await waitFor(() => expect(tooltipShown()).toBe(true))
    fireEvent.keyDown(document.body, { key: 'Escape' })
    await waitFor(() => expect(tooltipShown()).toBe(false))
  })

  it('the icon is decoration only', () => {
    const { container } = render(<PrStateTag state="open" />)
    expect(container.querySelector('.anticon')).toHaveAttribute('aria-hidden', 'true')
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

  // ui1 IN-01: a state from a newer server (or a stale cached payload) renders nothing instead of
  // crashing the Development panel or the Team card.
  it('ReviewTag and CiTag render nothing for a state this build does not know', () => {
    const { container } = render(
      <>
        <ReviewTag state={'dismissed' as never} />
        <CiTag state={'neutral' as never} />
      </>,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it.each([
    ['review_required' as const, 'Review needed', 'Review: review needed'],
    ['approved' as const, 'Approved', 'Review: approved'],
    ['changes_requested' as const, 'Changes requested', 'Review: changes requested'],
  ])('ReviewTag %s shows "%s" and reads "%s"', (state, text, label) => {
    const { container } = render(<ReviewTag state={state} />)
    expect(screen.getByText(text)).toBeInTheDocument()
    expect(spoken(onlyTag(container))).toBe(label)
  })

  it.each([
    ['pending' as const, 'CI running', 'CI checks: running'],
    ['success' as const, 'CI passed', 'CI checks: passed'],
    ['failure' as const, 'CI failing', 'CI checks: failing'],
  ])('CiTag %s shows "%s" and reads "%s"', (state, text, label) => {
    const { container } = render(<CiTag state={state} />)
    expect(screen.getByText(text)).toBeInTheDocument()
    expect(spoken(onlyTag(container))).toBe(label)
  })
})
