import { useId, useRef, useState, type FocusEvent, type KeyboardEvent } from 'react'
import { App, Button, Flex, Form, Input, Modal, Radio, Typography, theme } from 'antd'
import {
  formatMeetingDate,
  useDeleteMeetingRsvpMutation,
  usePutMeetingRsvpMutation,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { errorMessage, getErrorCode, hasErrorCopy } from '@/shared/api'
import { codePointCount } from '@/shared/lib/codePoints'
import type { Language } from '@/shared/const/languages'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { answerView, pastAnswerText, savedToast } from './lib/pastAnswer'

const { Text } = Typography

/** At most this many characters (code points) in a reason (the server's `REASON_MAX`, D-18). */
const REASON_MAX = 300

type Translate = (key: TranslationKey, params?: Record<string, string | number>) => string

/** `errorMessage(code, language)`, or the RSVP fallback for a network failure or a code with no line. */
const failureCopy = (error: unknown, t: Translate, language: Language): string => {
  const code = getErrorCode(error)
  return code === undefined || code === 'network_error' || !hasErrorCopy(code)
    ? t('meetings.answerSaveFailed')
    : errorMessage(code, language)
}

type Answer = 'going' | 'maybe' | 'cant'

const isAnswer = (value: unknown): value is Answer =>
  value === 'going' || value === 'maybe' || value === 'cant'

interface Saved {
  answer: string | null
  reason: string | null
}

export interface CantModalProps {
  open: boolean
  title: string
  dateLabel: string
  /** The reason the field starts with (the saved one for **Edit reason**). */
  initialReason: string
  /** **Keep my answer**, the close button, Esc or the mask: nothing is sent. */
  onKeep: () => void
  /** **Send answer** with the trimmed reason (`''` for none). */
  onSend: (reason: string) => void
}

/**
 * The Can't modal (D-18; UI-SPEC "RSVP control"): "Can't make {title} on {date}?" with one
 * optional field, "Let the organizer know why (optional)", up to 300 characters with a counter,
 * focused on open. **Keep my answer** keeps the previous answer; **Send answer** sends the trimmed
 * reason. Mount it with a fresh `key` per opening, so the field starts from `initialReason`.
 */
export const CantModal = ({ open, title, dateLabel, initialReason, onKeep, onSend }: CantModalProps) => {
  const fieldId = useId()
  const { t } = useLanguageContext()
  const [text, setText] = useState(initialReason)
  return (
    <Modal
      open={open}
      title={t('meetings.cantTitle', { title, date: dateLabel })}
      onCancel={onKeep}
      destroyOnHidden
      footer={[
        <Button key="keep" onClick={onKeep}>
          {t('meetings.keepAnswer')}
        </Button>,
        <Button key="send" type="primary" onClick={() => onSend(text.trim())}>
          {t('meetings.sendAnswer')}
        </Button>,
      ]}
    >
      <Form layout="vertical" component="div">
        <Form.Item label={t('meetings.cantReasonLabel')} htmlFor={fieldId} style={{ marginBottom: 0 }}>
          <Input.TextArea
            id={fieldId}
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            count={codePointCount(REASON_MAX)}
            autoSize={{ minRows: 2, maxRows: 5 }}
            placeholder={t('meetings.cantReasonPlaceholder')}
          />
        </Form.Item>
      </Form>
    </Modal>
  )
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
  /** The viewer's saved reason (`my_reason` on every row and in the Drawer). */
  reason?: string | null
  /** `small` in rows from `md`, the default size elsewhere. */
  size?: 'small' | 'middle'
  /**
   * The Drawer's extras under the group: "Your reason: …" when given, **Edit reason** on Can't
   * and **Clear my answer** when answered.
   */
  showExtras?: boolean
}

/**
 * The answer group (D-18, U13; UI-SPEC "RSVP control", Interaction Contract 7): **Going** ·
 * **Maybe** · **Can't** as solid buttons, labelled "Your answer for {title} on {date}".
 * - A pointer click on Going or Maybe sends one `PUT …/rsvp` at once. Maybe sends no `reason` key,
 *   so the server keeps the saved reason; Going sends `reason: null`, which clears it (R1 WR-01).
 *   Can't opens the Can't modal, filled with the saved reason, and sends nothing until **Send
 *   answer** (an emptied field clears the reason); Can't again from Can't does nothing (the Radio
 *   does not fire).
 * - The keyboard: the group is one tab stop and the arrows move and select (AntD), but an arrow
 *   selection commits only on Space or Enter, or when the focus leaves the group, so arrowing
 *   past an option sends nothing (the 5.4 date-input rule).
 * - The chosen answer shows while the request runs and the group is disabled until the answer;
 *   no optimistic cache patch. A success toasts and the meeting tags refresh the counts; a
 *   failure returns to the saved answer and toasts the mapped copy.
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
  const { t, language } = useLanguageContext()
  const [putRsvp] = usePutMeetingRsvpMutation()
  const [deleteRsvp] = useDeleteMeetingRsvpMutation()
  // The choice on screen while a request runs (`value: null` is a clear).
  const [pending, setPending] = useState<{ value: string | null } | null>(null)
  // The server's answer to the last save, until the refetched props catch up: kept against the
  // props it was saved over, so a newer answer from the server always wins.
  const [confirmed, setConfirmed] = useState<{ over: Saved; value: Saved } | null>(null)
  // An arrow-key selection not committed yet (Space, Enter or leaving the group commits it).
  const [draft, setDraft] = useState<Answer | null>(null)
  // The Can't modal: `fromGroup` shows Can't selected while it is open (not for Edit reason).
  const [cant, setCant] = useState<{ key: number; initial: string; fromGroup: boolean } | null>(null)
  // Set by a pointer press on the group, read by the change it causes.
  const pointerRef = useRef(false)

  const props: Saved = { answer, reason }
  const saved =
    confirmed && confirmed.over.answer === answer && confirmed.over.reason === reason
      ? confirmed.value
      : props

  const run = async (next: Saved, request: () => Promise<unknown>) => {
    setPending({ value: next.answer })
    try {
      await request()
      setConfirmed({ over: props, value: next })
      message.success(savedToast(next.answer, language))
    } catch (e) {
      message.error(failureCopy(e, t, language))
    } finally {
      setPending(null)
    }
  }

  /**
   * One answer. `reason: undefined` sends no `reason` key, so the server keeps the stored one;
   * `null` clears it (R1 WR-01).
   */
  const put = (response: Answer, nextReason: string | null | undefined) =>
    run({ answer: response, reason: nextReason === undefined ? saved.reason : nextReason }, () =>
      putRsvp({
        meetingId,
        occurrenceDate,
        rsvpPut: nextReason === undefined ? { response } : { response, reason: nextReason },
      }).unwrap(),
    )

  const clear = () =>
    run({ answer: null, reason: null }, () => deleteRsvp({ meetingId, occurrenceDate }).unwrap())

  const openCant = (initial: string, fromGroup: boolean) =>
    setCant((c) => ({ key: (c?.key ?? 0) + 1, initial, fromGroup }))

  /** Commit a choice: Going and Maybe send at once, Can't opens the modal; the saved one is a no-op. */
  const commit = (value: Answer) => {
    setDraft(null)
    if (pending || value === saved.answer) return
    if (value === 'going') void put('going', null)
    else if (value === 'maybe') void put('maybe', undefined)
    else openCant(saved.reason ?? '', true)
  }

  const onChange = (value: unknown) => {
    const byPointer = pointerRef.current
    pointerRef.current = false
    if (!isAnswer(value)) return
    if (byPointer) commit(value)
    else setDraft(value)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    pointerRef.current = false
    if (e.key !== ' ' && e.key !== 'Enter') return
    const focused = (e.target as HTMLInputElement).value
    const value = isAnswer(focused) ? focused : draft
    if (value === null) return
    e.preventDefault()
    commit(value)
  }

  const onBlur = (e: FocusEvent<HTMLDivElement>) => {
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) return
    if (draft !== null) commit(draft)
  }

  const keep = () => setCant(null)
  const sendCant = (text: string) => {
    setCant(null)
    void put('cant', text || null)
  }

  let shown: string | null = saved.answer
  if (pending) shown = pending.value
  else if (cant?.fromGroup) shown = 'cant'
  else if (draft !== null) shown = draft

  const busy = pending !== null
  const group = (
    <div
      onPointerDown={() => (pointerRef.current = true)}
      onMouseDown={() => (pointerRef.current = true)}
      onKeyDown={onKeyDown}
      onBlur={onBlur}
      style={{ minWidth: 0 }}
    >
      <Radio.Group
        optionType="button"
        buttonStyle="solid"
        size={size}
        aria-label={t('meetings.answerAria', { title, date: dateLabel })}
        value={shown}
        disabled={busy}
        onChange={(e) => onChange(e.target.value)}
        options={[
          { label: t('meetings.answerGoing'), value: 'going' },
          { label: t('meetings.answerMaybe'), value: 'maybe' },
          { label: t('meetings.answerCant'), value: 'cant' },
        ]}
      />
    </div>
  )
  const modal = cant && (
    <CantModal
      key={cant.key}
      open
      title={title}
      dateLabel={dateLabel}
      initialReason={cant.initial}
      onKeep={keep}
      onSend={sendCant}
    />
  )
  if (!showExtras) {
    return (
      <>
        {group}
        {modal}
      </>
    )
  }
  const answered = saved.answer !== null
  return (
    <Flex vertical gap={4} style={{ minWidth: 0 }}>
      {group}
      {saved.reason && (saved.answer === 'cant' || saved.answer === 'maybe') && (
        <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
          {t('meetings.yourReason', { reason: saved.reason })}
        </Text>
      )}
      {answered && (
        <Flex gap={8} wrap>
          {saved.answer === 'cant' && (
            <Button
              type="link"
              size="small"
              disabled={busy}
              style={{ paddingInline: 0 }}
              onClick={() => openCant(saved.reason ?? '', false)}
            >
              {t('meetings.editReason')}
            </Button>
          )}
          <Button
            type="link"
            size="small"
            disabled={busy}
            style={{ paddingInline: 0 }}
            onClick={() => void clear()}
          >
            {t('meetings.clearAnswer')}
          </Button>
        </Flex>
      )}
      {modal}
    </Flex>
  )
}

