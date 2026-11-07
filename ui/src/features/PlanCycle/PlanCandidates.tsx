import { useMemo, useState } from 'react'
import { Alert, Button, Flex, Input, Table, Tag, Typography } from 'antd'
import type { CheckboxProps, TableColumnsType } from 'antd'
import { SearchOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  STATUSES,
  TicketKey,
  parseTicketRef,
  useListTicketsQuery,
  type Ticket,
  type TicketStatus,
} from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { PRIORITY_COLOR, STATUS_COLOR } from '@/shared/lib/tickets/display'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Title, Text } = Typography

const CLOSED: TicketStatus[] = ['DONE', 'WONTFIX']
const OPEN_STATUSES = STATUSES.filter((s) => !CLOSED.includes(s)).join(',')
const LIMIT = 200

// AntD's getCheckboxProps return type omits aria props, and a bare object fails the weak-type check.
type LabelledCheckbox = Partial<Omit<CheckboxProps, 'checked' | 'defaultChecked'>> & { 'aria-label'?: string }

// Rows are keyed by `key`, so `t.key` is always set (G-02-18).
const candidateCheckbox = (t: Ticket): LabelledCheckbox => ({ 'aria-label': `Add ${t.key} to the plan` })

interface Props {
  /** The query runs only in Plan mode. */
  active: boolean
  /** Keys picked to add (from the URL). */
  selected: string[]
  onChange: (keys: string[]) => void
}

/**
 * "Add tickets" in Plan mode (UI-SPEC U8): open tickets in no cycle (`cycle=none`, every
 * non-closed status, up to 200). A checkbox means "add". The filter runs over the loaded rows;
 * a key typed as `UL-42` or `42` also matches that ticket. Picks hidden by the filter stay picked.
 */
export const PlanCandidates = ({ active, selected, onChange }: Props) => {
  const [query, setQuery] = useState('')
  const { nameOf } = useUsersById()
  const { data, isLoading, isError, refetch } = useListTicketsQuery(
    { cycle: 'none', status: OPEN_STATUSES, limit: LIMIT },
    { skip: !active },
  )

  const q = query.trim()
  const rows = useMemo(() => {
    const items = data?.items ?? []
    if (!q) return items
    const needle = q.toLowerCase()
    const id = parseTicketRef(q)
    return items.filter((t) => t.id === id || t.title.toLowerCase().includes(needle))
  }, [data, q])

  const columns: TableColumnsType<Ticket> = [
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
        <Flex gap={8} align="center" style={{ minWidth: 0 }}>
          <Link
            to={getRouteTicket(t.key || t.id)}
            title={t.title}
            style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
          >
            {t.title}
          </Link>
          {selected.includes(t.key) && (
            <Tag color="success" variant="outlined">
              Will add
            </Tag>
          )}
        </Flex>
      ),
    },
    {
      key: 'status',
      title: 'Status',
      width: 128,
      render: (_, t) => <Tag color={STATUS_COLOR[t.status] ?? 'default'}>{t.status}</Tag>,
    },
    {
      key: 'priority',
      title: 'Priority',
      width: 104,
      render: (_, t) => <Tag color={PRIORITY_COLOR[t.priority] ?? 'default'}>{t.priority}</Tag>,
    },
    {
      key: 'assignees',
      title: 'Assignees',
      width: 200,
      ellipsis: true,
      render: (_, t) =>
        t.assignees.length ? (
          t.assignees.map((a) => nameOf(a)).join(', ')
        ) : (
          <Text type="secondary">—</Text>
        ),
    },
  ]

  return (
    <Flex vertical gap={16}>
      <Title level={5} style={{ margin: 0 }}>
        Add tickets
      </Title>
      {isError && !data ? (
        <Alert
          type="error"
          showIcon
          title="Couldn't load tickets to add."
          action={<Button onClick={() => void refetch()}>Reload tickets</Button>}
        />
      ) : (
        <>
          <Input
            prefix={<SearchOutlined />}
            placeholder="Filter by title or UL-42"
            allowClear
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ maxWidth: 360 }}
          />
          <Table<Ticket>
            rowKey="key"
            size="middle"
            dataSource={rows}
            columns={columns}
            pagination={false}
            scroll={{ x: 720 }}
            loading={isLoading}
            rowSelection={{
              selectedRowKeys: selected,
              preserveSelectedRowKeys: true,
              onChange: (keys) => onChange(keys.map(String)),
              getCheckboxProps: candidateCheckbox,
            }}
            locale={{
              emptyText: q
                ? `No tickets match “${q}”. Clear the search to see all open tickets.`
                : 'No open tickets outside a cycle.',
            }}
          />
        </>
      )}
    </Flex>
  )
}
