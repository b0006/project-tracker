import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { TicketKey } from '@/entities/Ticket'

// G-02-13: on a narrow board card the key broke one character per line. It must never wrap
// and, in a flex row, never be the element that shrinks.
const keyOf = (text: string) => screen.getByText(text).closest('.ant-typography') as HTMLElement

describe('TicketKey', () => {
  it('falls back to UL-{id} and stays on one line without shrinking', () => {
    render(<TicketKey id={9} />)
    const key = keyOf('UL-9')
    expect(key).toHaveStyle({ whiteSpace: 'nowrap', flexShrink: '0' })
  })

  it('renders the server key with the same style', () => {
    render(<TicketKey id={9} ticketKey="UL-42" />)
    expect(screen.queryByText('UL-9')).not.toBeInTheDocument()
    const key = keyOf('UL-42')
    expect(key).toHaveStyle({ whiteSpace: 'nowrap', flexShrink: '0' })
  })
})
