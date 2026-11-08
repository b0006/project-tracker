import type { ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'
import { formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
import { hastText, rehypeHeadingIds } from './rehypeHeadingIds'

interface Props {
  children: string
  /** Docs mode: h1-h6 get the server's anchors as ids (set after sanitising), h1-h4 a link slot. */
  headingIds?: boolean
  /** Rendered after each h1-h4's text in docs mode (the Copy link button, from a higher layer). */
  renderHeadingLink?: (anchor: string, text: string) => ReactNode
  /** `#42` autolinks to UL-42 (default). Docs mode passes false: `#` numbers are common there. */
  ticketHashRefs?: boolean
}

const HEADING_TAGS = ['h1', 'h2', 'h3', 'h4'] as const

/**
 * Renders markdown. Autolinks `UL-42`, `ul-42` and `#42` ticket refs to their detail pages.
 * Paragraphs get wrapped so that raw ref tokens resolve to React Router Links instead of text.
 */
export const Markdown = ({ children, headingIds = false, renderHeadingLink }: Props) => {
  if (!children) return <span style={{ color: '#999' }}>—</span>

  const headings: Components = {}
  if (headingIds) {
    for (const Tag of HEADING_TAGS) {
      headings[Tag] = ({ node, id, children: inner }) => (
        <Tag id={id} tabIndex={-1}>
          {inner}
          {id !== undefined && renderHeadingLink?.(id, node ? hastText(node) : '')}
        </Tag>
      )
    }
  }

  return (
    <div className="markdown-body" style={{ lineHeight: 1.6 }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={headingIds ? [rehypeSanitize, rehypeHeadingIds] : [rehypeSanitize]}
        components={{
          ...headings,
          img: ({ ...p }) => (
            <img {...p} style={{ maxWidth: '100%', borderRadius: 4 }} alt={p.alt ?? ''} />
          ),
          a: ({ href, children, ...p }) => (
            <a href={href} target="_blank" rel="noreferrer" {...p}>{children}</a>
          ),
          p: ({ children }) => <p style={{ margin: '0 0 8px 0' }}>{autolinkTickets(children)}</p>,
          li: ({ children }) => <li>{autolinkTickets(children)}</li>,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}

/**
 * Walks the React children produced by react-markdown and, in any string leaf,
 * replaces tokens like `#42` or `ul-42` with <Link to="/tickets/UL-42">UL-42</Link> (D-27).
 */
function autolinkTickets(children: React.ReactNode): React.ReactNode {
  if (typeof children === 'string') return replaceTicketRefs(children)
  if (Array.isArray(children)) return children.map((c, i) => (
    <span key={i}>{typeof c === 'string' ? replaceTicketRefs(c) : c}</span>
  ))
  return children
}

// A standalone `UL-n` or `#n`: no letter, digit, `_`, `#` or `-` right before it (so `abc#42` and
// `XUL-42` stay text) and no word character right after it (so `UL-42x` stays text). The number
// must also pass parseTicketRef, so `#0` and over-long ids are not links.
const TICKET_RE = /(?<![\w#-])(?:UL-|#)([0-9]+)(?!\w)/gi

function replaceTicketRefs(text: string): React.ReactNode {
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(TICKET_RE)) {
    const idx = m.index ?? 0
    const id = parseTicketRef(m[1])
    if (id === null) continue
    if (idx > last) parts.push(text.slice(last, idx))
    parts.push(
      <Link key={`${idx}-${id}`} to={getRouteTicket(id)}>
        {formatTicketKey(id)}
      </Link>
    )
    last = idx + m[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}
