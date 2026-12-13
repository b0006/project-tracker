import type { CSSProperties, MouseEvent, ReactNode } from 'react'
import { Flex, Typography, theme } from 'antd'
import {
  formatMeetingTime,
  isInProgress,
  isOffStatus,
  isPastOccurrence,
  isSafeCallUrl,
  JoinButton,
  KindTag,
  MeetingStatusTag,
  RsvpCounts,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { useLanguageContext } from '@/shared/lib/language'

const { Link, Text } = Typography

export interface MeetingRowProps {
  occurrence: MeetingOccurrence
  /** The viewer's effective zone (`me.timezone`). */
  viewerZone: string
  /** The page's minute clock (U27): Now, Join now and past turn over with no refetch. */
  now: number
  /** The title link's `href` (the page's `?occ=` URL), so it works as a real link too. */
  href: string
  /** A plain click on the title: the page opens the Drawer. */
  onOpen: (occurrence: MeetingOccurrence, link: HTMLElement) => void
  /** The row's own controls after Join (the RSVP control from 07-17), composed by the page. */
  actionsSlot?: ReactNode
  /** The viewer's day the list shows the row under: another day than the start's keeps its weekday. */
  listedOn?: string
}

const NOWRAP: CSSProperties = { whiteSpace: 'nowrap' }

/**
 * One occurrence in the Week or Agenda list (UI-SPEC "Meeting row", U12): a plain `div`, not a
 * button. Line 1 the time (the display rule with `range`, no weekday; the viewer's time in 600,
 * the organizer's hint secondary, each part `nowrap` so the line breaks only between parts, U7)
 * and the status tag; line 2 the title as the link that opens the Drawer, then the kind tag;
 * line 3 the answer counts (not on skipped or cancelled rows); line 4 Join (not on past, skipped
 * or cancelled rows) and the page's actions. A past row (end before now) is secondary; a skipped
 * or cancelled one is struck through. Titles are React text and wrap anywhere.
 */
export const MeetingRow = ({
  occurrence: occ,
  viewerZone,
  now,
  href,
  onOpen,
  actionsSlot,
  listedOn,
}: MeetingRowProps) => {
  const { token } = theme.useToken()
  const { t, language } = useLanguageContext()
  const past = isPastOccurrence(occ, now)
  const off = isOffStatus(occ.status)
  const dim = past || off
  const time = formatMeetingTime(
    occ.start,
    {
      viewerZone,
      organizerZone: occ.tz,
      endIso: occ.end,
      range: true,
      weekday: false,
      listedOn,
    },
    language,
  )
  const color = dim ? token.colorTextSecondary : undefined

  const open = (e: MouseEvent<HTMLElement>) => {
    // A new tab or window keeps the browser's own handling of the link.
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    onOpen(occ, e.currentTarget)
  }

  // Only with an `https://` call link, never on a past, skipped or cancelled row.
  const join = !past && !off && isSafeCallUrl(occ.call_url) && <JoinButton url={occ.call_url} start={occ.start} end={occ.end} now={now} />
  const status = (
    <MeetingStatusTag
      status={occ.status}
      inProgress={!off && isInProgress(occ, now)}
      movedFrom={occ.moved_from}
      viewerZone={viewerZone}
      now={now}
    />
  )

  return (
    <Flex
      vertical
      gap={8}
      style={{ padding: token.padding, minWidth: 0 }}
      data-meeting-row=""
      data-past={past ? '' : undefined}
    >
      <Flex align="center" gap={8} wrap style={{ minWidth: 0 }}>
        <span data-time-line="" style={{ fontVariantNumeric: 'tabular-nums', minWidth: 0 }}>
          <span style={NOWRAP}>
            <Text strong style={{ color }}>
              {time.when}
            </Text>
            {time.hint && <Text style={{ color }}>{t('meetings.yourTime')}</Text>}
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
        {status}
      </Flex>
      <Flex align="center" gap={4} wrap style={{ minWidth: 0 }}>
        <Link
          href={href}
          onClick={open}
          style={{
            minWidth: 0,
            overflowWrap: 'anywhere',
            ...(dim ? { color: token.colorTextSecondary } : {}),
            ...(off ? { textDecoration: 'line-through' } : {}),
          }}
        >
          {occ.title}
        </Link>
        <KindTag kind={occ.kind} />
      </Flex>
      {!off && <RsvpCounts counts={occ.rsvp_counts} />}
      {(join || actionsSlot) && (
        <Flex align="center" gap={8} wrap style={{ minWidth: 0 }}>
          {join}
          {actionsSlot}
        </Flex>
      )}
    </Flex>
  )
}
