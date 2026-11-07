import { Typography } from 'antd'
import { formatTicketKey } from '@/shared/lib/tickets/ticketKey'

interface Props {
  id: number
  /** The server's key (`ticket.key`, `event.ticket_key`, `hit.ticket_key`); falls back to UL-{id}. */
  ticketKey?: string | null
}

// UI-SPEC "Component Inventory: TicketKey": the one place a ticket key is drawn. Props are the
// id plus the optional server key (not a `ticket` object) so tickets, events and search hits
// all use it without reshaping. `key` itself is reserved by React, hence `ticketKey`.
export const TicketKey = ({ id, ticketKey }: Props) => (
  <Typography.Text code>{ticketKey || formatTicketKey(id)}</Typography.Text>
)
