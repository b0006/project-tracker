import type { ReactNode } from 'react'
import { Button, Empty, Flex, Tag, Typography, theme } from 'antd'
import { LeftOutlined, RightOutlined } from '@ant-design/icons'
import {
  dayKeyOf,
  FIRST_WEEK,
  formatDayKey,
  formatWeekLabel,
  LAST_WEEK,
  mondayOf,
  shiftDayKey,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { useLanguageContext } from '@/shared/lib/language'
import { wallParts } from '@/shared/lib/timeZone'
import { MeetingRow } from './MeetingRow'

const { Title, Text } = Typography

/** The props both lists share; the page passes the clock, the zone and the callbacks down. */
interface ListProps {
  occurrences: MeetingOccurrence[]
  /** The viewer's effective zone (`me.timezone`): days are the viewer's days. */
  viewerZone: string
  /** The page's minute clock (U27). */
  now: number
  /** A lead sees skipped occurrences (members never get them from the server, D-16). */
  isLead: boolean
  /** The role's empty body (UI-SPEC "Core elements"). */
  emptyBody: ReactNode
  /** The lead's empty-state action (**New meeting**, 07-18). */
  emptyAction?: ReactNode
  /** The title link's `href` for an occurrence (the page's `?occ=` URL). */
  hrefOf: (occurrence: MeetingOccurrence) => string
  onOpen: (occurrence: MeetingOccurrence, link: HTMLElement) => void
  /** A row's own controls (the RSVP control, 07-17). */
  renderActions?: (occurrence: MeetingOccurrence) => ReactNode
}

const byStart = (a: MeetingOccurrence, b: MeetingOccurrence) =>
  Date.parse(a.start) - Date.parse(b.start) || a.meeting_id - b.meeting_id

/**
 * The occurrences by the day of their start in `zone`, each day sorted by start. The server
 * returns every occurrence that overlaps the window, so one that started on an earlier day and is
 * still on (a call across midnight) is put on today, where it sorts first, when today is a day
 * the list shows (`showsToday`); one that started earlier and is over keeps its own day, which
 * neither list shows (R1 WR-03). A week that does not hold today (the previous week opened just
 * after midnight) keeps the running call on its start day (R2 IN-01).
 */
const groupByDay = (
  occurrences: MeetingOccurrence[],
  zone: string,
  isLead: boolean,
  now: number,
  showsToday: boolean,
) => {
  const today = dayKeyOf(now, zone)
  const days = new Map<string, MeetingOccurrence[]>()
  for (const occ of [...occurrences].sort(byStart)) {
    if (occ.status === 'skipped' && !isLead) continue
    const started = dayKeyOf(occ.start, zone)
    const key = showsToday && started < today && Date.parse(occ.end) > now ? today : started
    const list = days.get(key)
    if (list) list.push(occ)
    else days.set(key, [occ])
  }
  return days
}

const EmptyState = ({ heading, body, action }: { heading: string; body: ReactNode; action?: ReactNode }) => (
  <Empty
    image={Empty.PRESENTED_IMAGE_SIMPLE}
    description={
      <Flex vertical gap={4} align="center">
        <Text strong>{heading}</Text>
        <Text type="secondary">{body}</Text>
      </Flex>
    }
  >
    {action}
  </Empty>
)

/** The bordered box holding a day's rows, each row separated by a border (Contract 4). */
const RowBox = ({
  label,
  day,
  rows,
  props,
}: {
  label: string
  /** The day key the rows are listed under. */
  day: string
  rows: MeetingOccurrence[]
  props: ListProps
}) => {
  const { token } = theme.useToken()
  return (
    <div
      role="list"
      aria-label={label}
      style={{
        background: token.colorBgContainer,
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: token.borderRadiusLG,
        minWidth: 0,
      }}
    >
      {rows.map((occ, i) => (
        <div
          key={`${occ.meeting_id}:${occ.occurrence_date}`}
          role="listitem"
          style={i > 0 ? { borderTop: `1px solid ${token.colorBorderSecondary}` } : undefined}
        >
          <MeetingRow
            occurrence={occ}
            viewerZone={props.viewerZone}
            now={props.now}
            href={props.hrefOf(occ)}
            onOpen={props.onOpen}
            actionsSlot={props.renderActions?.(occ)}
            listedOn={day}
          />
        </div>
      ))}
    </div>
  )
}

const DayHeading = ({ children, today }: { children: ReactNode; today?: boolean }) => {
  const { t } = useLanguageContext()
  return (
    <Flex align="center" gap={8} wrap>
      <Title level={5} style={{ margin: 0 }}>
        {children}
      </Title>
      {today && <Tag style={{ marginInlineEnd: 0 }}>{t('meetings.today')}</Tag>}
    </Flex>
  )
}

/**
 * The Week tab's list (D-17, U19; Contract 4): Mon–Sun of the week starting `monday`, one block
 * per day in the viewer's zone with its heading (`Mon 9 Nov`, a **Today** tag on today) and the
 * day's rows in one box; an empty day says "No meetings" with no box; a fully empty week is the
 * `Empty` state with no day headings. No grid.
 */
export const WeekList = ({ monday, ...props }: ListProps & { monday: string }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const today = dayKeyOf(props.now, props.viewerZone)
  const inWeek = Array.from({ length: 7 }, (_, i) => shiftDayKey(monday, i))
  const days = groupByDay(props.occurrences, props.viewerZone, props.isLead, props.now, inWeek.includes(today))
  if (!inWeek.some((key) => days.has(key))) {
    return (
      <EmptyState heading={t('meetings.noMeetingsWeek')} body={props.emptyBody} action={props.emptyAction} />
    )
  }
  const year = wallParts(props.now, props.viewerZone, language).year
  return (
    <Flex vertical gap={24} style={{ minWidth: 0 }}>
      {inWeek.map((key) => {
        const rows = days.get(key) ?? []
        const label = formatDayKey(key, year, language)
        return (
          <section key={key} aria-label={label} style={{ minWidth: 0 }}>
            <Flex vertical gap={8}>
              <DayHeading today={key === today}>{label}</DayHeading>
              {rows.length > 0 ? (
                <RowBox label={label} day={key} rows={rows} props={props} />
              ) : (
                <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                  {t('meetings.noMeetings')}
                </Text>
              )}
            </Flex>
          </section>
        )
      })}
    </Flex>
  )
}

/**
 * The Agenda tab's list (U20): today plus 30 days, only the dates with meetings, headed
 * `Today · Thu 12 Nov`, `Tomorrow · Fri 13 Nov` or `Mon 16 Nov`, after the intro line. A call
 * still on from yesterday sits first under today; nothing gets a heading before today.
 */
export const AgendaList = (props: ListProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const days = groupByDay(props.occurrences, props.viewerZone, props.isLead, props.now, true)
  const today = dayKeyOf(props.now, props.viewerZone)
  const tomorrow = shiftDayKey(today, 1)
  const year = wallParts(props.now, props.viewerZone, language).year
  // No heading for a day before today: what is left there is over (R1 WR-03).
  const keys = [...days.keys()].filter((key) => key >= today).sort()
  const heading = (key: string) => {
    const date = formatDayKey(key, year, language)
    if (key === today) return `${t('meetings.today')} · ${date}`
    if (key === tomorrow) return `${t('meetings.tomorrow')} · ${date}`
    return date
  }
  return (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        {t('meetings.agendaIntro')}
      </Text>
      {keys.length === 0 ? (
        <EmptyState
          heading={t('meetings.noMeetingsAgenda')}
          body={props.emptyBody}
          action={props.emptyAction}
        />
      ) : (
        <Flex vertical gap={24} style={{ minWidth: 0 }}>
          {keys.map((key) => {
            const label = heading(key)
            return (
              <section key={key} aria-label={label} style={{ minWidth: 0 }}>
                <Flex vertical gap={8}>
                  <DayHeading>{label}</DayHeading>
                  <RowBox label={label} day={key} rows={days.get(key) ?? []} props={props} />
                </Flex>
              </section>
            )
          })}
        </Flex>
      )}
    </Flex>
  )
}

interface NavigatorProps {
  /** The Monday of the shown week (`YYYY-MM-DD`). */
  monday: string
  viewerZone: string
  now: number
  onPrev: () => void
  onNext: () => void
  onThisWeek: () => void
}

/**
 * The week navigator (UI-SPEC "Week tab", Contract 4): the week label on its own line, a polite
 * live region so Previous / Next announce the new week, then **Previous week** · **Next week** ·
 * **This week** (a link, only off the current week) in a wrapping row. Previous and Next are
 * disabled at the first and last week the server answers (R1 WR-01).
 */
export const WeekNavigator = ({ monday, viewerZone, now, onPrev, onNext, onThisWeek }: NavigatorProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const thisWeek = mondayOf(now, viewerZone)
  const year = wallParts(now, viewerZone, language).year
  return (
    <Flex vertical gap={8}>
      <div
        aria-live="polite"
        style={{ fontSize: token.fontSizeLG, fontWeight: 600, lineHeight: 1.5 }}
      >
        {formatWeekLabel(monday, year, language)}
      </div>
      <Flex align="center" gap={8} wrap>
        <Button icon={<LeftOutlined aria-hidden />} onClick={onPrev} disabled={monday <= FIRST_WEEK}>
          {t('meetings.prevWeek')}
        </Button>
        <Button
          icon={<RightOutlined aria-hidden />}
          iconPlacement="end"
          onClick={onNext}
          disabled={monday >= LAST_WEEK}
        >
          {t('meetings.nextWeek')}
        </Button>
        {monday !== thisWeek && (
          <Button type="link" onClick={onThisWeek}>
            {t('meetings.thisWeek')}
          </Button>
        )}
      </Flex>
    </Flex>
  )
}