type AnswerSource = Pick<
  MeetingOccurrence,
  | 'meeting_id'
  | 'occurrence_date'
  | 'title'
  | 'start'
  | 'end'
  | 'status'
  | 'is_attendee'
  | 'my_rsvp'
  | 'my_reason'
  | 'series_cancelled'
>

export interface MeetingAnswerProps {
  occurrence: AnswerSource
  /** The viewer is a lead (a lead who is not invited sees `Not invited`). */
  isLead: boolean
  /** The viewer's effective zone, for the date in the group label. */
  viewerZone: string
  /** The page's minute clock: a past occurrence shows the past wording. */
  now: number
  size?: 'small' | 'middle'
  /** The Drawer: the extras under the group. */
  showExtras?: boolean
}

/**
 * What an occurrence shows for the viewer's answer (Interaction Contract 7, UI Considerations
 * "partial"): nothing on a skipped or cancelled occurrence; `Not invited` (12px secondary) for a
 * lead who is not an attendee; on a past occurrence the past wording when they answered; else the
 * answer group, with the viewer's saved reason (`my_reason`). Rows, the My work card and the
 * Drawer all use it.
 */
export const MeetingAnswer = ({
  occurrence: occ,
  isLead,
  viewerZone,
  now,
  size,
  showExtras,
}: MeetingAnswerProps) => {
  const { token } = theme.useToken()
  const { t, language } = useLanguageContext()
  const small = { fontSize: token.fontSizeSM }
  const view = answerView(occ, isLead, now)
  if (view === 'none') return null
  if (view !== 'control') {
    return (
      <Text type="secondary" style={small}>
        {view === 'not_invited' ? t('meetings.notInvited') : pastAnswerText(occ.my_rsvp, language)}
      </Text>
    )
  }
  return (
    <RsvpControl
      meetingId={occ.meeting_id}
      occurrenceDate={occ.occurrence_date}
      title={occ.title}
      dateLabel={formatMeetingDate(occ.start, viewerZone, now, language)}
      answer={occ.my_rsvp}
      reason={occ.my_reason ?? null}
      size={size}
      showExtras={showExtras}
    />
  )
}
