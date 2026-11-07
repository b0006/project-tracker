import type { ReactNode } from 'react'
import { App, Button, Card, Select, Space, Tag, Typography, theme } from 'antd'
import { EyeOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import {
  AREAS,
  PRIORITIES,
  STATUSES,
  TYPES,
  useListWatchersQuery,
  usePatchTicketMutation,
  useUnwatchTicketMutation,
  useWatchTicketMutation,
  type Ticket,
  type TicketArea,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
} from '@/entities/Ticket'
import { selectUser } from '@/entities/User'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  ticket: Ticket
  /**
   * Slots the page fills, because a feature must not import another feature (FSD): `cycleSlot`
   * is the Cycle row's value after Assignees, `takeSlot` sits under Watch (Take, D-20).
   */
  cycleSlot?: ReactNode
  takeSlot?: ReactNode
}

export const TicketSidebar = ({ ticket, cycleSlot, takeSlot }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const me = useSelector(selectUser)
  const { users, nameOf } = useUsersById()
  const [patch] = usePatchTicketMutation()
  const [watch] = useWatchTicketMutation()
  const [unwatch] = useUnwatchTicketMutation()
  const { data: watchers = [] } = useListWatchersQuery(ticket.id)

  const amWatching = me ? watchers.includes(me.id) : false

  const updatePatch = async (body: Record<string, unknown>) => {
    try {
      await patch({ id: ticket.id, patch: body }).unwrap()
    } catch (e) {
      // A code with its own copy (for example `invalid_labels`, WR-R2-01) says what to change.
      const copy = errorMessage(getErrorCode(e))
      message.error(copy === GENERIC_ERROR ? 'Update failed' : copy)
    }
  }

  const toggleWatch = async () => {
    try {
      if (amWatching) await unwatch(ticket.id).unwrap()
      else await watch(ticket.id).unwrap()
    } catch {
      message.error('Could not update watch state')
    }
  }

  return (
    <Card size="small">
      <Space orientation="vertical" style={{ width: '100%' }}>
        <Button
          block
          type={amWatching ? 'default' : 'primary'}
          icon={<EyeOutlined />}
          onClick={toggleWatch}
        >
          {amWatching ? 'Watching' : 'Watch'}
        </Button>
        {takeSlot}

        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Status</Text>
          <Select
            value={ticket.status}
            style={{ width: '100%' }}
            options={STATUSES.map((s) => ({ label: s, value: s }))}
            onChange={(v) => updatePatch({ status: v as TicketStatus })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Priority</Text>
          <Select
            value={ticket.priority}
            style={{ width: '100%' }}
            options={PRIORITIES.map((p) => ({ label: p, value: p }))}
            onChange={(v) => updatePatch({ priority: v as TicketPriority })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Type</Text>
          <Select
            value={ticket.type}
            style={{ width: '100%' }}
            options={TYPES.map((t) => ({ label: t, value: t }))}
            onChange={(v) => updatePatch({ type: v as TicketType })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Area</Text>
          <Select
            value={ticket.area}
            style={{ width: '100%' }}
            options={AREAS.map((a) => ({ label: a, value: a }))}
            onChange={(v) => updatePatch({ area: v as TicketArea })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Assignees</Text>
          <Select<number[]>
            mode="multiple"
            value={ticket.assignees}
            allowClear
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            placeholder="Unassigned"
            options={users.map((u) => ({ label: u.name, value: u.id }))}
            onChange={(v) => updatePatch({ assignees: v })}
          />
        </div>
        {cycleSlot && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Cycle</Text>
            <div>{cycleSlot}</div>
          </div>
        )}
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Reporter</Text>
          <div>{nameOf(ticket.reporter_id)}</div>
        </div>
        {ticket.branch_name && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Branch</Text>
            {/* The manual-copy fallback for Copy branch: selectable, the full value in title. */}
            <Text
              code
              ellipsis
              title={ticket.branch_name}
              style={{ display: 'block', maxWidth: '100%', userSelect: 'all' }}
            >
              {ticket.branch_name}
            </Text>
          </div>
        )}
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Labels</Text>
          <Select
            mode="tags"
            value={ticket.labels}
            style={{ width: '100%' }}
            onChange={(v) => updatePatch({ labels: v })}
            tokenSeparators={[',', ' ']}
          />
        </div>
        {watchers.length > 0 && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Watchers</Text>
            <div>
              {watchers.map((id) => <Tag key={id}>{nameOf(id)}</Tag>)}
            </div>
          </div>
        )}
      </Space>
    </Card>
  )
}
