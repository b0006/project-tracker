import { useId, type CSSProperties, type ReactNode } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { Alert, App, Button, Drawer, Flex, Grid, Result, Skeleton, Typography, theme } from 'antd'
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  CopyOutlined,
  FileTextOutlined,
  MinusCircleOutlined,
  QuestionCircleOutlined,
  ReadOutlined,
} from '@ant-design/icons'
import {
  describeRepeat,
  formatMeetingDate,
  formatMeetingTime,
  isInProgress,
  isOffStatus,
  isPastOccurrence,
  isSafeCallUrl,
  JoinButton,
  KindTag,
  MeetingStatusTag,
  useGetMeetingOccurrenceQuery,
  type MeetingOccurrenceDetail,
  type OccurrenceAttendee,
} from '@/entities/Meeting'
import {
  canRestoreOccurrence,
  CreateNotesButton,
  isCancelledSeries,
  ManageOccurrence,
  RestoreOccurrenceButton,
} from '@/features/ManageOccurrence'
import { answerView, MeetingAnswer } from '@/features/RsvpMeeting'
import { getRouteDoc } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { formatClock, wallParts } from '@/shared/lib/timeZone'
import { Markdown } from '@/shared/ui/Markdown'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

const WRAP: CSSProperties = { overflowWrap: 'anywhere', minWidth: 0 }
const NOWRAP: CSSProperties = { whiteSpace: 'nowrap' }

export interface OccurrenceKey {
  meetingId: number
  /** The occurrence's original local date (`YYYY-MM-DD`). */
  occurrenceDate: string
}

export interface OccurrenceDrawerProps {
  /** The occurrence in `?occ` (already validated by the page), or null. */
  occ: OccurrenceKey | null
  open: boolean
  /** Close: the page goes back or removes `occ`. */
  onClose: () => void
  /**
   * After the close animation, however the Drawer was closed (R1 WR-04): the page owns the focus
   * return, so the Drawer never restores focus itself.
   */
  onAfterClose?: () => void
  isLead: boolean
  /** The viewer's effective zone (`me.timezone`). */
  viewerZone: string
  /** The page's minute clock. */
  now: number
  /** **Edit series** goes up to the page, which owns the form (07-18; FSD). */
  onEditSeries?: (meetingId: number) => void
}

/** A Drawer section (`section aria-labelledby` its `Text strong` heading; Contract 12). */
const Section = ({ title, children }: { title: string; children: ReactNode }) => {
  const id = useId()
  return (
    <section aria-labelledby={id} style={{ minWidth: 0 }}>
      <Flex vertical gap={8} style={{ minWidth: 0 }}>
        <Text strong id={id}>
          {title}
        </Text>
        {children}
      </Flex>
    </section>
  )
}

const GROUPS: { key: string | null; labelKey: TranslationKey; icon: ReactNode }[] = [
  { key: 'going', labelKey: 'meetings.groupGoing', icon: <CheckCircleOutlined aria-hidden /> },
  { key: 'maybe', labelKey: 'meetings.groupMaybe', icon: <QuestionCircleOutlined aria-hidden /> },
  { key: 'cant', labelKey: 'meetings.groupCant', icon: <CloseCircleOutlined aria-hidden /> },
  { key: null, labelKey: 'meetings.groupNoAnswer', icon: <MinusCircleOutlined aria-hidden /> },
]

/**
 * **Who's coming** (D-16, D-17): Going, Maybe, Can't and No answer, each with its icon and count
 * heading; an empty group is not rendered. Each person: avatar and name, and for Can't (and Maybe,
 * when given) the reason under the name. Names and reasons are React text and wrap anywhere.
 */
const WhosComing = ({ attendees }: { attendees: OccurrenceAttendee[] }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      {GROUPS.map((group) => {
        const people = attendees.filter((a) => (a.response ?? null) === group.key)
        if (people.length === 0) return null
        const label = t(group.labelKey)
        return (
          <Flex key={group.labelKey} vertical gap={8} style={{ minWidth: 0 }}>
            <Flex align="center" gap={8}>
              {group.icon}
              <Text>{`${label} · ${people.length}`}</Text>
            </Flex>
            {people.map((a) => (
              <Flex key={a.user.id} align="flex-start" gap={8} style={{ minWidth: 0 }}>
                <UserAvatar name={a.user.name} color={a.user.avatar_color} size="small" />
                <Flex vertical style={{ minWidth: 0 }}>
                  <Text style={WRAP}>{a.user.name}</Text>
                  {a.reason && (a.response === 'cant' || a.response === 'maybe') && (
                    <Text type="secondary" style={{ ...WRAP, fontSize: token.fontSizeSM }}>
                      {a.reason}
                    </Text>
                  )}
                </Flex>
              </Flex>
            ))}
          </Flex>
        )
      })}
    </Flex>
  )
}

