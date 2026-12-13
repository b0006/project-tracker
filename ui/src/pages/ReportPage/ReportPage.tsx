import { useRef, useState } from 'react'
import { useSelector } from 'react-redux'
import { Alert, App, Button, Empty, Flex, Spin, Typography } from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import {
  ReportStatusTag,
  parseReportCycleRef,
  useGetMyReportQuery,
  type Report,
  type ReportSubmission,
  type ReportWeek,
} from '@/entities/Report'
import { selectIsLead } from '@/entities/User'
import { ReportWeekSelector } from '@/widgets/ReportWeekSelector'
import { ReportEditor, type ReportEditorHandle } from '@/features/EditReport'
import { getErrorCode } from '@/shared/api'
import { getRouteReport, getRouteTeamReport } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useLanguageContext } from '@/shared/lib/language'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Title, Text } = Typography

/** `cycle` is the page's `?cycle=` value, kept on the lead's link to the team report. */
const TitleRow = ({ report, cycle }: { report?: Report; cycle?: string }) => {
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Flex align="baseline" justify="space-between" gap={8} wrap style={{ maxWidth: 880 }}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          {t('report.myTitle')}
        </Title>
        {report && (
          <>
            <Text type="secondary">
              {report.cycle.key} · {formatCycleRange(report.cycle.first_day, report.cycle.last_day)}
            </Text>
            <ReportStatusTag status={report.status} />
          </>
        )}
      </Flex>
      {isLead && (
        <Button type="link" style={{ paddingInline: 0 }} onClick={() => navigate(getRouteTeamReport(cycle))}>
          {t('report.seeTeamReport')}
        </Button>
      )}
    </Flex>
  )
}

/** An older week (U19): the latest submission as it was sent, or a note that there was none. */
const ReadOnlyWeek = ({ report }: { report: Report }) => {
  const { language, t } = useLanguageContext()
  const submission = report.latest_submission
  const key = report.cycle.key
  const sectionTitles: [keyof Pick<ReportSubmission, 'done' | 'planned' | 'problems'>, string][] = [
    ['done', t('report.sectionDone')],
    ['planned', t('report.sectionPlanned')],
    ['problems', t('report.sectionProblems')],
  ]
  return (
    <Flex vertical gap={24} style={{ maxWidth: 880 }}>
      <Alert
        type="info"
        showIcon
        title={t('report.readOnlyWeek', { cycleKey: key })}
      />
      {submission ? (
        <>
          {sectionTitles.map(([field, title]) => (
            <Flex vertical gap={8} key={field}>
              <Title level={5} style={{ margin: 0 }}>
                {title}
              </Title>
              <ChannelText text={submission[field]} />
            </Flex>
          ))}
          <Text type="secondary">
            {t('report.submittedVersion', {
              timestamp: formatTimestamp(submission.submitted_at, undefined, undefined, language),
              version: submission.version,
            })}
          </Text>
        </>
      ) : (
        <Empty description={t('report.noneSubmitted', { cycleKey: key })} />
      )}
    </Flex>
  )
}

/**
 * My report (`/report`, UI-SPEC "My report", D-02, D-24): this week (`/report`), last week
 * (`?cycle=previous`, still editable until this week ends) and older weeks (`?cycle=2026-W44`,
 * read-only). The `cycle` value is checked before anything is fetched, so an invalid one never
 * reaches the request (T-03-09).
 */
export const ReportPage = () => {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  const ref = parseReportCycleRef(params.get('cycle'))
  if (ref === null) {
    return (
      <Flex vertical gap={16}>
        <TitleRow />
        <Alert
          type="warning"
          showIcon
          title={t('report.invalidWeek')}
          action={<Button onClick={() => navigate(getRouteReport())}>{t('report.showThisWeek')}</Button>}
        />
      </Flex>
    )
  }
  return <ReportWeekView key={ref} cycleRef={ref} />
}

