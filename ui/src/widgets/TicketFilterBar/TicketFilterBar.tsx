import { Input, Segmented, Select, Space, Tag } from 'antd'
import { SearchOutlined } from '@ant-design/icons'
import { formatCycleRange, useCycleLabels, type Cycle } from '@/entities/Cycle'
import {
  AREAS,
  PRIORITIES,
  STATUSES,
  TYPES,
  type TicketArea,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
} from '@/entities/Ticket'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { useLanguageContext } from '@/shared/lib/language'
import { cycleSegmentValue, cycleTagLabel, type CycleOption } from './cycleFilter'

export interface Filters {
  q?: string
  area?: TicketArea
  status?: TicketStatus
  priority?: TicketPriority
  type?: TicketType
  assignee_id?: number
  label?: string
  /** `current` | `next` | `none` | an ISO key; unset = All (no URL param, D-23). */
  cycle?: string
}

interface Props {
  value: Filters
  onChange: (next: Filters) => void
  labelOptions?: string[]
  allowStatus?: boolean
  compact?: boolean
  /** The All · This week · Next week Segmented, first in the bar (default true). */
  showCycle?: boolean
}

// Tooltips are omitted until the cycle labels load; the control works without them.
const tooltipOf = (c: Cycle | undefined) =>
  c ? `${c.key} · ${formatCycleRange(c.first_day, c.last_day)}` : undefined

export const TicketFilterBar = ({
  value,
  onChange,
  labelOptions = [],
  allowStatus = true,
  compact,
  showCycle = true,
}: Props) => {
  const { t, language } = useLanguageContext()
  const { users } = useUsersById()
  const labels = useCycleLabels()
  const set = <K extends keyof Filters>(k: K, v: Filters[K] | undefined) => {
    const next = { ...value }
    if (v === undefined) delete next[k]
    else (next as Record<string, unknown>)[k] = v
    onChange(next)
  }

  return (
    <Space wrap size={8} style={{ marginBottom: compact ? 0 : 16 }}>
      {showCycle && (
        <Segmented<CycleOption | ''>
          aria-label={t('list.filter.cycle')}
          value={cycleSegmentValue(value.cycle)}
          options={[
            { label: t('list.filter.all'), value: 'all' },
            { label: t('list.filter.thisWeek'), value: 'current', tooltip: tooltipOf(labels.current) },
            { label: t('list.filter.nextWeek'), value: 'next', tooltip: tooltipOf(labels.next) },
          ]}
          onChange={(v) => set('cycle', v === 'all' || v === '' ? undefined : v)}
        />
      )}
      {showCycle && cycleTagLabel(value.cycle, language) && (
        <Tag key={value.cycle} closable onClose={() => set('cycle', undefined)}>
          {cycleTagLabel(value.cycle, language)}
        </Tag>
      )}
      <Input
        allowClear
        placeholder={t('list.filter.search')}
        prefix={<SearchOutlined />}
        value={value.q ?? ''}
        onChange={(e) => set('q', e.target.value || undefined)}
        style={{ width: 240 }}
      />
      <Select
        allowClear
        placeholder={t('list.filter.area')}
        value={value.area}
        onChange={(v) => set('area', (v as TicketArea) || undefined)}
        options={AREAS.map((a) => ({ label: a, value: a }))}
        style={{ width: 140 }}
      />
      {allowStatus && (
        <Select
          allowClear
          placeholder={t('list.filter.status')}
          value={value.status}
          onChange={(v) => set('status', (v as TicketStatus) || undefined)}
          options={STATUSES.map((s) => ({ label: s, value: s }))}
          style={{ width: 160 }}
        />
      )}
      <Select
        allowClear
        placeholder={t('list.filter.priority')}
        value={value.priority}
        onChange={(v) => set('priority', (v as TicketPriority) || undefined)}
        options={PRIORITIES.map((p) => ({ label: p, value: p }))}
        style={{ width: 140 }}
      />
      <Select
        allowClear
        placeholder={t('list.filter.type')}
        value={value.type}
        onChange={(v) => set('type', (v as TicketType) || undefined)}
        options={TYPES.map((type) => ({ label: type, value: type }))}
        style={{ width: 140 }}
      />
      <Select
        allowClear
        showSearch
        optionFilterProp="label"
        placeholder={t('list.filter.assignee')}
        value={value.assignee_id}
        onChange={(v) => set('assignee_id', (v as number) || undefined)}
        options={users.map((u) => ({ label: u.name, value: u.id }))}
        style={{ width: 180 }}
      />
      {labelOptions.length > 0 && (
        <Select
          allowClear
          showSearch
          optionFilterProp="label"
          placeholder={t('list.filter.label')}
          value={value.label}
          onChange={(v) => set('label', (v as string) || undefined)}
          options={labelOptions.map((l) => ({ label: l, value: l }))}
          style={{ width: 180 }}
        />
      )}
    </Space>
  )
}
