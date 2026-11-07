import type { ReactNode } from 'react'
import { Flex, theme } from 'antd'
import { Link } from 'react-router-dom'
import { TicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'

interface Props {
  ticket: { id: number; key: string; title: string }
  /** Tags or a button after the title (StuckTag, Take, status, …). */
  trailing?: ReactNode
  /** The first row of a list draws no top border. */
  first?: boolean
}

/**
 * One ticket row on the team views (UI-SPEC Interaction Contract 8, the `UnassignedPanel`
 * pattern): key · one-line title link with the full title in `title` · trailing slot. The title
 * keeps a 120px basis, so on a narrow card the trailing items wrap under it instead of crushing it.
 */
export const TeamTicketRow = ({ ticket, trailing, first }: Props) => {
  const { token } = theme.useToken()
  return (
    <Flex
      align="center"
      gap={8}
      wrap
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <TicketKey id={ticket.id} ticketKey={ticket.key} />
      <Link
        to={getRouteTicket(ticket.key || ticket.id)}
        title={ticket.title}
        style={{
          flex: '1 1 120px',
          minWidth: 0,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
        }}
      >
        {ticket.title}
      </Link>
      {trailing}
    </Flex>
  )
}