/** The series fields of the repeat line: a moved occurrence's own start is not the series'. */
const repeatSource = (occ: MeetingOccurrenceDetail, language: Language) => {
  if (!occ.moved_from) return occ
  const original = wallParts(Date.parse(occ.moved_from), occ.tz, language)
  return { ...occ, start_local: `${original.date}T${original.time}` }
}

interface BodyProps {
  occ: MeetingOccurrenceDetail
  isLead: boolean
  viewerZone: string
  now: number
  onEditSeries?: (meetingId: number) => void
}

/** The loaded occurrence, in the UI-SPEC section order (Contract 5). */
const OccurrenceBody = ({ occ, isLead, viewerZone, now, onEditSeries }: BodyProps) => {
  const { token } = theme.useToken()
  const { message } = App.useApp()
  const { t, language } = useLanguageContext()
  const small: CSSProperties = { fontSize: token.fontSizeSM }
  const off = isOffStatus(occ.status)
  const past = isPastOccurrence(occ, now)
  const time = formatMeetingTime(
    occ.start,
    {
      viewerZone,
      organizerZone: occ.tz,
      endIso: occ.end,
      range: true,
    },
    language,
  )
  const showJoin = !past && !off && isSafeCallUrl(occ.call_url)
  const answer = answerView(occ, isLead, now)

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(occ.call_url ?? '')
      message.success(t('meetings.linkCopied'))
    } catch {
      message.error(t('meetings.copyFailed'))
    }
  }

  return (
    <Flex vertical gap={24} style={{ minWidth: 0 }}>
      <Flex vertical gap={8} style={{ minWidth: 0 }}>
        <Flex align="center" gap={8} wrap>
          <KindTag kind={occ.kind} />
          <MeetingStatusTag
            status={occ.status}
            inProgress={!off && isInProgress(occ, now)}
            movedFrom={occ.moved_from}
            viewerZone={viewerZone}
            now={now}
          />
        </Flex>
        <Text strong>{formatMeetingDate(occ.start, viewerZone, now, language)}</Text>
        <span data-time-line="" style={{ fontVariantNumeric: 'tabular-nums', minWidth: 0 }}>
          <span style={NOWRAP}>
            <Text>{time.when}</Text>
            {time.hint && <Text>{t('meetings.yourTime')}</Text>}
          </span>
          {time.hint && (
            <>
              {' '}
              <Text type="secondary" style={NOWRAP}>
                · {time.hint}
              </Text>
            </>
          )}
        </span>
        <Text type="secondary" style={small}>
          {describeRepeat(repeatSource(occ, language), now, language)}
        </Text>
        <Text type="secondary" style={{ ...small, ...WRAP }}>
          {t('meetings.organizedBy', { name: occ.organizer.name })}
        </Text>
        {occ.status === 'moved' && occ.moved_from && (
          <Text type="secondary" style={small}>
            {`${t('meetings.movedFrom', {
              day: formatMeetingDate(occ.moved_from, viewerZone, now, language),
              clock: formatClock(new Date(occ.moved_from), viewerZone),
            })}.`}
          </Text>
        )}
        {occ.status === 'skipped' && isLead && (
          <Alert
            type="info"
            showIcon
            title={t('meetings.skippedTitle')}
            description={t('meetings.skippedBody')}
            action={
              canRestoreOccurrence(occ, now) ? (
                <RestoreOccurrenceButton occurrence={occ} size="small" />
              ) : undefined
            }
          />
        )}
        {occ.status === 'cancelled' && (
          <Alert
            type="info"
            showIcon
            title={t('meetings.cancelledTitle')}
            description={
              occ.cancelled_at
                ? occ.cancelled_by
                  ? t('meetings.cancelledOnBy', {
                      day: formatMeetingDate(occ.cancelled_at, viewerZone, now, language),
                      name: occ.cancelled_by.name,
                    })
                  : t('meetings.cancelledOn', {
                      day: formatMeetingDate(occ.cancelled_at, viewerZone, now, language),
                    })
                : t('meetings.cancelledPlain')
            }
          />
        )}
        {occ.status !== 'cancelled' &&
          occ.status !== 'skipped' &&
          occ.cancelled_at &&
          Date.parse(occ.start) < Date.parse(occ.cancelled_at) && (
            // A call held (or under way) before its series was cancelled keeps its status (R2
            // IN-06). Never on a skipped one, whose Alert already says it is off (R3 WR-06).
            <Text type="secondary" style={small}>
              {t('meetings.cancelledBefore', {
                day: formatMeetingDate(occ.cancelled_at, viewerZone, now, language),
              })}
            </Text>
          )}
      </Flex>

      {showJoin && (
        <Flex align="center" gap={8} wrap>
          <JoinButton url={occ.call_url} start={occ.start} end={occ.end} now={now} />
          <Button type="link" icon={<CopyOutlined aria-hidden />} onClick={() => void copyLink()}>
            {t('meetings.copyLink')}
          </Button>
        </Flex>
      )}

      {answer !== 'none' && (
        <Section title={t('meetings.yourAnswer')}>
          <MeetingAnswer
            occurrence={occ}
            isLead={isLead}
            viewerZone={viewerZone}
            now={now}
            showExtras
          />
        </Section>
      )}

      <Section title={t('meetings.agenda')}>
        {occ.agenda_md.trim() ? (
          <div style={WRAP}>
            <Markdown ticketHashRefs={false}>{occ.agenda_md}</Markdown>
          </div>
        ) : (
          <Text type="secondary" style={small}>
            {t('meetings.noAgenda')}
          </Text>
        )}
      </Section>

      <Section title={t('meetings.notes')}>
        {occ.notes_path ? (
          <RouterLink to={getRouteDoc(occ.notes_path)} style={WRAP}>
            <FileTextOutlined aria-hidden /> {occ.notes_path}
          </RouterLink>
        ) : isLead && !isCancelledSeries(occ) ? (
          // A cancelled series takes no notes (409 `meeting_cancelled`, R1).
          <CreateNotesButton occurrence={occ} />
        ) : (
          <Text type="secondary" style={small}>
            {t('meetings.noNotes')}
          </Text>
        )}
        {occ.doc_path && (
          <Flex vertical style={{ minWidth: 0 }}>
            <RouterLink to={getRouteDoc(occ.doc_path)} style={WRAP}>
              <ReadOutlined aria-hidden /> {occ.doc_path}
            </RouterLink>
            <Text type="secondary" style={small}>
              {t('meetings.docPageLabel')}
            </Text>
          </Flex>
        )}
      </Section>

      {occ.attendees.length > 0 && (
        <Section title={t('meetings.whoIsComing')}>
          <WhosComing attendees={occ.attendees} />
        </Section>
      )}

      {isLead && !isCancelledSeries(occ) && (
        <Section title={t('meetings.manage')}>
          <ManageOccurrence
            occurrence={occ}
            viewerZone={viewerZone}
            now={now}
            onEditSeries={onEditSeries}
          />
        </Section>
      )}
    </Flex>
  )
}

