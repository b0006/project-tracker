import type { MouseEvent } from 'react'
import { PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Empty, Flex, Grid, Progress, Skeleton, Tag, Typography, theme } from 'antd'
import { useSelector } from 'react-redux'
import { Link, useNavigate } from 'react-router-dom'
import { progressFill, useSpecProgressQuery, type SpecProgressRow } from '@/entities/Team'
import { selectIsLead } from '@/entities/User'
import { getRouteBoard, getRouteDoc, getRouteNewDoc } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

/** The board filtered to one label; encoded, so a label can never add query parameters. */
const boardForLabel = (label: string) => `${getRouteBoard()}?label=${encodeURIComponent(label)}`

/**
 * The row's architecture item (D-15, UI-SPEC Contract 13, U30): the first page the server lists
 * (plain pages first, then ADRs by path) as **Architecture →**, or **No architecture page yet**
 * with a lead's **Create one** that opens the editor prefilled with the label under `product/`.
 */
const SpecArchitecture = ({ row }: { row: SpecProgressRow }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const screens = Grid.useBreakpoint()
  const navigate = useNavigate()
  const doc = row.docs?.[0]
  const newDoc = getRouteNewDoc({ path: 'product/', spec: row.label })
  // A real link (open in a new tab works); a plain click navigates in the app.
  const inApp = (event: MouseEvent<HTMLElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return
    }
    event.preventDefault()
    navigate(newDoc)
  }
  if (doc) {
    return (
      <Link
        to={getRouteDoc(doc.path)}
        aria-label={t('team.architectureAria', { label: row.label, title: doc.title })}
        title={doc.title}
        style={{ fontSize: token.fontSizeSM, flexShrink: 0 }}
      >
        {t('team.architectureLink')}
      </Link>
    )
  }
  return (
    <Flex align="center" gap={4} style={{ flexShrink: 0 }}>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        {t('team.noArchitecture')}
      </Text>
      {isLead && (
        <Button
          type="link"
          // 24px, 32px below md (the Phase 2 touch rule).
          size={screens.md === false ? 'middle' : 'small'}
          icon={<PlusOutlined aria-hidden />}
          href={newDoc}
          onClick={inApp}
          aria-label={t('team.createArchitectureAria', { label: row.label })}
        >
          {t('team.createOne')}
        </Button>
      )}
    </Flex>
  )
}

const SpecRow = ({ row, first }: { row: SpecProgressRow; first: boolean }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const closed = row.total > 0 && row.closed >= row.total
  const countText =
    row.total === 0
      ? t('team.noTicketsYet')
      : closed
        ? t('team.allClosed')
        : t('team.closedOfTotal', { closed: row.closed, total: row.total })
  return (
    <Flex
      align="center"
      gap={8}
      wrap
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Link to={boardForLabel(row.label)} style={{ flexShrink: 0 }}>
        <Tag style={{ marginInlineEnd: 0, cursor: 'pointer' }}>{row.label}</Tag>
      </Link>
      <Progress
        type="line"
        size="small"
        {...progressFill(row.closed, row.total)}
        showInfo={false}
        strokeColor={token.colorSuccess}
        aria-label={t('team.specAria', { label: row.label, closed: row.closed, total: row.total })}
        // AntD sets aria-valuenow to the fill percent; say the count instead (UI2-WR-05).
        aria-valuetext={t('team.closedOf', { closed: row.closed, total: row.total })}
        style={{ flex: '1 1 80px', minWidth: 80, margin: 0 }}
      />
      <Text type="secondary" style={{ fontSize: token.fontSizeSM, flexShrink: 0 }}>
        {countText}
      </Text>
      <SpecArchitecture row={row} />
    </Flex>
  )
}

/**
 * Progress per `spec:*` label (D-17, UI-SPEC "Specs", U16): each label links to the board
 * filtered by it, with a small green bar and "3 / 7 closed", never a share. The server sends
 * open specs first (most open first), then the fully closed ones, which read "All closed", and
 * the labels only doc pages carry (0/0, "No tickets yet"). Each row ends with its architecture
 * page link (D-15) or, without one, a lead's Create one. The panel owns its query, so it loads and fails on its own: a spec failure never hides the people.
 */
export const SpecProgressPanel = () => {
  const { t } = useLanguageContext()
  // Fresh on focus and reconnect, like the team status (Interaction Contract 4).
  const { data, isError, refetch } = useSpecProgressQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    // A teammate's MCP change shows when I come back to the page, not after the 60 s cache (R2-IN-03).
    refetchOnMountOrArgChange: true,
  })

  let body
  if (isError && !data) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('team.specsLoadError')}
        description={t('team.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('team.reloadSpecs')}</Button>}
      />
    )
  } else if (!data) {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  } else if (data.items.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={t('team.noSpecs')}
      />
    )
  } else {
    body = (
      <Flex vertical>
        {data.items.map((row, i) => (
          <SpecRow key={row.label} row={row} first={i === 0} />
        ))}
      </Flex>
    )
  }

  return <Card title={t('team.specs')}>{body}</Card>
}
