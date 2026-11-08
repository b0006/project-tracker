import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { TicketDocLink } from '@/entities/Ticket'
import { TicketDocLinks } from './TicketDocLinks'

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
})
