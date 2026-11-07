import { Card, Empty, Flex, Tag, Tooltip, Typography, theme } from 'antd'
import type { StuckTicket } from '@/entities/Team'
import type { TicketStatus } from '@/entities/Ticket'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { plural } from '@/shared/lib/plural'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { TeamTicketRow } from './TeamTicketRow'

const { Text } = Typography

interface Props {
  /** The server's stuck list, oldest first; rendered in that order. */
  items: StuckTicket[]
  /** `STUCK_AFTER_DAYS` from the server, for the subtitle and the empty copy. */
  stuckAfterDays: number
}

const Assignees = ({ assignees }: Pick<StuckTicket, 'assignees'>) => {
  if (assignees.length === 0) return <Text type="secondary">Unassigned</Text>
  return (
    <Flex gap={4}>
      {assignees.map((a) => (
        <Tooltip key={a.username} title={a.name}>
          <span role="img" aria-label={a.name}>
            <UserAvatar name={a.name} size="small" />
          </span>
        </Tooltip>
      ))}
    </Flex>
  )
}

/**
 * The team's stuck tickets (D-15, UI-SPEC "Card Stuck", U14): in progress, in review or blocked
 * with no status change for `stuckAfterDays` team days or more, oldest first as the server sends
 * them. The panel lists tickets with their owners; it never ranks or flags a person.
 */
export const StuckPanel = ({ items, stuckAfterDays }: Props) => {
  const { token } = theme.useToken()
  const n = plural(stuckAfterDays, 'day')

  return (
    <Card title="Stuck">
      <Flex vertical gap={8}>
        <Text type="secondary">
          {`Tickets in progress, in review or blocked with no status change for ${n} or more. Oldest first.`}
        </Text>
        {items.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={`Nothing is stuck. Every ticket in progress, in review or blocked changed status in the last ${n}.`}
          />
        ) : (
          <Flex vertical>
            {items.map((t, i) => (
              <TeamTicketRow
                key={t.id}
                ticket={t}
                first={i === 0}
                trailing={
                  <>
                    <Tag
                      color={STATUS_COLOR[t.status as TicketStatus] ?? 'default'}
                      style={{ marginInlineEnd: 0 }}
                    >
                      {t.status}
                    </Tag>
                    <Assignees assignees={t.assignees} />
                    <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                      {`No status change for ${plural(t.stuck_days, 'day')}`}
                    </Text>
                  </>
                }
              />
            ))}
          </Flex>
        )}
      </Flex>
    </Card>
  )
}
