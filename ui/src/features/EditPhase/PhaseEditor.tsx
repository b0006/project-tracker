import { useState } from 'react'
import {
  App,
  Button,
  Checkbox,
  Drawer,
  Flex,
  Form,
  Grid,
  Input,
  Select,
  Typography,
  theme,
} from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  PHASE_STATUS_WORD,
  isBacklogNum,
  isValidPhaseNum,
  useCreatePhaseMutation,
  useListPhasesQuery,
  type PhaseDetail,
  type PhaseRow,
} from '@/entities/Phase'
import { AREAS } from '@/entities/Ticket'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import { getRoutePhase } from '@/shared/const/router'
import {
  composeTitle,
  createDefaults,
  nextBacklogNum,
  toCreateBody,
  type PhaseFormValues,
} from './phaseForm'

const { Text } = Typography

const STATUS_OPTIONS = ['TODO', 'IN_PROGRESS', 'DONE'].map((value) => ({
  value,
  label: PHASE_STATUS_WORD[value],
}))
const AREA_OPTIONS = AREAS.map((value) => ({ value, label: value }))
const NUM_EXTRA = 'Digits separated by dots, like 5, 5.2 or 999.4. 999.x numbers are the backlog.'
const SAVE_FAILED = "Couldn't save the phase. Try again."

interface Props {
  mode: 'create' | 'edit'
  /** The loaded phase (edit mode). */
  phase?: PhaseDetail
  /** The phases the caller already holds: the default number and the Depends on options until
   * the full list (`GET /phases?view=all`) arrives. */
  phases?: PhaseRow[]
  open: boolean
  onClose: () => void
}

