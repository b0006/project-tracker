import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PrBadge, PrRow, type PrSummary, type TeamPr } from '@/entities/GitHub'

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

// A GitHub tag by the text a screen reader reads (its visually hidden meaning, ui1 WR-03).
const tagNamed = (scope: Pick<typeof screen, 'getByText'>, name: string) =>
  scope.getByText(name, { selector: '[data-visually-hidden]' }).closest('.ant-tag') as HTMLElement

// The text left once every `aria-hidden` subtree is removed: what a screen reader reads.
const spokenText = (root: HTMLElement) => {
  const copy = root.cloneNode(true) as HTMLElement
  copy.querySelectorAll('[aria-hidden="true"]').forEach((n) => n.remove())
  return (copy.textContent ?? '').replace(/\s+/g, ' ').trim()
}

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
    const tag = tagNamed(screen, 'Pull request: open, approved')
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
      tagNamed(screen, 'Pull request: open, changes requested, CI failing'),
    ).toHaveTextContent('PR open')
    expect(screen.getByText('Changes requested')).toBeInTheDocument()
    expect(screen.getByText('CI failing')).toBeInTheDocument()
  })

  it('review needed is spelled out in the aria-label of an open PR', () => {
    render(<PrBadge pr={summary({ ci: 'failure' })} />)
    expect(tagNamed(screen, 'Pull request: open, review needed, CI failing')).toBeInTheDocument()
  })

  it.each([
    ['draft' as const, 'Pull request: draft', 'Draft PR'],
    ['merged' as const, 'Pull request: merged', 'Merged'],
    ['closed' as const, 'Pull request: closed without merging', 'PR closed'],
  ])('state %s reads "%s"', (state, label, text) => {
    render(<PrBadge pr={summary({ state, review: 'none' })} />)
    expect(tagNamed(screen, label)).toHaveTextContent(text)
  })

  it('the tooltip says none for a missing review or CI and pluralizes one PR', async () => {
    render(<PrBadge pr={summary({ state: 'draft', review: 'none', ci: 'pending' })} />)
    fireEvent.mouseEnter(tagNamed(screen, 'Pull request: draft'))
    await waitFor(() =>
      expect(
        screen.getByText('1 pull request. Most advanced: draft. Review: none. CI: running.'),
      ).toBeInTheDocument(),
    )
  })

  // ui1 WR-03: the meaning is read as text, once: the visible word is hidden from screen
  // readers and the role-less tag span carries no aria-label.
  it('reads the full meaning as text, not as an aria-label', () => {
    render(<PrBadge pr={summary({ review: 'changes_requested', ci: 'failure' })} />)
    const tag = tagNamed(screen, 'Pull request: open, changes requested, CI failing')
    expect(tag).not.toHaveAttribute('aria-label')
    expect(screen.getByText('PR open')).toHaveAttribute('aria-hidden', 'true')
  })

  // R2 ui WR-01: the compact Changes requested / CI failing tags repeat what the state tag's
  // hidden text already says, so they are hidden from assistive tech and the badge reads once.
  it('reads the whole badge once: the compact tags are hidden from screen readers', () => {
    const { container } = render(
      <PrBadge pr={summary({ review: 'changes_requested', ci: 'failure' })} />,
    )
    expect(spokenText(container)).toBe('Pull request: open, changes requested, CI failing')
    expect(screen.getByText('Changes requested').closest('[aria-hidden="true"]')).not.toBeNull()
    expect(screen.getByText('CI failing').closest('[aria-hidden="true"]')).not.toBeNull()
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

const teamPr = (over: Partial<TeamPr> = {}): TeamPr => ({
  repo: 'ulbi-project-group-12/project-tracker',
  repo_name: 'project-tracker',
  number: 12,
  title: 'Login page',
  url: 'https://github.com/ulbi-project-group-12/project-tracker/pull/12',
  state: 'open',
  review_state: 'review_required',
  ci_state: 'none',
  head_ref: 'feat/UL-42-login',
  ticket_keys: ['UL-42'],
  author: { login: 'ivan-dev', name: 'Ivan Petrov', user_id: 3 },
  waiting_days: null,
  requested_on: null,
  updated_at: '2026-11-12T10:00:00Z',
  ...over,
})

describe('PrRow (D-26, UI-SPEC Interaction Contract 4)', () => {
  it('renders the title as a GitHub link in a new tab, the short ref, the key slot, the author and the trailing slot', () => {
    render(
      <PrRow
        pr={teamPr()}
        keySlot={<span>KEY-SLOT</span>}
        trailing={<span>TRAILING-SLOT</span>}
      />,
    )
    const link = screen.getByRole('link', { name: 'Login page' })
    expect(link).toHaveAttribute('href', 'https://github.com/ulbi-project-group-12/project-tracker/pull/12')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    const ref = screen.getByText('project-tracker#12')
    // The repo name drops the org; the full owner/name is in the title attribute.
    expect(ref).toHaveAttribute('title', 'ulbi-project-group-12/project-tracker#12')
    expect(screen.getByText('KEY-SLOT')).toBeInTheDocument()
    expect(screen.getByText('Ivan Petrov')).toBeInTheDocument()
    expect(screen.getByText('TRAILING-SLOT')).toBeInTheDocument()
  })

  it('shows an unmapped author as @login', () => {
    render(<PrRow pr={teamPr({ author: { login: 'ghost-dev', name: null, user_id: null } })} />)
    expect(screen.getByText('@ghost-dev')).toBeInTheDocument()
  })

  it('renders a markup title as literal text, never as HTML', () => {
    const { container } = render(<PrRow pr={teamPr({ title: '<img src=x onerror=alert(1)>' })} />)
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByRole('link', { name: '<img src=x onerror=alert(1)>' })).toBeInTheDocument()
  })

  it('ellipsizes a 200-character title on one line with the full text in title', () => {
    const long = 'A'.repeat(200)
    render(<PrRow pr={teamPr({ title: long })} />)
    const link = screen.getByRole('link', { name: long })
    expect(link.getAttribute('title')).toContain(long)
    const text = screen.getByText(long)
    expect(text).toHaveStyle({ whiteSpace: 'nowrap', textOverflow: 'ellipsis', overflow: 'hidden' })
  })

  it('drops the link for a non-GitHub URL and falls back to PR #n for a missing title', () => {
    render(<PrRow pr={teamPr({ title: null, url: 'javascript:alert(1)' })} />)
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText('PR #12')).toBeInTheDocument()
  })
})
