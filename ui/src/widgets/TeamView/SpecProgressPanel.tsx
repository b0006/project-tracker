import { Alert, Button, Card, Empty, Flex, Progress, Skeleton, Tag, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { progressFill, useSpecProgressQuery, type SpecProgressRow } from '@/entities/Team'
import { getRouteBoard } from '@/shared/const/router'

const { Text } = Typography

/** The board filtered to one label; encoded, so a label can never add query parameters. */
const boardForLabel = (label: string) => `${getRouteBoard()}?label=${encodeURIComponent(label)}`

const SpecRow = ({ row, first }: { row: SpecProgressRow; first: boolean }) => {
  const { token } = theme.useToken()
  const closed = row.total > 0 && row.closed >= row.total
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
        aria-label={`${row.label}: ${row.closed} of ${row.total} closed`}
        // AntD sets aria-valuenow to the fill percent; say the count instead (UI2-WR-05).
        aria-valuetext={`${row.closed} of ${row.total} closed`}
        style={{ flex: '1 1 80px', minWidth: 80, margin: 0 }}
      />
      <Text type="secondary" style={{ fontSize: token.fontSizeSM, flexShrink: 0 }}>
        {closed ? 'All closed' : `${row.closed} / ${row.total} closed`}
      </Text>
    </Flex>
  )
}

/**
 * Progress per `spec:*` label (D-17, UI-SPEC "Specs", U16): each label links to the board
 * filtered by it, with a small green bar and "3 / 7 closed", never a share. The server sends
 * open specs first (most open first), then the fully closed ones, which read "All closed". The
 * panel owns its query, so it loads and fails on its own: a spec failure never hides the people.
 */
export const SpecProgressPanel = () => {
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
        title="Couldn't load spec progress."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload specs</Button>}
      />
    )
  } else if (!data) {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  } else if (data.items.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description="No spec labels yet. Add a label like spec:login to tickets to follow a spec here."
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

  return <Card title="Specs">{body}</Card>
}