const isNotFound = (error: unknown): boolean =>
  typeof error === 'object' && error !== null && (error as { status?: unknown }).status === 404

/**
 * The occurrence Drawer (D-16, D-17, D-18, U11, U49, U50; UI-SPEC "Occurrence Drawer",
 * Interaction Contract 5): `GET /meetings/{id}/occurrences/{date}` for the `occ` in the URL, on
 * the right, 480px from `sm` and full width below, destroyed when hidden. Loading is a 6-row
 * skeleton; a load error the reload Alert; a 404 (a meeting the viewer may not see, or a date the
 * series does not have) the Result with **Back to meetings**, never a toast, so a stale bell link
 * explains itself. For a lead (07-18): the Manage section last (`features/ManageOccurrence`),
 * **Create notes** in Notes when there are none, and **Restore this occurrence** in the skipped
 * Alert; **Edit series** goes up through `onEditSeries` (the page owns the form).
 */
export const OccurrenceDrawer = ({
  occ,
  open,
  onClose,
  onAfterClose,
  isLead,
  viewerZone,
  now,
  onEditSeries,
}: OccurrenceDrawerProps) => {
  const screens = Grid.useBreakpoint()
  const { t } = useLanguageContext()
  const { currentData, error, isError, isFetching, refetch } = useGetMeetingOccurrenceQuery(
    occ ?? { meetingId: 0, occurrenceDate: '' },
    { skip: !occ || !open },
  )

  let body: ReactNode
  if (currentData) {
    body = (
      <OccurrenceBody
        occ={currentData}
        isLead={isLead}
        viewerZone={viewerZone}
        now={now}
        onEditSeries={onEditSeries}
      />
    )
  } else if (isError && isNotFound(error)) {
    body = (
      <Result
        status="404"
        title={t('meetings.notAvailable')}
        subTitle={t('meetings.notAvailableBody')}
        extra={<Button onClick={onClose}>{t('meetings.backToMeetings')}</Button>}
      />
    )
  } else if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('meetings.meetingLoadError')}
        description={t('meetings.checkConnection')}
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            {t('meetings.reloadMeeting')}
          </Button>
        }
      />
    )
  } else {
    body = <Skeleton active paragraph={{ rows: 6 }} />
  }

  return (
    <Drawer
      placement="right"
      size={screens.sm === false ? '100%' : 480}
      open={open}
      onClose={onClose}
      // The page alone returns focus, once the Drawer has closed and released its focus trap; the
      // Drawer's own restore would race it (and the form that Edit series opens) (R1 WR-04).
      focusable={{ focusTriggerAfterClose: false }}
      afterOpenChange={(opened) => {
        if (!opened) onAfterClose?.()
      }}
      destroyOnHidden
      title={currentData ? <span style={WRAP}>{currentData.title}</span> : undefined}
    >
      {body}
    </Drawer>
  )
}
