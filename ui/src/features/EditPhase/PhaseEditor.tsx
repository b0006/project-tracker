import { useEffect, useRef, useState } from 'react'
import {
  Alert,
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
  isBacklogNum,
  phaseStatusWord,
  sortByNum,
  useCreatePhaseMutation,
  useGetPhaseQuery,
  useListPhasesQuery,
  useUpdatePhaseMutation,
  type PhaseDetail,
  type PhaseLinkRef,
  type PhasePatch,
  type PhaseRow,
} from '@/entities/Phase'
import { AREAS, useListLabelsQuery } from '@/entities/Ticket'
import { errorMessage, getErrorCode, getErrorExtra, hasErrorCopy } from '@/shared/api'
import { getRoutePhase } from '@/shared/const/router'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { CriteriaListEditor } from './CriteriaListEditor'
import { MarkdownField } from './MarkdownField'
import { markDoneConfirm, needsMarkDoneConfirm } from './markDoneConfirm'
import {
  bodyDiff,
  changedFields,
  composeTitle,
  createDefaults,
  dependencyChoices,
  formValuesOf,
  loopMessage,
  nextBacklogNum,
  nextWholeNum,
  normaliseSpecLabel,
  numError,
  toCreateBody,
  toPatchBody,
  validatePhaseForm,
  type PhaseFieldErrors,
  type PhaseFormValues,
} from './phaseForm'

const { Text } = Typography

const AREA_OPTIONS = AREAS.map((value) => ({ value, label: value }))

type Notice = 'split' | 'backlog' | null

/**
 * Server `invalid_phase` `field` → the form field it lands on and the message key. The length
 * fields reuse the client rule's copy (the server's limits are the same); the rest use the code's
 * line.
 */
const INVALID_FIELD: Record<string, { name: keyof PhaseFormValues; key?: TranslationKey }> = {
  goal: { name: 'goal', key: 'phase.goalTooLong' },
  notes_md: { name: 'notes_md', key: 'phase.notesTooLong' },
  schedule: { name: 'schedule', key: 'phase.scheduleTooLong' },
  start_date: { name: 'start_date', key: 'phase.datesRule' },
  due_date: { name: 'due_date', key: 'phase.datesRule' },
  area: { name: 'area', key: 'phase.areaRequired' },
  success_criteria: { name: 'success_criteria' },
  status: { name: 'status' },
  optional: { name: 'optional' },
}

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

/** What a Depends on option needs: a phase row, or one of the loaded phase's own links. */
type Choice = Pick<PhaseRow, 'num' | 'theme' | 'title' | 'status'>

/** `{num} · {theme or title}`: the option label and the tag text. */
const choiceLabel = (p: Pick<PhaseRow, 'num' | 'theme' | 'title'>) =>
  `${p.num} · ${isBacklogNum(p.num) ? p.title : (p.theme ?? p.title)}`

/** A dependency link as an option: a link carries the full title, so the theme is its first part. */
const linkChoice = (link: PhaseLinkRef): Choice => ({
  num: link.num,
  title: link.title,
  theme: isBacklogNum(link.num) ? null : link.title.split(' — ')[0],
  status: link.status,
})

/**
 * The options until the full list arrives: the caller's phases plus the loaded phase's own
 * dependencies and blocks, so the selected tags keep their labels while the list loads.
 */
const fallbackChoices = (seed: readonly Choice[], phase: PhaseDetail | undefined): Choice[] => {
  const known = new Set(seed.map((p) => p.num))
  const links = phase ? [...phase.depends_on, ...phase.blocks] : []
  const extra: Choice[] = []
  for (const link of links) {
    if (known.has(link.num)) continue
    known.add(link.num)
    extra.push(linkChoice(link))
  }
  return [...seed, ...extra]
}

