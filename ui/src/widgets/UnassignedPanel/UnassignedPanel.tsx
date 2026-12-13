import { Alert, Button, Card, Empty, Flex, Spin, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { useCycleUnassignedQuery } from '@/entities/Cycle'
import { TicketKey, type TicketPriority } from '@/entities/Ticket'
import { TakeButton } from '@/features/TakeTicket'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { PRIORITY_COLOR } from '@/shared/lib/tickets/display'

const { Text } = Typography

interface Props {
  cycleKey: string
}

/**
 * "Unassigned in this cycle" (D-21; UI-SPEC "Unassigned in this cycle"): the open tickets of the
 * active week that nobody owns, each with a one-click Take. It loads on its own, so its error
 * stays inside the card and the rest of the Cycles page still renders.
 */
export const UnassignedPanel = ({ cycleKey }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const { data, isLoading, isError, refetch } = useCycleUnassignedQuery({ cycle: cycleKey })
  const items = data?.items ?? []

  let body
  if (isError && !data) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('cycles.unassignedLoadError')}
        action={<Button onClick={() => void refetch()}>{t('cycles.unassignedReload')}</Button>}
      />
    )
  } else if (isLoading) {
    body = (
      <Flex justify="center" style={{ padding: 16 }}>
        <Spin />
      </Flex>
    )
  } else if (items.length === 0) {
    body = (
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('cycles.unassignedEmpty')} />
    )
  } else {
    body = (
      <Flex vertical>
        {items.map((t, i) => (
          <Flex
            key={t.id}
            align="center"
            gap={8}
            style={{
              padding: '8px 0',
              borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
            }}
          >
            <TicketKey id={t.id} ticketKey={t.key} />
            <Link
              to={getRouteTicket(t.key || t.id)}
              title={t.title}
              style={{
                flex: 1,
                minWidth: 0,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {t.title}
            </Link>
            <Tag color={PRIORITY_COLOR[t.priority as TicketPriority] ?? 'default'}>{t.priority}</Tag>
            <Tag>{t.area}</Tag>
            <TakeButton ticket={t} size="small" onConflict={refetch} />
          </Flex>
        ))}
      </Flex>
    )
  }

  return (
    <Card
      title={
        <Flex gap={8} align="baseline">
          <span>{t('cycles.unassignedTitle')}</span>
          {data && <Text type="secondary">({items.length})</Text>}
        </Flex>
      }
    >
      {body}
    </Card>
  )
}
