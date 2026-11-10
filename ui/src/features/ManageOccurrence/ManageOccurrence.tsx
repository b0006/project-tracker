import { useRef, useState } from 'react'
import { useDispatch } from 'react-redux'
import { App, Button, Flex, Grid, Typography, theme } from 'antd'
import type { ButtonProps } from 'antd'
import {
  EditOutlined,
  FieldTimeOutlined,
  FileAddOutlined,
  StopOutlined,
  UndoOutlined,
} from '@ant-design/icons'
import {
  formatMeetingDate,
  refreshOccurrence,
  useCancelMeetingMutation,
  useCreateMeetingNotesMutation,
  useDeleteMeetingExceptionMutation,
  usePutMeetingExceptionMutation,
  type MeetingOccurrenceDetail,
} from '@/entities/Meeting'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatClock } from '@/shared/lib/timeZone'
import {
  canChangeOccurrence,
  canRestoreOccurrence,
  isCancelledSeries,
  REFRESH_CODES,
  type Occ,
} from './lib/occurrenceActions'
import { MoveOccurrenceModal } from './MoveOccurrenceModal'

const { Text } = Typography

const RESTORE_COLLISION =
  "Another occurrence now starts at that time, so this one can't be restored. Move it instead."

/** A failed occurrence write: the mapped toast, and a refetch when the schedule moved under us. */
const useOccurrenceFailure = (occ: Occ) => {
  const { message } = App.useApp()
  const dispatch = useDispatch()
  return (error: unknown) => {
    const code = getErrorCode(error)
    message.error(errorMessage(code))
    if (REFRESH_CODES.has(code ?? '')) dispatch(refreshOccurrence(occ.meeting_id, occ.occurrence_date))
  }
}

/**
 * **Restore this occurrence** (D-14, U28): `DELETE …/exception` with no confirm (it puts the
 * series' own time back, or, for a skipped moved occurrence, the moved time: R3 WR-01), toast
 * "Occurrence restored.". Used in the Manage section and in the Drawer's skipped Alert.
 */
export const RestoreOccurrenceButton = ({
  occurrence: occ,
  block,
  size,
}: {
  occurrence: Occ
  block?: boolean
  size?: ButtonProps['size']
}) => {
  const { message } = App.useApp()
  const dispatch = useDispatch()
  const [restore, { isLoading }] = useDeleteMeetingExceptionMutation()
  const fail = useOccurrenceFailure(occ)
  const busy = useRef(false)
  const onClick = async () => {
    if (busy.current) return
    busy.current = true
    try {
      await restore({ meetingId: occ.meeting_id, occurrenceDate: occ.occurrence_date }).unwrap()
      message.success('Occurrence restored.')
    } catch (error) {
      if (getErrorCode(error) === 'invalid_occurrence_move') {
        // R4 IN-02: Restore takes no time, so a collision gets its own line and a refetch.
        message.error(RESTORE_COLLISION)
        dispatch(refreshOccurrence(occ.meeting_id, occ.occurrence_date))
      } else {
        fail(error)
      }
    } finally {
      busy.current = false
    }
  }
  return (
    <Button
      icon={<UndoOutlined aria-hidden />}
      block={block}
      size={size}
      loading={isLoading}
      onClick={() => void onClick()}
    >
      Restore this occurrence
    </Button>
  )
}

/**
 * **Create notes** (D-19, CAL-03): `POST …/notes` makes the occurrence's Docs page from the notes
 * template (or links the one that already exists). Loading while in flight; the toast names the
 * path; the Notes section shows the link once the occurrence refetches. `notes_template_missing`
 * toasts the template copy.
 */
export const CreateNotesButton = ({ occurrence: occ }: { occurrence: Occ }) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [createNotes, { isLoading }] = useCreateMeetingNotesMutation()
  const fail = useOccurrenceFailure(occ)
  const busy = useRef(false)
  const onClick = async () => {
    if (busy.current) return
    busy.current = true
    try {
      const result = await createNotes({
        meetingId: occ.meeting_id,
        occurrenceDate: occ.occurrence_date,
      }).unwrap()
      message.success(
        result.created
          ? `Notes page ${result.notes_path} is ready.`
          : `A notes page already existed at ${result.notes_path}. It's linked now.`,
      )
    } catch (error) {
      fail(error)
    } finally {
      busy.current = false
    }
  }
  return (
    <Flex vertical gap={4} align="flex-start" style={{ minWidth: 0 }}>
      <Button icon={<FileAddOutlined aria-hidden />} loading={isLoading} onClick={() => void onClick()}>
        Create notes
      </Button>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        Makes a Docs page for this meeting from the notes template.
      </Text>
    </Flex>
  )
}

