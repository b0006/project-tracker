import { useRef, useState } from 'react'
import { useDispatch } from 'react-redux'
import { Alert, App, Button, Flex, Form, Input, InputNumber, Modal, Select, Typography, theme } from 'antd'
import {
  formatDuration,
  formatMeetingDate,
  MEETING_DURATIONS,
  refreshOccurrence,
  usePutMeetingExceptionMutation,
  type MeetingOccurrenceDetail,
} from '@/entities/Meeting'
import { errorMessage, getErrorCode, getErrorExtra } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { canFormatZone, formatClock, teamZoneLabel, wallParts, wallToUtc } from '@/shared/lib/timeZone'
import { movePreview, REFRESH_CODES } from './lib/occurrenceActions'

const { Text } = Typography

type DurationChoice = number | 'custom'

interface MoveValues {
  date: string
  time: string
  duration: DurationChoice
  custom_min: number | null
}

/** The line under Start time for a refused move, by the server's `extra.reason`. */
const moveRefusalLine = (
  error: unknown,
  t: ReturnType<typeof useLanguageContext>['t'],
  language: ReturnType<typeof useLanguageContext>['language'],
): string => {
  const reason = getErrorExtra(error).reason
  if (reason === 'past') return t('meetings.movePast')
  if (reason === 'malformed') return t('meetings.moveMalformed')
  // `invalid_occurrence_move` by its `extra.reason` (R1 WR-04); `collision` keeps the code's line.
  return errorMessage('invalid_occurrence_move', language)
}

const LOCAL_RE = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/

const minutesOf = (v: MoveValues): number | null => (v.duration === 'custom' ? v.custom_min : v.duration)

/**
 * The client checks: a date, a start time not before the page's minute clock (by the server's
 * wall-time rule in the meeting's zone, R1 WR-04; the server checks again) and a length from 5 to
 * 480 minutes. When this browser does not know the meeting's zone the past check is skipped
 * (R2 WR-02): `wallToUtc` would read the wall time in the browser's zone and could refuse a valid
 * start; the server's `extra.reason: past` decides.
 */
const checkMove = (
  v: MoveValues,
  tz: string,
  now: number,
  t: ReturnType<typeof useLanguageContext>['t'],
): Partial<Record<keyof MoveValues, string>> => {
  const errors: Partial<Record<keyof MoveValues, string>> = {}
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.date)) errors.date = t('meetings.dateRequired')
  if (!/^\d{2}:\d{2}$/.test(v.time)) errors.time = t('meetings.timeRequired')
  else if (canFormatZone(tz)) {
    const at = wallToUtc(v.date, v.time, tz)
    if (at !== null && Date.parse(at) <= now) errors.time = t('meetings.movePast')
  }
  const m = minutesOf(v)
  if (m === null || !Number.isInteger(m) || m < 5 || m > 480) {
    errors[v.duration === 'custom' ? 'custom_min' : 'duration'] = t('meetings.durationRange')
  }
  return errors
}

export interface MoveOccurrenceModalProps {
  occurrence: MeetingOccurrenceDetail
  viewerZone: string
  now: number
  onClose: () => void
}

/**
 * **Move this occurrence** (D-14, U28; UI-SPEC "Move this occurrence"): mounted while open,
 * prefilled with the occurrence's current wall date and time in the meeting's zone, as the server
 * sends it (`start_local`, never this browser's `Intl`, R1 WR-03), and its length. A start in the
 * past is refused before sending. **Move occurrence** sends `PUT …/exception {action: 'move', start_local, duration_min}`
 * (the wall time as typed, never UTC); **Keep current time** closes with nothing sent.
 * `invalid_occurrence_move` lands under Start time; a schedule that moved under the lead
 * (`occurrence_past`, `meeting_cancelled`, `unknown_occurrence`) closes with the toast and a
 * refetch.
 */
