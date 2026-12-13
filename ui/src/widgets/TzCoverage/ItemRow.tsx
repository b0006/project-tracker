import { memo, useState } from 'react'
import { Flex, Tag, theme, Tooltip, Typography } from 'antd'
import { BulbOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { OptionalTag } from '@/entities/Phase'
import { TicketKey } from '@/entities/Ticket'
import { TzCode, TzStatusTag, type TzItemRow, type TzTicketRef } from '@/entities/TzItem'
import { AcceptSuggestionButton, TzStatusSelect } from '@/features/SetTzStatus'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

/**
 * One linked ticket on line 4: its key as a link to the ticket, with `{key} · {title} · {status}`
 * as the tooltip and as the link's title (React text, so a title with markup stays text). A
 * WONTFIX ticket adds a tag after its key: it is why the key counts neither as linked nor in the
 * suggestion (the server's rule).
 */
const TicketRef = ({ ticket }: { ticket: TzTicketRef }) => {
  const { token } = theme.useToken()
  const label = `${ticket.key} · ${ticket.title} · ${ticket.status}`
  return (
    <Flex gap={4} align="center" style={{ flex: 'none' }}>
      <Tooltip title={label}>
        <Link to={getRouteTicket(ticket.key)} title={label}>
          <TicketKey id={ticket.id} ticketKey={ticket.key} />
        </Link>
      </Tooltip>
      {ticket.status === 'WONTFIX' ? (
        <Tag style={{ marginInlineEnd: 0, fontSize: token.fontSizeSM }}>WONTFIX</Tag>
      ) : null}
    </Flex>
  )
}

/** A section group heading (UI-SPEC "Group heading"), at the top of its section's first row. */
const GroupHeading = ({ item }: { item: TzItemRow }) => (
  <div role="heading" aria-level={3} style={{ display: 'flex', gap: 8, alignItems: 'baseline' }}>
    <Text strong lang="ru" style={{ overflowWrap: 'anywhere', minWidth: 0 }}>
      {item.section_title}
    </Text>
    <Text code style={{ whiteSpace: 'nowrap', flex: 'none' }}>
      {item.section}
    </Text>
  </div>
)

interface Props {
  item: TzItemRow
  /** The page passes the role; the widget reads none (FSD). */
  isLead: boolean
  /** The first row under a group heading draws no divider above it. */
  first: boolean
  /** The first row of a section carries the section's group heading above its content. */
  heading?: boolean
  /** The list's first row: no space above its heading (24 above every later one). */
  firstInList?: boolean
}

/**
 * One ТЗ item (UI-SPEC "Item row"): line 1 the code, Optional when optional, and at the right the
 * lead's status Select or a member's status tag (it wraps to its own line when the row is
 * narrow); line 2 the Russian text, never clamped; line 3, only when the server says the
 * tickets suggest another status, that status (and the lead's Accept suggestion); line 4 the
 * linked tickets in key order. The Select and Accept share one pending state: while either sends,
 * the Select is disabled. Memoised on its props: RTK Query keeps an unchanged row's identity across
 * a refetch, so only the rows that changed render again (ui-core WR-03).
 */
export const ItemRow = memo(function ItemRow({
  item,
  isLead,
  first,
  heading = false,
  firstInList = false,
}: Props) {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const [pending, setPending] = useState(false)
  const tickets = [...item.tickets].sort((a, b) => a.id - b.id)
  return (
    <li
      style={{
        padding: heading ? '0 0 16px' : '16px 0',
        marginTop: heading && !firstInList ? 24 : undefined,
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      {heading && <GroupHeading item={item} />}
      <Flex vertical gap={8} style={heading ? { paddingTop: 16 } : undefined}>
        <Flex wrap gap={8} justify="space-between" align="center">
          <Flex gap={4} align="center">
            <TzCode code={item.code} />
            {item.optional && <OptionalTag />}
          </Flex>
          {isLead ? (
            <TzStatusSelect item={item} disabled={pending} onPendingChange={setPending} />
          ) : (
            <TzStatusTag status={item.status} />
          )}
        </Flex>
        <div lang="ru" style={{ overflowWrap: 'anywhere' }}>
          {item.text}
        </div>
        {item.suggestion_differs ? (
          <Flex wrap gap={8} align="center">
            <Flex gap={4} align="center">
              <BulbOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {t('tz.ticketsSuggest')}
              </Text>
              <TzStatusTag status={item.suggested_status} />
            </Flex>
            {isLead ? (
              <AcceptSuggestionButton item={item} disabled={pending} onPendingChange={setPending} />
            ) : null}
          </Flex>
        ) : null}
        <Flex wrap gap={8} align="center" style={{ fontSize: token.fontSizeSM }}>
          {tickets.length === 0 ? (
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {t('tz.noTickets')}
            </Text>
          ) : (
            <>
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {t('tz.ticketsLine')}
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
})