export interface ManageOccurrenceProps {
  occurrence: MeetingOccurrenceDetail
  /** The lead's effective zone. */
  viewerZone: string
  /** The page's minute clock. */
  now: number
  /** **Edit series** goes up to the page, which closes the Drawer and opens the form. */
  onEditSeries?: (meetingId: number) => void
}

/**
 * The lead's **Manage** buttons in the occurrence Drawer (D-08, D-14, D-17; UI-SPEC "Occurrence
 * Drawer", "Lead action copy", Interaction Contract 5, U26-U30): **Edit series**, **Move this
 * occurrence** (the Move modal), **Restore this occurrence** on a skipped or moved one (while the
 * time it returns to is ahead), **Skip this occurrence** (a danger confirm) on any one not
 * skipped, a moved one included (R2 WR-04: the skip keeps the moved time and its confirm says
 * Restore brings it back there, R3 WR-01), and **Cancel meeting** (a danger confirm). Move, Skip
 * and Restore are not rendered once the occurrence has started; a cancelled series renders
 * nothing here. Each confirm's `onOk` awaits its write and always resolves (a failure toasts).
 * Stacked `block` below `sm`, a wrapping row from `sm`. The Drawer renders this for leads only;
 * the server's `require_lead` is the real control.
 */
export const ManageOccurrence = ({ occurrence: occ, viewerZone, now, onEditSeries }: ManageOccurrenceProps) => {
  const { message, modal } = App.useApp()
  const screens = Grid.useBreakpoint()
  const [putException] = usePutMeetingExceptionMutation()
  const [cancelMeeting] = useCancelMeetingMutation()
  const fail = useOccurrenceFailure(occ)
  const [moving, setMoving] = useState(false)
  if (isCancelledSeries(occ)) return null

  const block = !screens.sm
  const changeable = canChangeOccurrence(occ, now)
  const changed = occ.status === 'skipped' || occ.status === 'moved'
  const dateLabel = formatMeetingDate(occ.start, viewerZone, now)
  // A skip of a moved occurrence keeps its moved time (R3 WR-01): Restore brings it back there.
  const skipContent =
    occ.status === 'moved'
      ? `Attendees get a notice that this one is off. The rest of the series stays, and you can restore it before it starts. Restore brings it back at ${dateLabel} ${formatClock(new Date(occ.start), viewerZone)}.`
      : 'Attendees get a notice that this one is off. The rest of the series stays, and you can restore it before it starts.'

  const skip = () =>
    modal.confirm({
      title: `Skip ${occ.title} on ${dateLabel}?`,
      content: skipContent,
      okText: 'Skip occurrence',
      okButtonProps: { danger: true },
      cancelText: 'Keep it',
      onOk: async () => {
        try {
          await putException({
            meetingId: occ.meeting_id,
            occurrenceDate: occ.occurrence_date,
            exceptionPut: { action: 'skip' },
          }).unwrap()
          message.success('Occurrence skipped. Attendees get a notice in a minute.')
        } catch (error) {
          fail(error)
        }
      },
    })

  const cancel = () =>
    modal.confirm({
      title: `Cancel ${occ.title}?`,
      content:
        "Every upcoming occurrence is called off, and attendees get a notice. The meeting stays in history, and calendars show it as cancelled. This can't be undone.",
      okText: 'Cancel meeting',
      okButtonProps: { danger: true },
      cancelText: 'Keep meeting',
      onOk: async () => {
        try {
          await cancelMeeting({ meetingId: occ.meeting_id }).unwrap()
          message.success('Meeting cancelled. Attendees get a notice in a minute.')
        } catch (error) {
          fail(error)
        }
      },
    })

  return (
    <>
      <Flex vertical={block} gap={8} wrap style={{ minWidth: 0 }}>
        <Button icon={<EditOutlined aria-hidden />} block={block} onClick={() => onEditSeries?.(occ.meeting_id)}>
          Edit series
        </Button>
        {changeable && (
          <Button icon={<FieldTimeOutlined aria-hidden />} block={block} onClick={() => setMoving(true)}>
            Move this occurrence
          </Button>
        )}
        {changeable && changed && canRestoreOccurrence(occ, now) && (
          <RestoreOccurrenceButton occurrence={occ} block={block} />
        )}
        {/* A moved occurrence can still be skipped (R2 WR-04): the server records `was: move`. */}
        {changeable && occ.status !== 'skipped' && (
          <Button icon={<StopOutlined aria-hidden />} danger block={block} onClick={skip}>
            Skip this occurrence
          </Button>
        )}
        <Button icon={<StopOutlined aria-hidden />} danger block={block} onClick={cancel}>
          Cancel meeting
        </Button>
      </Flex>
      {moving && (
        <MoveOccurrenceModal
          occurrence={occ}
          viewerZone={viewerZone}
          now={now}
          onClose={() => setMoving(false)}
        />
      )}
    </>
  )
}
