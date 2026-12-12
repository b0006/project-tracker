import { Alert, Button, Card, Empty, Flex, Skeleton, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { StuckReasonTags, type MyWorkGroup, type TeamTicket } from '@/entities/Team'
import { TicketKey, type TicketPriority } from '@/entities/Ticket'
import { getRouteCycles, getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { TranslationKey } from '@/shared/lib/i18n'
import { PRIORITY_COLOR } from '@/shared/lib/tickets/display'

const { Text } = Typography

// Group labels are words, not status enums (UI-SPEC Copywriting). The server sends the groups in
// this order and only the non-empty ones; the UI keeps its order and never counts.
const GROUP_KEY: Record<string, TranslationKey> = {
  IN_PROGRESS: 'myWork.group.inProgress',
  IN_REVIEW: 'myWork.group.inReview',
  BLOCKED: 'myWork.group.blocked',
  TODO: 'myWork.group.toDo',
  BACKLOG: 'myWork.group.backlog',
  DONE: 'myWork.group.doneThisWeek',
}

interface Props {
  /** `this_week` from `/me/work`; `undefined` while the first load runs. */
  groups: MyWorkGroup[] | undefined
  /** The my-work request failed and there is nothing to show. */
  isError?: boolean
  onReload?: () => void
  /** The server's team day (`MyWork.today`), for a daily blocker's `today` / `yesterday`. */
  today?: string
}

interface RowProps {
  ticket: TeamTicket
  done: boolean
  first: boolean
  today?: string
}

const TicketRow = ({ ticket, done, first, today }: RowProps) => {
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
          color: done ? token.colorTextSecondary : undefined,
        }}
      >
        {ticket.title}
      </Link>
      <Tag
        color={PRIORITY_COLOR[ticket.priority as TicketPriority] ?? 'default'}
        style={{ marginInlineEnd: 0 }}
      >
        {ticket.priority}
      </Tag>
      <StuckReasonTags ticket={ticket} today={today} />
    </Flex>
  )
}

/**
 * "This week" on My work (D-18, DASH-02, UI-SPEC "My work (/)"): my tickets in the active cycle,
 * grouped In progress → In review → Blocked → To do → Backlog → Done this week, each group only
 * when it has tickets and never with a count. Done rows are secondary; stuck rows carry the flag
 * by the Team cards' `reasons` rule (5.4 D-14, U30): `Stuck · N days` for the age reason,
 * the `DailyBlockerTag` when a recent daily named the ticket, both when both apply.
 */
export const MyCycleTicketsPanel = ({ groups, isError, onReload, today }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()

  let body
  if (isError && !groups) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('myWork.workLoadError')}
        description={t('myWork.workLoadErrorDesc')}
        action={<Button onClick={onReload}>{t('myWork.reloadWork')}</Button>}
      />
    )
  } else if (!groups) {
    body = <Skeleton active paragraph={{ rows: 4 }} />
  } else if (groups.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <Flex vertical gap={4} align="center">
            <Text strong>{t('myWork.cycleEmptyTitle')}</Text>
            <Text type="secondary">{t('myWork.cycleEmptyDesc')}</Text>
          </Flex>
        }
      >
        <Link to={getRouteCycles()}>{t('myWork.openThisWeek')}</Link>
      </Empty>
    )
  } else {
    body = (
      <Flex vertical gap={16}>
        {groups.map((g) => (
          <section
            key={g.status}
            aria-label={GROUP_KEY[g.status] ? t(GROUP_KEY[g.status]) : g.status}
          >
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {GROUP_KEY[g.status] ? t(GROUP_KEY[g.status]) : g.status}
            </Text>
            <Flex vertical>
              {g.tickets.map((t, i) => (
                <TicketRow
                  key={t.id}
                  ticket={t}
                  done={g.status === 'DONE'}
                  first={i === 0}
                  today={today}
                />
              ))}
            </Flex>
          </section>
        ))}
      </Flex>
    )
  }

  return <Card title={t('myWork.thisWeek')}>{body}</Card>
}
