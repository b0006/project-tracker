import { useMemo, useState } from 'react'
import { Button, Empty, Space, Spin, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link, useSearchParams } from 'react-router-dom'
import {
  useListTicketsQuery,
  type TicketArea,
  type TicketListParams,
} from '@/entities/Ticket'
import { selectIsLead } from '@/entities/User'
import { getRouteCycle, getRouteCycles } from '@/shared/const/router'
import { TicketFilterBar, TicketLoadAlert, type Filters } from '@/widgets/TicketFilterBar'
import { KanbanBoard } from '@/widgets/KanbanBoard'
import { CreateTicketModal } from '@/features/CreateTicket'

const { Title, Text } = Typography

const FILTER_KEYS = ['q', 'area', 'status', 'priority', 'type', 'assignee_id', 'label', 'cycle']

// The board with a cycle filter and nothing in it (UI-SPEC "Cycle filter"): an Empty in place of
// the four empty columns, plus the lead's way into Plan mode for that week.
const EMPTY_COPY: Record<string, { text: string; plan: string; to: string }> = {
  current: {
    text: "Nothing in this week's cycle yet.",
    plan: 'Plan this week',
    to: `${getRouteCycles()}?plan=1`,
  },
  next: {
    text: 'Nothing planned for next week yet.',
    plan: 'Plan next week',
    to: `${getRouteCycle('next')}?plan=1`,
  },
}

export const BoardPage = () => {
  const [params, setParams] = useSearchParams()
  const [createOpen, setCreateOpen] = useState(false)
  const isLead = useSelector(selectIsLead)

  const filters: Filters = useMemo(() => ({
    q: params.get('q') || undefined,
    area: (params.get('area') as TicketArea) || undefined,
    priority: (params.get('priority') as never) || undefined,
    type: (params.get('type') as never) || undefined,
    assignee_id: params.get('assignee_id') ? Number(params.get('assignee_id')) : undefined,
    label: params.get('label') || undefined,
    cycle: params.get('cycle') || undefined,
  }), [params])

  const updateFilters = (next: Filters) => {
    const n = new URLSearchParams(params)
    for (const k of FILTER_KEYS) n.delete(k)
    for (const [k, v] of Object.entries(next)) {
      if (v !== undefined && v !== null && v !== '') n.set(k, String(v))
    }
    setParams(n, { replace: true })
  }

  // Board columns align with the "active" view bucket (TODO/IN_PROGRESS/IN_REVIEW/BLOCKED).
  const queryParams: TicketListParams = {
    ...filters,
    view: 'active',
    limit: 500,
    order: '-updated_at',
  }

  // currentData, not data: data is the last result for any args, so a filter switch would keep
  // the previous board on screen, with no spinner, until the new one lands (WR-GAP-01).
  const { currentData, error, refetch } = useListTicketsQuery(queryParams)

  const showAll = () => updateFilters({ ...filters, cycle: undefined })
  const emptyCopy = filters.cycle ? EMPTY_COPY[filters.cycle] : undefined
  const cycleEmpty = currentData && currentData.items.length === 0 ? emptyCopy : undefined

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Board</Title>
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            New ticket
          </Button>
        </Space>
      </div>

      <TicketFilterBar
        value={filters}
        onChange={updateFilters}
        allowStatus={false}
      />

      {error ? (
        <TicketLoadAlert
          error={error}
          onShowAll={showAll}
          onClearAll={() => setParams(new URLSearchParams(), { replace: true })}
          onReload={() => void refetch()}
        />
      ) : !currentData ? (
        <Spin />
      ) : cycleEmpty ? (
        <Empty description={<Text type="secondary">{cycleEmpty.text}</Text>}>
          {isLead && <Link to={cycleEmpty.to}>{cycleEmpty.plan}</Link>}
        </Empty>
      ) : (
        <KanbanBoard tickets={currentData.items} />
      )}

      <CreateTicketModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        defaultArea={filters.area ?? 'FRONTEND'}
      />
    </div>
  )
}
