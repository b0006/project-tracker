import type { CSSProperties } from 'react'
import { Flex, Tag, theme, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { useGetPhaseGraphQuery, type PhaseGraphTicket } from '@/entities/Phase'
import { TicketKey, type TicketStatus } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { plural } from '@/shared/lib/plural'

const { Text } = Typography

const INTRO =
  'Each ticket sits one level after the last ticket it needs in this phase. Level 0 needs nothing in this phase.'

const LIST: CSSProperties = { listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }

// Two lines at most; a long or Russian title wraps anywhere inside the clamp (UI-SPEC Contract 9).
const TITLE_CLAMP: CSSProperties = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  overflowWrap: 'anywhere',
}

/** `UL-12` → 12; the order inside a level (UI-SPEC Contract 6: by key number). */
const keyNumber = (key: string) => Number(/(\d+)$/.exec(key)?.[1] ?? Number.MAX_SAFE_INTEGER)

const StatusTag = ({ status }: { status: string }) => (
  <Tag color={STATUS_COLOR[status as TicketStatus] ?? 'default'} style={{ marginInlineEnd: 0 }}>
    {status}
  </Tag>
)

const GraphCard = ({ ticket }: { ticket: PhaseGraphTicket }) => {
  const { token } = theme.useToken()
  return (
    <li
      role="listitem"
      id={`graph-${ticket.key}`}
      tabIndex={-1}
      style={{
        background: token.colorBgContainer,
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: token.borderRadiusLG,
        padding: `${token.paddingXS}px ${token.paddingSM}px`,
      }}
    >
      <Flex vertical gap={4}>
        <Flex wrap gap={8} align="center">
          <TicketKey id={ticket.id} ticketKey={ticket.key} />
          <StatusTag status={ticket.status} />
        </Flex>
        <Link to={getRouteTicket(ticket.key)} title={ticket.title} style={TITLE_CLAMP}>
          {ticket.title}
        </Link>
      </Flex>
    </li>
  )
}

interface Props {
  /** The phase number, already checked by the page. */
  num: string
}

/**
 * The phase's tickets in levels by dependency depth (Phase 9 D-03, UI-SPEC Contract 6, P17):
 * level 0 needs nothing in the phase, every other ticket sits one level after the last ticket it
 * needs here. No graph library and no edges: the structure is the levels. Titles are React text.
 */
export const PhaseDependencyGraph = ({ num }: Props) => {
  // The phase query's refetch flags: ticket statuses and links change over MCP all day (D-18).
  const { currentData } = useGetPhaseGraphQuery(
    { num },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const { token } = theme.useToken()
  if (!currentData) return null

  const byKey = new Map(currentData.tickets.map((t) => [t.key, t]))
  const levels = currentData.levels.map((keys) =>
    keys
      .map((key) => byKey.get(key))
      .filter((t): t is PhaseGraphTicket => t !== undefined)
      .sort((a, b) => keyNumber(a.key) - keyNumber(b.key)),
  )

  return (
    <Flex vertical gap={16}>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        {INTRO}
      </Text>
      {levels.map((tickets, n) => (
        <Flex key={n} vertical gap={8}>
          <Flex gap={8} align="baseline" wrap>
            <Text strong>Level {n}</Text>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {plural(tickets.length, 'ticket')}
            </Text>
          </Flex>
          <ul role="list" aria-label={`Level ${n}`} style={LIST}>
            {tickets.map((t) => (
              <GraphCard key={t.key} ticket={t} />
            ))}
          </ul>
        </Flex>
      ))}
    </Flex>
  )
}
