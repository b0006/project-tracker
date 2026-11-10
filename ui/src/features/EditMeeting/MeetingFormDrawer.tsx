import { useRef, useState, type CSSProperties } from 'react'
import { useSelector } from 'react-redux'
import {
  App,
  Button,
  Drawer,
  Flex,
  Form,
  Grid,
  Input,
  InputNumber,
  Radio,
  Select,
  Typography,
  theme,
} from 'antd'
import type { InputRef } from 'antd'
import { useListDocTreeQuery } from '@/entities/Doc'
import { formatDuration, useCreateMeetingMutation } from '@/entities/Meeting'
import { TimeZoneSelect } from '@/entities/TimeZone'
import { selectUser, useListUsersQuery } from '@/entities/User'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import {
  AGENDA_COUNTER_FROM,
  AGENDA_MAX,
  DURATION_MAX,
  DURATION_MIN,
  DURATION_PRESETS,
  KIND_OPTIONS,
  TITLE_MAX,
  createDefaults,
  isRepeat,
  toCreateBody,
  validateMeeting,
  type MeetingFieldErrors,
  type MeetingFormValues,
} from './meetingForm'

const { Text } = Typography

const CREATED = 'Meeting created. Attendees get a notice in a minute.'
const SAVE_FAILED = "Couldn't save the meeting. Check your connection and try again."

