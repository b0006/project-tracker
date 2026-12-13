import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { DocStatusTag, LeadOnlyTag, RepoTag } from './DocTags'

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

describe('DocStatusTag', () => {
  it.each([
    ['proposed', 'Proposed', 'ant-tag-warning', '.anticon-clock-circle'],
    ['accepted', 'Accepted', 'ant-tag-success', '.anticon-check-circle'],
    ['superseded', 'Superseded', null, '.anticon-stop'],
  ] as const)('renders %s as an outlined tag with its preset, icon and word', (status, word, preset, icon) => {
    render(<DocStatusTag status={status} />)
    const tag = screen.getByText(word).closest('.ant-tag')!
    expect(tag).toHaveClass('ant-tag-outlined')
    if (preset) expect(tag).toHaveClass(preset)
    else expect(tag.className).not.toMatch(/ant-tag-(warning|success|error|processing)/)
    const svg = tag.querySelector(icon)
    expect(svg).not.toBeNull()
    expect(svg).toHaveAttribute('aria-hidden', 'true')
  })

  it('renders nothing for an unknown or missing status', () => {
    const { container } = render(<DocStatusTag status={null} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('RepoTag', () => {
  it('says Maintained in the repo with the GitHub icon and explains it in a tooltip', async () => {
    render(<RepoTag />)
    const word = screen.getByText('Maintained in the repo')
    expect(word.closest('.ant-tag')?.querySelector('.anticon-github')).not.toBeNull()
    fireEvent.mouseEnter(word)
    expect(
      await screen.findByText(
        'This page is synced from the repo on every release. Change it with a pull request.',
      ),
    ).toBeInTheDocument()
  })
})

describe('LeadOnlyTag', () => {
  it('says Lead only with the lock icon', () => {
    render(<LeadOnlyTag />)
    const tag = screen.getByText('Lead only').closest('.ant-tag')!
    expect(tag.querySelector('.anticon-lock')).toHaveAttribute('aria-hidden', 'true')
  })
})
