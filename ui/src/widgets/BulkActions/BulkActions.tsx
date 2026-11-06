import { App, Button, Select, Space } from 'antd'
import { DeleteOutlined } from '@ant-design/icons'
import {
  PRIORITIES,
  STATUSES,
  useBulkPatchTicketsMutation,
  useDeleteTicketMutation,
  type TicketPriority,
  type TicketStatus,
} from '@/entities/Ticket'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

interface Props {
  ticketIds: number[]
  onClear: () => void
  onDone?: () => void
}

export const BulkActions = ({ ticketIds, onClear, onDone }: Props) => {
  const { users } = useUsersById()
  const { message, modal } = App.useApp()
  const [bulkPatch] = useBulkPatchTicketsMutation()
  const [deleteTicket] = useDeleteTicketMutation()

  if (ticketIds.length === 0) return null

  const patchAll = async (patch: Record<string, unknown>) => {
    const r = await bulkPatch(ticketIds.map((id) => ({ id, ...patch }))).unwrap()
    message.success(`Updated ${r.updated} ticket${r.updated === 1 ? '' : 's'}`)
    onDone?.()
  }

  const confirmDelete = () => {
    modal.confirm({
      title: `Delete ${ticketIds.length} ticket${ticketIds.length === 1 ? '' : 's'}?`,
      content: 'This is permanent.',
      okText: 'Delete',
      okButtonProps: { danger: true },
      onOk: async () => {
        for (const id of ticketIds) await deleteTicket(id).unwrap()
        message.success(`Deleted ${ticketIds.length}`)
        onDone?.()
      },
    })
  }

  return (
    <div
      style={{
        padding: 12,
        marginBottom: 8,
        background: '#fafafa',
        border: '1px solid #f0f0f0',
        borderRadius: 6,
      }}
    >
      <Space wrap>
        <span>
          <strong>{ticketIds.length}</strong> selected
        </span>
        <Select
          placeholder="Set status…"
          style={{ width: 160 }}
          options={STATUSES.map((s) => ({ label: s, value: s }))}
          onChange={(v) => patchAll({ status: v as TicketStatus })}
        />
        <Select
          placeholder="Set priority…"
          style={{ width: 160 }}
          options={PRIORITIES.map((p) => ({ label: p, value: p }))}
          onChange={(v) => patchAll({ priority: v as TicketPriority })}
        />
        <Select<number[]>
          mode="multiple"
          placeholder="Set assignees…"
          style={{ minWidth: 240 }}
          showSearch
          optionFilterProp="label"
          options={users.map((u) => ({ label: u.name, value: u.id }))}
          // Each patch replaces the whole assignees array. Empty = clear all assignees.
          onChange={(values) => patchAll({ assignees: values })}
        />
        <Button danger icon={<DeleteOutlined />} onClick={confirmDelete}>
          Delete
        </Button>
        <Button onClick={onClear}>Clear selection</Button>
      </Space>
    </div>
  )
}
