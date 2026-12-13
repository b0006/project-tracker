import { useEffect, useRef } from 'react'
import { App, Checkbox, Form, Input, Modal, Select, theme } from 'antd'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import {
  AREAS,
  assigneesForbidden,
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
import { useLanguageContext } from '@/shared/lib/language'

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
  const { language, t } = useLanguageContext()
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
      message.success(t('ticketAction.created', { key: ticket.key || formatTicketKey(ticket.id) }))
      onClose()
      navigate(getRouteTicket(ticket.key || ticket.id))
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'forbidden') {
        // Only an assignment is refused here; the flag may have been removed meanwhile, so the
        // session's user is read again and the form follows it. The values stay.
        message.error(assigneesForbidden(language))
        void fetchMe()
        return
      }
      // Mapped copy only; the server's raw `detail` is never shown (UI-SPEC error map, T-01-31).
      message.error(errorMessage(code, language))
    }
  }

  return (
    <Modal
      open={open}
      onCancel={onClose}
      onOk={handleSubmit}
      okText={t('ticketAction.create')}
      title={t('board.newTicket')}
      width={680}
      confirmLoading={isLoading}
      destroyOnClose
    >
      <Form form={form} layout="vertical">
        <Form.Item label={t('list.col.title')} name="title" rules={[{ required: true, max: 500 }]}>
          <Input autoFocus size="large" placeholder={t('ticketAction.titlePlaceholder')} />
        </Form.Item>
        <Form.Item label={t('list.col.type')} name="type">
          <Select options={TYPES.map((type) => ({ label: type, value: type }))} />
        </Form.Item>
        <Form.Item label={t('list.col.area')} name="area" rules={[{ required: true }]}>
          <Select options={AREAS.map((area) => ({ label: area, value: area }))} />
        </Form.Item>
        <Form.Item label={t('list.col.status')} name="status">
          <Select options={STATUSES.map((status) => ({ label: status, value: status }))} />
        </Form.Item>
        <Form.Item label={t('list.col.priority')} name="priority">
          <Select options={PRIORITIES.map((priority) => ({ label: priority, value: priority }))} />
        </Form.Item>
        {canAssign ? (
          <Form.Item label={t('list.col.assignees')} name="assignees">
            <Select
              mode="multiple"
              allowClear
              showSearch
              optionFilterProp="label"
              placeholder={t('ticketAction.unassigned')}
              options={users.map((u) => ({ label: u.name, value: u.id }))}
            />
          </Form.Item>
        ) : (
          <Form.Item
            name="assignToMe"
            valuePropName="checked"
            extra={
              <span style={{ fontSize: token.fontSizeSM }}>
                {t('ticketAction.assignOthersHint')}
              </span>
            }
          >
            <Checkbox>{t('ticketAction.assignToMe')}</Checkbox>
          </Form.Item>
        )}
        <Form.Item
          label={
            <span>
              {t('ticketAction.description')}{' '}
              <span style={{ fontWeight: 400, color: '#999' }}>{t('ticketAction.markdown')}</span>
            </span>
          }
          name="body_md"
        >
          <Input.TextArea rows={8} />
        </Form.Item>
      </Form>
    </Modal>
  )
}