/** A non-empty list of strings from an error body's extra field (untrusted), else undefined. */
const stringList = (value: unknown): string[] | undefined =>
  Array.isArray(value) && value.length > 0 && value.every((v) => typeof v === 'string')
    ? value
    : undefined

/** The form behind the Drawer; mounted fresh for every open (see PhaseEditor). */
const EditorDrawer = ({ mode, phase, phases: seed = [], open, onClose }: Props) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const navigate = useNavigate()
  const { language, t } = useLanguageContext()
  const STATUS_OPTIONS = ['TODO', 'IN_PROGRESS', 'DONE'].map((value) => ({
    value,
    label: phaseStatusWord(value, language),
  }))
  const [form] = Form.useForm<PhaseFormValues>()
  const [createPhase, { isLoading: creating }] = useCreatePhaseMutation()
  const [updatePhase, { isLoading: updating }] = useUpdatePhaseMutation()
  const editing = mode === 'edit' && phase !== undefined
  const {
    data: list,
    isLoading: listLoading,
    isError: listError,
    refetch: refetchList,
  } = useListPhasesQuery({ view: 'all' }, { skip: !open })
  const { data: labels } = useListLabelsQuery(undefined, { skip: !open })
  // The same cache entry the detail page reads; Reload phase refetches it (U18, D-08).
  const { refetch } = useGetPhaseQuery({ num: phase?.num ?? '' }, { skip: !editing || !open })
  const all: Choice[] = list?.phases ?? fallbackChoices(seed, phase)
  const saving = creating || updating

  // The phase the form was loaded from (replaced by Reload phase): the no-change check, the
  // revision and the renumber line compare against it.
  const [base, setBase] = useState(phase)
  const [initial] = useState(() =>
    editing && phase ? formValuesOf(phase) : createDefaults(seed),
  )
  // The default number the form holds now. The seed can miss phases (the overview leaves out
  // Done phases older than the last 8, and it is empty before GET /roadmap answers), so the
  // default is recomputed from the full list once it arrives, until the lead picks a number.
  const defaultNum = useRef(initial.num)
  // The 999.x number Park it in the backlog set, recomputed the same way until the lead edits the
  // field: parked from the seed, it may already be taken (05.2 ui R2 IN-02).
  const parkedNum = useRef<string | null>(null)
  // True once the lead has typed in Number, and reset by Park. `form.isFieldTouched` can't tell:
  // this rc-field-form marks a field touched on `setFieldsValue` too, so Park would count as an
  // edit.
  const numEdited = useRef(false)
  const [backlog, setBacklog] = useState(() => isBacklogNum(initial.num))
  const [notice, setNotice] = useState<Notice>(null)
  const [stale, setStale] = useState(false)
  // A save or a confirm in flight: a second click before `saving` renders sends nothing.
  const busy = useRef(false)
  const asking = useRef(false)

  const themeValue = Form.useWatch('theme', form) ?? ''
  const scope = Form.useWatch('scope', form) ?? ''
  const numValue = Form.useWatch('num', form) ?? initial.num

  useEffect(() => {
    if (editing || !list || numEdited.current) return
    const current = form.getFieldValue('num')
    if (current === defaultNum.current) {
      const num = nextWholeNum(list.phases)
      defaultNum.current = num
      form.setFieldsValue({ num })
    } else if (current === parkedNum.current) {
      const num = nextBacklogNum(list.phases)
      parkedNum.current = num
      form.setFieldsValue({ num })
    }
  }, [editing, list, form])

  const small = { fontSize: token.fontSizeSM }
  const readValues = (): PhaseFormValues => ({ ...initial, ...form.getFieldsValue(true) })
  const check = { mode, selfNum: base?.num }

  /** A Form rule that shows the shared validator's message for one field. */
  const rule = (field: keyof PhaseFieldErrors) => ({
    validator: async () => {
      const text = validatePhaseForm(readValues(), check, language)[field]
      if (text) throw new Error(text)
    },
  })

  const setError = (name: keyof PhaseFormValues, text: string) =>
    form.setFields([{ name, errors: [text] }])

  /**
   * The number decides the fields (U17): crossing into 999.x prefills Title with the composed
   * title; crossing out of it prefills Theme with the old title. Typed text is kept: a prefill
   * only fills an empty field. The status is never written here: the body already sends To do
   * for a 999.x number (`toCreateBody`), and the Status field is hidden there, so the stored
   * status comes back when the number leaves 999.x. Overwriting it would reopen a Done phase
   * whose number only passed through 999 while being typed.
   */
  const onNumChange = (num: string) => {
    const next = isBacklogNum(num.trim())
    if (next === backlog) return
    setBacklog(next)
    const v = readValues()
    if (next) {
      const composed = v.scope.trim() ? composeTitle(v.theme, v.scope) : v.theme.trim()
      form.setFieldsValue({ title: v.title.trim() ? v.title : composed })
      setNotice('backlog')
    } else if (!v.theme.trim() && v.title.trim()) {
      form.setFieldsValue({ theme: v.title.trim() })
      setNotice('split')
    } else {
      setNotice(null)
    }
  }

  const isDirty = () => {
    const values = readValues()
    if (editing && base) return Object.keys(changedFields(base, values)).length > 0
    const start = { ...initial, num: defaultNum.current }
    return Object.keys(bodyDiff(toCreateBody(start), toCreateBody(values))).length > 0
  }

  /**
   * Every close path (footer, ✕, Esc, the mask) asks first when something was typed (U18). None
   * of them works while a save is in flight: a "discarded" create would still land and navigate,
   * and a failed edit would report into a destroyed form.
   */
  const requestClose = () => {
    if (asking.current || busy.current || saving) return
    if (!isDirty()) {
      onClose()
      return
    }
    asking.current = true
    modal.confirm({
      title: t('phase.discardTitle'),
      content: t('phase.discardBody'),
      okText: t('phase.discardOk'),
      okButtonProps: { danger: true },
      cancelText: t('phase.keepEditing'),
      onOk: () => {
        asking.current = false
        onClose()
      },
      onCancel: () => {
        asking.current = false
      },
    })
  }

  /** Server codes land on their fields (UI-SPEC error map); the rest are toasts. */
  const showServerError = (error: unknown, values: PhaseFormValues) => {
    const code = getErrorCode(error)
    const extra = getErrorExtra(error)
    const num = values.num.trim()
    switch (code) {
      case 'stale_phase':
        setStale(true)
        return
      case 'phase_num_taken':
        setError('num', t('phase.numTaken', { num }))
        return
      case 'invalid_phase_num':
        setError('num', errorMessage(code, language))
        return
      case 'invalid_phase_title':
        setError(isBacklogNum(num) ? 'title' : 'theme', errorMessage(code, language))
        return
      case 'phase_cycle': {
        const path = stringList(extra.path)
        setError('depends_on', path ? loopMessage(path, language) : errorMessage(code, language))
        return
      }
      case 'unknown_phases': {
        const nums = stringList(extra.nums)
        setError(
          'depends_on',
          nums ? t('phase.unknownPhases', { list: nums.join(', ') }) : errorMessage(code, language),
        )
        return
      }
      case 'invalid_spec_labels':
        setError('spec_labels', errorMessage(code, language))
        return
      case 'invalid_phase': {
        // `field` is untrusted: an own key only, so `toString` or `constructor` never reads the
        // prototype (05.2 ui R2 IN-01).
        const target =
          typeof extra.field === 'string' && Object.hasOwn(INVALID_FIELD, extra.field)
            ? INVALID_FIELD[extra.field]
            : undefined
        // Status is hidden for a 999.x number, so its error stays a toast there.
        if (target && !(target.name === 'status' && isBacklogNum(num))) {
          setError(target.name, target.key ? t(target.key) : errorMessage(code, language))
          return
        }
        break
      }
    }
    message.error(hasErrorCopy(code) ? errorMessage(code, language) : t('phase.saveFailed'))
  }

  const create = async (values: PhaseFormValues) => {
    try {
      const created = await createPhase({ phaseCreate: toCreateBody(values) }).unwrap()
      onClose()
      navigate(getRoutePhase(created.num))
      message.success(t('phase.createdToast', { num: created.num }))
    } catch (error) {
      showServerError(error, values)
    }
  }

  const update = async (loaded: PhaseDetail, changed: PhasePatch, values: PhaseFormValues) => {
    try {
      const saved = await updatePhase({
        num: loaded.num,
        phasePatch: toPatchBody(changed, loaded.revision),
      }).unwrap()
      onClose()
      if (changed.num !== undefined && saved.num !== loaded.num) {
        navigate(getRoutePhase(saved.num), { replace: true })
        message.success(t('phase.savedRenumbered', { num: saved.num, was: loaded.num }))
      } else {
        message.success(t('phase.savedToast', { num: loaded.num }))
      }
    } catch (error) {
      showServerError(error, values)
    }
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
      const errors = validatePhaseForm(values, check, language)
      if (Object.keys(errors).length > 0) {
        form.setFields(
          Object.entries(errors).map(([name, text]) => ({
            name: name as keyof PhaseFormValues,
            errors: [text],
          })),
        )
        return
      }
      if (!editing || !base) {
        await create(values)
        return
      }
      const changed = changedFields(base, values)
      if (Object.keys(changed).length === 0) {
        message.info(t('phase.noChanges'))
        onClose()
        return
      }
      if (needsMarkDoneConfirm(base, changed.status)) {
        // Keep phase open leaves the Drawer open with the form as it is (D-06).
        await new Promise<void>((resolve) => {
          modal.confirm({
            ...markDoneConfirm(base.num, base.progress.open_tickets, language),
            onOk: async () => {
              await update(base, changed, values)
              resolve()
            },
            onCancel: () => resolve(),
          })
        })
        return
      }
      await update(base, changed, values)
    } finally {
      busy.current = false
    }
  }

  /** Reload phase: the latest version replaces the form and its revision (D-08). */
  const reload = async () => {
    try {
      const fresh = await refetch().unwrap()
      const values = formValuesOf(fresh)
      form.resetFields()
      form.setFieldsValue(values)
      setBase(fresh)
      setBacklog(isBacklogNum(fresh.num))
      setNotice(null)
      setStale(false)
    } catch (error) {
      message.error(errorMessage(getErrorCode(error), language))
    }
  }

  const specOptions = (labels ?? [])
    .filter((l) => l.startsWith('spec:'))
    .map((l) => ({ value: l, label: l }))
  const dependencyOptions = dependencyChoices(all, base?.num).map((p) => ({
    value: p.num,
    label: choiceLabel(p),
    status: p.status,
    // Search by number and title (UI-SPEC U20).
    search: `${p.num} ${p.title}`,
  }))
  const renumbering = editing && base !== undefined && numValue.trim() !== base.num
  const blocks = base ? sortByNum(base.blocks).map((b) => b.num) : []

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
      title={editing && base ? t('phase.editTitle', { num: base.num }) : t('roadmap.newPhase')}
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={requestClose} disabled={saving}>
            {editing ? t('phase.stopEditing') : t('phase.discardDraft')}
          </Button>
          <Button type="primary" loading={saving} onClick={() => void submit()}>
            {editing ? t('phase.savePhase') : t('phase.createPhase')}
          </Button>
        </Flex>
      }
    >
      <Flex vertical gap={16} style={{ marginBottom: stale || notice ? 24 : 0 }}>
        {stale && (
          <Alert
            type="warning"
            showIcon
            title={t('phase.staleTitle')}
            description={t('phase.staleBody')}
            action={<Button onClick={() => void reload()}>{t('phase.reload')}</Button>}
          />
        )}
        {notice && (
          <Alert
            type="info"
            showIcon
            title={notice === 'split' ? t('phase.splitNotice') : t('phase.backlogNotice')}
          />
        )}
      </Flex>
      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        initialValues={initial}
        onValuesChange={(changed: Partial<PhaseFormValues>) => {
          // `onValuesChange` fires for the lead's own edits only, never for `setFieldsValue`.
          if (changed.num !== undefined) {
            numEdited.current = true
            onNumChange(changed.num)
          }
        }}
      >
        <Form.Item
          label={t('phase.fieldNum')}
          name="num"
          extra={renumbering ? t('phase.renumberHelp') : t('phase.numHelp')}
          rules={[
            {
              validator: async (_, value: string | undefined) => {
                const text = numError(value, language)
                if (text) throw new Error(text)
              },
            },
          ]}
          style={editing || backlog ? undefined : { marginBottom: 8 }}
        >
          <Input placeholder="16" autoComplete="off" />
        </Form.Item>
        {!editing && !backlog && (
          <Button
            type="link"
            style={{ padding: 0, marginBottom: 24 }}
            onClick={() => {
              const num = nextBacklogNum(all)
              parkedNum.current = num
              // Park is a computed number, not a typed one: the full list may still move it, until
              // the lead's next keystroke in Number (05.2 R3 IN-03).
              numEdited.current = false
              form.setFieldsValue({ num })
              void form.validateFields(['num'])
              onNumChange(num)
            }}
          >
            {t('phase.parkButton', { num: nextBacklogNum(all) })}
          </Button>
        )}

        {backlog ? (
          <Form.Item
            label={t('list.col.title')}
            name="title"
            extra={t('phase.titleHelp')}
            rules={[rule('title')]}
          >
            <Input placeholder={t('phase.titlePlaceholder')} />
          </Form.Item>
        ) : (
          <>
            <Form.Item label={t('phase.themeField')} name="theme" rules={[rule('theme')]}>
              <Input placeholder={t('phase.themePlaceholder')} />
            </Form.Item>
            <Form.Item
              label={t('phase.scopeField')}
              name="scope"
              extra={t('phase.scopeHelp')}
              rules={[rule('scope')]}
              dependencies={['theme']}
              style={{ marginBottom: 8 }}
            >
              <Input placeholder={t('phase.scopePlaceholder')} />
            </Form.Item>
            <Text
              type="secondary"
              style={{ ...small, display: 'block', marginBottom: 24, overflowWrap: 'anywhere' }}
              data-testid="title-preview"
            >
              {t('phase.titlePreview', { title: composeTitle(themeValue, scope) })}
            </Text>
          </>
        )}

        <Form.Item label={t('list.col.area')} name="area" rules={[rule('area')]}>
          <Select options={AREA_OPTIONS} />
        </Form.Item>

        {backlog ? (
          <Text type="secondary" style={{ ...small, display: 'block', marginBottom: 24 }}>
            {t('phase.backlogStatusLine')}
          </Text>
        ) : (
          <Form.Item label={t('phase.fieldStatus')} name="status">
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
        )}

        <Form.Item
          label={t('phase.scheduleOptional')}
          name="schedule"
          extra={t('phase.scheduleHelp')}
          rules={[rule('schedule')]}
        >
          <Input placeholder="W3–W4" />
        </Form.Item>

        {/* The planned window (ADR 0031): two native date inputs, as the meeting form uses. Both
            or neither; clearing both removes the phase's bar from the timeline. */}
        <Flex gap={16} wrap>
          <Form.Item
            label={t('phase.startOptional')}
            name="start_date"
            dependencies={['due_date']}
            rules={[rule('start_date')]}
            style={{ flex: '1 1 160px' }}
          >
            <Input type="date" allowClear />
          </Form.Item>
          <Form.Item
            label={t('phase.dueOptional')}
            name="due_date"
            dependencies={['start_date']}
            rules={[rule('due_date')]}
            extra={t('phase.datesHelp')}
            style={{ flex: '1 1 160px' }}
          >
            <Input type="date" allowClear />
          </Form.Item>
        </Flex>

        <Form.Item
          name="optional"
          valuePropName="checked"
          extra={t('phase.optionalHelp')}
        >
          <Checkbox>{t('phase.optionalCheck')}</Checkbox>
        </Form.Item>

        <Form.Item
          label={backlog ? t('phase.goalOptional') : t('phase.goal')}
          name="goal"
          extra={t('phase.markdownHelp')}
          rules={[rule('goal')]}
        >
          <MarkdownField
            label={t('phase.goal')}
            minRows={4}
            placeholder={t('phase.goalPlaceholder')}
          />
        </Form.Item>

        <Form.Item label={t('phase.criteriaOptional')} required={false}>
          <CriteriaListEditor />
        </Form.Item>

        <Form.Item
          label={t('phase.dependsOptional')}
          name="depends_on"
          extra={
            listError && !list ? (
              <>
                {t('phase.phasesLoadFailed')}{' '}
                <Button
                  type="link"
                  size="small"
                  style={{ padding: 0, height: 'auto' }}
                  onClick={() => void refetchList()}
                >
                  {t('ticket.reloadPhases')}
                </Button>
              </>
            ) : (
              t('phase.dependsHelp')
            )
          }
          rules={[rule('depends_on')]}
          style={editing ? { marginBottom: 8 } : undefined}
        >
          <Select
            mode="multiple"
            loading={listLoading}
            showSearch={{ optionFilterProp: 'search' }}
            allowClear
            maxTagCount="responsive"
            placeholder={t('phase.noDepsPlaceholder')}
            options={dependencyOptions}
            optionRender={(option) => (
              <Flex gap={8} justify="space-between" style={{ minWidth: 0 }}>
                <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {option.data.label}
                </span>
                <Text type="secondary" style={{ ...small, flex: 'none' }}>
                  {phaseStatusWord(option.data.status, language)}
                </Text>
              </Flex>
            )}
          />
        </Form.Item>
        {editing && (
          <Text
            type="secondary"
            style={{ ...small, display: 'block', marginBottom: 24, overflowWrap: 'anywhere' }}
          >
            {blocks.length > 0
              ? t('phase.blocksLine', { list: blocks.join(', ') })
              : t('phase.blocksNone')}
          </Text>
        )}

        <Form.Item
          label={t('phase.specLabelsOptional')}
          name="spec_labels"
          extra={t('phase.specLabelsHelp')}
          rules={[rule('spec_labels')]}
          normalize={(next: string[] | undefined) => [
            ...new Set((next ?? []).map(normaliseSpecLabel).filter((l) => l !== 'spec:')),
          ]}
        >
          <Select mode="tags" options={specOptions} maxTagCount="responsive" />
        </Form.Item>

        <Form.Item
          label={backlog ? t('phase.whyDeferredOptional') : t('phase.notesOptional')}
          name="notes_md"
          rules={[rule('notes_md')]}
        >
          <MarkdownField
            label={backlog ? t('phase.whyDeferred') : t('phase.notes')}
            minRows={3}
          />
        </Form.Item>
      </Form>
    </Drawer>
  )
}

/**
 * The lead's phase editor (D-02, D-03, D-04, D-08, D-12; UI-SPEC Contract 4, U15-U20): a right
 * Drawer, 640 from `md` and full width below. Create mode posts a new phase and opens its page;
 * edit mode sends only the changed fields with the loaded revision, replaces the URL after a
 * renumber, and keeps the form on `stale_phase` until the lead reloads. Every open starts a
 * fresh form: the form lives in a child keyed by the open count, so closing keeps the Drawer's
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
