import { useState, type CSSProperties } from 'react'
import { Alert, Button, Card, Flex, Grid, Tag, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { useMinuteClock } from '@/entities/Daily'
import {
  formatMeetingTime,
  isInProgress,
  JoinButton,
  useListMeetingsQuery,
  type IsoRange,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { selectIsLead, selectUser } from '@/entities/User'
import { MeetingAnswer } from '@/features/RsvpMeeting'
import { getRouteMeetings } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { browserZone } from '@/shared/lib/timeZone'

const { Text } = Typography

/** How far ahead the card looks (D-17): the next 7 days from now. */
const UPCOMING_DAYS = 7
/** At most this many rows (D-17). */
const UPCOMING_LIMIT = 3

const DAY_MS = 86_400_000
const WRAP: CSSProperties = { minWidth: 0, overflowWrap: 'anywhere' }
const NOWRAP: CSSProperties = { whiteSpace: 'nowrap' }

/** A UTC instant as `YYYY-MM-DDTHH:MM:SSZ` (no milliseconds), the form the list route reads. */
const isoMinuteOf = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z')

/** `from` = now, `to` = now + 7 days (Interaction Contract 2, "My work"). */
const upcomingRange = (now: number): IsoRange => ({
  from: isoMinuteOf(now),
  to: isoMinuteOf(now + UPCOMING_DAYS * DAY_MS),
})

/** The first 3 occurrences that still happen (scheduled or moved) and have not ended. */
const upcomingOf = (list: readonly MeetingOccurrence[], now: number): MeetingOccurrence[] =>
  list
    .filter((o) => (o.status === 'scheduled' || o.status === 'moved') && Date.parse(o.end) > now)
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start))
    .slice(0, UPCOMING_LIMIT)

interface RowProps {
  occ: MeetingOccurrence
  viewerZone: string
  now: number
  isLead: boolean
  small: boolean
}

/**
 * One upcoming occurrence (UI-SPEC "My work → Upcoming meetings", U32): line 1 the time display
 * rule with `relative` and the weekday ("Today 20:00", "Tomorrow 03:00 (your time) · Thu 20:00
 * MSK"), the viewer's part in 600 and the organizer's hint secondary, each part `nowrap` so the
 * line breaks only between them, then **Now** while it is on; line 2 the title as a link to the
 * Drawer (`/meetings?occ=…`, a push, so Back returns here); line 3 Join and the answer control.
 * Titles are React text and wrap anywhere.
 */
const UpcomingRow = ({ occ, viewerZone, now, isLead, small }: RowProps) => {
  const { t, language } = useLanguageContext()
  const time = formatMeetingTime(occ.start, {
    viewerZone,
    organizerZone: occ.tz,
    relative: true,
    now,
  }, language)
  // `MeetingAnswer` renders nothing where there is nothing to answer (R1 IN-08).
  const answer = (
    <MeetingAnswer
      occurrence={occ}
      isLead={isLead}
      viewerZone={viewerZone}
      now={now}
      size={small ? 'small' : 'middle'}
    />
  )
  const join = <JoinButton url={occ.call_url} start={occ.start} end={occ.end} now={now} />
  return (
    <Flex vertical gap={8} style={WRAP} data-upcoming-row="">
      <Flex align="center" gap={8} wrap style={{ minWidth: 0 }}>
        <span data-time-line="" style={{ fontVariantNumeric: 'tabular-nums', minWidth: 0 }}>
          <span style={NOWRAP}>
            <Text strong>{time.when}</Text>
            {time.hint && <Text>{t('myWork.yourTime')}</Text>}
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
        {isInProgress(occ, now) && (
          <Tag color="success" style={{ marginInlineEnd: 0 }}>
            {t('myWork.now')}
          </Tag>
        )}
      </Flex>
      <Link to={getRouteMeetings({ occ: `${occ.meeting_id}:${occ.occurrence_date}` })} style={WRAP}>
        {occ.title}
      </Link>
      <Flex align="center" gap={8} wrap style={{ minWidth: 0 }}>
        {join}
        {answer}
      </Flex>
    </Flex>
  )
}

/**
 * "Upcoming meetings" on My work (D-17, U31, U32; Interaction Contract 8): the viewer's next 3
 * scheduled or moved occurrences in the next 7 days whose end is after now, from its own
 * `GET /meetings?from=now&to=now+7d`, so it never blocks the rest of My work. Not rendered while
 * loading (no skeleton that would vanish) or when nothing is coming; a failed load renders the
 * card with the reload Alert. The range is fixed when the card mounts (a minute clock in the query
 * argument would refetch every minute, which is polling); the minute clock only drops rows that
 * ended, turns **Now** and **Join now**. Focus and remount ask again (no polling).
 */
export const UpcomingMeetingsCard = () => {
  const me = useSelector(selectUser)
  const isLead = useSelector(selectIsLead)
  const { t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const now = useMinuteClock()
  const viewerZone = me?.timezone || browserZone() || 'UTC'
  const [range] = useState(() => upcomingRange(Date.now()))
  const { currentData, isError, isFetching, refetch } = useListMeetingsQuery(range, {
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })

  const extra = <Link to={getRouteMeetings()}>{t('myWork.allMeetings')}</Link>

  if (!currentData) {
    if (!isError) return null
    return (
      <Card title={t('myWork.upcomingMeetings')} extra={extra}>
        <Alert
          type="error"
          showIcon
          title={t('myWork.meetingsLoadError')}
          description={t('myWork.workLoadErrorDesc')}
          action={
            <Button size="small" loading={isFetching} onClick={() => void refetch()}>
              {t('myWork.reloadMeetings')}
            </Button>
          }
        />
      </Card>
    )
  }

  const rows = upcomingOf(currentData, now)
  if (rows.length === 0) return null

  return (
    <Card title={t('myWork.upcomingMeetings')} extra={extra}>
      <Flex vertical gap={16}>
        {rows.map((occ) => (
          <UpcomingRow
            key={`${occ.meeting_id}:${occ.occurrence_date}`}
            occ={occ}
            viewerZone={viewerZone}
            now={now}
            isLead={isLead}
            small={!!screens.md}
          />
        ))}
      </Flex>
    </Card>
  )
}
