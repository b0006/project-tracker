import { Card, Flex, Progress, Skeleton, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import { getRouteCycles } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'
import { progressFill } from '@/shared/lib/progressFill'
import type { CycleProgress } from '../../model/types'

const { Text } = Typography

interface Props {
  /** `cycle_progress` from the team status or my work; `undefined` while it loads. */
  progress: CycleProgress | undefined
  /** The card title; My work calls it Cycle progress, beside its own This week tickets card. */
  title?: string
}

/**
 * This week's progress (D-16, UI-SPEC "This week (cycle progress)", U15): the week, a green bar
 * and "12 of 30 tickets done", never a share or a score. Presentational, data via props, so the
 * Team page and My work (03-07) share it from `entities/Team`.
 */
export const CycleProgressCard = ({ progress, title = 'This week' }: Props) => {
  const { token } = theme.useToken()

  let body
  if (!progress) {
    body = <Skeleton active paragraph={{ rows: 1 }} />
  } else {
    const week = `${progress.key} · ${formatCycleRange(progress.first_day, progress.last_day)}`
    const line = `${progress.done} of ${plural(progress.total, 'ticket')} done`
    body =
      progress.total === 0 ? (
        <Flex vertical gap={4}>
          <Text type="secondary">{week}</Text>
          <Flex gap={8} wrap align="baseline">
            <Text>Nothing in this week's cycle yet.</Text>
            <Link to={getRouteCycles()}>Open this week</Link>
          </Flex>
        </Flex>
      ) : (
        <Flex vertical gap={8}>
          <Text type="secondary">{week}</Text>
          <Progress
            type="line"
            {...progressFill(progress.done, progress.total)}
            showInfo={false}
            strokeColor={token.colorSuccess}
            aria-label={`This week: ${line}`}
            // AntD sets aria-valuenow to the fill percent; say the count instead (UI2-WR-05).
            aria-valuetext={line}
          />
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {line}
          </Text>
        </Flex>
      )
  }

  return <Card title={title}>{body}</Card>
}
