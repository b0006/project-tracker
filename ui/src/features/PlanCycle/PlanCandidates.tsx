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
import { useLanguageContext } from '@/shared/lib/language'
import { PRIORITY_COLOR, STATUS_COLOR } from '@/shared/lib/tickets/display'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Title, Text } = Typography

const CLOSED: TicketStatus[] = ['DONE', 'WONTFIX']
const OPEN_STATUSES = STATUSES.filter((s) => !CLOSED.includes(s)).join(',')
const LIMIT = 200

// AntD's getCheckboxProps return type omits aria props, and a bare object fails the weak-type check.
type LabelledCheckbox = Partial<Omit<CheckboxProps, 'checked' | 'defaultChecked'>> & { 'aria-label'?: string }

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
  const { t } = useLanguageContext()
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
      title: t('list.col.key'),
      width: 96,
      render: (_, t2) => <TicketKey id={t2.id} ticketKey={t2.key} />,
    },
    {
      key: 'title',
      title: t('list.col.title'),
      ellipsis: { showTitle: false },
      render: (_, t2) => (
        <Flex gap={8} align="center" style={{ minWidth: 0 }}>
          <Link
            to={getRouteTicket(t2.key || t2.id)}
            title={t2.title}
            style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
          >
            {t2.title}
          </Link>
          {selected.includes(t2.key) && (
            <Tag color="success" variant="outlined">
              {t('cycles.willAdd')}
            </Tag>
          )}
        </Flex>
      ),
    },
    {
      key: 'status',
      title: t('list.col.status'),
      width: 128,
      render: (_, t2) => <Tag color={STATUS_COLOR[t2.status] ?? 'default'}>{t2.status}</Tag>,
    },
    {
      key: 'priority',
      title: t('list.col.priority'),
      width: 104,
      render: (_, t2) => <Tag color={PRIORITY_COLOR[t2.priority] ?? 'default'}>{t2.priority}</Tag>,
    },
    {
      key: 'assignees',
      title: t('list.col.assignees'),
      width: 200,
      ellipsis: true,
      render: (_, t2) =>
        t2.assignees.length ? (
          t2.assignees.map((a) => nameOf(a)).join(', ')
        ) : (
          <Text type="secondary">—</Text>
        ),
    },
  ]

  return (
    <Flex vertical gap={16}>
      <Title level={5} style={{ margin: 0 }}>
        {t('cycles.plan.addTickets')}
      </Title>
      {isError && !data ? (
        <Alert
          type="error"
          showIcon
          title={t('cycles.plan.candidatesLoadError')}
          action={<Button onClick={() => void refetch()}>{t('list.alert.reload')}</Button>}
        />
      ) : (
        <>
          <Input
            prefix={<SearchOutlined />}
            placeholder={t('cycles.plan.filter')}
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
              // Rows are keyed by `key`, so `ticket.key` is always set (G-02-18).
              getCheckboxProps: (ticket: Ticket): LabelledCheckbox => ({
                'aria-label': t('cycles.plan.addAria', { key: ticket.key }),
              }),
            }}
            locale={{
              emptyText: q ? t('cycles.plan.noMatch', { q }) : t('cycles.plan.noCandidates'),
            }}
          />
        </>
      )}
    </Flex>
  )
}
