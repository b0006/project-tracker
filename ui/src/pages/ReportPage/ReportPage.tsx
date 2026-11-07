import { useState } from 'react'
import { Alert, Button, Flex, Spin, Typography } from 'antd'
import { formatCycleRange } from '@/entities/Cycle'
import { ReportStatusTag, useGetMyReportQuery, type Report } from '@/entities/Report'
import { ReportEditor } from '@/features/EditReport'

const { Title, Text } = Typography

/**
 * My report (`/report`, UI-SPEC "My report", D-24): the member's Friday report for this week.
 * Opening it creates the draft on the server (D-05). The page reads through `currentData`, so
 * the first load shows a Spin and later refetches never cover the editor.
 */
export const ReportPage = () => {
  const { currentData, isError, refetch } = useGetMyReportQuery({ cycle: 'current' })
  // The editor's newest copy of the report (after a save or a submit), for the title row.
  const [live, setLive] = useState<Report | null>(null)

  if (isError && !currentData) {
    return (
      <Alert
        type="error"
        showIcon
        title="Couldn't load your report."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload report</Button>}
      />
    )
  }

  if (!currentData) {
    return (
      <Flex justify="center" style={{ padding: 48 }}>
        <Spin />
      </Flex>
    )
  }

  const report = live && live.id === currentData.id ? live : currentData
  const { cycle } = report

  return (
    <Flex vertical gap={16}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          My report
        </Title>
        <Text type="secondary">
          {cycle.key} · {formatCycleRange(cycle.first_day, cycle.last_day)}
        </Text>
        <ReportStatusTag status={report.status} />
      </Flex>
      {currentData.editable && (
        <ReportEditor
          key={currentData.id ?? cycle.key}
          report={currentData}
          cycle="current"
          onReportChange={setLive}
          onReadOnly={() => void refetch()}
        />
      )}
    </Flex>
  )
}
