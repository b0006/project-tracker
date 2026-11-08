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
import { useNavigate } from 'react-router-dom'
import {
  PHASE_STATUS_WORD,
  isBacklogNum,
  phaseStatusWord,
  useCreatePhaseMutation,
  useListPhasesQuery,
  type PhaseDetail,
  type PhaseRow,
} from '@/entities/Phase'
import { AREAS, useListLabelsQuery } from '@/entities/Ticket'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import { getRoutePhase } from '@/shared/const/router'
import { CriteriaListEditor } from './CriteriaListEditor'
import { MarkdownField } from './MarkdownField'
import {
  composeTitle,
  createDefaults,
  dependencyChoices,
  nextBacklogNum,
  normaliseSpecLabel,
  numError,
  toCreateBody,
  validatePhaseForm,
  type PhaseFieldErrors,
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

/** `{num} · {theme or title}`: the option label and the tag text. */
const choiceLabel = (p: Pick<PhaseRow, 'num' | 'theme' | 'title'>) =>
  `${p.num} · ${isBacklogNum(p.num) ? p.title : (p.theme ?? p.title)}`

/** The form behind the Drawer; mounted fresh for every open (see PhaseEditor). */
const EditorDrawer = ({ mode, phases: seed = [], open, onClose }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const navigate = useNavigate()
  const [form] = Form.useForm<PhaseFormValues>()
  const [createPhase, { isLoading }] = useCreatePhaseMutation()
  const { data: list } = useListPhasesQuery({ view: 'all' }, { skip: !open })
  const { data: labels } = useListLabelsQuery(undefined, { skip: !open })
  const all = list?.phases ?? seed

  const [initial] = useState(() => createDefaults(seed))
  const [backlog, setBacklog] = useState(() => isBacklogNum(initial.num))
  const themeValue = Form.useWatch('theme', form) ?? ''
  const scope = Form.useWatch('scope', form) ?? ''

  const small = { fontSize: token.fontSizeSM }
  const readValues = (): PhaseFormValues => ({ ...initial, ...form.getFieldsValue(true) })
  const check = { mode }

  /** A Form rule that shows the shared validator's message for one field. */
  const rule = (field: keyof PhaseFieldErrors) => ({
    validator: async () => {
      const message = validatePhaseForm(readValues(), check)[field]
      if (message) throw new Error(message)
    },
  })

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
    const values = readValues()
    const errors = validatePhaseForm(values, check)
    if (Object.keys(errors).length > 0) {
      form.setFields(
        Object.entries(errors).map(([name, text]) => ({
          name: name as keyof PhaseFormValues,
          errors: [text],
        })),
      )
      return
    }
    try {
      const created = await createPhase({ phaseCreate: toCreateBody(values) }).unwrap()
      onClose()
      navigate(getRoutePhase(created.num))
      message.success(`Created phase ${created.num}.`)
    } catch (error) {
      const copy = errorMessage(getErrorCode(error))
      message.error(copy === GENERIC_ERROR ? SAVE_FAILED : copy)
    }
  }

  const specOptions = (labels ?? [])
    .filter((l) => l.startsWith('spec:'))
    .map((l) => ({ value: l, label: l }))
  const dependencyOptions = dependencyChoices(all).map((p) => ({
    value: p.num,
    label: choiceLabel(p),
    status: p.status,
    // Search by number and title (UI-SPEC U20).
    search: `${p.num} ${p.title}`,
  }))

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
            {
              validator: async (_, value: string | undefined) => {
                const message = numError(value)
                if (message) throw new Error(message)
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
              void form.validateFields(['num'])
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
            rules={[rule('title')]}
          >
            <Input placeholder="PWA and an offline message queue" />
          </Form.Item>
        ) : (
          <>
            <Form.Item label="Theme" name="theme" rules={[rule('theme')]}>
              <Input placeholder="Files" />
            </Form.Item>
            <Form.Item
              label="Scope"
              name="scope"
              extra="What the phase covers, separated by commas. The title becomes Theme — scope."
              rules={[rule('scope')]}
              dependencies={['theme']}
              style={{ marginBottom: 8 }}
            >
              <Input placeholder="upload, previews, private downloads, limits" />
            </Form.Item>
            <Text
              type="secondary"
              style={{ ...small, display: 'block', marginBottom: 24, overflowWrap: 'anywhere' }}
              data-testid="title-preview"
            >
              Title: {composeTitle(themeValue, scope)}
            </Text>
          </>
        )}

        <Form.Item label="Area" name="area" rules={[rule('area')]}>
          <Select options={AREA_OPTIONS} />
        </Form.Item>

        {backlog ? (
          <Text type="secondary" style={{ ...small, display: 'block', marginBottom: 24 }}>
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
          rules={[rule('schedule')]}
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

        <Form.Item
          label={backlog ? 'Goal (optional)' : 'Goal'}
          name="goal"
          extra="Markdown works."
          rules={[rule('goal')]}
        >
          <MarkdownField
            label="Goal"
            minRows={4}
            placeholder="What a teammate can do when this phase is done…"
          />
        </Form.Item>

        <Form.Item label="Success criteria (optional)" required={false}>
          <CriteriaListEditor />
        </Form.Item>

        <Form.Item
          label="Depends on (optional)"
          name="depends_on"
          extra="This phase starts when these are done."
          rules={[rule('depends_on')]}
        >
          <Select
            mode="multiple"
            showSearch={{ optionFilterProp: 'search' }}
            allowClear
            maxTagCount="responsive"
            placeholder="No dependencies"
            options={dependencyOptions}
            optionRender={(option) => (
              <Flex gap={8} justify="space-between" style={{ minWidth: 0 }}>
                <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {option.data.label}
                </span>
                <Text type="secondary" style={{ ...small, flex: 'none' }}>
                  {phaseStatusWord(option.data.status)}
                </Text>
              </Flex>
            )}
          />
        </Form.Item>

        <Form.Item
          label="Spec labels (optional)"
          name="spec_labels"
          extra="Like spec:messaging. Typing messaging adds spec:messaging."
          rules={[rule('spec_labels')]}
          normalize={(next: string[] | undefined) => [
            ...new Set((next ?? []).map(normaliseSpecLabel).filter((l) => l !== 'spec:')),
          ]}
        >
          <Select mode="tags" options={specOptions} maxTagCount="responsive" />
        </Form.Item>

        <Form.Item
          label={backlog ? 'Why deferred (optional)' : 'Notes (optional)'}
          name="notes_md"
          rules={[rule('notes_md')]}
        >
          <MarkdownField label={backlog ? 'Why deferred' : 'Notes'} minRows={3} />
        </Form.Item>
      </Form>
    </Drawer>
  )
}

/**
 * The lead's phase editor (D-12, UI-SPEC Contract 4, U15-U17, U19, U20): a right Drawer, 640
 * from `md` and full width below. Every open starts a fresh form from the defaults or the loaded
 * phase: the form lives in a child keyed by the open count, so closing keeps the Drawer's
 * animation and reopening never shows what was typed before. The client checks mirror the
 * server's (`validatePhaseForm`); the server checks them all again.
 */
export const PhaseEditor = (props: Props) => {
  const [session, setSession] = useState({ open: props.open, key: 0 })
  if (session.open !== props.open) {
    setSession({ open: props.open, key: props.open ? session.key + 1 : session.key })
  }
  return <EditorDrawer key={session.key} {...props} />
}
