import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Alert, Button, Flex, Grid, Skeleton, Tabs, Typography } from 'antd'
import { CloseOutlined, GlobalOutlined, PlusOutlined } from '@ant-design/icons'
import { useMinuteClock } from '@/entities/Daily'
import {
  agendaRange,
  isDayKey,
  isShownWeek,
  mondayOf,
  shiftDayKey,
  useListMeetingsQuery,
  weekRange,
  type IsoRange,
  type MeetingOccurrence,
} from '@/entities/Meeting'
import { selectIsLead, selectUser } from '@/entities/User'
import { MeetingFormDrawer } from '@/features/EditMeeting'
import { answerView, MeetingAnswer } from '@/features/RsvpMeeting'
import { AgendaList, WeekList, WeekNavigator } from '@/widgets/MeetingList'
import { OccurrenceDrawer, type OccurrenceKey } from '@/widgets/OccurrenceDrawer'
import { APP_NAME } from '@/shared/const/app'
import { getRouteMeetings, getRouteSettings } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import {
  browserZone,
  canFormatZone,
  teamZoneLabel,
  zoneOffsetLabel,
  zoneOffsetMinutes,
} from '@/shared/lib/timeZone'

const { Title, Text } = Typography

type View = 'week' | 'agenda'

/** The lead's meeting form: closed, a new meeting, or an edit of one series. */
type OpenForm = { open: true; mode: 'create' } | { open: true; mode: 'edit'; meetingId: number }
type FormState = { open: false } | OpenForm

/** `?occ=<meeting_id>:<YYYY-MM-DD>` (Contract 1; T-07-57): the shape, then a real date. */
const OCC_RE = /^\d{1,15}:\d{4}-\d{2}-\d{2}$/

/** The occurrence in `?occ`, `null` when there is none, `'invalid'` for a malformed value. */
const parseOcc = (raw: string | null): OccurrenceKey | 'invalid' | null => {
  if (raw === null) return null
  if (!OCC_RE.test(raw)) return 'invalid'
  const [id, date] = raw.split(':')
  if (!isDayKey(date)) return 'invalid'
  return { meetingId: Number(id), occurrenceDate: date }
}

/**
 * The URL after normalising `view`, `week` and `occ` (U10, Contract 1; T-07-55, T-07-57), or
 * `null` when it is already clean: an unknown `view` is dropped; a `week` that is not a real
 * `YYYY-MM-DD`, or whose week is outside 2000..2099 (`isShownWeek`), is dropped and a real date
 * that is not a Monday becomes its Monday; a malformed or
 * impossible `occ` is dropped (the Drawer does not open). Applied with `replace`, before any
 * request.
 */
const normalisedSearch = (params: URLSearchParams): string | null => {
  const next = new URLSearchParams(params)
  const view = params.get('view')
  if (view !== null && view !== 'agenda') next.delete('view')
  const week = params.get('week')
  if (week !== null) {
    const monday = isDayKey(week) ? mondayOf(week, null) : null
    // Outside the weeks the server answers (2000 to 2099, R1 WR-01): dropped, not crashed on.
    if (monday === null || !isShownWeek(monday)) next.delete('week')
    else if (monday !== week) next.set('week', monday)
  }
  if (parseOcc(params.get('occ')) === 'invalid') next.delete('occ')
  const before = params.toString()
  const after = next.toString()
  return before === after ? null : after
}

/**
 * The device-zone hint (U47; UI-SPEC "Meetings page"): an info Alert only while the browser's
 * current offset differs from the profile zone's (offsets, not names, so Minsk on a Moscow profile
 * stays quiet), with **Change in Settings** to the Profile card's zone field. Closable for the
 * visit: closed, it stays gone until the page is left.
 */