/** The form behind the Drawer; mounted fresh for every open (see PhaseEditor). */
const EditorDrawer = ({ phases: seed = [], open, onClose }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const navigate = useNavigate()
  const [form] = Form.useForm<PhaseFormValues>()
  const [createPhase, { isLoading }] = useCreatePhaseMutation()
  const { data: list } = useListPhasesQuery({ view: 'all' }, { skip: !open })
  const all = list?.phases ?? seed

  const [initial] = useState(() => createDefaults(seed))
  const [backlog, setBacklog] = useState(() => isBacklogNum(initial.num))
  const themeValue = Form.useWatch('theme', form) ?? ''
  const scope = Form.useWatch('scope', form) ?? ''

  const readValues = (): PhaseFormValues => ({ ...initial, ...form.getFieldsValue(true) })

  const onNumChange = (num: string) => {
    const next = isBacklogNum(num.trim())
    if (next === backlog) return
    setBacklog(next)
    if (next) form.setFieldsValue({ status: 'TODO' })
  }

  const submit = async () => {
    if (isLoading) return
    try {
      await form.validateFields()
    } catch {
      return
    }
    const body = toCreateBody(readValues())
    try {
      const created = await createPhase({ phaseCreate: body }).unwrap()
      onClose()
      navigate(getRoutePhase(created.num))
      message.success(`Created phase ${created.num}.`)
    } catch (error) {
      const copy = errorMessage(getErrorCode(error))
      message.error(copy === GENERIC_ERROR ? SAVE_FAILED : copy)
    }
  }

  const required = (copy: string) => ({ required: true, whitespace: true, message: copy })

  return (
    <Drawer
      placement="right"
      size={screens.md ? 640 : '100%'}
      open={open}
      onClose={onClose}
      destroyOnHidden
      title="New phase"
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={onClose} disabled={isLoading}>
            Discard draft
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void submit()}>
            Create phase
          </Button>
        </Flex>
      }
    >
      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        initialValues={initial}
        onValuesChange={(changed: Partial<PhaseFormValues>) => {
          if (changed.num !== undefined) onNumChange(changed.num)
        }}
      >
        <Form.Item
          label="Number"
          name="num"
          extra={NUM_EXTRA}
          rules={[
            required('Give the phase a number.'),
            {
              validator: async (_, value: string | undefined) => {
                const v = (value ?? '').trim()
                if (v && !isValidPhaseNum(v)) {
                  throw new Error(
                    'Use digits separated by dots, like 5, 5.2 or 999.4, with no leading zeros.',
                  )
                }
              },
            },
          ]}
          style={{ marginBottom: 8 }}
        >
          <Input placeholder="16" autoComplete="off" />
        </Form.Item>
        {!backlog && (
          <Button
            type="link"
            style={{ padding: 0, marginBottom: 24 }}
            onClick={() => {
              const num = nextBacklogNum(all)
              form.setFieldsValue({ num })
              onNumChange(num)
            }}
          >
            Park it in the backlog instead ({nextBacklogNum(all)})
          </Button>
        )}

        {backlog ? (
          <Form.Item
            label="Title"
            name="title"
            extra="Backlog items can have any title."
            rules={[required('Give the item a title.')]}
          >
            <Input placeholder="PWA and an offline message queue" />
          </Form.Item>
        ) : (
          <>
            <Form.Item label="Theme" name="theme" rules={[required('Give the phase a theme.')]}>
              <Input placeholder="Files" />
            </Form.Item>
            <Form.Item
              label="Scope"
              name="scope"
              extra="What the phase covers, separated by commas. The title becomes Theme — scope."
              rules={[required('List what the phase covers.')]}
              style={{ marginBottom: 8 }}
            >
              <Input placeholder="upload, previews, private downloads, limits" />
            </Form.Item>
            <Text
              type="secondary"
              style={{
                display: 'block',
                fontSize: token.fontSizeSM,
                marginBottom: 24,
                overflowWrap: 'anywhere',
              }}
              data-testid="title-preview"
            >
              Title: {composeTitle(themeValue, scope)}
            </Text>
          </>
        )}

        <Form.Item label="Area" name="area" rules={[{ required: true, message: 'Pick an area.' }]}>
          <Select options={AREA_OPTIONS} />
        </Form.Item>

        {backlog ? (
          <Text
            type="secondary"
            style={{ display: 'block', fontSize: token.fontSizeSM, marginBottom: 24 }}
          >
            Status: To do (backlog items stay To do).
          </Text>
        ) : (
          <Form.Item label="Status" name="status">
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
        )}

        <Form.Item
          label="Schedule (optional)"
          name="schedule"
          extra="Free text, like W3–W4 or W10–W11."
        >
          <Input placeholder="W3–W4" />
        </Form.Item>

        <Form.Item
          name="optional"
          valuePropName="checked"
          extra="Shown with a star. The team does it only if there's time."
        >
          <Checkbox>Optional phase</Checkbox>
        </Form.Item>

        <Form.Item label={backlog ? 'Goal (optional)' : 'Goal'} name="goal" extra="Markdown works.">
          <Input.TextArea
            autoSize={{ minRows: 4, maxRows: 12 }}
            placeholder="What a teammate can do when this phase is done…"
          />
        </Form.Item>

        <Form.Item label="Success criteria (optional)">
          <Form.List name="success_criteria">
            {(fields, { add }) => (
              <Flex vertical gap={8}>
                {fields.map((field, i) => (
                  <Flex key={field.key} gap={8} align="start">
                    <Text type="secondary">{i + 1}.</Text>
                    <Form.Item name={field.name} style={{ flex: 1, marginBottom: 0 }}>
                      <Input.TextArea
                        autoSize={{ minRows: 1, maxRows: 4 }}
                        aria-label={`Criterion ${i + 1}`}
                      />
                    </Form.Item>
                  </Flex>
                ))}
                <Button type="dashed" icon={<PlusOutlined />} onClick={() => add('')}>
                  Add criterion
                </Button>
              </Flex>
            )}
          </Form.List>
        </Form.Item>

        <Form.Item
          label="Depends on (optional)"
          name="depends_on"
          extra="This phase starts when these are done."
        >
          <Select
            mode="multiple"
            allowClear
            placeholder="No dependencies"
            options={all.map((p) => ({ value: p.num, label: `${p.num} · ${p.theme ?? p.title}` }))}
          />
        </Form.Item>

        <Form.Item
          label="Spec labels (optional)"
          name="spec_labels"
          extra="Like spec:messaging. Typing messaging adds spec:messaging."
        >
          <Select mode="tags" />
        </Form.Item>

        <Form.Item label={backlog ? 'Why deferred (optional)' : 'Notes (optional)'} name="notes_md">
          <Input.TextArea autoSize={{ minRows: 3, maxRows: 12 }} />
        </Form.Item>
      </Form>
    </Drawer>
  )
}

/**
 * The lead's phase editor (D-12, UI-SPEC Contract 4, U15, U17): a right Drawer, 640 from `md`
 * and full width below. Every open starts a fresh form from the defaults or the loaded phase:
 * the form lives in a child keyed by the open count, so closing keeps the Drawer's animation
 * and reopening never shows what was typed before.
 */
export const PhaseEditor = (props: Props) => {
  const [session, setSession] = useState({ open: props.open, key: 0 })
  if (session.open !== props.open) {
    setSession({ open: props.open, key: props.open ? session.key + 1 : session.key })
  }
  return <EditorDrawer key={session.key} {...props} />
}
