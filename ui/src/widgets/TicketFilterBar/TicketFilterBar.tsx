import { Input, Select, Space } from 'antd'
import { SearchOutlined } from '@ant-design/icons'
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

export interface Filters {
  q?: string
  area?: TicketArea
  status?: TicketStatus
  priority?: TicketPriority
  type?: TicketType
  assignee_id?: number
  label?: string
}

interface Props {
  value: Filters
  onChange: (next: Filters) => void
  labelOptions?: string[]
  allowStatus?: boolean
  compact?: boolean
}

export const TicketFilterBar = ({ value, onChange, labelOptions = [], allowStatus = true, compact }: Props) => {
  const { users } = useUsersById()
  const set = <K extends keyof Filters>(k: K, v: Filters[K] | undefined) => {
    const next = { ...value }
    if (v === undefined) delete next[k]
    else (next as Record<string, unknown>)[k] = v
    onChange(next)
  }

  return (
    <Space wrap size={8} style={{ marginBottom: compact ? 0 : 16 }}>
      <Input
        allowClear
        placeholder="Search title/body…"
        prefix={<SearchOutlined />}
        value={value.q ?? ''}
        onChange={(e) => set('q', e.target.value || undefined)}
        style={{ width: 240 }}
      />
      <Select
        allowClear
        placeholder="Area"
        value={value.area}
        onChange={(v) => set('area', (v as TicketArea) || undefined)}
        options={AREAS.map((a) => ({ label: a, value: a }))}
        style={{ width: 140 }}
      />
      {allowStatus && (
        <Select
          allowClear
          placeholder="Status"
          value={value.status}
          onChange={(v) => set('status', (v as TicketStatus) || undefined)}
          options={STATUSES.map((s) => ({ label: s, value: s }))}
          style={{ width: 160 }}
        />
      )}
      <Select
        allowClear
        placeholder="Priority"
        value={value.priority}
        onChange={(v) => set('priority', (v as TicketPriority) || undefined)}
        options={PRIORITIES.map((p) => ({ label: p, value: p }))}
        style={{ width: 140 }}
      />
      <Select
        allowClear
        placeholder="Type"
        value={value.type}
        onChange={(v) => set('type', (v as TicketType) || undefined)}
        options={TYPES.map((t) => ({ label: t, value: t }))}
        style={{ width: 140 }}
      />
      <Select
        allowClear
        showSearch
        optionFilterProp="label"
        placeholder="Assignee"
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
          placeholder="Label"
          value={value.label}
          onChange={(v) => set('label', (v as string) || undefined)}
          options={labelOptions.map((l) => ({ label: l, value: l }))}
          style={{ width: 180 }}
        />
      )}
    </Space>
  )
}
