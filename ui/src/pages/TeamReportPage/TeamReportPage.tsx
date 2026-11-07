import { Card, Flex, Spin, Typography } from 'antd'
import { useSearchParams } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import { parseReportCycleRef, useGetTeamReportQuery } from '@/entities/Report'
import { CopyTeamReportButton } from '@/features/CopyTeamReport'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Title, Text } = Typography

/**
 * The lead's team report (`/report/team`, UI-SPEC "Team report", D-03, D-11, D-12, D-24): how
 * many roster members submitted, and the channel text built by the server from the stored
 * submissions, copied in one click. Lead-only on the server; `RequireLead` wraps the route.
 */
export const TeamReportPage = () => {
  const [params] = useSearchParams()
  const ref = parseReportCycleRef(params.get('cycle')) ?? 'current'
  const { currentData: team } = useGetTeamReportQuery({ cycle: ref })

  return (
    <Flex vertical gap={16} style={{ maxWidth: 880 }}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          Team report
        </Title>
        {team && (
          <Text type="secondary">
            {team.cycle.key} · {formatCycleRange(team.cycle.first_day, team.cycle.last_day)}
          </Text>
        )}
      </Flex>
      {!team ? (
        <Flex justify="center" style={{ padding: 48 }}>
          <Spin />
        </Flex>
      ) : (
        <>
          <Card title={`${team.submitted}/${team.expected} submitted`} />
          <Card title="Channel text" extra={<CopyTeamReportButton text={team.team_text} />}>
            <Flex vertical gap={12}>
              <Text type="secondary">
                This is the text for «Еженедельные отчёты». It includes only submitted reports.
              </Text>
              <ChannelText text={team.team_text} maxHeight={480} />
            </Flex>
          </Card>
        </>
      )}
    </Flex>
  )
}
