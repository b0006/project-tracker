import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'

interface Props {
  children: string
}

/**
 * Renders markdown. Autolinks `#42` ticket refs to their detail pages.
 * Paragraphs get wrapped so that raw `#42` tokens resolve to React Router Links instead of text.
 */
export const Markdown = ({ children }: Props) => {
  if (!children) return <span style={{ color: '#999' }}>—</span>

  return (
    <div className="markdown-body" style={{ lineHeight: 1.6 }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeSanitize]}
        components={{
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
 * replaces tokens like `#42` with <Link to="/tickets/42">#42</Link>.
 */
function autolinkTickets(children: React.ReactNode): React.ReactNode {
  if (typeof children === 'string') return replaceTicketRefs(children)
  if (Array.isArray(children)) return children.map((c, i) => (
    <span key={i}>{typeof c === 'string' ? replaceTicketRefs(c) : c}</span>
  ))
  return children
}

const TICKET_RE = /#(\d+)/g

function replaceTicketRefs(text: string): React.ReactNode {
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(TICKET_RE)) {
    const idx = m.index ?? 0
    if (idx > last) parts.push(text.slice(last, idx))
    const id = Number(m[1])
    parts.push(
      <Link key={`${idx}-${id}`} to={getRouteTicket(id)}>
        #{id}
      </Link>
    )
    last = idx + m[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}
