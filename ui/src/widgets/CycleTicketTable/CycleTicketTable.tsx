import { useMemo } from 'react'
import { Space, Table, Tag, Typography } from 'antd'
import type { TableColumnsType } from 'antd'
import { Link } from 'react-router-dom'
import { TicketKey, type TicketPriority, type TicketStatus } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { PRIORITY_COLOR, STATUS_COLOR } from '@/shared/lib/tickets/display'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { byStatusThenPriority, type CycleTableTicket } from './sortTickets'

const { Text } = Typography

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
}

/**
 * The tickets of this week or next week. At most a few dozen rows, so there is no pagination and
 * no user sorting: the order is fixed (status, then priority). Plan 02-06 adds the badges after
 * the title link.
 */
export const CycleTicketTable = ({ tickets, loading = false }: Props) => {
  const rows = useMemo(() => [...tickets].sort(byStatusThenPriority), [tickets])

  const columns: TableColumnsType<CycleTableTicket> = [
    {
      key: 'key',
      title: 'Key',
      width: 96,
      render: (_, t) => <TicketKey id={t.id} ticketKey={t.key} />,
    },
    {
      key: 'title',
      title: 'Title',
      ellipsis: { showTitle: false },
      render: (_, t) => (
        <Link to={getRouteTicket(t.key || t.id)} title={t.title}>
          {t.title}
        </Link>
      ),
    },
    {
      key: 'status',
      title: 'Status',
      width: 128,
      render: (_, t) => (
        <Tag color={STATUS_COLOR[t.status as TicketStatus] ?? 'default'}>{t.status}</Tag>
      ),
    },
    {
      key: 'priority',
      title: 'Priority',
      width: 104,
      render: (_, t) => (
        <Tag color={PRIORITY_COLOR[t.priority as TicketPriority] ?? 'default'}>{t.priority}</Tag>
      ),
    },
    {
      key: 'assignees',
      title: 'Assignees',
      width: 220,
      render: (_, t) => <AssigneeList ids={t.assignees} />,
    },
  ]

  return (
    <Table<CycleTableTicket>
      rowKey="id"
      size="middle"
      dataSource={rows}
      columns={columns}
      pagination={false}
      scroll={{ x: 720 }}
      loading={loading}
    />
  )
}
