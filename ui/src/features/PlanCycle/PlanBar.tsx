import { Affix, App, Button, Card, Flex, Typography, theme } from 'antd'
import { formatCycleRange, type Cycle } from '@/entities/Cycle'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import { plural } from '@/shared/lib/plural'

const { Text } = Typography

interface Props {
  cycle: Pick<Cycle, 'key' | 'first_day' | 'last_day'>
  addCount: number
  removeCount: number
  reviewing: boolean
  onReview: () => void
  onExit: () => void
}

const countText = (a: number, r: number) =>
  a + r === 0 ? 'No changes yet' : `${a} to add · ${r} to remove`

/**
 * The pinned Plan-mode bar (UI-SPEC "Plan mode", focal point: Review changes). It stays under the
 * header while the lead scrolls, and wraps to two lines on narrow screens.
 */
export const PlanBar = ({ cycle, addCount, removeCount, reviewing, onReview, onExit }: Props) => {
  const { modal } = App.useApp()
  const { token } = theme.useToken()
  const picks = addCount + removeCount

  const exit = () => {
    if (picks === 0) {
      onExit()
      return
    }
    modal.confirm({
      title: 'Discard your plan changes?',
      content: `You picked ${plural(picks, 'change')} that ${picks === 1 ? "hasn't" : "haven't"} been applied.`,
      okText: 'Discard changes',
      cancelText: 'Keep planning',
      onOk: onExit,
    })
  }

  return (
    <div>
      <Affix offsetTop={HEADER_HEIGHT + 8}>
        <Card size="small" style={{ background: token.colorBgLayout }}>
          <Flex justify="space-between" align="center" gap={8} wrap>
            <Flex align="baseline" gap={8} wrap>
              <Text strong>Planning {cycle.key}</Text>
              <Text type="secondary">{formatCycleRange(cycle.first_day, cycle.last_day)}</Text>
              <Text aria-live="polite">{countText(addCount, removeCount)}</Text>
            </Flex>
            <Flex gap={8} wrap>
              <Button onClick={exit}>Exit plan mode</Button>
              <Button type="primary" disabled={picks === 0} loading={reviewing} onClick={onReview}>
                Review changes
              </Button>
            </Flex>
          </Flex>
        </Card>
      </Affix>
      <Text type="secondary" style={{ display: 'block', marginTop: 8 }}>
        Pick tickets to add or remove, then review. Nothing changes until you apply.
      </Text>
    </div>
  )
}
