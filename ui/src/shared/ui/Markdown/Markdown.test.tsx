import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { Markdown } from './Markdown'

const renderMd = (md: string) =>
  render(
    <MemoryRouter>
      <Markdown>{md}</Markdown>
    </MemoryRouter>,
  )

describe('Markdown ticket autolinks', () => {
  it.each(['See UL-42 now', 'See ul-42 now', 'See #42 now', 'UL-42', '(#42).'])(
    'links %j as UL-42 to /tickets/UL-42',
    (md) => {
      renderMd(md)
      const link = screen.getByRole('link', { name: 'UL-42' })
      expect(link).toHaveAttribute('href', '/tickets/UL-42')
    },
  )

  it.each(['abc#42x', 'UL-42x', 'abc#42', 'XUL-42', '#0 and UL-0'])('leaves %j as plain text', (md) => {
    renderMd(md)
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText(md)).toBeInTheDocument()
  })

  it('links several refs in one paragraph', () => {
    renderMd('Blocked by #7, see UL-8')
    expect(screen.getByRole('link', { name: 'UL-7' })).toHaveAttribute('href', '/tickets/UL-7')
    expect(screen.getByRole('link', { name: 'UL-8' })).toHaveAttribute('href', '/tickets/UL-8')
  })
})
