import { useEffect, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Alert, Button, Flex, Skeleton, Tabs, Typography } from 'antd'
import { useMinuteClock } from '@/entities/Daily'
import {
  agendaRange,
  isDayKey,
  mondayOf,
  shiftDayKey,
  useListMeetingsQuery,
  weekRange,
  type IsoRange,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { selectIsLead, selectUser } from '@/entities/User'
import { AgendaList, WeekList, WeekNavigator } from '@/widgets/MeetingList'
import { APP_NAME } from '@/shared/const/app'
import { getRouteMeetings } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { browserZone, teamZoneLabel, zoneOffsetLabel } from '@/shared/lib/timeZone'

const { Title, Text } = Typography

const MEMBER_EMPTY = 'When the lead plans a meeting, it shows up here with its time in your zone.'
const LEAD_EMPTY = "Plan the team's sync, retro or a 1:1, and everyone sees it in their own time zone."

type View = 'week' | 'agenda'

/**
 * The URL after normalising `view` and `week` (U10, Contract 1; T-07-55), or `null` when it is
 * already clean: an unknown `view` is dropped; a `week` that is not a real `YYYY-MM-DD` is dropped
 * and a real date that is not a Monday becomes its Monday. Applied with `replace`, before any
 * list request.
 */
const normalisedSearch = (params: URLSearchParams): string | null => {
  const next = new URLSearchParams(params)
  const view = params.get('view')
  if (view !== null && view !== 'agenda') next.delete('view')
  const week = params.get('week')
  if (week !== null) {
    if (!isDayKey(week)) next.delete('week')
    else if (mondayOf(week, null) !== week) next.set('week', mondayOf(week, null))
  }
  const before = params.toString()
  const after = next.toString()
  return before === after ? null : after
}

interface TabProps {
  range: IsoRange
  /** No request yet (the page is still fixing the URL). */
  skip: boolean
  children: (occurrences: MeetingOccurrence[]) => ReactNode
}

/**
 * One tab's list query (Contract 2): refetched on focus and on every mount or range change (a
 * meeting may have changed from another lead or over the notify job), no polling. `currentData`,
 * so another week shows the skeleton, never the previous week's rows.
 */
const MeetingsQuery = ({ range, skip, children }: TabProps) => {
  const { currentData, isError, isFetching, refetch } = useListMeetingsQuery(range, {
    skip,
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  if (skip || (!currentData && !isError)) return <Skeleton active paragraph={{ rows: 4 }} />
  if (!currentData) {
    return (
      <Alert
        type="error"
        showIcon
        title="Couldn't load meetings."
        description="Check your connection and try again."
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            Reload meetings
          </Button>
        }
      />
    )
  }
  return <>{children(currentData)}</>
}

/**
 * `/meetings` (D-17; UI-SPEC "Meetings page", Contracts 1, 2 and 4): the title row with the
 * viewer's zone, then the **Week** and **Agenda** tabs. Every time is in the viewer's effective
 * zone (`me.timezone`, else the browser's). `?view=agenda` selects the Agenda (a tab change
 * pushes); `?week=` is the Monday of the shown week (Previous / Next push, This week removes it).
 * One minute clock drives Now, Join now and past rows (U27). Opening a row pushes
 * `?occ=<id>:<date>` with `{ fromList: true }` for the Drawer (07-17).
 */
export const MeetingsPage = () => {
  useDocumentTitle(`Meetings · ${APP_NAME}`)
  const navigate = useNavigate()
  const pathname = getRouteMeetings()
  const [params] = useSearchParams()
  const me = useSelector(selectUser)
  const isLead = useSelector(selectIsLead)
  const now = useMinuteClock()
  const viewerZone = me?.timezone || browserZone() || 'UTC'

  const fix = normalisedSearch(params)
  useEffect(() => {
    if (fix !== null) navigate({ pathname, search: fix ? `?${fix}` : '' }, { replace: true })
  }, [fix, navigate, pathname])

  const view: View = params.get('view') === 'agenda' ? 'agenda' : 'week'
  const asked = params.get('week')
  const thisMonday = mondayOf(now, viewerZone)
  const monday = fix === null && asked !== null ? asked : thisMonday

  /** The current URL with `changes` applied (`null` deletes a key). */
  const withParams = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key)
      else next.set(key, value)
    }
    const search = next.toString()
    return `${pathname}${search ? `?${search}` : ''}`
  }

  const goWeek = (to: string) => navigate(withParams({ week: to === thisMonday ? null : to }))
  const occKey = (occ: MeetingOccurrence) => `${occ.meeting_id}:${occ.occurrence_date}`
  const hrefOf = (occ: MeetingOccurrence) => withParams({ occ: occKey(occ) })
  const onOpen = (occ: MeetingOccurrence) =>
    navigate(withParams({ occ: occKey(occ) }), { state: { fromList: true } })

  const listProps = {
    viewerZone,
    now,
    isLead,
    emptyBody: isLead ? LEAD_EMPTY : MEMBER_EMPTY,
    hrefOf,
    onOpen,
  }

  const weekTab = (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      <WeekNavigator
        monday={monday}
        viewerZone={viewerZone}
        now={now}
        onPrev={() => goWeek(shiftDayKey(monday, -7))}
        onNext={() => goWeek(shiftDayKey(monday, 7))}
        onThisWeek={() => goWeek(thisMonday)}
      />
      <MeetingsQuery range={weekRange(monday, viewerZone)} skip={fix !== null}>
        {(occurrences) => <WeekList {...listProps} occurrences={occurrences} monday={monday} />}
      </MeetingsQuery>
    </Flex>
  )
  const agendaTab = (
    <MeetingsQuery range={agendaRange(now, viewerZone)} skip={fix !== null}>
      {(occurrences) => <AgendaList {...listProps} occurrences={occurrences} />}
    </MeetingsQuery>
  )

  return (
    <Flex vertical gap={24} style={{ minWidth: 0 }}>
      <Flex justify="space-between" align="flex-start" gap={8} wrap>
        <Flex align="baseline" gap={8} wrap style={{ minWidth: 0 }}>
          <Title level={3} style={{ margin: 0 }}>
            Meetings
          </Title>
          <Text type="secondary">
            Times in your zone: {teamZoneLabel(viewerZone)} ({zoneOffsetLabel(viewerZone, now)})
          </Text>
        </Flex>
      </Flex>
      <Tabs
        activeKey={view}
        onChange={(key) => navigate(withParams({ view: key === 'agenda' ? 'agenda' : null }))}
        items={[
          { key: 'week', label: 'Week', children: view === 'week' ? weekTab : null },
          { key: 'agenda', label: 'Agenda', children: view === 'agenda' ? agendaTab : null },
        ]}
      />
    </Flex>
  )
}