const ReportWeekView = ({ cycleRef }: { cycleRef: string }) => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  const editor = useRef<ReportEditorHandle>(null)
  // Opening an editable week creates its draft on the server (D-05); a past week only reads.
  // `currentData` belongs to this week only, and later refetches never cover the editor.
  // Every mount asks again (UI1-CR-01): the editor takes its text and revision from the copy it
  // mounts with, so it waits for this fresh copy instead of a cached one that another writer (an
  // AI client, another tab) may have moved on from.
  const { currentData, error, isError, isFetching, fulfilledTimeStamp, refetch } = useGetMyReportQuery(
    { cycle: cycleRef },
    { refetchOnMountOrArgChange: true },
  )
  // Latched once the mount's own answer is in, so a later refetch (after a submit, a read-only
  // turn) never unmounts an editor that is already showing. RTK starts the mount refetch in an
  // effect, so the first render can show a cached copy with isFetching false: the latch waits
  // for a copy fulfilled after that first render (R2-WR-01), or settles on the cached copy only
  // when the refetch failed.
  const [cachedStamp] = useState(fulfilledTimeStamp)
  const fresh =
    currentData !== undefined &&
    !isFetching &&
    (cachedStamp === undefined || (fulfilledTimeStamp ?? 0) > cachedStamp || isError)
  const [settled, setSettled] = useState(false)
  if (!settled && fresh) setSettled(true)
  // The editor's newest copy of the report (a save, a submit), for the title row's tag.
  const [live, setLive] = useState<Report | null>(null)

  const { modal } = App.useApp()
  // A pending edit is saved before the week changes (Interaction Contract 2). When it can't be
  // (a failed save, autosave paused by a conflict), the member decides (UI1-WR-02; the UI-SPEC
  // leave-with-pending-save confirm), so unsaved words are never dropped silently.
  const select = async (cycle: string | undefined) => {
    const saved = (await editor.current?.flush()) ?? true
    if (saved) {
      navigate(getRouteReport(cycle))
      return
    }
    modal.confirm({
      title: t('report.unsavedTitle'),
      content: t('report.unsavedBody'),
      okText: t('report.switchAnyway'),
      okButtonProps: { danger: true },
      cancelText: t('report.stayHere'),
      onOk: () => navigate(getRouteReport(cycle)),
    })
  }

  const report = currentData && live && live.id === currentData.id ? live : currentData
  const week: ReportWeek =
    report?.week ?? (cycleRef === 'current' ? 'current' : cycleRef === 'previous' ? 'previous' : 'past')
  const missing = isError && !currentData && getErrorCode(error) === 'not_found'
  // A week after this one is 422 invalid_cycle_key (R2-WR-04): say so, never "check your connection".
  const invalidWeek = isError && !currentData && getErrorCode(error) === 'invalid_cycle_key'

  let content
  if (invalidWeek) {
    content = (
      <Alert
        type="warning"
        showIcon
        title={t('report.noFutureWeek')}
        action={<Button onClick={() => navigate(getRouteReport())}>{t('report.showThisWeek')}</Button>}
      />
    )
  } else if (isError && !currentData && !missing) {
    content = (
      <Alert
        type="error"
        showIcon
        title={t('report.loadFailed')}
        description={t('report.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('report.reload')}</Button>}
      />
    )
  } else if (missing) {
    content = (
      <Empty
        description={
          cycleRef === 'previous' ? t('report.noReportPrevious') : t('report.noReportWeek', { cycleKey: cycleRef })
        }
      />
    )
  } else if (!currentData || !report || !settled) {
    content = (
      <Flex justify="center" style={{ padding: 48 }}>
        <Spin />
      </Flex>
    )
  } else if (currentData.editable) {
    content = (
      <Flex vertical gap={16}>
        {currentData.week === 'previous' && (
          <Alert
            type="info"
            showIcon
            title={t('report.previousEditable')}
            style={{ maxWidth: 880 }}
          />
        )}
        <ReportEditor
          key={currentData.id ?? currentData.cycle.key}
          ref={editor}
          report={currentData}
          cycle={cycleRef}
          onReportChange={setLive}
          onReadOnly={() => void refetch()}
        />
      </Flex>
    )
  } else {
    content = <ReadOnlyWeek report={currentData} />
  }

  return (
    <Flex vertical gap={16}>
      <TitleRow report={report} cycle={cycleRef === 'current' ? undefined : cycleRef} />
      <ReportWeekSelector
        week={week}
        cycleKey={report?.cycle.key}
        onSelect={(cycle) => void select(cycle)}
      />
      {content}
    </Flex>
  )
}
