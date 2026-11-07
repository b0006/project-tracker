import { Alert, Button, Flex, Spin, Table, Tabs, Tag, Typography } from 'antd'
import type { TableColumnsType } from 'antd'
import { Link } from 'react-router-dom'
import { useCycleHistoryQuery, type CycleHistoryRow } from '@/entities/Cycle'
import { TicketKey, type TicketStatus } from '@/entities/Ticket'
import { getRouteCycle, getRouteTicket } from '@/shared/const/router'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  cycleKey: string
}

type Group = 'planned' | 'added_mid_cycle' | 'done' | 'slipped' | 'removed'

// D-17's five groups, in reading order, each with its own empty copy (UI-SPEC "Closed cycle
// history"). The Done tab holds both `done` and `wontfix` outcomes; the status tag tells them apart.
const GROUPS: { key: Group; label: string; empty: string }[] = [
  { key: 'planned', label: 'Planned', empty: 'Nothing was planned before the cycle started.' },
  { key: 'added_mid_cycle', label: 'Added mid-cycle', empty: 'Nothing was added mid-cycle.' },
  { key: 'done', label: 'Done', empty: 'Nothing was finished in this cycle.' },
  {
    key: 'slipped',
    label: 'Slipped',
    empty: 'Nothing slipped. Everything planned was finished or removed.',
  },
  { key: 'removed', label: 'Removed', empty: 'Nothing was removed.' },
]

const formatDate = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    : '—'

/**
 * What happened in a week (D-17): planned, added mid-cycle, done, slipped (with where it was
 * carried) and removed. Read-only for everyone. Only counts in the tab labels, no metrics (U16).
 */
export const CycleHistory = ({ cycleKey }: Props) => {
  // currentData, not data: data keeps the previous week's history while the next one loads, and
  // the page stays mounted across week switches (IN-UI-09, as CyclesPage does).
  const { currentData: data, isError, refetch } = useCycleHistoryQuery({ cycle: cycleKey })
  const { nameOf } = useUsersById()

  if (isError && !data) {
    return (
      <Alert
        type="error"
        showIcon
        title="Couldn't load this cycle's history."
        action={<Button onClick={() => void refetch()}>Reload history</Button>}
      />
    )
  }

  if (!data) {
    return (
      <Flex justify="center" style={{ padding: 24 }}>
        <Spin />
      </Flex>
    )
  }

  const base: TableColumnsType<CycleHistoryRow> = [
    {
      key: 'key',
      title: 'Key',
      width: 96,
      render: (_, r) => <TicketKey id={r.ticket_id} ticketKey={r.key} />,
    },
    {
      key: 'title',
      title: 'Title',
      ellipsis: { showTitle: false },
      render: (_, r) => (
        <Link to={getRouteTicket(r.key || r.ticket_id)} title={r.title}>
          {r.title}
        </Link>
      ),
    },
    {
      key: 'status',
      title: 'Status now',
      width: 128,
      render: (_, r) => (
        <Tag color={STATUS_COLOR[r.status as TicketStatus] ?? 'default'}>{r.status}</Tag>
      ),
    },
    {
      key: 'assignees',
      title: 'Assignees',
      width: 200,
      ellipsis: true,
      render: (_, r) =>
        r.assignees.length ? (
          r.assignees.map((id) => nameOf(id)).join(', ')
        ) : (
          <Text type="secondary">—</Text>
        ),
    },
  ]

  const columnsFor = (group: Group): TableColumnsType<CycleHistoryRow> => {
    if (group === 'slipped') {
      return [
        ...base,
        {
          key: 'carried_to',
          title: 'Carried to',
          width: 120,
          render: (_, r) =>
            r.carried_to ? (
              <Link to={getRouteCycle(r.carried_to)}>{r.carried_to}</Link>
            ) : (
              <Text type="secondary">—</Text>
            ),
        },
      ]
    }
    if (group === 'removed') {
      return [
        ...base,
        { key: 'removed_at', title: 'Removed', width: 128, render: (_, r) => formatDate(r.removed_at) },
      ]
    }
    return base
  }

  return (
    <Tabs
      items={GROUPS.map((g) => {
        const rows = data[g.key] ?? []
        return {
          key: g.key,
          label: `${g.label} (${rows.length})`,
          children: (
            <Table<CycleHistoryRow>
              rowKey="ticket_id"
              size="middle"
              dataSource={rows}
              columns={columnsFor(g.key)}
              pagination={false}
              scroll={{ x: 720 }}
              locale={{ emptyText: g.empty }}
            />
          ),
        }
      })}
    />
  )
}
