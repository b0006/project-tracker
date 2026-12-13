import { useRef, useState, type CSSProperties } from 'react'
import { useSelector } from 'react-redux'
import {
  Alert,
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
  Skeleton,
  Typography,
  theme,
} from 'antd'
import type { InputRef } from 'antd'
import { useMinuteClock } from '@/entities/Daily'
import { useListDocTreeQuery } from '@/entities/Doc'
import {
  formatDuration,
  useCreateMeetingMutation,
  useGetMeetingQuery,
  useUpdateMeetingMutation,
  type MeetingPatch,
  type MeetingSeries,
} from '@/entities/Meeting'
import { TimeZoneSelect } from '@/entities/TimeZone'
import { selectUser, useListUsersQuery } from '@/entities/User'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, getErrorCode, getErrorExtra, hasErrorCopy } from '@/shared/api'
import { codePointCount, codePointLength } from '@/shared/lib/codePoints'
import { useLanguageContext } from '@/shared/lib/language'
import {
  AGENDA_COUNTER_FROM,
  AGENDA_MAX,
  DURATION_PRESETS,
  kindOptions,
  TIME_FIELDS,
  TITLE_MAX,
  createDefaults,
  formValuesOf,
  isRepeat,
  orphanedNotice,
  pastWarning,
  presetValues,
  previewLine,
  rekeyChanged,
  toCreateBody,
  toPatchBody,
  validateMeeting,
  type MeetingFieldErrors,
  type MeetingFormValues,
} from './meetingForm'

const { Text } = Typography

