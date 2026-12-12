import { useMemo, useState } from 'react'
import { Button, Empty, Space, Spin, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link, useSearchParams } from 'react-router-dom'
import { useCycleLabels } from '@/entities/Cycle'
import {
  useListTicketsQuery,
  type TicketArea,
  type TicketListParams,
} from '@/entities/Ticket'
import { selectIsLead } from '@/entities/User'
import { getRouteCycle, getRouteCycles } from '@/shared/const/router'
import { type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { TicketFilterBar, TicketLoadAlert, type Filters } from '@/widgets/TicketFilterBar'
import { KanbanBoard } from '@/widgets/KanbanBoard'
import { CreateTicketModal } from '@/features/CreateTicket'

const { Title, Text } = Typography

const FILTER_KEYS = ['q', 'area', 'status', 'priority', 'type', 'assignee_id', 'label', 'cycle']

// The board with a cycle filter and nothing in it (UI-SPEC "Cycle filter"): an Empty in place of
// the four empty columns. Only a week that really has no tickets says so and offers the lead's
// way into Plan mode. The board shows open work only (view=active), so a week whose tickets are
// all done, or whose tickets other filters rule out, says that instead (WR-GAP-03).
const EMPTY_COPY: Record<
  string,
  { text: TranslationKey; plan: TranslationKey; to: string; noOpen: TranslationKey; noMatch: TranslationKey }
> = {
  current: {
    text: 'board.emptyThisWeek',
    plan: 'board.planThisWeek',
    to: `${getRouteCycles()}?plan=1`,
    noOpen: 'board.noOpenThisWeek',
    noMatch: 'board.noMatchThisWeek',
  },
  next: {
    text: 'board.emptyNextWeek',
    plan: 'board.planNextWeek',
    to: `${getRouteCycle('next')}?plan=1`,
    noOpen: 'board.noOpenNextWeek',
    noMatch: 'board.noMatchNextWeek',
  },
}

// Filters besides the cycle; any of them can empty the board while the week has tickets.
const OTHER_FILTERS = ['q', 'area', 'priority', 'type', 'assignee_id', 'label']

export const BoardPage = () => {
  const [params, setParams] = useSearchParams()
  const [createOpen, setCreateOpen] = useState(false)
  const { t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const labels = useCycleLabels()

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
  const boardEmpty = currentData && currentData.items.length === 0 ? emptyCopy : undefined
  const otherFilters = OTHER_FILTERS.some((k) => params.get(k))
  const cycleCounts = filters.cycle === 'current' ? labels.currentCounts : labels.nextCounts
  // Unknown counts (still loading, or failed) never claim the week is empty.
  const weekEmpty = !otherFilters && cycleCounts?.tickets === 0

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
        <Title level={3} style={{ margin: 0 }}>{t('board.title')}</Title>
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            {t('board.newTicket')}
          </Button>
        </Space>
      </div>

      <TicketFilterBar
        value={filters}
        onChange={updateFilters}
        allowStatus={false}
      />

      {/* WR-R2-04: a failed refetch of the same query (after a drag, an edit, or a Reload that
          failed again) keeps its board under a non-blocking alert. With no result for these args
          there is only the alert; currentData is never another query's result (WR-GAP-01). */}
      {error && (
        <TicketLoadAlert
          error={error}
          onShowAll={showAll}
          onClearAll={() => setParams(new URLSearchParams(), { replace: true })}
          onReload={() => void refetch()}
          stale={currentData !== undefined}
        />
      )}
      {error && (!currentData || boardEmpty) ? null : !currentData ? (
        <Spin />
      ) : boardEmpty && weekEmpty ? (
        <Empty description={<Text type="secondary">{t(boardEmpty.text)}</Text>}>
          {isLead && <Link to={boardEmpty.to}>{t(boardEmpty.plan)}</Link>}
        </Empty>
      ) : boardEmpty ? (
        <Empty
          description={
            <Text type="secondary">{t(otherFilters ? boardEmpty.noMatch : boardEmpty.noOpen)}</Text>
          }
        />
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
