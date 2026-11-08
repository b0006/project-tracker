import { Link } from 'react-router-dom'
import { TicketKey, parseTicketRef } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'

/**
 * The `TicketKey` of every ticket a PR is linked to, each linking to the ticket in the app
 * (UI-SPEC Interaction Contract 4). The Team page passes it into `PrRow`'s key slot, so
 * `entities/GitHub` stays free of tickets and the router.
 */
export const PrTicketKeys = ({ keys }: { keys: string[] }) => (
  <>
    {keys.map((k) => (
      <Link key={k} to={getRouteTicket(k)}>
        <TicketKey id={parseTicketRef(k) ?? 0} ticketKey={k} />
      </Link>
    ))}
  </>
)
