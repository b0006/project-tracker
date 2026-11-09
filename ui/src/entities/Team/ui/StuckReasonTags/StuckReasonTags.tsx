import { Flex } from 'antd'
import type { TeamTicket } from '../../model/types'
import { blockerDayLabel, showsAgeReason } from '../../lib/stuckReasons'
import { DailyBlockerTag } from '../DailyBlockerTag'
import { StuckTag } from '../StuckTag'

interface Props {
  ticket: Pick<TeamTicket, 'reasons' | 'stuck_days' | 'daily_blocker'>
  /** The server's team day (`today` on team status and My work), for `today` / `yesterday`. */
  today?: string
}

/**
 * The stuck flags of one ticket row on the Team person cards and My work (D-14, UI-SPEC U30):
 * `Stuck · N days` only for the age reason (or a server without `reasons`), `Daily blocker` when
 * a recent daily named the ticket; both when both apply, nothing otherwise.
 */
export const StuckReasonTags = ({ ticket, today }: Props) => {
  const age = showsAgeReason(ticket) && ticket.stuck_days != null
  const blocker = ticket.daily_blocker ?? null
  if (!age && !blocker) return null
  return (
    <Flex wrap gap={4}>
      {age && <StuckTag days={ticket.stuck_days as number} />}
      {blocker && (
        <DailyBlockerTag name={blocker.user_name} when={blockerDayLabel(blocker.day, today)} />
      )}
    </Flex>
  )
}
