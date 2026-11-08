import { Link } from 'react-router-dom'
import type { TicketDocLink } from '@/entities/Ticket'
import { getRouteDoc } from '@/shared/const/router'

interface Props {
  link: TicketDocLink
}

const ELLIPSIS = {
  display: 'block',
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
} as const

/**
 * One row of the ticket Docs card (UI-SPEC "Ticket page Docs card", U28): an existing section as
 * "{page} › {section}", an existing page as its title, both one router link into the Docs
 * section. Titles and headings are React text, never markup.
 */
export const DocLinkRow = ({ link }: Props) => {
  const anchor = link.anchor ?? undefined
  const to = getRouteDoc(link.path, anchor)
  const text = anchor
    ? `${link.page_title ?? ''} › ${link.section_heading ?? ''}`
    : (link.page_title ?? '')
  return (
    <Link to={to} title={text} style={ELLIPSIS}>
      {text}
    </Link>
  )
}
