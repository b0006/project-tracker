import { useState } from 'react'
import { App, Flex, Radio, Typography, theme } from 'antd'
import {
  formatMeetingDate,
  usePutMeetingRsvpMutation,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { errorMessage, GENERIC_ERROR, getErrorCode } from '@/shared/api'
import { answerView, pastAnswerText, savedToast } from './lib/pastAnswer'

const { Text } = Typography

/** The toast of a failed save with no specific line (UI-SPEC "RSVP control"). */
const SAVE_FAILED = "Couldn't save your answer. Check your connection and try again."

/** `errorMessage(code)`, or the RSVP fallback for a network failure or a code with no line. */
const failureCopy = (error: unknown): string => {
  const code = getErrorCode(error)
  const text = errorMessage(code)
  return code === undefined || code === 'network_error' || text === GENERIC_ERROR ? SAVE_FAILED : text
}

type Answer = 'going' | 'maybe' | 'cant'

interface Saved {
  answer: string | null
  reason: string | null
}

export interface RsvpControlProps {
  meetingId: number
  /** The occurrence's original local date (`YYYY-MM-DD`), its key in the URL. */
  occurrenceDate: string
  /** The meeting title, for the group label and the Can't modal. */
  title: string
  /** `Thu 12 Nov` in the viewer's zone. */
  dateLabel: string
  /** The viewer's saved answer (`going` | `maybe` | `cant`), or null. */
  answer: string | null
  /** The viewer's saved reason, when the caller has it (the Drawer); rows do not. */
  reason?: string | null
  /** `small` in rows from `md`, the default size elsewhere. */
  size?: 'small' | 'middle'
  /** The Drawer's extras under the group: the saved reason shown back. */
  showExtras?: boolean
}

/**
 * The answer group (D-18, U13; UI-SPEC "RSVP control", Interaction Contract 7): **Going** ·
 * **Maybe** · **Can't** as solid buttons, labelled "Your answer for {title} on {date}". A click on
 * Going or Maybe sends one `PUT …/rsvp` at once (Maybe re-sends the saved reason, Going drops
 * it). The clicked choice shows while the request runs and the group is disabled until the
 * answer; no optimistic cache patch. A success toasts and the meeting tags refresh the counts; a
 * failure returns to the saved answer and toasts the mapped copy.
 */
export const RsvpControl = ({
  meetingId,
  occurrenceDate,
  title,
  dateLabel,
  answer,
  reason = null,
  size,
  showExtras = false,
}: RsvpControlProps) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [putRsvp] = usePutMeetingRsvpMutation()
  // The choice on screen while a request runs (`value: null` is a clear).
  const [pending, setPending] = useState<{ value: string | null } | null>(null)
  // The server's answer to the last save, until the refetched props catch up: kept against the
  // props it was saved over, so a newer answer from the server always wins.
  const [confirmed, setConfirmed] = useState<{ over: Saved; value: Saved } | null>(null)

  const props: Saved = { answer, reason }
  const saved =
    confirmed && confirmed.over.answer === answer && confirmed.over.reason === reason
      ? confirmed.value
      : props

  const send = async (response: Answer, nextReason: string | null) => {
    setPending({ value: response })
    try {
      const body = nextReason ? { response, reason: nextReason } : { response }
      const result = await putRsvp({ meetingId, occurrenceDate, rsvpPut: body }).unwrap()
      setConfirmed({ over: props, value: { answer: result.my_rsvp ?? response, reason: nextReason } })
      message.success(savedToast(response))
    } catch (e) {
      message.error(failureCopy(e))
    } finally {
      setPending(null)
    }
  }

  const choose = (value: Answer) => {
    if (pending || value === saved.answer) return
    if (value === 'going') void send('going', null)
    else if (value === 'maybe') void send('maybe', saved.reason)
  }

  const shown = pending ? pending.value : saved.answer

  const group = (
    <Radio.Group
      optionType="button"
      buttonStyle="solid"
      size={size}
      aria-label={`Your answer for ${title} on ${dateLabel}`}
      value={shown}
      disabled={pending !== null}
      onChange={(e) => choose(e.target.value as Answer)}
      options={[
        { label: 'Going', value: 'going' },
        { label: 'Maybe', value: 'maybe' },
        { label: "Can't", value: 'cant' },
      ]}
    />
  )
  if (!showExtras) return group
  return (
    <Flex vertical gap={4} style={{ minWidth: 0 }}>
      {group}
      {saved.reason && (saved.answer === 'cant' || saved.answer === 'maybe') && (
        <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
          Your reason: {saved.reason}
        </Text>
      )}
    </Flex>
  )
}

type AnswerSource = Pick<
  MeetingOccurrence,
  'meeting_id' | 'occurrence_date' | 'title' | 'start' | 'end' | 'status' | 'is_attendee' | 'my_rsvp'
>

export interface MeetingAnswerProps {
  occurrence: AnswerSource
  /** The viewer is a lead (a lead who is not invited sees `Not invited`). */
  isLead: boolean
  /** The viewer's effective zone, for the date in the group label. */
  viewerZone: string
  /** The page's minute clock: a past occurrence shows the past wording. */
  now: number
  reason?: string | null
  size?: 'small' | 'middle'
  /** The Drawer: the extras under the group. */
  showExtras?: boolean
}

/**
 * What an occurrence shows for the viewer's answer (Interaction Contract 7, UI Considerations
 * "partial"): nothing on a skipped or cancelled occurrence; `Not invited` (12px secondary) for a
 * lead who is not an attendee; on a past occurrence the past wording when they answered; else the
 * answer group. Rows and the Drawer both use it.
 */
export const MeetingAnswer = ({
  occurrence: occ,
  isLead,
  viewerZone,
  now,
  reason,
  size,
  showExtras,
}: MeetingAnswerProps) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const view = answerView(occ, isLead, now)
  if (view === 'none') return null
  if (view !== 'control') {
    return (
      <Text type="secondary" style={small}>
        {view === 'not_invited' ? 'Not invited' : pastAnswerText(occ.my_rsvp)}
      </Text>
    )
  }
  return (
    <RsvpControl
      meetingId={occ.meeting_id}
      occurrenceDate={occ.occurrence_date}
      title={occ.title}
      dateLabel={formatMeetingDate(occ.start, viewerZone, now)}
      answer={occ.my_rsvp}
      reason={reason}
      size={size}
      showExtras={showExtras}
    />
  )
}
