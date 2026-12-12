import { useMemo, useState } from 'react'
import { Space, Table, Tag, Typography } from 'antd'
import type { CheckboxProps, TableColumnsType, TableProps } from 'antd'
import type { SorterResult } from 'antd/es/table/interface'
import { Link } from 'react-router-dom'
import { PrBadge } from '@/entities/GitHub'
import { TicketBadges, TicketKey, formatTicketKey, type Ticket } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { PRIORITY_COLOR, STATUS_COLOR, TYPE_COLOR } from '@/shared/lib/tickets/display'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { BulkActions } from '@/widgets/BulkActions'

// AntD's getCheckboxProps return type omits aria props, and a bare object fails the weak-type check.
type LabelledCheckbox = Partial<Omit<CheckboxProps, 'checked' | 'defaultChecked'>> & { 'aria-label'?: string }

// Each row checkbox names its ticket; the header keeps AntD's "Select all" (G-02-18).
const selectCheckbox = (language: Language) => (t: Ticket): LabelledCheckbox => ({
  'aria-label': translate(language, 'list.selectTicket', { key: t.key || formatTicketKey(t.id) }),
})

const { Text } = Typography

// Below this the Title and Labels columns would squeeze to a letter per line; together with the
// fixed widths they set the table's own scroll width, so at 320 px the table scrolls sideways in
// its box and the page does not (the CycleTicketTable pattern).
const TITLE_MIN_WIDTH = 260
const LABELS_MIN_WIDTH = 120
const SELECTION_WIDTH = 48

type SortField = 'id' | 'title' | 'area' | 'type' | 'status' | 'priority' | 'updated_at' | 'created_at'
type SortOrder = 'ascend' | 'descend'

interface Props {
  tickets: Ticket[]
  loading?: boolean
  total?: number
  page?: number
  pageSize?: number
  onPageChange?: (page: number, pageSize: number) => void
  onChanged?: () => void  // notify after a bulk op so the caller can refetch
  sortField?: SortField
  sortOrder?: SortOrder
  onSortChange?: (field: SortField | undefined, order: SortOrder | undefined) => void
  /** Table `locale.emptyText`, e.g. the cycle filter's copy; unset keeps AntD's default. */
  emptyText?: string
}

