import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { TicketDocLink } from '@/entities/Ticket'
import { TicketDocLinks } from './TicketDocLinks'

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

const TOOLTIP =
  "This link points to a doc that isn't there anymore. It may have been renamed. Edit the link in the description or comment."

const link = (over: Partial<TicketDocLink> = {}): TicketDocLink => ({
  path: 'tracker/architecture',
  anchor: 'data-model',
  page_title: 'Architecture: Project Tracker',
  section_heading: 'Data model',
  exists: true,
  ...over,
})

const renderCard = (links: TicketDocLink[]) =>
  render(
    <MemoryRouter>
      <TicketDocLinks links={links} />
    </MemoryRouter>,
  )

describe('TicketDocLinks (D-09, U28)', () => {
  it('renders no card for a ticket without doc links', () => {
    const { container } = renderCard([])
    expect(container).toBeEmptyDOMElement()
    expect(screen.queryByText('Docs')).not.toBeInTheDocument()
  })

  it('shows a section link as "page › section" and a page link as its title, in order', () => {
    renderCard([
      link(),
      link({ path: 'conventions/frontend', anchor: null, page_title: 'Frontend', section_heading: null }),
    ])
    expect(screen.getByText('Docs')).toBeInTheDocument()
    const section = screen.getByRole('link', { name: 'Architecture: Project Tracker › Data model' })
    expect(section).toHaveAttribute('href', '/docs/tracker/architecture#data-model')
    expect(section).toHaveAttribute('title', 'Architecture: Project Tracker › Data model')
    const page = screen.getByRole('link', { name: 'Frontend' })
    expect(page).toHaveAttribute('href', '/docs/conventions/frontend')
    const links = screen.getAllByRole('link')
    expect(links.indexOf(section)).toBeLessThan(links.indexOf(page))
  })

  it('encodes a Cyrillic anchor in the href', () => {
    renderCard([
      link({
        path: 'guides/mcp-setup',
        anchor: '1-получите-личный-токен',
        page_title: 'MCP',
        section_heading: '1. Получите личный токен',
      }),
    ])
    expect(screen.getByRole('link', { name: 'MCP › 1. Получите личный токен' })).toHaveAttribute(
      'href',
      `/docs/guides/mcp-setup#${encodeURIComponent('1-получите-личный-токен')}`,
    )
  })

  it('renders a markup title as text, never as HTML (T-05-46)', () => {
    const { container } = renderCard([
      link({ page_title: '<img src=x onerror=alert(1)>', section_heading: '<b>bold</b>' }),
    ])
    expect(screen.getByText('<img src=x onerror=alert(1)> › <b>bold</b>')).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('b')).toBeNull()
  })

  it('a missing section shows the warning icon, the code path and "Missing section", and stays a link', async () => {
    const { container } = renderCard([
      link({ anchor: 'gone', section_heading: null, exists: false }),
    ])
    const row = screen.getByRole('link', { name: /Missing section/ })
    expect(row).toHaveAttribute('href', '/docs/tracker/architecture#gone')
    expect(screen.getByText('/docs/tracker/architecture#gone').closest('code')).not.toBeNull()
    expect(screen.getByText('Missing section')).toBeInTheDocument()
    expect(screen.queryByText('Missing page')).not.toBeInTheDocument()
    const icon = container.querySelector('.anticon-exclamation-circle')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
    // The page title is not shown as the link text: the row names the stale path.
    expect(screen.queryByText(/Architecture: Project Tracker ›/)).not.toBeInTheDocument()
    fireEvent.mouseEnter(row)
    expect(await screen.findByText(TOOLTIP)).toBeInTheDocument()
  })

  it('a missing page (or one hidden from the reader) shows "Missing page" and no #fragment without an anchor', async () => {
    renderCard([
      link({ path: 'product/nope', anchor: null, page_title: null, section_heading: null, exists: false }),
    ])
    const row = screen.getByRole('link', { name: /Missing page/ })
    expect(row).toHaveAttribute('href', '/docs/product/nope')
    expect(screen.getByText('/docs/product/nope').closest('code')).not.toBeNull()
    expect(screen.queryByText('Missing section')).not.toBeInTheDocument()
    fireEvent.mouseEnter(row)
    expect(await screen.findByText(TOOLTIP)).toBeInTheDocument()
  })

  it('a missing link with an anchor to a missing page shows the full path and "Missing page"', () => {
    renderCard([
      link({ path: 'lead/memo', anchor: 'flow', page_title: null, section_heading: null, exists: false }),
    ])
    expect(screen.getByText('/docs/lead/memo#flow')).toBeInTheDocument()
    expect(screen.getByText('Missing page')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Missing page/ })).toHaveAttribute('href', '/docs/lead/memo#flow')
  })
})