export const MoveOccurrenceModal = ({ occurrence: occ, viewerZone, now, onClose }: MoveOccurrenceModalProps) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { t, language } = useLanguageContext()
  const dispatch = useDispatch()
  const [form] = Form.useForm<MoveValues>()
  const [put, { isLoading }] = usePutMeetingExceptionMutation()
  const durationOptions = [
    ...MEETING_DURATIONS.map((value) => ({ value, label: formatDuration(value, language) })),
    { value: 'custom', label: t('meetings.customDuration') },
  ]
  const busy = useRef(false)
  const [initial] = useState<MoveValues>(() => {
    // The organizer's wall time from the server: an `Intl` that does not know `occ.tz` would
    // prefill the browser's wall clock, and Move would shift the occurrence (R1 WR-03).
    const local = LOCAL_RE.exec(occ.start_local)
    const wall = local ? { date: local[1], time: local[2] } : wallParts(Date.parse(occ.start), occ.tz, language)
    const preset = MEETING_DURATIONS.includes(occ.duration_min)
    return {
      date: wall.date,
      time: wall.time,
      duration: preset ? occ.duration_min : 'custom',
      custom_min: preset ? null : occ.duration_min,
    }
  })
  const date = Form.useWatch('date', form) ?? initial.date
  const time = Form.useWatch('time', form) ?? initial.time
  const duration = Form.useWatch('duration', form) ?? initial.duration
  const readValues = (): MoveValues => ({ ...initial, ...form.getFieldsValue(true) })
  const rule = (field: keyof MoveValues) => ({
    validator: async () => {
      const text = checkMove(readValues(), occ.tz, now, t)[field]
      if (text) throw new Error(text)
    },
  })

  const close = () => {
    if (busy.current || isLoading) return
    onClose()
  }

  const submit = async () => {
    if (busy.current || isLoading) return
    busy.current = true
    try {
      try {
        await form.validateFields()
      } catch {
        return
      }
      const values = readValues()
      const errors = checkMove(values, occ.tz, now, t)
      if (Object.keys(errors).length > 0) {
        form.setFields(
          Object.entries(errors).map(([name, text]) => ({ name: name as keyof MoveValues, errors: [text] })),
        )
        return
      }
      try {
        const moved = await put({
          meetingId: occ.meeting_id,
          occurrenceDate: occ.occurrence_date,
          exceptionPut: {
            action: 'move',
            start_local: `${values.date}T${values.time}`,
            duration_min: minutesOf(values),
          },
        }).unwrap()
        const when = `${formatMeetingDate(moved.start, viewerZone, now, language)} ${formatClock(
          new Date(moved.start),
          viewerZone,
        )}`
        message.success(t('meetings.movedToast', { when }))
        busy.current = false
        onClose()
      } catch (error) {
        const code = getErrorCode(error)
        if (code === 'invalid_occurrence_move') {
          form.setFields([{ name: 'time', errors: [moveRefusalLine(error, t, language)] }])
          return
        }
        message.error(errorMessage(code, language))
        if (REFRESH_CODES.has(code ?? '')) {
          dispatch(refreshOccurrence(occ.meeting_id, occ.occurrence_date))
          busy.current = false
          onClose()
        }
      }
    } finally {
      busy.current = false
    }
  }

  return (
    <Modal
      open
      title={
        <span style={{ overflowWrap: 'anywhere' }}>
          {t('meetings.moveTitle', { title: occ.title, date: formatMeetingDate(occ.start, viewerZone, now, language) })}
        </span>
      }
      onCancel={close}
      closable={!isLoading}
      keyboard={!isLoading}
      mask={{ closable: !isLoading }}
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={close} disabled={isLoading}>
            {t('meetings.keepTime')}
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void submit()}>
            {t('meetings.moveButton')}
          </Button>
        </Flex>
      }
    >
      <Flex vertical gap={16} style={{ minWidth: 0 }}>
        <Text type="secondary">{t('meetings.moveNote')}</Text>
        {!canFormatZone(occ.tz) && (
          <Alert type="warning" showIcon title={t('meetings.moveUnknownZone', { tz: occ.tz })} />
        )}
        <Form form={form} layout="vertical" requiredMark={false} initialValues={initial}>
          <Flex gap={16} wrap style={{ minWidth: 0 }}>
            <Form.Item label={t('meetings.fieldDate')} name="date" rules={[rule('date')]}>
              <Input type="date" />
            </Form.Item>
            <Form.Item
              label={t('meetings.fieldStart')}
              name="time"
              rules={[rule('time')]}
              extra={t('meetings.inZoneTime', { zone: teamZoneLabel(occ.tz) })}
            >
              <Input type="time" />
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
          <div
            data-testid="move-preview"
            aria-live="polite"
            style={{
              fontSize: token.fontSizeSM,
              background: token.colorFillQuaternary,
              borderRadius: token.borderRadius,
              padding: '8px 12px',
              overflowWrap: 'anywhere',
            }}
          >
            {movePreview({ date, time }, occ.tz, viewerZone, now, language)}
          </div>
        </Form>
      </Flex>
    </Modal>
  )
}
