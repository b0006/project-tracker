import { useState } from 'react'
import { Alert, Card, Flex, Typography } from 'antd'
import { CloseOutlined } from '@ant-design/icons'
import type { ResyncResponse } from '@/entities/GitHub'
import { ResyncAllButton } from '@/features/ResyncGitHub'
import { plural } from '@/shared/lib/plural'

const { Paragraph } = Typography

interface Outcome {
  type: 'success' | 'warning' | 'info'
  text: string
}

const INCOMPLETE =
  'It stopped before checking every ticket; the nightly resync finishes the rest, or run it again.'

/**
 * The team run's result in plain words, counts of tickets only (UI-SPEC "Result", U31). A run the
 * server time-boxed (`incomplete`: the budget behind the proxy ran out) is a warning that says so,
 * never a plain success (ui2 WR-01), even when it checked nothing before it stopped.
 */
const outcome = (r: ResyncResponse): Outcome => {
  if (r.tickets_checked === 0) {
    return r.incomplete
      ? { type: 'warning', text: INCOMPLETE }
      : { type: 'info', text: 'No open tickets have GitHub links yet.' }
  }
  const upToDate = Math.max(0, r.tickets_checked - r.tickets_moved - r.tickets_failed)
  let text = `Checked ${plural(r.tickets_checked, 'ticket')}: ${r.tickets_moved} moved, ${upToDate} already up to date.`
  if (r.tickets_failed > 0) text = `${text} ${r.tickets_failed} couldn't be fetched; try again later.`
  if (r.incomplete) text = `${text} ${INCOMPLETE}`
  if (r.mode === 'recompute_only') text = `Recomputed from stored data. ${text}`
  return { type: r.tickets_failed > 0 || r.incomplete ? 'warning' : 'success', text }
}

/**
 * The GitHub page's Resync card (UI-SPEC "GitHub page", Contract 7, D-22): what a team resync
 * does, the Resync all tickets action, and the last run's result as a closable Alert that stays
 * after the confirm closes. A new run clears the old result first, so a failed run (its error is a
 * toast) never leaves the previous success on screen. Nothing to load, so no Skeleton.
 */
export const ResyncCard = () => {
  const [result, setResult] = useState<Outcome | null>(null)

  return (
    <Card title="Resync">
      <Flex vertical gap={16} align="flex-start">
        <Paragraph style={{ margin: 0 }}>
          Fetches every open ticket that has GitHub links and moves the ones that are behind.
          Tickets in BLOCKED, WONTFIX, IDEA or DONE are never moved. Without a token it recomputes
          from stored data only.
        </Paragraph>
        <ResyncAllButton onStart={() => setResult(null)} onResult={(r) => setResult(outcome(r))} />
        {result && (
          <Alert
            // A new run remounts the Alert, so a closed one comes back with the new result.
            key={result.text}
            type={result.type}
            showIcon
            title={result.text}
            closable={{
              closeIcon: <CloseOutlined />,
              onClose: () => setResult(null),
              'aria-label': 'Close the resync result',
            }}
            style={{ alignSelf: 'stretch' }}
          />
        )}
      </Flex>
    </Card>
  )
}
