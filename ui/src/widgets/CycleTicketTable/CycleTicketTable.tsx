import { useMemo } from 'react'
import { Button, Flex, Grid, Space, Table, Tag, Typography } from 'antd'
import type { TableColumnsType } from 'antd'
import { MinusCircleOutlined, UndoOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  ReadinessTag,
  TicketBadges,
  TicketKey,
  isReadinessEmpty,
  readinessView,
  type TicketPriority,
  type TicketStatus,
} from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { DIFFICULTY_COLOR, difficultyOf } from '@/shared/lib/tickets/difficulty'
import { PRIORITY_COLOR, STATUS_COLOR } from '@/shared/lib/tickets/display'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { byStatusThenPriority, type CycleTableTicket } from './sortTickets'

const { Text } = Typography

// The Title column's `ellipsis` makes AntD lay the table out with `table-layout: fixed`, where a
// column `minWidth` is ignored. Title has no width, so it gets what is left after the fixed
// columns: `scroll.x` reserves 260px for it, and narrow screens scroll instead of crushing
// titles to "Stan…" (G-02-14).
const TITLE_MIN_WIDTH = 260

export const AssigneeList = ({ ids }: { ids: number[] }) => {
  const { nameOf, colorOf } = useUsersById()
  if (ids.length === 0) return <Text type="secondary">—</Text>
  return (
    <Space size={8} wrap>
      {ids.map((id) => (
        <Space key={id} size={4}>
          <UserAvatar name={nameOf(id)} color={colorOf(id)} size="small" />
          <Text>{nameOf(id)}</Text>
        </Space>
      ))}
    </Space>
  )
}

interface Props {
  tickets: CycleTableTicket[]
  loading?: boolean
  /** Plan mode: keys picked for removal. */
  planRemove?: string[]
  /** Plan mode: present only for a lead planning this cycle; adds the Remove / Undo column. */
  onToggleRemove?: (key: string) => void
}

const RemoveToggle = ({
  ticket,
  pressed,
  onToggle,
}: {
  ticket: CycleTableTicket
  pressed: boolean
  onToggle: (key: string) => void
}) => {
  const screens = Grid.useBreakpoint()
  const { language } = useLanguageContext()
  return (
    <Button
      size={screens.md ? 'small' : 'middle'}
      icon={pressed ? <UndoOutlined /> : <MinusCircleOutlined />}
      aria-pressed={pressed}
      aria-label={
        pressed
          ? translate(language, 'cycles.undoAria', { key: ticket.key, title: ticket.title })
          : translate(language, 'cycles.removeAria', { key: ticket.key, title: ticket.title })
      }
      onClick={() => onToggle(ticket.key)}
    >
      {pressed
        ? translate(language, 'cycles.undo')
        : translate(language, 'cycles.remove')}
    </Button>
  )
}

/**
 * The tickets of this week or next week. At most a few dozen rows, so there is no pagination and
 * no user sorting: the order is fixed (status, then priority). The Mid-cycle / Carried badges
 * follow the title link.
 */
export const CycleTicketTable = ({ tickets, loading = false, planRemove, onToggleRemove }: Props) => {
  const { language } = useLanguageContext()
  const rows = useMemo(() => [...tickets].sort(byStatusThenPriority), [tickets])
  const willRemove = (t: CycleTableTicket) => !!planRemove?.includes(t.key)

  const columns: TableColumnsType<CycleTableTicket> = [
    {
      key: 'key',
      title: translate(language, 'list.col.key'),
      width: 96,
      render: (_, t) => <TicketKey id={t.id} ticketKey={t.key} />,
    },
    {
      key: 'title',
      title: translate(language, 'list.col.title'),
      ellipsis: { showTitle: false },
      render: (_, t) => {
        const removing = willRemove(t)
        return (
          <Flex wrap gap={8} align="center" style={{ minWidth: 0 }}>
            <Link
              to={getRouteTicket(t.key || t.id)}
              title={t.title}
              style={{
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
                ...(removing ? { color: 'inherit' } : {}),
              }}
            >
              {removing ? <Text type="secondary">{t.title}</Text> : t.title}
            </Link>
            <TicketBadges ticket={t} />
            {removing && (
              <Tag icon={<MinusCircleOutlined />}>{translate(language, 'cycles.willRemove')}</Tag>
            )}
          </Flex>
        )
      },
    },
    {
      key: 'status',
      title: translate(language, 'list.col.status'),
      width: 128,
      render: (_, t) => (
        <Tag color={STATUS_COLOR[t.status as TicketStatus] ?? 'default'}>{t.status}</Tag>
      ),
    },
    // Phase 9 (D-10, D-17): Ready / Blocked by / Blocks from the readiness every server row
    // carries; a dash when no tag applies (a closed ticket, a started one with nothing open).
    {
      key: 'readiness',
      title: translate(language, 'cycles.col.readiness'),
      width: 200,
      render: (_, t) =>
        isReadinessEmpty(readinessView(t.status, t.readiness)) ? (
          <Text type="secondary">—</Text>
        ) : (
          <ReadinessTag status={t.status} readiness={t.readiness} />
        ),
    },
    {
      key: 'priority',
      title: translate(language, 'list.col.priority'),
      width: 104,
      render: (_, t) => (
        <Tag color={PRIORITY_COLOR[t.priority as TicketPriority] ?? 'default'}>{t.priority}</Tag>
      ),
    },
    {
      key: 'difficulty',
      title: translate(language, 'cycles.col.difficulty'),
      width: 104,
      render: (_, t) => {
        const d = difficultyOf(t.labels)
        return d ? <Tag color={DIFFICULTY_COLOR[d]}>{d}</Tag> : <Text type="secondary">—</Text>
      },
    },
    {
      key: 'assignees',
      title: translate(language, 'list.col.assignees'),
      width: 220,
      render: (_, t) => <AssigneeList ids={t.assignees} />,
    },
    ...(onToggleRemove
      ? [
          {
            key: 'plan',
            title: '',
            width: 112,
            align: 'right' as const,
            render: (_: unknown, t: CycleTableTicket) => (
              <RemoveToggle ticket={t} pressed={willRemove(t)} onToggle={onToggleRemove} />
            ),
          },
        ]
      : []),
  ]
  const scrollX =
    TITLE_MIN_WIDTH +
    columns.reduce((sum, c) => sum + (typeof c.width === 'number' ? c.width : 0), 0)

  return (
    <Table<CycleTableTicket>
      rowKey="id"
      size="middle"
      dataSource={rows}
      columns={columns}
      pagination={false}
      scroll={{ x: scrollX }}
      loading={loading}
    />
  )
}