/** The agenda's MarkdownEditor as a form control: no uploads, no mentions (U51). */
const AgendaField = ({
  value = '',
  onChange,
  id,
}: {
  value?: string
  onChange?: (value: string) => void
  id?: string
}) => {
  const { t } = useLanguageContext()
  return (
    <MarkdownEditor
      id={id}
      value={value}
      onChange={(next) => onChange?.(next)}
      attachments={false}
      mentions={false}
      rows={6}
      placeholder={t('meetings.agendaPlaceholder')}
    />
  )
}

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
const FormDrawer = ({ open, mode, meetingId, onClose, onSaved }: MeetingFormDrawerProps) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const { t, language } = useLanguageContext()
  const me = useSelector(selectUser)
  const [form] = Form.useForm<MeetingFormValues>()
  const editing = mode === 'edit' && meetingId !== undefined
  const [createMeeting, { isLoading: creating }] = useCreateMeetingMutation()
  const [updateMeeting, { isLoading: updating }] = useUpdateMeetingMutation()
  const {
    data: loaded,
    isError: loadFailed,
    isFetching: loading,
    refetch,
  } = useGetMeetingQuery({ meetingId: meetingId ?? 0 }, { skip: !editing || !open })
  const { data: users, isLoading: usersLoading } = useListUsersQuery(undefined, { skip: !open })
  const { data: tree, isLoading: treeLoading } = useListDocTreeQuery(undefined, { skip: !open })
  const saving = creating || updating
  // The preview's "today" (its next dates start there) turns over with the minute clock.
  const now = useMinuteClock()

  // The series the form was loaded from (replaced by Reload meeting): the patch, the re-key
  // notice and the revision compare against it. Set once, the first time the series arrives.
  const [base, setBase] = useState<MeetingSeries | undefined>(undefined)
  if (editing && loaded && base === undefined) setBase(loaded)
  const [createInitial] = useState(() => createDefaults(me?.timezone ?? null))
  const initial = editing && base ? formValuesOf(base) : createInitial
  const [stale, setStale] = useState(false)
  // The fields the lead changed since opening: presets never overwrite them (U22).
  const touched = useRef(new Set<string>())
  // A save or a confirm in flight: a second click before `saving` renders sends nothing.
  const busy = useRef(false)
  const asking = useRef(false)
  const titleRef = useRef<InputRef>(null)

  const date = Form.useWatch('date', form) ?? initial.date
  const time = Form.useWatch('time', form) ?? initial.time
  const tz = Form.useWatch('tz', form) ?? initial.tz
  const duration = Form.useWatch('duration', form) ?? initial.duration
  const recurrence = Form.useWatch('recurrence', form) ?? initial.recurrence
  const untilDate = Form.useWatch('until_date', form) ?? initial.until_date
  const audience = Form.useWatch('audience', form) ?? initial.audience
  const agenda = Form.useWatch('agenda_md', form) ?? initial.agenda_md

  const small: CSSProperties = { fontSize: token.fontSizeSM }
  const readValues = (): MeetingFormValues => ({ ...initial, ...form.getFieldsValue(true) })
  const watched = { ...initial, date, time, tz, recurrence, until_date: untilDate }
  const durationOptions = [
    ...DURATION_PRESETS.map((value) => ({ value, label: formatDuration(value, language) })),
    { value: 'custom', label: t('meetings.customDuration') },
  ]
  const repeatOptions = [
    { value: 'once', label: t('meetings.recurrenceOnce') },
    { value: 'weekly', label: t('meetings.recurrenceWeekly') },
    { value: 'biweekly', label: t('meetings.recurrenceBiweekly') },
  ]
  const audienceOptions = [
    { value: 'team', label: t('meetings.audienceTeam') },
    { value: 'selected', label: t('meetings.audienceSelected') },
  ]
  const ready = !editing || base !== undefined

  /** A Form rule that shows the shared validator's line for one field. */
  const rule = (field: keyof MeetingFieldErrors) => ({
    validator: async () => {
      const text = validateMeeting(readValues(), language)[field]
      if (text) throw new Error(text)
    },
  })
  const pastRule = {
    warningOnly: true,
    validator: async () => {
      const text = pastWarning(readValues(), Date.now(), language)
      if (text) throw new Error(text)
    },
  }

  const setError = (name: keyof MeetingFormValues, text: string) =>
    form.setFields([{ name, errors: [text] }])

  const isDirty = () => {
    if (!ready) return false
    const values = readValues()
    if (editing && base) return Object.keys(toPatchBody(values, base)).length > 0
    return JSON.stringify(toCreateBody(values)) !== JSON.stringify(toCreateBody(createInitial))
  }

  /** The Discard confirm; `then` runs after **Discard changes**. */
  const confirmDiscard = (then: () => void) => {
    asking.current = true
    modal.confirm({
      title: t('meetings.discardConfirmTitle'),
      content: t('meetings.discardConfirmBody'),
      okText: t('meetings.discardButton'),
      okButtonProps: { danger: true },
      cancelText: t('meetings.keepEditing'),
      onOk: () => {
        asking.current = false
        then()
      },
      onCancel: () => {
        asking.current = false
      },
    })
  }

  /** Every close path asks first when something was typed; none works while a save is in flight. */
  const requestClose = () => {
    if (asking.current || busy.current || saving) return
    if (isDirty()) confirmDiscard(onClose)
    else onClose()
  }

  /** Server codes land under their fields (Contract 6, D-35); `stale_meeting` is the Alert. */
  const showServerError = (error: unknown, values: MeetingFormValues) => {
    const code = getErrorCode(error)
    const extra = getErrorExtra(error)
    const line = errorMessage(code, language)
    switch (code) {
      case 'stale_meeting':
        setStale(true)
        return
      case 'invalid_meeting_title':
        // Worded by the server's `extra.reason` (R3 WR-05); with none, the line covers both.
        return setError(
          'title',
          extra.reason === 'length'
            ? t('meetings.titleTooLong')
            : extra.reason === 'characters'
              ? t('meetings.titleHidden')
              : line,
        )
      case 'invalid_meeting_kind':
        return setError('kind', line)
      case 'invalid_meeting_duration':
        return setError(values.duration === 'custom' ? 'custom_min' : 'duration', line)
      case 'invalid_recurrence':
        return setError(isRepeat(values.recurrence) ? 'until_date' : 'recurrence', line)
      case 'invalid_call_url':
        return setError('call_url', line)
      case 'unknown_doc':
        return setError('doc_path', line)
      case 'invalid_timezone':
        return setError('tz', line)
      case 'invalid_attendees':
        // The line asks the lead to fix the pick; nobody is removed by the UI.
        if (values.audience === 'selected') return setError('attendee_ids', line)
        break
      case 'meeting_too_long':
        if (extra.field === 'agenda_md') return setError('agenda_md', line)
        break
      case 'invalid_input':
        if (extra.field === 'start_local') return setError('time', line)
        break
    }
    message.error(hasErrorCopy(code) ? line : t('meetings.saveFailed'))
  }

  const create = async (values: MeetingFormValues) => {
    try {
      await createMeeting({ meetingCreate: toCreateBody(values) }).unwrap()
      message.success(t('meetings.createdToast'))
      onSaved?.()
      onClose()
    } catch (error) {
      showServerError(error, values)
    }
  }

  const update = async (loadedSeries: MeetingSeries, body: MeetingPatch, values: MeetingFormValues) => {
    try {
      const result = await updateMeeting({ meetingId: loadedSeries.id, meetingPatch: body }).unwrap()
      const newTime = TIME_FIELDS.some((name) => name in body)
      message.success(newTime ? t('meetings.savedNewTimeToast') : t('meetings.savedToast'))
      const hidden = orphanedNotice(result.orphaned, language)
      if (hidden) message.info(hidden)
      onSaved?.()
      onClose()
    } catch (error) {
      showServerError(error, values)
    }
  }

  const submit = async () => {
    if (busy.current || saving || !ready) return
    busy.current = true
    try {
      try {
        await form.validateFields()
      } catch {
        return
      }
      const values = readValues()
      const errors = validateMeeting(values, language)
      if (Object.keys(errors).length > 0) {
        form.setFields(
          Object.entries(errors).map(([name, text]) => ({
            name: name as keyof MeetingFormValues,
            errors: [text],
          })),
        )
        return
      }
      if (!editing || !base) {
        await create(values)
        return
      }
      const body = toPatchBody(values, base)
      if (Object.keys(body).length === 0) {
        message.info(t('meetings.noChanges'))
        onClose()
        return
      }
      await update(base, body, values)
    } finally {
      busy.current = false
    }
  }

  /** Reload meeting: the latest version replaces the form and its revision (D-10). */
  const reload = () => {
    const apply = async () => {
      try {
        const fresh = await refetch().unwrap()
        form.resetFields()
        form.setFieldsValue(formValuesOf(fresh))
        touched.current.clear()
        setBase(fresh)
        setStale(false)
      } catch (error) {
        message.error(errorMessage(getErrorCode(error), language))
      }
    }
    if (asking.current) return
    if (isDirty()) confirmDiscard(() => void apply())
    else void apply()
  }

  const onValuesChange = (changed: Partial<MeetingFormValues>) => {
    // `onValuesChange` fires for the lead's own edits only, never for `setFieldsValue`.
    for (const name of Object.keys(changed)) touched.current.add(name)
    if (changed.kind !== undefined && !editing) {
      const next = presetValues(changed.kind, touched.current, me?.id)
      if (Object.keys(next).length > 0) form.setFieldsValue(next)
    }
  }

  const people = new Map<number, { label: string; username: string }>()
  for (const a of base?.attendees ?? []) people.set(a.id, { label: a.name, username: a.username })
  for (const u of users ?? []) {
    if (u.is_active) people.set(u.id, { label: u.name, username: u.username })
  }
  const peopleOptions = [...people.entries()]
    .map(([value, p]) => ({ value, ...p, search: `${p.label} ${p.username}` }))
    .sort((a, b) => a.label.localeCompare(b.label))
  const docOptions = (tree?.pages ?? []).map((p) => ({
    value: p.path,
    label: p.title,
    path: p.path,
    search: `${p.path} ${p.title}`,
  }))
  const rekey = editing && base !== undefined && rekeyChanged(watched, base)

  let body
  if (!ready && loadFailed && !loading) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('meetings.meetingLoadError')}
        description={t('meetings.checkConnection')}
        action={
          <Button size="small" onClick={() => void refetch()}>
            {t('meetings.reloadMeeting')}
          </Button>
        }
      />
    )
  } else if (!ready) {
    body = <Skeleton active paragraph={{ rows: 8 }} />
  } else {
    body = (
      <>
        {(stale || rekey) && (
          <Flex vertical gap={16} style={{ marginBottom: 24 }}>
            {stale && (
              <Alert
                type="warning"
                showIcon
                title={t('meetings.staleTitle')}
                description={t('meetings.staleBody')}
                action={<Button onClick={reload}>{t('meetings.reloadMeeting')}</Button>}
              />
            )}
            {rekey && (
              <Alert
                type="info"
                showIcon
                title={t('meetings.rekeyTitle')}
                description={t('meetings.rekeyBody')}
              />
            )}
          </Flex>
        )}
        <Form
          form={form}
          layout="vertical"
          requiredMark={false}
          initialValues={initial}
          onValuesChange={onValuesChange}
        >
          <Form.Item label={t('meetings.fieldTitle')} name="title" rules={[rule('title')]}>
            <Input
              ref={titleRef}
              autoFocus
              count={codePointCount(TITLE_MAX)}
              placeholder={t('meetings.titlePlaceholder')}
              autoComplete="off"
            />
          </Form.Item>

          <Form.Item
            label={t('meetings.fieldType')}
            name="kind"
            extra={t('meetings.typeHint')}
          >
            <Select options={kindOptions(language)} />
          </Form.Item>

          <Flex gap={screens.md ? 16 : 0} vertical={!screens.md} style={{ minWidth: 0 }}>
            <Form.Item
              label={t('meetings.fieldDate')}
              name="date"
              rules={[rule('date'), pastRule]}
              dependencies={['time', 'recurrence', 'tz']}
              style={screens.md ? { flex: 'none', width: 168 } : undefined}
            >
              <Input type="date" />
            </Form.Item>
            <Form.Item
              label={t('meetings.fieldStart')}
              name="time"
              rules={[rule('time')]}
              style={screens.md ? { flex: 'none', width: 128 } : undefined}
            >
              <Input type="time" />
            </Form.Item>
            <Form.Item
              label={t('meetings.fieldZone')}
              name="tz"
              rules={[rule('tz')]}
              extra={t('meetings.zoneHint')}
              style={{ flex: 1, minWidth: 0 }}
            >
              <TimeZoneSelect placeholder={t('meetings.zonePlaceholder')} />
            </Form.Item>
          </Flex>

          <Flex gap={16} wrap align="flex-start">
            <Form.Item
              label={t('meetings.fieldDuration')}
              name="duration"
              rules={[rule('duration')]}
              style={{ minWidth: 160 }}
            >
              <Select options={durationOptions} />
            </Form.Item>
            {duration === 'custom' && (
              <Form.Item label={t('meetings.fieldMinutes')} name="custom_min" rules={[rule('custom_min')]}>
                {/* No min/max: an out-of-range value stays visible with the range line (U23). */}
                <InputNumber precision={0} suffix="min" />
              </Form.Item>
            )}
          </Flex>

          <Form.Item label={t('meetings.fieldRepeat')} name="recurrence">
            <Radio.Group optionType="button" options={repeatOptions} />
          </Form.Item>

          {isRepeat(recurrence) && (
            <Form.Item
              label={t('meetings.fieldEnds')}
              name="until_date"
              rules={[rule('until_date')]}
              dependencies={['date']}
              extra={t('meetings.untilHint')}
            >
              <Input type="date" style={{ maxWidth: 200 }} />
            </Form.Item>
          )}

          <div
            data-testid="meeting-preview"
            aria-live="polite"
            style={{
              ...small,
              background: token.colorFillQuaternary,
              borderRadius: token.borderRadius,
              padding: '8px 12px',
              marginBottom: 24,
              overflowWrap: 'anywhere',
            }}
          >
            {previewLine(watched, { leadZone: me?.timezone, now }, language)}
          </div>

          <Form.Item
            label={t('meetings.fieldAudience')}
            name="audience"
            extra={audience === 'team' ? t('meetings.teamAudienceHint') : undefined}
          >
            <Radio.Group optionType="button" options={audienceOptions} />
          </Form.Item>

          {audience === 'selected' && (
            <Form.Item label={t('meetings.fieldPeople')} name="attendee_ids" rules={[rule('attendee_ids')]}>
              <Select
                mode="multiple"
                loading={usersLoading}
                showSearch={{ optionFilterProp: 'search' }}
                placeholder={t('meetings.peoplePlaceholder')}
                options={peopleOptions}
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
            label={t('meetings.fieldCall')}
            name="call_url"
            rules={[rule('call_url')]}
            extra={t('meetings.callHint')}
          >
            <Input type="url" placeholder={t('meetings.callPlaceholder')} autoComplete="off" />
          </Form.Item>

          <Form.Item
            label={t('meetings.agenda')}
            name="agenda_md"
            rules={[rule('agenda_md')]}
            extra={
              codePointLength(agenda) >= AGENDA_COUNTER_FROM ? (
                <span data-testid="agenda-counter">
                  {codePointLength(agenda).toLocaleString('en-US')} / {AGENDA_MAX.toLocaleString('en-US')}
                </span>
              ) : undefined
            }
          >
            <AgendaField />
          </Form.Item>

          <Form.Item
            label={t('meetings.docPageLabel')}
            name="doc_path"
            extra={t('meetings.docHint')}
          >
            <Select
              allowClear
              loading={treeLoading}
              showSearch={{ optionFilterProp: 'search' }}
              placeholder={t('meetings.docPlaceholder')}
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
      </>
    )
  }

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
      title={
        editing ? (
          <span style={{ overflowWrap: 'anywhere' }}>
            {base ? t('meetings.editTitle', { title: base.title }) : t('meetings.editFallback')}
          </span>
        ) : (
          t('meetings.newMeeting')
        )
      }
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={requestClose} disabled={saving}>
            {editing ? t('meetings.stopEditing') : t('meetings.discardDraft')}
          </Button>
          <Button type="primary" loading={saving} disabled={!ready} onClick={() => void submit()}>
            {editing ? t('meetings.saveChanges') : t('meetings.createMeeting')}
          </Button>
        </Flex>
      }
    >
      {body}
    </Drawer>
  )
}

/**
 * The lead's meeting form (D-10, D-12, D-17, D-35; UI-SPEC "Meeting form", Interaction Contract
 * 6, U21-U25): a right Drawer, 640px from `md` and full width below. Create mode posts one
 * `POST /meetings` with the date, time and zone as typed (`start_local` + `tz`); a type preset
 * fills the length, repeat and audience the lead has not touched. Edit mode waits for
 * `GET /meetings/{id}`, sends only the changed fields with the loaded `revision`, shows the re-key
 * Alert once the date, time, zone or repeat differs, toasts the hidden (`orphaned`) answers, and
 * keeps the form on `stale_meeting` until **Reload meeting**. The preview line restates the rule
 * in words. Every open starts a fresh form: the form lives in a child keyed by the open count, so
 * closing keeps the Drawer's animation and reopening never shows what was typed before. Rendered
 * for leads only; the server's `require_lead` is the real control.
 */
export const MeetingFormDrawer = (props: MeetingFormDrawerProps) => {
  const [session, setSession] = useState({ open: props.open, key: 0 })
  if (session.open !== props.open) {
    setSession({ open: props.open, key: props.open ? session.key + 1 : session.key })
  }
  return <FormDrawer key={session.key} {...props} />
}
