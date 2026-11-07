import { Affix, Alert, App, Button, Card, Flex, Typography, theme } from 'antd'
import { formatCycleRange, type Cycle } from '@/entities/Cycle'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import { plural } from '@/shared/lib/plural'
import type { PlanIgnored } from './usePlanMode'

const { Text } = Typography

interface Props {
  cycle: Pick<Cycle, 'key' | 'first_day' | 'last_day'>
  addCount: number
  removeCount: number
  reviewing: boolean
  onReview: () => void
  onExit: () => void
  /** What the URL held that can't be planned; shown as a warning (WR-UI-03). */
  ignored?: PlanIgnored
}

const SHOWN = 5
const clip = (v: string) => (v.length > 40 ? `${v.slice(0, 40)}…` : v)
const listOf = (values: string[], quote: boolean) => {
  const shown = values.slice(0, SHOWN).map((v) => (quote ? `“${clip(v)}”` : clip(v)))
  const more = values.length - shown.length
  return more > 0 ? `${shown.join(', ')} and ${more} more` : shown.join(', ')
}

// One sentence per kind, plain and short (UI-SPEC voice). The values come from the URL, so they
// are clipped and rendered as text only.
const ignoredLines = ({ invalid, conflicts }: PlanIgnored) => {
  const lines: string[] = []
  if (invalid.length === 1) lines.push(`${listOf(invalid, true)} isn't a ticket key.`)
  else if (invalid.length > 1) lines.push(`${listOf(invalid, true)} aren't ticket keys.`)
  if (conflicts.length === 1) {
    lines.push(`${listOf(conflicts, false)} was in both the add and the remove list. Pick it again to add or remove it.`)
  } else if (conflicts.length > 1) {
    lines.push(`${listOf(conflicts, false)} were in both the add and the remove list. Pick them again to add or remove them.`)
  }
  return lines
}

const countText = (a: number, r: number) =>
  a + r === 0 ? 'No changes yet' : `${a} to add · ${r} to remove`

/**
 * The pinned Plan-mode bar (UI-SPEC "Plan mode", focal point: Review changes). It stays under the
 * header while the lead scrolls, and wraps to two lines on narrow screens.
 */
export const PlanBar = ({
  cycle,
  addCount,
  removeCount,
  reviewing,
  onReview,
  onExit,
  ignored,
}: Props) => {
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
      {ignored && ignoredLines(ignored).length > 0 && (
        <Alert
          type="warning"
          showIcon
          title="Some picks from the link were left out."
          description={
            <Flex vertical gap={4}>
              {ignoredLines(ignored).map((line) => (
                <span key={line}>{line}</span>
              ))}
            </Flex>
          }
          style={{ marginTop: 8 }}
        />
      )}
    </div>
  )
}
