import { useMemo, useState } from 'react'
import { Button, Space, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSearchParams } from 'react-router-dom'
import {
  useListLabelsQuery,
  useListTicketsQuery,
  type TicketArea,
  type TicketListParams,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
  type TicketView,
} from '@/entities/Ticket'
import {
  TicketFilterBar,
  TicketLoadAlert,
  cycleListEmptyText,
  type Filters,
} from '@/widgets/TicketFilterBar'
import { TicketList } from '@/widgets/TicketList'
import { CreateTicketModal } from '@/features/CreateTicket'
import { useLanguageContext } from '@/shared/lib/language'

const { Title } = Typography

type SortField = 'id' | 'title' | 'area' | 'type' | 'status' | 'priority' | 'updated_at' | 'created_at'
type SortOrder = 'ascend' | 'descend'

const SORT_FIELDS: SortField[] = [
  'id', 'title', 'area', 'type', 'status', 'priority', 'updated_at', 'created_at',
]

// URL ?sort=<field> (asc) or ?sort=-<field> (desc). Falls back to "-updated_at".
const DEFAULT_SORT = '-updated_at'

function parseSort(raw: string | null): { field: SortField; order: SortOrder } {
  const value = raw || DEFAULT_SORT
  const desc = value.startsWith('-')
  const field = (desc ? value.slice(1) : value) as SortField
  if (!SORT_FIELDS.includes(field)) return { field: 'updated_at', order: 'descend' }
  return { field, order: desc ? 'descend' : 'ascend' }
}

function serializeSort(field: SortField | undefined, order: SortOrder | undefined): string {
  if (!field || !order) return DEFAULT_SORT
  return order === 'descend' ? `-${field}` : field
}

interface Props {
  title: string
  /** Fixed view bucket. One of active|backlog|archive. */
  view: TicketView
  allowStatusFilter?: boolean   // false on Archive (view locks the status set)
}

/**
 * Params in URL:
 *   ?q=…&area=UI&status=TODO&priority=HIGH&type=BUG&assignee_id=3&label=bug
 *   &sort=-updated_at&page=1&pageSize=50
 * Filters + sort mirror the backend /tickets query signature.
 */
export const TicketListView = ({ title, view, allowStatusFilter = true }: Props) => {
  const [params, setParams] = useSearchParams()
  const [createOpen, setCreateOpen] = useState(false)
  const { t, language } = useLanguageContext()

  const filters: Filters = useMemo(() => ({
    q: params.get('q') || undefined,
    area: (params.get('area') as TicketArea) || undefined,
    status: (params.get('status') as TicketStatus) || undefined,
    priority: (params.get('priority') as TicketPriority) || undefined,
    type: (params.get('type') as TicketType) || undefined,
    assignee_id: params.get('assignee_id') ? Number(params.get('assignee_id')) : undefined,
    label: params.get('label') || undefined,
    cycle: params.get('cycle') || undefined,
  }), [params])

  const page = Number(params.get('page') || 1)
  const pageSize = Number(params.get('pageSize') || 50)
  const sort = parseSort(params.get('sort'))

  const queryParams: TicketListParams = {
    ...filters,
    view,
    limit: pageSize,
    offset: (page - 1) * pageSize,
    order: serializeSort(sort.field, sort.order),
  }

  // currentData, not data: data is the last result for any args, so after a filter, page or sort
  // change it would show (and offer for bulk edits) rows that never matched (WR-GAP-01).
  const { currentData, data, isFetching, error, refetch } = useListTicketsQuery(queryParams)
  // Only the paginator keeps the previous total while the next page loads, so it doesn't jump.
  const total = currentData?.total ?? (isFetching ? (data?.total ?? 0) : 0)
  const { data: labelOptions } = useListLabelsQuery()

  const updateFilters = (next: Filters) => {
    const n = new URLSearchParams(params)
    for (const k of ['q', 'area', 'status', 'priority', 'type', 'assignee_id', 'label', 'cycle']) n.delete(k)
    for (const [k, v] of Object.entries(next)) {
      if (v !== undefined && v !== null && v !== '') n.set(k, String(v))
    }
    n.set('page', '1')
    setParams(n, { replace: true })
  }

  const changePage = (p: number, ps: number) => {
    const n = new URLSearchParams(params)
    n.set('page', String(p))
    n.set('pageSize', String(ps))
    setParams(n, { replace: true })
  }

  const changeSort = (field: SortField | undefined, order: SortOrder | undefined) => {
    const n = new URLSearchParams(params)
    if (!field || !order) {
      n.delete('sort')
    } else {
      n.set('sort', serializeSort(field, order))
    }
    n.set('page', '1')
    setParams(n, { replace: true })
  }

  // New ticket default: TODO from Active (fresh scheduled work), BACKLOG from Backlog
  // (not yet scheduled). Archive never opens the create modal anyway.
  const defaultStatus: TicketStatus = view === 'backlog' ? 'BACKLOG' : 'TODO'

  return (
    <div>
      {/* Wraps, so on a narrow screen New ticket drops below the title (as on My work). */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 8,
          marginBottom: 16,
        }}
      >
        <Title level={3} style={{ margin: 0 }}>{title}</Title>
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            {t('board.newTicket')}
          </Button>
        </Space>
      </div>

      <TicketFilterBar
        value={filters}
        onChange={updateFilters}
        labelOptions={labelOptions ?? []}
        allowStatus={allowStatusFilter}
      />

      {/* WR-R2-04: an error hides the table only when there are no rows for THESE args. A failed
          refetch of the same query keeps its rows (currentData) under a non-blocking alert, and
          TicketList stays mounted, so the selection survives. Rows from other args never show:
          currentData is only ever this query's result (WR-GAP-01). */}
      {error && (
        <TicketLoadAlert
          error={error}
          onShowAll={() => updateFilters({ ...filters, cycle: undefined })}
          onClearAll={() => setParams(new URLSearchParams(), { replace: true })}
          onReload={() => void refetch()}
          stale={currentData !== undefined}
        />
      )}
      {!(error && !currentData) && (
        <TicketList
          tickets={currentData?.items ?? []}
          loading={isFetching}
          total={total}
          page={page}
          pageSize={pageSize}
          onPageChange={changePage}
          onChanged={() => refetch()}
          sortField={sort.field}
          sortOrder={sort.order}
          onSortChange={changeSort}
          // Nothing is claimed about a result that hasn't arrived, or that failed to refresh.
          emptyText={currentData && !error ? cycleListEmptyText(filters.cycle, language) : ' '}
        />
      )}

      <CreateTicketModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        defaultArea={filters.area ?? 'FRONTEND'}
        defaultStatus={defaultStatus}
      />
    </div>
  )
}
