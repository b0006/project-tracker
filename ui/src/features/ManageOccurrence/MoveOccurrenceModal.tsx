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

const DURATION_OPTIONS = [
  ...MEETING_DURATIONS.map((value) => ({ value, label: formatDuration(value) })),
  { value: 'custom', label: 'Custom…' },
]

const COPY = {
  dateRequired: 'Pick a date.',
  timeRequired: 'Pick a start time.',
  durationRange: 'Use 5 to 480 minutes.',
  // `invalid_occurrence_move` by its `extra.reason` (R1 WR-04); `collision` keeps the code's line.
  past: 'That time has passed. Pick a later one.',
  malformed: "That date or time can't be used. Pick a date up to 1 Jan 2100 and a time like 20:00.",
  // R2 WR-02: this browser's `Intl` has no rules for the meeting's zone.
  unknownZone: (tz: string) =>
    `This browser doesn't know the time zone ${tz}, so the preview shows the time as typed. The server checks the time.`,
}

/** The line under Start time for a refused move, by the server's `extra.reason`. */
const moveRefusal = (error: unknown): string => {
  const reason = getErrorExtra(error).reason
  if (reason === 'past') return COPY.past
  if (reason === 'malformed') return COPY.malformed
  return errorMessage('invalid_occurrence_move')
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
const checkMove = (v: MoveValues, tz: string, now: number): Partial<Record<keyof MoveValues, string>> => {
  const errors: Partial<Record<keyof MoveValues, string>> = {}
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.date)) errors.date = COPY.dateRequired
  if (!/^\d{2}:\d{2}$/.test(v.time)) errors.time = COPY.timeRequired
  else if (canFormatZone(tz)) {
    const at = wallToUtc(v.date, v.time, tz)
    if (at !== null && Date.parse(at) <= now) errors.time = COPY.past
  }
  const m = minutesOf(v)
  if (m === null || !Number.isInteger(m) || m < 5 || m > 480) {
    errors[v.duration === 'custom' ? 'custom_min' : 'duration'] = COPY.durationRange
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
  const dispatch = useDispatch()
  const [form] = Form.useForm<MoveValues>()
  const [put, { isLoading }] = usePutMeetingExceptionMutation()
  const busy = useRef(false)
  const [initial] = useState<MoveValues>(() => {
    // The organizer's wall time from the server: an `Intl` that does not know `occ.tz` would
    // prefill the browser's wall clock, and Move would shift the occurrence (R1 WR-03).
    const local = LOCAL_RE.exec(occ.start_local)
    const wall = local ? { date: local[1], time: local[2] } : wallParts(Date.parse(occ.start), occ.tz)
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
      const text = checkMove(readValues(), occ.tz, now)[field]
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
      const errors = checkMove(values, occ.tz, now)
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
        const when = `${formatMeetingDate(moved.start, viewerZone, now)} ${formatClock(
          new Date(moved.start),
          viewerZone,
        )}`
        message.success(`Moved to ${when}. Attendees get a notice in a minute.`)
        busy.current = false
        onClose()
      } catch (error) {
        const code = getErrorCode(error)
        if (code === 'invalid_occurrence_move') {
          form.setFields([{ name: 'time', errors: [moveRefusal(error)] }])
          return
        }
        message.error(errorMessage(code))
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
          {`Move ${occ.title} on ${formatMeetingDate(occ.start, viewerZone, now)}`}
        </span>
      }
      onCancel={close}
      closable={!isLoading}
      keyboard={!isLoading}
      mask={{ closable: !isLoading }}
      footer={
        <Flex gap={8} justify="flex-end" wrap>
          <Button onClick={close} disabled={isLoading}>
            Keep current time
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void submit()}>
            Move occurrence
          </Button>
        </Flex>
      }
    >
      <Flex vertical gap={16} style={{ minWidth: 0 }}>
        <Text type="secondary">Only this one moves. Attendees get a notice.</Text>
        {!canFormatZone(occ.tz) && (
          <Alert type="warning" showIcon title={COPY.unknownZone(occ.tz)} />
        )}
        <Form form={form} layout="vertical" requiredMark={false} initialValues={initial}>
          <Flex gap={16} wrap style={{ minWidth: 0 }}>
            <Form.Item label="Date" name="date" rules={[rule('date')]}>
              <Input type="date" />
            </Form.Item>
            <Form.Item
              label="Start time"
              name="time"
              rules={[rule('time')]}
              extra={`In ${teamZoneLabel(occ.tz)} time`}
            >
              <Input type="time" />
            </Form.Item>
          </Flex>
          <Flex gap={16} wrap align="flex-start">
            <Form.Item label="Duration" name="duration" rules={[rule('duration')]} style={{ minWidth: 160 }}>
              <Select options={DURATION_OPTIONS} />
            </Form.Item>
            {duration === 'custom' && (
              <Form.Item label="Minutes" name="custom_min" rules={[rule('custom_min')]}>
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
            {movePreview({ date, time }, occ.tz, viewerZone, now)}
          </div>
        </Form>
      </Flex>
    </Modal>
  )
}
