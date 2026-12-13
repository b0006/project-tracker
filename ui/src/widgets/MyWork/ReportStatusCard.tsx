import { Alert, Button, Card, Flex, Skeleton, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { ReportStatusTag, reportStatusCopy, type ReportStatus } from '@/entities/Report'
import type { MyWork } from '@/entities/Team'
import { getRouteReport } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'

const { Text } = Typography

const STATUSES: readonly ReportStatus[] = ['not_started', 'draft', 'submitted', 'edited_after_submit']

interface Props {
  /** `report` from `/me/work`; `undefined` while the first load runs. */
  report: MyWork['report'] | undefined
  isError?: boolean
  onReload?: () => void
}

/**
 * "My report" on My work (D-18, U8): where my report for this week stands, one sentence and one
 * button. The status comes from `/me/work`, which never creates a draft; only the button opens
 * `/report` (which does). The button is the page's only primary while the report isn't submitted.
 */
export const ReportStatusCard = ({ report, isError, onReload }: Props) => {
  const navigate = useNavigate()
  const { language, t } = useLanguageContext()

  let body
  if (isError && !report) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('myWork.reportLoadError')}
        description={t('myWork.workLoadErrorDesc')}
        action={<Button onClick={onReload}>{t('myWork.reloadReport')}</Button>}
      />
    )
  } else if (!report) {
    body = <Skeleton active paragraph={{ rows: 2 }} />
  } else {
    // An unknown status from a newer server reads as not started rather than breaking the card.
    const status = STATUSES.includes(report.status as ReportStatus)
      ? (report.status as ReportStatus)
      : 'not_started'
    const copy = reportStatusCopy(status, language)
    const at = status === 'draft' ? report.updated_at : report.submitted_at
    const sentence = copy.sentence({
      cycleKey: report.cycle_key,
      timestamp: at ? formatTimestamp(at, undefined, undefined, language) : undefined,
    })
    body = (
      <Flex vertical gap={8} align="flex-start">
        <ReportStatusTag status={status} />
        <Text>{sentence}</Text>
        <Button type={copy.primary ? 'primary' : 'default'} onClick={() => navigate(getRouteReport())}>
          {copy.button}
        </Button>
      </Flex>
    )
  }

  return <Card title={t('myWork.myReport')}>{body}</Card>
}