const DeviceZoneHint = ({ profileZone, now }: { profileZone: string; now: number }) => {
  const [closed, setClosed] = useState(false)
  const { t } = useLanguageContext()
  const device = browserZone()
  if (closed || !device || zoneOffsetMinutes(device, now) === zoneOffsetMinutes(profileZone, now)) {
    return null
  }
  return (
    <Alert
      type="info"
      showIcon
      icon={<GlobalOutlined aria-hidden />}
      title={t('timeZone.deviceHint', { zone: device, offset: zoneOffsetLabel(device, now) })}
      description={t('meetings.profileZoneTimes', { zone: profileZone })}
      action={<Link to={getRouteSettings('timezone')}>{t('meetings.changeInSettings')}</Link>}
      // An object `closable` needs its `closeIcon` to render the button at all (antd 6).
      closable={{
        closeIcon: <CloseOutlined aria-hidden />,
        'aria-label': t('meetings.closeAria'),
        onClose: () => setClosed(true),
      }}
    />
  )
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
  const { t } = useLanguageContext()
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
        title={t('meetings.listError')}
        description={t('meetings.checkConnection')}
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            {t('meetings.reloadList')}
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
  const { t } = useLanguageContext()
  useDocumentTitle(`${t('nav.meetings')} · ${APP_NAME}`)
  const navigate = useNavigate()
  const pathname = getRouteMeetings()
  const [params] = useSearchParams()
  const { state } = useLocation()
  const me = useSelector(selectUser)
  const isLead = useSelector(selectIsLead)
  const now = useMinuteClock()
  const screens = Grid.useBreakpoint()
  const viewerZone = me?.timezone || browserZone() || 'UTC'
  // The zone every time here is really in: a profile zone this browser cannot format falls back
  // to the browser's (`safeZone`), so the subtitle names that one, not the profile's (R1 IN-03).
  const shownZone = canFormatZone(viewerZone) ? viewerZone : browserZone() || 'UTC'
  const [meetingForm, setMeetingForm] = useState<FormState>({ open: false })
  // The last form opened stays mounted while it closes, so the Drawer animates out with its mode.
  const [lastForm, setLastForm] = useState<OpenForm>({ open: true, mode: 'create' })
  const openForm = (next: OpenForm) => {
    setLastForm(next)
    setMeetingForm(next)
  }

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
  // The title link that opened the Drawer, for the focus return (Contract 12).
  const openerRef = useRef<HTMLElement | null>(null)
  const tabsRef = useRef<HTMLDivElement | null>(null)
  const onOpen = (occ: MeetingOccurrence, link: HTMLElement) => {
    openerRef.current = link
    navigate(withParams({ occ: occKey(occ) }), { state: { fromList: true } })
  }

  const parsedOcc = fix === null ? parseOcc(params.get('occ')) : null
  const openOcc = parsedOcc === 'invalid' ? null : parsedOcc
  /** Focus the title link that opened the Drawer, else (a deep link) the active tab. */
  const focusOpener = () => {
    const opener = openerRef.current
    openerRef.current = null
    const target =
      opener?.isConnected === true
        ? opener
        : tabsRef.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')
    target?.focus()
  }
  /** The same, after the form Drawer that Edit series opened has closed. */
  const returnFocus = () => {
    window.setTimeout(focusOpener, 0)
  }
  // Set by Edit series: the form takes focus, so the Drawer's close leaves focus alone.
  const handedToForm = useRef(false)
  /**
   * Close the Drawer (Contract 1): a Drawer opened from a row goes back in history, so Back never
   * reopens it; a deep-linked one replaces `occ` away. The focus return waits for the Drawer's
   * close animation (`afterDrawerClose`), when the history change has landed and the Drawer's
   * focus trap is gone (R1 WR-04).
   */
  const closeDrawer = (refocus = true) => {
    handedToForm.current = !refocus
    if ((state as { fromList?: boolean } | null)?.fromList) navigate(-1)
    else navigate(withParams({ occ: null }), { replace: true })
  }
  /**
   * The Drawer has closed (by its button, Back to meetings or the browser's Back): focus returns to
   * the title link that opened it, else (a deep link) to the active tab; not after Edit series.
   */
  const afterDrawerClose = () => {
    if (handedToForm.current) {
      handedToForm.current = false
      return
    }
    focusOpener()
  }
  /**
   * **Edit series** (Contract 5): the Drawer closes the same way, then the form opens in edit mode
   * (it takes focus); focus goes back to the opener when the form closes.
   */
  const editSeries = (meetingId: number) => {
    closeDrawer(false)
    openForm({ open: true, mode: 'edit', meetingId })
  }
  const closeForm = () => {
    const handedOff = lastForm.mode === 'edit'
    setMeetingForm({ open: false })
    if (handedOff) returnFocus()
  }

  const newMeetingButton = (
    <Button
      type="primary"
      icon={<PlusOutlined aria-hidden />}
      onClick={() => openForm({ open: true, mode: 'create' })}
    >
      {t('meetings.newMeeting')}
    </Button>
  )

  const listProps = {
    viewerZone,
    now,
    isLead,
    emptyBody: t(isLead ? 'meetings.emptyLead' : 'meetings.emptyMember'),
    emptyAction: isLead ? newMeetingButton : undefined,
    hrefOf,
    onOpen,
    // Line 4 of a row (Interaction Contract 7): the answer group for an attendee on a future or
    // in-progress row (small from `md`), `Not invited` for a lead who is not an attendee, the past
    // wording on a past row; nothing on a skipped or cancelled one.
    renderActions: (occ: MeetingOccurrence) =>
      answerView(occ, isLead, now) === 'none' ? null : (
      <MeetingAnswer
        occurrence={occ}
        isLead={isLead}
        viewerZone={viewerZone}
        now={now}
        size={screens.md ? 'small' : 'middle'}
      />
      ),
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
            {t('nav.meetings')}
          </Title>
          <Text type="secondary">
            {t('meetings.timesInZone', { zone: teamZoneLabel(shownZone), offset: zoneOffsetLabel(shownZone, now) })}
          </Text>
        </Flex>
        {isLead && newMeetingButton}
      </Flex>
      <DeviceZoneHint profileZone={viewerZone} now={now} />
      <div ref={tabsRef} style={{ minWidth: 0 }}>
      <Tabs
        activeKey={view}
        onChange={(key) => navigate(withParams({ view: key === 'agenda' ? 'agenda' : null }))}
        items={[
          { key: 'week', label: t('meetings.weekTab'), children: view === 'week' ? weekTab : null },
          { key: 'agenda', label: t('meetings.agendaTab'), children: view === 'agenda' ? agendaTab : null },
        ]}
      />
      </div>
      <OccurrenceDrawer
        occ={openOcc}
        open={openOcc !== null}
        onClose={() => closeDrawer()}
        onAfterClose={afterDrawerClose}
        isLead={isLead}
        viewerZone={viewerZone}
        now={now}
        onEditSeries={isLead ? editSeries : undefined}
      />
      {isLead && (
        <MeetingFormDrawer
          open={meetingForm.open}
          mode={lastForm.mode}
          meetingId={lastForm.mode === 'edit' ? lastForm.meetingId : undefined}
          onClose={closeForm}
        />
      )}
    </Flex>
  )
}