const DURATION_OPTIONS = [
  ...DURATION_PRESETS.map((value) => ({ value, label: formatDuration(value) })),
  { value: 'custom', label: 'Custom…' },
]
const REPEAT_OPTIONS = [
  { value: 'once', label: 'Once' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Every 2 weeks' },
]
const AUDIENCE_OPTIONS = [
  { value: 'team', label: 'Whole team' },
  { value: 'selected', label: 'Selected people' },
]

/** The agenda's MarkdownEditor as a form control: no uploads, no mentions (U51). */
const AgendaField = ({
  value = '',
  onChange,
  id,
}: {
  value?: string
  onChange?: (value: string) => void
  id?: string
}) => (
  <MarkdownEditor
    id={id}
    value={value}
    onChange={(next) => onChange?.(next)}
    attachments={false}
    mentions={false}
    rows={6}
    placeholder="What's this meeting for? Markdown works."
  />
)

export interface MeetingFormDrawerProps {
  open: boolean
  mode: 'create' | 'edit'
  /** The series to edit (edit mode). */
  meetingId?: number
  onClose: () => void
  /** After a successful save, before the Drawer closes. */
  onSaved?: () => void
}

/** The form behind the Drawer; mounted fresh for every open (see MeetingFormDrawer). */
const FormDrawer = ({ open, onClose, onSaved }: MeetingFormDrawerProps) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const me = useSelector(selectUser)
  const [form] = Form.useForm<MeetingFormValues>()
  const [createMeeting, { isLoading: creating }] = useCreateMeetingMutation()
  const { data: users, isLoading: usersLoading } = useListUsersQuery(undefined, { skip: !open })
  const { data: tree, isLoading: treeLoading } = useListDocTreeQuery(undefined, { skip: !open })
  const saving = creating
  const [initial] = useState(() => createDefaults(me?.timezone ?? null))
  // A save or a confirm in flight: a second click before `saving` renders sends nothing.
  const busy = useRef(false)
  const asking = useRef(false)
  const titleRef = useRef<InputRef>(null)

  const duration = Form.useWatch('duration', form) ?? initial.duration
  const recurrence = Form.useWatch('recurrence', form) ?? initial.recurrence
  const audience = Form.useWatch('audience', form) ?? initial.audience
  const agenda = Form.useWatch('agenda_md', form) ?? ''

  const small: CSSProperties = { fontSize: token.fontSizeSM }
  const readValues = (): MeetingFormValues => ({ ...initial, ...form.getFieldsValue(true) })

  /** A Form rule that shows the shared validator's line for one field. */
  const rule = (field: keyof MeetingFieldErrors) => ({
    validator: async () => {
      const text = validateMeeting(readValues())[field]
      if (text) throw new Error(text)
    },
  })

  const isDirty = () => {
    const values = readValues()
    return JSON.stringify(toCreateBody(values)) !== JSON.stringify(toCreateBody(initial))
  }

  /** Every close path asks first when something was typed; none works while a save is in flight. */
  const requestClose = () => {
    if (asking.current || busy.current || saving) return
    if (!isDirty()) {
      onClose()
      return
    }
    asking.current = true
    modal.confirm({
      title: 'Discard your changes?',
      content: 'Nothing you typed here is saved.',
      okText: 'Discard changes',
      okButtonProps: { danger: true },
      cancelText: 'Keep editing',
      onOk: () => {
        asking.current = false
        onClose()
      },
      onCancel: () => {
        asking.current = false
      },
    })
  }

  const showServerError = (error: unknown) => {
    const copy = errorMessage(getErrorCode(error))
    message.error(copy === GENERIC_ERROR ? SAVE_FAILED : copy)
  }

  const submit = async () => {
    if (busy.current || saving) return
    busy.current = true
    try {
      try {
        await form.validateFields()
      } catch {
        return
      }
      const values = readValues()
      const errors = validateMeeting(values)
      if (Object.keys(errors).length > 0) {
        form.setFields(
          Object.entries(errors).map(([name, text]) => ({
            name: name as keyof MeetingFormValues,
            errors: [text],
          })),
        )
        return
      }
      try {
        await createMeeting({ meetingCreate: toCreateBody(values) }).unwrap()
        message.success(CREATED)
        onSaved?.()
        onClose()
      } catch (error) {
        showServerError(error)
      }
    } finally {
      busy.current = false
    }
  }

  const peopleOptions = (users ?? [])
    .filter((u) => u.is_active)
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((u) => ({ value: u.id, label: u.name, username: u.username, search: `${u.name} ${u.username}` }))
  const docOptions = (tree?.pages ?? []).map((p) => ({
    value: p.path,
    label: p.title,
    path: p.path,
    search: `${p.path} ${p.title}`,
  }))

  return (
    <Drawer
      placement="right"
      size={screens.md ? 640 : '100%'}
      open={open}
      onClose={requestClose}
      closable={!saving}
      keyboard={!saving}
      mask={{ closable: !saving }}
      destroyOnHidden
      afterOpenChange={(opened) => {
        if (opened) titleRef.current?.focus()
      }}
      title="New meeting"
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={requestClose} disabled={saving}>
            Discard draft
          </Button>
          <Button type="primary" loading={saving} onClick={() => void submit()}>
            Create meeting
          </Button>
        </Flex>
      }
    >
      <Form form={form} layout="vertical" requiredMark={false} initialValues={initial}>
        <Form.Item label="Title" name="title" rules={[rule('title')]}>
          <Input
            ref={titleRef}
            autoFocus
            maxLength={TITLE_MAX}
            showCount
            placeholder="Weekly sync"
            autoComplete="off"
          />
        </Form.Item>

        <Form.Item
          label="Type"
          name="kind"
          extra="Picking a type fills in the usual length and repeat while you haven't changed them."
        >
          <Select options={KIND_OPTIONS} />
        </Form.Item>

        <Flex gap={screens.md ? 16 : 0} vertical={!screens.md} style={{ minWidth: 0 }}>
          <Form.Item
            label="Date"
            name="date"
            rules={[rule('date')]}
            style={screens.md ? { flex: 'none', width: 168 } : undefined}
          >
            <Input type="date" />
          </Form.Item>
          <Form.Item
            label="Start time"
            name="time"
            rules={[rule('time')]}
            style={screens.md ? { flex: 'none', width: 128 } : undefined}
          >
            <Input type="time" />
          </Form.Item>
          <Form.Item
            label="Time zone"
            name="tz"
            rules={[rule('tz')]}
            extra="Defaults to your zone. The meeting keeps this wall time across daylight-saving changes."
            style={{ flex: 1, minWidth: 0 }}
          >
            <TimeZoneSelect placeholder="Pick a time zone" />
          </Form.Item>
        </Flex>

        <Flex gap={16} wrap align="flex-start">
          <Form.Item label="Duration" name="duration" rules={[rule('duration')]} style={{ minWidth: 160 }}>
            <Select options={DURATION_OPTIONS} />
          </Form.Item>
          {duration === 'custom' && (
            <Form.Item label="Minutes" name="custom_min" rules={[rule('custom_min')]}>
              <InputNumber min={DURATION_MIN} max={DURATION_MAX} precision={0} suffix="min" />
            </Form.Item>
          )}
        </Flex>

        <Form.Item label="Repeat" name="recurrence">
          <Radio.Group optionType="button" options={REPEAT_OPTIONS} />
        </Form.Item>

        {isRepeat(recurrence) && (
          <Form.Item
            label="Ends"
            name="until_date"
            rules={[rule('until_date')]}
            dependencies={['date']}
            extra="Leave empty to repeat until you cancel it."
          >
            <Input type="date" style={{ maxWidth: 200 }} />
          </Form.Item>
        )}

        <Form.Item
          label="Who's invited"
          name="audience"
          extra={
            audience === 'team'
              ? 'Everyone active in the tracker, including people who join later.'
              : undefined
          }
        >
          <Radio.Group optionType="button" options={AUDIENCE_OPTIONS} />
        </Form.Item>

        {audience === 'selected' && (
          <Form.Item label="People" name="attendee_ids" rules={[rule('attendee_ids')]}>
            <Select
              mode="multiple"
              loading={usersLoading}
              showSearch={{ optionFilterProp: 'search' }}
              placeholder="Pick people."
              options={peopleOptions}
              maxTagCount="responsive"
              optionRender={(option) => (
                <Flex gap={8} style={{ minWidth: 0 }}>
                  <span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>{option.data.label}</span>
                  <Text type="secondary" style={{ ...small, flex: 'none' }}>
                    @{option.data.username}
                  </Text>
                </Flex>
              )}
            />
          </Form.Item>
        )}

        <Form.Item
          label="Call link"
          name="call_url"
          rules={[rule('call_url')]}
          extra="Paste the link from Google Meet, Zoom or Telegram."
        >
          <Input type="url" placeholder="https://meet.google.com/abc-defg-hij" autoComplete="off" />
        </Form.Item>

        <Form.Item
          label="Agenda"
          name="agenda_md"
          rules={[rule('agenda_md')]}
          extra={
            agenda.length >= AGENDA_COUNTER_FROM ? (
              <span data-testid="agenda-counter">
                {agenda.length.toLocaleString('en-US')} / {AGENDA_MAX.toLocaleString('en-US')}
              </span>
            ) : undefined
          }
        >
          <AgendaField />
        </Form.Item>

        <Form.Item
          label="Meeting page"
          name="doc_path"
          rules={[rule('doc_path')]}
          extra="A standing Docs page for this meeting, like a running agenda."
        >
          <Select
            allowClear
            loading={treeLoading}
            showSearch={{ optionFilterProp: 'search' }}
            placeholder="No linked page."
            options={docOptions}
            optionRender={(option) => (
              <Flex vertical style={{ minWidth: 0 }}>
                <span style={{ overflowWrap: 'anywhere' }}>{option.data.label}</span>
                <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
                  {option.data.path}
                </Text>
              </Flex>
            )}
          />
        </Form.Item>
      </Form>
    </Drawer>
  )
}

/**
 * The lead's meeting form (D-10, D-17; UI-SPEC "Meeting form", Interaction Contract 6, U21-U25):
 * a right Drawer, 640px from `md` and full width below. Create mode posts one `POST /meetings`
 * with the date, time and zone as typed (`start_local` + `tz`). Every open starts a fresh form:
 * the form lives in a child keyed by the open count, so closing keeps the Drawer's animation and
 * reopening never shows what was typed before. Rendered for leads only; the server's
 * `require_lead` is the real control.
 */
export const MeetingFormDrawer = (props: MeetingFormDrawerProps) => {
  const [session, setSession] = useState({ open: props.open, key: 0 })
  if (session.open !== props.open) {
    setSession({ open: props.open, key: props.open ? session.key + 1 : session.key })
  }
  return <FormDrawer key={session.key} {...props} />
}
