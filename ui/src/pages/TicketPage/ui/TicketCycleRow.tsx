import { Flex, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { useCycleLabels } from '@/entities/Cycle'
import type { Ticket } from '@/entities/Ticket'
import { selectIsLead } from '@/entities/User'
import { getRouteCycle, getRouteCycles } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

const CLOSED: Ticket['status'][] = ['DONE', 'WONTFIX']

type Labels = ReturnType<typeof useCycleLabels>

// This week is plain `/cycles`, next week `/cycles/next`, any other week its key (UI-SPEC U6).
const routeOf = (key: string, labels: Labels) => {
  if (labels.current && key === labels.current.key) return getRouteCycles()
  if (labels.next && key === labels.next.key) return getRouteCycle('next')
  return getRouteCycle(key)
}

/** The ticket's cycle as a link: "This week · 2026-W46", "Next week · 2026-W47" or the key. */
export const TicketCycleLink = ({ cycleKey }: { cycleKey: string }) => {
  const labels = useCycleLabels()
  return <Link to={routeOf(cycleKey, labels)}>{labels.labelOf(cycleKey)}</Link>
}

interface Props {
  ticket: Pick<Ticket, 'key' | 'status' | 'cycle_key'>
}

/**
 * The value of the ticket sidebar's Cycle row (UI-SPEC "Ticket page sidebar", U9, D-18). There is
 * no cycle Select: a lead's Add / Remove links open the Cycles page in Plan mode with this ticket
 * preselected, so every cycle edit goes through the one preview → apply path. Members see only
 * the value; the server's `require_lead` stays the boundary.
 */
export const TicketCycleRow = ({ ticket }: Props) => {
  const labels = useCycleLabels()
  const { t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const key = ticket.key
  const open = !CLOSED.includes(ticket.status)

  const inCurrent = !!ticket.cycle_key && ticket.cycle_key === labels.current?.key
  const inNext = !!ticket.cycle_key && ticket.cycle_key === labels.next?.key

  return (
    <Flex vertical gap={4}>
      {ticket.cycle_key ? (
        <TicketCycleLink cycleKey={ticket.cycle_key} />
      ) : (
        <Text type="secondary">{t('list.notInCycle')}</Text>
      )}
      {isLead && open && !ticket.cycle_key && (
        <Flex gap={12} wrap>
          <Link to={`${getRouteCycles()}?plan=1&add=${key}`}>{t('ticket.cycleAddThis')}</Link>
          <Link to={`${getRouteCycle('next')}?plan=1&add=${key}`}>{t('ticket.cycleAddNext')}</Link>
        </Flex>
      )}
      {isLead && (inCurrent || inNext) && (
        <Link
          to={`${inCurrent ? getRouteCycles() : getRouteCycle('next')}?plan=1&remove=${key}`}
        >
          {t('ticket.cycleRemove')}
        </Link>
      )}
    </Flex>
  )
}