export const TicketList = ({
  tickets,
  loading,
  total,
  page = 1,
  pageSize = 50,
  onPageChange,
  onChanged,
  sortField,
  sortOrder,
  onSortChange,
  emptyText,
}: Props) => {
  const { t, language } = useLanguageContext()
  const { nameOf } = useUsersById()
  const [selectedIds, setSelectedIds] = useState<number[]>([])

  const columns: TableColumnsType<Ticket> = useMemo(() => {
    // Helper — tells AntD which column shows the sort arrow right now.
    const orderFor = (field: SortField): SortOrder | null =>
      sortField === field && sortOrder ? sortOrder : null
    return [
      {
        title: t('list.col.key'),
        dataIndex: 'id',  // still sorts by id: UL-9 before UL-10
        width: 96,
        sorter: true,
        sortOrder: orderFor('id'),
        render: (id: number, ticket) => <TicketKey id={id} ticketKey={ticket.key} />,
      },
      {
        title: t('list.col.title'),
        dataIndex: 'title',
        sorter: true,
        sortOrder: orderFor('title'),
        render: (title, ticket) => (
          <Space size={8} wrap>
            <Link to={getRouteTicket(ticket.key || ticket.id)}>{title}</Link>
            <TicketBadges ticket={ticket} />
            <PrBadge pr={ticket.pr} />
          </Space>
        ),
      },
      {
        title: t('list.col.area'),
        dataIndex: 'area',
        width: 110,
        sorter: true,
        sortOrder: orderFor('area'),
        render: (a) => <Tag>{a}</Tag>,
      },
      {
        title: t('list.col.type'),
        dataIndex: 'type',
        width: 110,
        sorter: true,
        sortOrder: orderFor('type'),
        render: (x) => <Tag color={TYPE_COLOR[x as keyof typeof TYPE_COLOR]}>{x}</Tag>,
      },
      {
        title: t('list.col.status'),
        dataIndex: 'status',
        width: 130,
        sorter: true,
        sortOrder: orderFor('status'),
        render: (x) => <Tag color={STATUS_COLOR[x as keyof typeof STATUS_COLOR]}>{x}</Tag>,
      },
      {
        title: t('list.col.priority'),
        dataIndex: 'priority',
        width: 110,
        sorter: true,
        sortOrder: orderFor('priority'),
        render: (x) => <Tag color={PRIORITY_COLOR[x as keyof typeof PRIORITY_COLOR]}>{x}</Tag>,
      },
      {
        title: t('list.col.assignees'),
        dataIndex: 'assignees',
        width: 200,
        render: (ids: number[]) => (
          ids.length === 0
            ? <Text type="secondary">—</Text>
            : <Text>{ids.map(nameOf).join(', ')}</Text>
        ),
      },
      {
        title: t('list.col.labels'),
        dataIndex: 'labels',
        render: (labels: string[]) =>
          labels.length === 0 ? <Text type="secondary">—</Text> : (
            <Space size={4} wrap>{labels.map((l) => <Tag key={l}>{l}</Tag>)}</Space>
          ),
      },
      {
        title: t('list.col.updated'),
        dataIndex: 'updated_at',
        width: 150,
        sorter: true,
        sortOrder: orderFor('updated_at'),
        render: (d: string) => <Text type="secondary">{new Date(d).toLocaleString()}</Text>,
      },
    ]
  }, [nameOf, sortField, sortOrder, t])

  const scrollX =
    SELECTION_WIDTH +
    TITLE_MIN_WIDTH +
    LABELS_MIN_WIDTH +
    columns.reduce((sum, c) => sum + (typeof c.width === 'number' ? c.width : 0), 0)

  // Only rows on screen can be selected: when the query changes or fails, a selection made on the
  // previous rows must not reach the bulk actions (WR-GAP-01).
  const visibleSelected = selectedIds.filter((id) => tickets.some((t) => t.id === id))

  const rowSelection: TableProps<Ticket>['rowSelection'] = {
    selectedRowKeys: visibleSelected,
    onChange: (keys) => setSelectedIds(keys as number[]),
    getCheckboxProps: selectCheckbox(language),
  }

  // AntD fires onChange on pagination / filter / sort. We only dispatch
  // sort from here — pagination is wired via props.onPageChange and would
  // otherwise get clobbered (the sort callback resets ?page=1 in the URL).
  // The `extra.action` flag tells us which interaction triggered the event.
  const handleTableChange: TableProps<Ticket>['onChange'] = (_pagination, _filters, sorterArg, extra) => {
    if (!onSortChange) return
    if (extra.action !== 'sort') return
    const s = sorterArg as SorterResult<Ticket>
    const field = (s.field as SortField | undefined) ?? undefined
    const order = s.order ?? undefined
    onSortChange(order ? field : undefined, order as SortOrder | undefined)
  }

  return (
    <>
      <BulkActions
        tickets={tickets.filter((t) => visibleSelected.includes(t.id))}
        onClear={() => setSelectedIds([])}
        onDone={() => {
          setSelectedIds([])
          onChanged?.()
        }}
      />
      <Table<Ticket>
        rowKey="id"
        loading={loading}
        dataSource={tickets}
        columns={columns}
        rowSelection={rowSelection}
        size="middle"
        scroll={{ x: scrollX }}
        onChange={handleTableChange}
        locale={emptyText ? { emptyText } : undefined}
        pagination={
          onPageChange
            ? {
                current: page,
                pageSize,
                total: total ?? tickets.length,
                showSizeChanger: true,
                onChange: onPageChange,
              }
            : false
        }
      />
    </>
  )
}
