import type { ReactNode } from 'react'
import { Alert, Button, Card, Flex, Grid, Skeleton, Tag, Typography, theme } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  MinusCircleOutlined,
} from '@ant-design/icons'
import { useListGithubDeliveriesQuery, type DeliveryRow } from '@/entities/GitHub'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'

const { Text } = Typography

/** The last 20 are enough for setup checks (UI-SPEC assumption); the server caps the limit at 20. */
const LIMIT = 20

// The words per stored verdict code; the codes themselves (`done`, `ignored`, …) never show.
const STATUS: Record<
  DeliveryRow['status'],
  { color?: string; icon: ReactNode; key: TranslationKey }
> = {
  done: { color: 'success', icon: <CheckCircleOutlined />, key: 'github.deliveryDone' },
  ignored: { icon: <MinusCircleOutlined />, key: 'github.deliveryIgnored' },
  pending: { icon: <ClockCircleOutlined />, key: 'github.deliveryPending' },
  failed: { color: 'error', icon: <CloseCircleOutlined />, key: 'github.deliveryFailed' },
}

const Row = ({ d, stacked }: { d: DeliveryRow; stacked: boolean }) => {
  const { language, t } = useLanguageContext()
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const time = (
    <Text type="secondary" style={small}>
      {formatTimestamp(d.received_at, undefined, undefined, language)}
    </Text>
  )
  // Event names (`pull_request.opened`) and repo slugs are GitHub data: verbatim in every language.
  const event = <Text code>{d.action ? `${d.event}.${d.action}` : d.event}</Text>
  const repo = d.repo && (
    <Text type="secondary" style={small}>
      {d.repo}
    </Text>
  )
  const s = STATUS[d.status]
  const tag = <Tag color={s.color} icon={s.icon}>{t(s.key)}</Tag>

  return (
    <Flex vertical gap={4} data-delivery={d.delivery_id}>
      {stacked ? (
        // Phone (UI-SPEC Responsive): time + status on line 1, event + repo on line 2.
        <>
          <Flex align="center" gap={8} wrap>
            {time}
            {tag}
          </Flex>
          <Flex align="center" gap={8} wrap>
            {event}
            {repo}
          </Flex>
        </>
      ) : (
        <Flex align="center" gap={8} wrap>
          {time}
          {event}
          {repo}
          {tag}
        </Flex>
      )}
      {d.status === 'failed' && d.error && (
        // Stored sanitised and truncated (T-04-35), rendered as text only; one line, full in title.
        <Text
          type="secondary"
          title={d.error}
          style={{
            ...small,
            display: 'block',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {d.error}
        </Text>
      )}
    </Flex>
  )
}

/**
 * The GitHub page's Recent deliveries card (UI-SPEC "GitHub page", D-09, U26): the last 20
 * webhook deliveries, newest first (server order), so the lead can see GitHub's ping and whether
 * each delivery was processed, ignored, queued or failed. Read-only: nothing here sends a
 * delivery again; recovery is resync and the sweep (D-22, D-23). It loads and fails on its own.
 */
export const DeliveriesCard = () => {
  const { t } = useLanguageContext()
  // Not polled (U24), but refetched on focus and on every mount (ui2 WR-04): the D-09 setup check is
  // "open /github, press ping on GitHub, come back", and the polled Status card must not say "Last
  // delivery … (ping)" while this card still says "No deliveries yet".
  const { data: rows, isError, refetch } = useListGithubDeliveriesQuery(
    { limit: LIMIT },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const screens = Grid.useBreakpoint()
  const stacked = screens.md === false

  let body: ReactNode
  if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('github.deliveriesLoadFailed')}
        action={<Button onClick={() => void refetch()}>{t('github.reloadDeliveries')}</Button>}
      />
    )
  } else if (!rows) {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  } else if (rows.length === 0) {
    body = <Text type="secondary">{t('github.deliveriesEmpty')}</Text>
  } else {
    body = (
      <Flex vertical gap={16}>
        {rows.map((d) => (
          <Row key={d.delivery_id} d={d} stacked={stacked} />
        ))}
      </Flex>
    )
  }

  return <Card title={t('github.cardDeliveries')}>{body}</Card>
}
