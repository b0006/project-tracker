import { useMemo, useState } from 'react'
import { Button, Space, Spin, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSearchParams } from 'react-router-dom'
import {
  useListTicketsQuery,
  type TicketArea,
  type TicketListParams,
} from '@/entities/Ticket'
import { TicketFilterBar, type Filters } from '@/widgets/TicketFilterBar'
import { KanbanBoard } from '@/widgets/KanbanBoard'
import { CreateTicketModal } from '@/features/CreateTicket'

const { Title } = Typography

export const BoardPage = () => {
  const [params, setParams] = useSearchParams()
  const [createOpen, setCreateOpen] = useState(false)

  const filters: Filters = useMemo(() => ({
    q: params.get('q') || undefined,
    area: (params.get('area') as TicketArea) || undefined,
    priority: (params.get('priority') as never) || undefined,
    type: (params.get('type') as never) || undefined,
    assignee_id: params.get('assignee_id') ? Number(params.get('assignee_id')) : undefined,
    label: params.get('label') || undefined,
  }), [params])

  const updateFilters = (next: Filters) => {
    const n = new URLSearchParams(params)
    for (const k of ['q', 'area', 'status', 'priority', 'type', 'assignee_id', 'label']) n.delete(k)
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

  const { data, isFetching } = useListTicketsQuery(queryParams)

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

      {isFetching && !data && <Spin />}
      {data && <KanbanBoard tickets={data.items} />}

      <CreateTicketModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        defaultArea={filters.area ?? 'FRONTEND'}
      />
    </div>
  )
}
