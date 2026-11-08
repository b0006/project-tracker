import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'
import { parseTicketRef } from '@/shared/lib/tickets/ticketKey'
import { TicketKey } from './TicketKey'

/**
 * One `TicketKey` per key, each linking to the ticket in the app (UI-SPEC Interaction Contract
 * 4). The Team page and My work pass it into `PrRow`'s key slot, so `entities/GitHub` stays free
 * of tickets and the router.
 */
export const TicketKeyLinks = ({ keys }: { keys: string[] }) => (
  <>
    {keys.map((k) => (
      <Link key={k} to={getRouteTicket(k)}>
        <TicketKey id={parseTicketRef(k) ?? 0} ticketKey={k} />
      </Link>
    ))}
  </>
)
