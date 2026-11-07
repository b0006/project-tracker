import type { CSSProperties } from 'react'
import { Typography } from 'antd'
import { formatTicketKey } from '@/shared/lib/tickets/ticketKey'

interface Props {
  id: number
  /** The server's key (`ticket.key`, `event.ticket_key`, `hit.ticket_key`); falls back to UL-{id}. */
  ticketKey?: string | null
}

// A key must never break mid-token ("U/L/-/9" on a narrow card), and in a flex row such as the
// board card header it must not be the element that shrinks: the neighbours wrap instead (G-02-13).
const KEY_STYLE: CSSProperties = { whiteSpace: 'nowrap', flexShrink: 0 }

// UI-SPEC "Component Inventory: TicketKey": the one place a ticket key is drawn. Props are the
// id plus the optional server key (not a `ticket` object) so tickets, events and search hits
// all use it without reshaping. `key` itself is reserved by React, hence `ticketKey`.
export const TicketKey = ({ id, ticketKey }: Props) => (
  <Typography.Text code style={KEY_STYLE}>
    {ticketKey || formatTicketKey(id)}
  </Typography.Text>
)
