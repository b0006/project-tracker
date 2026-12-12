import { Card, Empty, Flex, Tag, Tooltip, Typography, theme } from 'antd'
import { blockerDayLabel, daysWord, showsAgeReason, type StuckTicket } from '@/entities/Team'
import type { TicketStatus } from '@/entities/Ticket'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { useLanguageContext } from '@/shared/lib/language'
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
  const { t } = useLanguageContext()
  if (assignees.length === 0) return <Text type="secondary">{t('team.unassigned')}</Text>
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
  const { t, language } = useLanguageContext()
  const n = daysWord(stuckAfterDays, language)

  return (
    <Card title={t('team.stuck')}>
      <Flex vertical gap={8}>
        <Text type="secondary">{t('team.stuckSubtitle', { days: n })}</Text>
        {items.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={t('team.stuckEmpty', { days: n })}
          />
        ) : (
          <Flex vertical>
            {items.map((item, i) => {
              const blocker = item.daily_blocker ?? null
              const when = blocker ? blockerDayLabel(blocker.day, today, language) : ''
              return (
                <TeamTicketRow
                  key={item.id}
                  ticket={item}
                  first={i === 0}
                  trailing={
                    <>
                      <Tag
                        color={STATUS_COLOR[item.status as TicketStatus] ?? 'default'}
                        style={{ marginInlineEnd: 0 }}
                      >
                        {item.status}
                      </Tag>
                      <Assignees assignees={item.assignees} />
                      {showsAgeReason(item) && (
                        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                          {t('team.noStatusChange', {
                            days: daysWord(item.stuck_days ?? 0, language),
                          })}
                        </Text>
                      )}
                      {blocker && (
                        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                          {t('team.blockerInDaily', { name: blocker.user_name, when })}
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
