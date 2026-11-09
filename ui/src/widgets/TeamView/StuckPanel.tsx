import { Card, Empty, Flex, Tag, Tooltip, Typography, theme } from 'antd'
import { blockerDayLabel, showsAgeReason, type StuckTicket } from '@/entities/Team'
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
  /** The server's team day (`TeamStatus.today`), for the `today` / `yesterday` of a daily blocker. */
  today?: string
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
 * with no status change for `stuckAfterDays` team days or more, and open tickets named as a
 * blocker in a daily since yesterday (5.4 D-14, U30), in the server's order. Each row's meta says
 * why by `reasons`: `No status change for N days` for the age reason (also when `reasons` is
 * absent: a server before 5.4) and `Blocker in {name}'s daily · today` for the daily reason; a row
 * can carry both. The `Daily blocker` tag belongs to ticket rows on person cards and My work
 * (UI-SPEC "Stuck feed"), so it is not repeated here next to the meta line. The panel lists tickets with their owners; it never
 * ranks or flags a person.
 */
export const StuckPanel = ({ items, stuckAfterDays, today }: Props) => {
  const { token } = theme.useToken()
  const n = plural(stuckAfterDays, 'day')

  return (
    <Card title="Stuck">
      <Flex vertical gap={8}>
        <Text type="secondary">
          {`Tickets in progress, in review or blocked with no status change for ${n} or more, and open tickets named as a blocker in a daily since yesterday. Oldest first.`}
        </Text>
        {items.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={`Nothing is stuck. Every ticket in progress, in review or blocked changed status in the last ${n}, and no daily since yesterday names an open ticket as a blocker.`}
          />
        ) : (
          <Flex vertical>
            {items.map((t, i) => {
              const blocker = t.daily_blocker ?? null
              const when = blocker ? blockerDayLabel(blocker.day, today) : ''
              return (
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
                      {showsAgeReason(t) && (
                        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                          {`No status change for ${plural(t.stuck_days, 'day')}`}
                        </Text>
                      )}
                      {blocker && (
                        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                          {`Blocker in ${blocker.user_name}'s daily · ${when}`}
                        </Text>
                      )}
                    </>
                  }
                />
              )
            })}
          </Flex>
        )}
      </Flex>
    </Card>
  )
}
