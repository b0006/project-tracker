import { Alert, Button, Card, Empty, Flex, Skeleton, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { StuckTag, type MyWorkGroup, type TeamTicket } from '@/entities/Team'
import { TicketKey, type TicketPriority } from '@/entities/Ticket'
import { getRouteCycles, getRouteTicket } from '@/shared/const/router'
import { PRIORITY_COLOR } from '@/shared/lib/tickets/display'

const { Text } = Typography

// Group labels are words, not status enums (UI-SPEC Copywriting). The server sends the groups in
// this order and only the non-empty ones; the UI keeps its order and never counts.
const GROUP_LABEL: Record<string, string> = {
  IN_PROGRESS: 'In progress',
  IN_REVIEW: 'In review',
  BLOCKED: 'Blocked',
  TODO: 'To do',
  BACKLOG: 'Backlog',
  DONE: 'Done this week',
}

interface Props {
  /** `this_week` from `/me/work`; `undefined` while the first load runs. */
  groups: MyWorkGroup[] | undefined
  /** The my-work request failed and there is nothing to show. */
  isError?: boolean
  onReload?: () => void
}

const TicketRow = ({ ticket, done, first }: { ticket: TeamTicket; done: boolean; first: boolean }) => {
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
      {ticket.stuck_days != null && <StuckTag days={ticket.stuck_days} />}
    </Flex>
  )
}

/**
 * "This week" on My work (D-18, DASH-02, UI-SPEC "My work (/)"): my tickets in the active cycle,
 * grouped In progress → In review → Blocked → To do → Backlog → Done this week, each group only
 * when it has tickets and never with a count. Done rows are secondary; stuck rows carry the flag.
 */
export const MyCycleTicketsPanel = ({ groups, isError, onReload }: Props) => {
  const { token } = theme.useToken()

  let body
  if (isError && !groups) {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load your work."
        description="Check your connection and try again."
        action={<Button onClick={onReload}>Reload my work</Button>}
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
            <Text strong>Nothing of yours in this week's cycle</Text>
            <Text type="secondary">
              Take a ticket from Unassigned in this cycle, or move one of yours to IN_PROGRESS and
              it joins the week on its own.
            </Text>
          </Flex>
        }
      >
        <Link to={getRouteCycles()}>Open this week</Link>
      </Empty>
    )
  } else {
    body = (
      <Flex vertical gap={16}>
        {groups.map((g) => (
          <section key={g.status} aria-label={GROUP_LABEL[g.status] ?? g.status}>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {GROUP_LABEL[g.status] ?? g.status}
            </Text>
            <Flex vertical>
              {g.tickets.map((t, i) => (
                <TicketRow key={t.id} ticket={t} done={g.status === 'DONE'} first={i === 0} />
              ))}
            </Flex>
          </section>
        ))}
      </Flex>
    )
  }

  return <Card title="This week">{body}</Card>
}
