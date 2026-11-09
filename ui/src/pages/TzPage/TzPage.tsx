import { Flex, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { useGetTzOverviewQuery } from '@/entities/TzItem'
import { selectIsLead } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { TzCoverage } from '@/widgets/TzCoverage'

const { Title, Text } = Typography

/**
 * `/tz` (D-13): the ТЗ coverage for every signed-in user. Members read it; the lead's controls
 * arrive with later plans and hide by role (absent, not disabled).
 */
export const TzPage = () => {
  const isLead = useSelector(selectIsLead)
  useDocumentTitle(`ТЗ · ${APP_NAME}`)
  const scope = 'required'
  // Ticket statuses, and the suggestions with them, change over MCP all day: refetch on focus,
  // reconnect and every visit (UI-SPEC U28).
  const { data } = useGetTzOverviewQuery(
    { scope },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )

  return (
    <Flex vertical gap={16}>
      <Flex gap={16} justify="space-between" align="flex-start" wrap>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          <Title level={3} style={{ margin: 0 }}>
            ТЗ coverage
          </Title>
          <Text type="secondary">
            The organizer&apos;s spec, item by item: what is built, what has tickets and what nobody
            has picked up yet.
          </Text>
        </div>
      </Flex>
      {data ? <TzCoverage data={data} isLead={isLead} /> : null}
    </Flex>
  )
}
