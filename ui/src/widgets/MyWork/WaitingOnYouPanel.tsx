import { useRef, useState } from 'react'
import { App, Button, Card, Empty, Flex, Grid, Skeleton, Tooltip, Typography, theme } from 'antd'
import { CheckOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { useMarkReadMutation } from '@/entities/Notification'
import type { MentionRow } from '@/entities/Team'
import { TicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { TranslationKey } from '@/shared/lib/i18n'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'

const { Text } = Typography

type T = (key: TranslationKey, params?: Record<string, string | number>) => string

interface Props {
  /** `waiting_on_you` from `/me/work`; `undefined` while the first load runs. */
  items: MentionRow[] | undefined
  /** The server's `today` (TEAM_TZ), for the day labels. */
  today: string | undefined
}

const actorName = (m: MentionRow, t: T) => m.actor?.name || m.actor?.username || t('myWork.someone')

/**
 * "Waiting on you" on My work (D-18, MENT-01, UI-SPEC U26): one row per unread @mention of the
 * last 14 days, in the server's order (newest first). Marking it read, from the check button or by
 * opening the ticket, invalidates the my-work tag, so the row leaves after the refetch; no toast.
 * Excerpts, names and titles are people-written: React text only, never HTML. Review requests
 * have their own card under this one (`ReviewsRequestedPanel`).
 */
export const WaitingOnYouPanel = ({ items, today }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const [markRead] = useMarkReadMutation()
  const { message } = App.useApp()
  // One request per row: a double click or a click-through during a pending mark sends nothing more.
  // The ref guards synchronously; the state only drives the button's spinner. After a successful
  // mark the guard stays on: the row only leaves once the /me/work refetch lands, and a click in
  // that window must not send a second request (UI2-WR-02). A failure releases it for a retry.
  const inFlight = useRef(new Set<number>())
  const [pending, setPending] = useState<ReadonlySet<number>>(new Set())

  const mark = (id: number) => {
    if (inFlight.current.has(id)) return
    inFlight.current.add(id)
    setPending((s) => new Set(s).add(id))
    void markRead([id])
      .unwrap()
      .catch(() => {
        inFlight.current.delete(id)
        setPending((s) => {
          const next = new Set(s)
          next.delete(id)
          return next
        })
        void message.error(t('myWork.markReadError'))
      })
  }

  let body
  if (!items) {
    body = <Skeleton active paragraph={{ rows: 2 }} />
  } else if (items.length === 0) {
    body = <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('myWork.nothingWaiting')} />
  } else {
    body = (
      <Flex vertical>
        {items.map((m, i) => {
          const label = t('myWork.markMentionRead', { key: m.ticket_key })
          return (
            <Flex
              key={m.notification_id}
              data-mention-row
              align="center"
              gap={8}
              style={{
                padding: '8px 0',
                borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
              }}
            >
              <Flex vertical gap={4} style={{ flex: 1, minWidth: 0 }}>
                <Flex align="center" gap={8} style={{ minWidth: 0 }}>
                  <TicketKey id={m.ticket_id} ticketKey={m.ticket_key} />
                  <Link
                    to={getRouteTicket(m.ticket_key || m.ticket_id)}
                    title={m.title}
                    onClick={() => mark(m.notification_id)}
                    style={{
                      flex: 1,
                      minWidth: 0,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {m.title}
                  </Link>
                </Flex>
                <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                  {t('myWork.mentionedYouBy', {
                    name: actorName(m, t),
                    day: today ? formatTeamDay(m.day, today, language) : m.day,
                  })}
                </Text>
                {m.excerpt && (
                  <Text type="secondary" ellipsis={{ tooltip: false }} title={m.excerpt}>
                    {m.excerpt}
                  </Text>
                )}
              </Flex>
              <Tooltip title={t('myWork.markAsRead')}>
                <Button
                  type="text"
                  size={screens.md === false ? 'middle' : 'small'}
                  icon={<CheckOutlined />}
                  aria-label={label}
                  loading={pending.has(m.notification_id)}
                  onClick={() => mark(m.notification_id)}
                />
              </Tooltip>
            </Flex>
          )
        })}
      </Flex>
    )
  }

  return <Card title={t('myWork.waitingOnYou')}>{body}</Card>
}
