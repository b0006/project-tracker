import { useEffect, useRef } from 'react'
import { App, Checkbox, Form, Input, Modal, Select, theme } from 'antd'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import {
  AREAS,
  ASSIGNEES_FORBIDDEN,
  PRIORITIES,
  STATUSES,
  TYPES,
  formatTicketKey,
  useCreateTicketMutation,
  type TicketArea,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
} from '@/entities/Ticket'
import { selectCanAssignOthers, selectUser, useLazyMeQuery } from '@/entities/User'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { getRouteTicket } from '@/shared/const/router'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  open: boolean
  onClose: () => void
  defaultArea?: TicketArea
  defaultStatus?: TicketStatus
  /** Prefills the title, e.g. Quick open's "New ticket “{query}”" row. */
  defaultTitle?: string
}

interface FormValues {
  title: string
  type: TicketType
  area: TicketArea
  status: TicketStatus
  priority: TicketPriority
  assignees: number[]
  // A plain member's one choice: the new ticket is theirs or nobody's (UI-SPEC §4).
  assignToMe: boolean
  body_md: string
}

export const CreateTicketModal = ({
  open,
  onClose,
  defaultArea = 'FRONTEND',
  defaultStatus = 'TODO',
  defaultTitle,
}: Props) => {
  const { message } = App.useApp()
  const [form] = Form.useForm<FormValues>()
  const navigate = useNavigate()
  const [createTicket, { isLoading }] = useCreateTicketMutation()
  const { users } = useUsersById()
  const { token } = theme.useToken()
  // A lead or a sub-lead assigns anyone; a plain member only themselves (D-01, D-07).
  const canAssign = useSelector(selectCanAssignOthers)
  const me = useSelector(selectUser)
  const [fetchMe] = useLazyMeQuery()

  // Fill the defaults only when the modal opens. A default that changes while it is open (Quick
  // open's New-ticket rows pass a different title) must never wipe what the user typed (WR-UI-04).
  const wasOpen = useRef(false)
  useEffect(() => {
    const opening = open && !wasOpen.current
    wasOpen.current = open
    if (opening) {
      form.resetFields()
      form.setFieldsValue({
        title: defaultTitle,
        type: 'TASK',
        area: defaultArea,
        status: defaultStatus,
        priority: 'MEDIUM',
        assignees: [],
        assignToMe: false,
        body_md: '',
      })
    }
  }, [open, form, defaultArea, defaultStatus, defaultTitle])

  const handleSubmit = async () => {
    const values = await form.validateFields()
    try {
      const ticket = await createTicket({
        title: values.title,
        body_md: values.body_md,
        area: values.area,
        status: values.status,
        priority: values.priority,
        type: values.type,
        // The member path never sends anyone else's id.
        assignees: canAssign
          ? (values.assignees ?? [])
          : values.assignToMe && me
            ? [me.id]
            : [],
      }).unwrap()
      message.success(`Created ${ticket.key || formatTicketKey(ticket.id)}`)
      onClose()
      navigate(getRouteTicket(ticket.key || ticket.id))
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'forbidden') {
        // Only an assignment is refused here; the flag may have been removed meanwhile, so the
        // session's user is read again and the form follows it. The values stay.
        message.error(ASSIGNEES_FORBIDDEN)
        void fetchMe()
        return
      }
      // Mapped copy only; the server's raw `detail` is never shown (UI-SPEC error map, T-01-31).
      message.error(errorMessage(code))
    }
  }

  return (
    <Modal
      open={open}
      onCancel={onClose}
      onOk={handleSubmit}
      okText="Create"
      title="New ticket"
      width={680}
      confirmLoading={isLoading}
      destroyOnClose
    >
      <Form form={form} layout="vertical">
        <Form.Item label="Title" name="title" rules={[{ required: true, max: 500 }]}>
          <Input autoFocus size="large" placeholder="Short, imperative title" />
        </Form.Item>
        <Form.Item label="Type" name="type">
          <Select options={TYPES.map((t) => ({ label: t, value: t }))} />
        </Form.Item>
        <Form.Item label="Area" name="area" rules={[{ required: true }]}>
          <Select options={AREAS.map((a) => ({ label: a, value: a }))} />
        </Form.Item>
        <Form.Item label="Status" name="status">
          <Select options={STATUSES.map((s) => ({ label: s, value: s }))} />
        </Form.Item>
        <Form.Item label="Priority" name="priority">
          <Select options={PRIORITIES.map((p) => ({ label: p, value: p }))} />
        </Form.Item>
        {canAssign ? (
          <Form.Item label="Assignees" name="assignees">
            <Select
              mode="multiple"
              allowClear
              showSearch
              optionFilterProp="label"
              placeholder="Unassigned"
              options={users.map((u) => ({ label: u.name, value: u.id }))}
            />
          </Form.Item>
        ) : (
          <Form.Item
            name="assignToMe"
            valuePropName="checked"
            extra={
              <span style={{ fontSize: token.fontSizeSM }}>
                Only a lead or a sub-lead can assign other people.
              </span>
            }
          >
            <Checkbox>Assign to me</Checkbox>
          </Form.Item>
        )}
        <Form.Item
          label={<span>Description <span style={{ fontWeight: 400, color: '#999' }}>(markdown)</span></span>}
          name="body_md"
        >
          <Input.TextArea rows={8} />
        </Form.Item>
      </Form>
    </Modal>
  )
}
