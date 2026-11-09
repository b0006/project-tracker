import { Flex, theme, Tooltip, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { OptionalTag } from '@/entities/Phase'
import { TicketKey } from '@/entities/Ticket'
import { TzCode, TzStatusTag, type TzItemRow, type TzTicketRef } from '@/entities/TzItem'
import { TzStatusSelect } from '@/features/SetTzStatus'
import { getRouteTicket } from '@/shared/const/router'

const { Text } = Typography

/**
 * One linked ticket on line 4: its key as a link to the ticket, with `{key} · {title} · {status}`
 * as the tooltip and as the link's title (React text, so a title with markup stays text).
 */
const TicketRef = ({ ticket }: { ticket: TzTicketRef }) => {
  const label = `${ticket.key} · ${ticket.title} · ${ticket.status}`
  return (
    <Tooltip title={label}>
      <Link to={getRouteTicket(ticket.key)} title={label} style={{ flex: 'none' }}>
        <TicketKey id={ticket.id} ticketKey={ticket.key} />
      </Link>
    </Tooltip>
  )
}

interface Props {
  item: TzItemRow
  /** The page passes the role; the widget reads none (FSD). */
  isLead: boolean
  /** The first row under a group heading draws no divider above it. */
  first: boolean
}

/**
 * One ТЗ item (UI-SPEC "Item row"): line 1 the code, Optional when optional, and at the right the
 * lead's status Select or a member's status tag (it wraps to its own line when the row is
 * narrow); line 2 the Russian text, never clamped; line 4 the linked tickets in key order.
 */
export const ItemRow = ({ item, isLead, first }: Props) => {
  const { token } = theme.useToken()
  const tickets = [...item.tickets].sort((a, b) => a.id - b.id)
  return (
    <li
      style={{
        padding: '16px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex vertical gap={8}>
        <Flex wrap gap={8} justify="space-between" align="center">
          <Flex gap={4} align="center">
            <TzCode code={item.code} />
            {item.optional && <OptionalTag />}
          </Flex>
          {isLead ? <TzStatusSelect item={item} /> : <TzStatusTag status={item.status} />}
        </Flex>
        <div lang="ru" style={{ overflowWrap: 'anywhere' }}>
          {item.text}
        </div>
        <Flex wrap gap={8} align="center" style={{ fontSize: token.fontSizeSM }}>
          {tickets.length === 0 ? (
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              No tickets linked.
            </Text>
          ) : (
            <>
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                Tickets:
              </Text>
              {tickets.map((ticket) => (
                <TicketRef key={ticket.id} ticket={ticket} />
              ))}
            </>
          )}
        </Flex>
      </Flex>
    </li>
  )
}
