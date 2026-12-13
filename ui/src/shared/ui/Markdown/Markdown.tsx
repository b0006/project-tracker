import { createContext, useContext, useId, useMemo, type CSSProperties, type JSX, type ReactNode } from 'react'
import ReactMarkdown, { type Components, type ExtraProps, type Options } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import { Link } from 'react-router-dom'
import { theme } from 'antd'
import { attachmentPath } from '@/shared/api'
import { getRouteTicket, RoutePaths } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
import { AttachmentImage, AttachmentLink } from './AttachmentFile'
import { CLOBBER_PREFIX, FOOTNOTE_LABEL_ID, footnotePrefix } from './footnoteIds'
import { MermaidBlock } from './MermaidBlock'
import { hastText, rehypeHeadingIds } from './rehypeHeadingIds'
import './Markdown.css'

interface Props {
  children: string
  /** Docs mode: h1-h6 get the server's anchors as ids (set after sanitising), h1-h4 a link slot,
   * and the docs typography (headings on the four app sizes, code, tables, blockquotes). */
  headingIds?: boolean
  /** Rendered after each h1-h4's text in docs mode (the Copy link button, from a higher layer). */
  renderHeadingLink?: (anchor: string, text: string) => ReactNode
  /** `#42` autolinks to UL-42 (default). Docs mode passes false: `#` numbers are common there. */
  ticketHashRefs?: boolean
  /** When given, only a ticket ref whose id is in the set becomes a link; any other stays plain
   * text (D-09: a daily links only the keys the server resolved, so a deleted ticket's key is
   * text). Pass a memoised set: it is part of the context value. Absent: every ref links. */
  linkableTicketIds?: ReadonlySet<number>
}

type Token = ReturnType<typeof theme.useToken>['token']

type HeadingTag = 'h1' | 'h2' | 'h3' | 'h4'
const SCHEME = /^[a-z][a-z\d+.-]*:/i
const HTTP = /^https?:/i
const MAILTO = /^mailto:/i
const NEW_TAB = { target: '_blank', rel: 'noopener noreferrer' } as const

// The first path segment of every app route (`docs`, `tickets`, `board`, ...): only these paths are
// router links, matched case-insensitively as the router matches them (`/Docs/x`, R2 IN-05). Server
// paths on this origin (`/mcp`, `/healthz`) and anything else stay plain same-tab links, never the
// catch-all (CR-01); an attachment (`/api/v1/attachments/5`) is fetched with the token (R2 WR-01).
const APP_SEGMENTS = new Set(
  Object.values(RoutePaths)
    .map((route) => route.split('/')[1])
    .filter(Boolean),
)

const isAppRoute = (path: string): boolean => {
  const segment = /^\/([^/?#]*)/.exec(path)?.[1] ?? ''
  return segment === '' || APP_SEGMENTS.has(segment.toLowerCase())
}

/** Where a link goes: an app route (router link), another path on this origin (plain link), an
 * in-page `#anchor`, or off-site (new tab). null: no link at all, only its text. */
type LinkTarget = { kind: 'route' | 'server' | 'hash' | 'external'; href: string }

/** The path, search and hash of a URL on this origin; null for another origin, or for a path that
 * starts with `//` or `/\`, which a browser or the router reads as another host (WR-01). */
const sameOriginPath = (url: URL): string | null => {
  if (url.origin !== window.location.origin) return null
  const path = `${url.pathname}${url.search}${url.hash}`
  return path.startsWith('//') || path.startsWith('/\\') ? null : path
}

const onThisOrigin = (url: URL): LinkTarget | null => {
  const path = sameOriginPath(url)
  if (path === null) return null
  return { kind: isAppRoute(path) ? 'route' : 'server', href: path }
}

/**
 * The target of a markdown href (D-09, D-17, U29). An absolute http(s) URL on exactly this
 * window's origin and every relative reference (`/docs/x`, `../guides/x`, `?a=1`), resolved against
 * the current page as a browser would, become paths on this origin; a protocol-relative `//host`
 * is refused. Other http(s) URLs and mailto open in a new tab; any other scheme is no link.
 */
const linkTarget = (href: string): LinkTarget | null => {
  if (href.startsWith('#')) return { kind: 'hash', href }
  if (href.startsWith('//') || href.startsWith('/\\') || href.startsWith('\\')) return null
  try {
    if (SCHEME.test(href)) {
      if (MAILTO.test(href)) return { kind: 'external', href }
      if (!HTTP.test(href)) return null
      const url = new URL(href)
      if (url.origin !== window.location.origin) return { kind: 'external', href }
      return onThisOrigin(url)
    }
    return onThisOrigin(new URL(href, window.location.href))
  } catch {
    return null
  }
}

const hostOf = (href: string): string => {
  try {
    return new URL(href).host || href
  } catch {
    return href
  }
}

const headingStyles = (token: Token): Record<HeadingTag, CSSProperties> => {
  const base: CSSProperties = { fontWeight: 600, scrollMarginTop: 80 }
  return {
    h1: { ...base, fontSize: token.fontSizeHeading3, lineHeight: 1.3333, margin: '0 0 16px' },
    h2: {
      ...base,
      fontSize: token.fontSizeLG,
      lineHeight: 1.5,
      margin: '32px 0 8px',
      paddingBottom: 8,
      borderBottom: `1px solid ${token.colorBorderSecondary}`,
    },
    h3: { ...base, fontSize: token.fontSize, margin: '24px 0 8px' },
    h4: { ...base, fontSize: token.fontSize, margin: '16px 0 8px', color: token.colorTextSecondary },
  }
}

interface MdContextValue {
  token: Token
  docs: boolean
  ticketRe: RegExp
  linkableTicketIds?: ReadonlySet<number>
  headingStyle: ReturnType<typeof headingStyles>
  renderHeadingLink?: (anchor: string, text: string) => ReactNode
  /** This instance's footnotes label id (remark-rehype gives every instance the same one). */
  footnoteLabelId: string
}

// What the module-level components below read. Passing it through context (not closures built in
// render) keeps every component identity stable, so a re-render (a refetch on focus, a new
// `renderHeadingLink`) updates headings and their Copy link in place instead of remounting them,
// and focus on a heading or its button survives (WR-03).
const MdContext = createContext<MdContextValue | null>(null)

// True inside a link: an external image there renders as text, never a link inside a link (WR-04).
const InLinkContext = createContext(false)

const useMd = (): MdContextValue => {
  const value = useContext(MdContext)
  if (!value) throw new Error('Markdown components render only inside <Markdown>')
  return value
}

type Props_<T extends keyof JSX.IntrinsicElements> = JSX.IntrinsicElements[T] & ExtraProps

/** The element's own props, without react-markdown's hast `node` (never a DOM attribute). */
const domProps = <T extends ExtraProps>(props: T): Omit<T, 'node'> => {
  const copy = { ...props }
  delete copy.node
  return copy
}

const MdImg = ({ src, alt }: Props_<'img'>) => {
  const inLink = useContext(InLinkContext)
  const { t } = useLanguageContext()
  const url = typeof src === 'string' ? src : ''
  const target = url ? linkTarget(url) : null
  const file = target?.kind === 'server' ? attachmentPath(target.href) : null
  if (file) return <AttachmentImage path={file} alt={alt} inLink={inLink} />
  // A relative src (`img.png`) resolves against whatever page shows the markdown, so it never
  // names a real file (the SPA answers index.html): its alt text instead (R2 IN-05).
  const rooted = url.startsWith('/') || SCHEME.test(url)
  if (rooted && target && (target.kind === 'route' || target.kind === 'server')) {
    return <img src={target.href} alt={alt ?? ''} style={{ maxWidth: '100%', borderRadius: 4 }} />
  }
  if (target?.kind === 'external' && HTTP.test(url)) {
    const label = t('markdown.imageLinkLabel', { name: alt || hostOf(url) })
    if (inLink) return <>{label}</>
    return (
      <a href={url} {...NEW_TAB}>
        {label}
      </a>
    )
  }
  return alt ? <>{alt}</> : null
}

// The sanitiser prefixes every generated id (and aria-describedby) with CLOBBER_PREFIX; footnote
// hrefs are generated too, so they get the same prefix to keep pointing at their targets.
const isFootnoteLink = (props: Record<string, unknown>) =>
  'data-footnote-ref' in props || 'data-footnote-backref' in props

// Everything else the sanitiser kept (`id`, `className`, `aria-*`, `data-footnote-*`) is passed
// through, so footnote references and back-references keep their ids and targets (WR-09).
const MdLink = (props: Props_<'a'>) => {
  const { footnoteLabelId } = useMd()
  const { href, children, ...rest } = domProps(props)
  if (rest['aria-describedby'] === FOOTNOTE_LABEL_ID) rest['aria-describedby'] = footnoteLabelId
  const footnoteHref =
    href?.startsWith('#') && isFootnoteLink(rest) ? `#${CLOBBER_PREFIX}${href.slice(1)}` : href
  const target = footnoteHref ? linkTarget(footnoteHref) : null
  if (!target) return <>{children}</>
  const inner = <InLinkContext.Provider value>{children}</InLinkContext.Provider>
  if (target.kind === 'route') {
    return (
      <Link {...rest} to={target.href}>
        {inner}
      </Link>
    )
  }
  const file = target.kind === 'server' ? attachmentPath(target.href) : null
  if (file) {
    return (
      <AttachmentLink {...rest} href={file}>
        {inner}
      </AttachmentLink>
    )
  }
  return (
    <a {...rest} href={target.href} {...(target.kind === 'external' && NEW_TAB)}>
      {inner}
    </a>
  )
}

const MdParagraph = ({ children: inner }: Props_<'p'>) => {
  const { ticketRe, linkableTicketIds } = useMd()
  return (
    <p style={{ margin: '0 0 8px 0', overflowWrap: 'anywhere' }}>
      {autolinkTickets(inner, ticketRe, linkableTicketIds)}
    </p>
  )
}

const MdListItem = ({ id, className, children: inner }: Props_<'li'>) => {
  const { ticketRe, linkableTicketIds } = useMd()
  // `id` is a footnote definition's target; `className` marks task list items.
  return (
    <li id={id} className={className} style={{ overflowWrap: 'anywhere' }}>
      {autolinkTickets(inner, ticketRe, linkableTicketIds)}
    </li>
  )
}

/**
 * The text of a ` ```mermaid ` fence (the info string in any letter case), or null for any other
 * block. Read at the `pre`, so inline code is never a diagram and the fallback is the plain `pre`.
 */
const mermaidSource = (node: Props_<'pre'>['node']): string | null => {
  const code = node?.children.find((child) => child.type === 'element' && child.tagName === 'code')
  if (!code || code.type !== 'element') return null
  const cls = code.properties?.className
  const isMermaid =
    Array.isArray(cls) && cls.some((c) => String(c).toLowerCase() === 'language-mermaid')
  return isMermaid ? hastText(code) : null
}

// Every mode (docs, tickets, comments, dailies, agendas) draws a mermaid fence the same way (D-13).
const MdPre = ({ node, children: inner }: Props_<'pre'>) => {
  const { token, docs } = useMd()
  const source = mermaidSource(node)
  const pre = (
    <pre
      style={{
        overflowX: 'auto',
        maxWidth: '100%',
        ...(docs && {
          fontFamily: token.fontFamilyCode,
          fontSize: token.fontSizeSM,
          lineHeight: 1.6667,
          background: token.colorFillTertiary,
          border: `1px solid ${token.colorBorderSecondary}`,
          borderRadius: token.borderRadiusSM,
          padding: 16,
          margin: '0 0 8px',
        }),
      }}
    >
      {inner}
    </pre>
  )
  return source === null ? pre : <MermaidBlock source={source} fallback={pre} />
}

const MdTable = ({ children: inner }: Props_<'table'>) => {
  const { docs } = useMd()
  return (
    <div style={{ overflowX: 'auto', maxWidth: '100%', margin: '0 0 8px' }}>
      <table
        className={docs ? 'doc-table' : undefined}
        style={docs ? { borderCollapse: 'collapse', overflowWrap: 'break-word' } : undefined}
      >
        {inner}
      </table>
    </div>
  )
}

/** Outside docs mode only the footnotes label needs a change: hidden, as on GitHub. */
const BaseH2 = (props: Props_<'h2'>) => {
  const { footnoteLabelId } = useMd()
  const { style, ...rest } = domProps(props)
  if (!isScreenReaderOnly(rest.className)) return <h2 {...rest} style={style} />
  return <h2 {...rest} id={labelId(rest.id, footnoteLabelId)} style={VISUALLY_HIDDEN} />
}

/** The footnotes label's id, made this instance's own (R2 IN-02). */
const labelId = (id: string | undefined, own: string) => (id === FOOTNOTE_LABEL_ID ? own : id)

const BASE_COMPONENTS: Components = {
  img: MdImg,
  h2: BaseH2,
  a: MdLink,
  p: MdParagraph,
  li: MdListItem,
  pre: MdPre,
  table: MdTable,
}

// remark-gfm's screen-reader-only "Footnotes" label: hidden, as on GitHub, never a docs section.
const VISUALLY_HIDDEN: CSSProperties = {
  position: 'absolute',
  width: 1,
  height: 1,
  padding: 0,
  margin: -1,
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
}

const isScreenReaderOnly = (className: unknown) =>
  typeof className === 'string' && className.split(/\s+/).includes('sr-only')

/** A docs-mode h1-h4: the server's anchor as its id, focusable for deep links, the link slot. */
const docHeading = (Tag: HeadingTag) =>
  function DocHeading({ node, id, className, children: inner }: Props_<typeof Tag>) {
    const { headingStyle, renderHeadingLink, footnoteLabelId } = useMd()
    if (isScreenReaderOnly(className)) {
      return (
        <Tag id={labelId(id, footnoteLabelId)} className={className} style={VISUALLY_HIDDEN}>
          {inner}
        </Tag>
      )
    }
    return (
      <Tag id={id} className={className} tabIndex={-1} style={headingStyle[Tag]}>
        {inner}
        {id ? renderHeadingLink?.(id, node ? hastText(node) : '') : null}
      </Tag>
    )
  }

/** A docs-mode h5/h6: an anchor and focusable (a deep link can land there), no link slot. */
const minorHeading = (Tag: 'h5' | 'h6') =>
  function MinorHeading({ id, className, children: inner }: Props_<typeof Tag>) {
    return (
      <Tag id={id} className={className} tabIndex={-1} style={{ scrollMarginTop: 80 }}>
        {inner}
      </Tag>
    )
  }

const cellStyle = (token: Token): CSSProperties => ({
  border: `1px solid ${token.colorBorderSecondary}`,
  padding: '6px 12px',
  verticalAlign: 'top',
  // The body wraps `anywhere`, which lets a table shrink a column to one letter (its min-content
  // width). `break-word` still breaks a long word, but only once the column can't grow.
  overflowWrap: 'break-word',
})

const DocTh = ({ children: inner, style }: Props_<'th'>) => {
  const { token } = useMd()
  return (
    <th
      style={{
        textAlign: 'left',
        ...style,
        ...cellStyle(token),
        background: token.colorFillTertiary,
        fontWeight: 600,
        whiteSpace: 'nowrap',
      }}
    >
      {inner}
    </th>
  )
}

const DocTd = ({ children: inner, style }: Props_<'td'>) => {
  const { token } = useMd()
  return <td style={{ ...style, ...cellStyle(token) }}>{inner}</td>
}

const DocStrong = ({ children: inner }: Props_<'strong'>) => (
  <strong style={{ fontWeight: 600 }}>{inner}</strong>
)

const DocBlockquote = ({ children: inner }: Props_<'blockquote'>) => {
  const { token } = useMd()
  return (
    <blockquote
      style={{
        margin: '0 0 8px',
        padding: '0 0 0 12px',
        borderLeft: `4px solid ${token.colorBorder}`,
        color: token.colorTextSecondary,
      }}
    >
      {inner}
    </blockquote>
  )
}

const DOCS_COMPONENTS: Components = {
  ...BASE_COMPONENTS,
  h1: docHeading('h1'),
  h2: docHeading('h2'),
  h3: docHeading('h3'),
  h4: docHeading('h4'),
  h5: minorHeading('h5'),
  h6: minorHeading('h6'),
  th: DocTh,
  td: DocTd,
  strong: DocStrong,
  blockquote: DocBlockquote,
}

type PluggableList = NonNullable<Options['rehypePlugins']>

const BASE_REHYPE: PluggableList = [rehypeSanitize]
const DOCS_REHYPE: PluggableList = [rehypeSanitize, rehypeHeadingIds]
const REMARK: PluggableList = [remarkGfm]
// remark-rehype's own prefix is only the instance's footnote prefix: rehype-sanitize adds
// `user-content-` to every generated id itself, and with both the default `user-content-` came out
// twice and no footnote link had a target (WR-09).

/**
 * Renders markdown, sanitised by rehype-sanitize (no raw HTML). Autolinks `UL-42`, `ul-42` and
 * (unless `ticketHashRefs` is false) `#42` ticket refs to their detail pages. Links to an app route
 * open in the same tab as router links; attachment links and images load with the access token
 * (an image opens in a new tab, another file downloads); other paths on this origin (`/api`,
 * `/mcp`) are plain same-tab links, other http(s) and mailto links open in a new tab; external
 * images render as links because the CSP allows only same-origin images. Wide code blocks and
 * tables scroll inside their own box. With `linkableTicketIds`, only the refs in that set link.
 */
export const Markdown = ({
  children,
  headingIds = false,
  renderHeadingLink,
  ticketHashRefs = true,
  linkableTicketIds,
}: Props) => {
  const { token } = theme.useToken()
  const ticketRe = ticketHashRefs ? TICKET_RE : TICKET_KEY_RE
  const instanceId = useId()
  const prefix = footnotePrefix(headingIds, instanceId)
  const remarkRehype = useMemo<Options['remarkRehypeOptions']>(
    () => ({ clobberPrefix: prefix }),
    [prefix],
  )
  const ctx = useMemo<MdContextValue>(
    () => ({
      token,
      docs: headingIds,
      ticketRe,
      linkableTicketIds,
      headingStyle: headingStyles(token),
      renderHeadingLink,
      footnoteLabelId: `${CLOBBER_PREFIX}${prefix}footnote-label`,
    }),
    [token, headingIds, ticketRe, linkableTicketIds, renderHeadingLink, prefix],
  )
  if (!children) return <span style={{ color: token.colorTextTertiary }}>—</span>

  return (
    <div
      className={headingIds ? 'markdown-body markdown-docs' : 'markdown-body'}
      style={{ lineHeight: 1.6, overflowWrap: 'anywhere' }}
    >
      <MdContext.Provider value={ctx}>
        <ReactMarkdown
          remarkPlugins={REMARK}
          remarkRehypeOptions={remarkRehype}
          rehypePlugins={headingIds ? DOCS_REHYPE : BASE_REHYPE}
          components={headingIds ? DOCS_COMPONENTS : BASE_COMPONENTS}
        >
          {children}
        </ReactMarkdown>
      </MdContext.Provider>
    </div>
  )
}

/**
 * Walks the React children produced by react-markdown and, in any string leaf,
 * replaces tokens like `#42` or `ul-42` with <Link to="/tickets/UL-42">UL-42</Link> (D-27).
 */
function autolinkTickets(
  children: React.ReactNode,
  re: RegExp,
  linkable?: ReadonlySet<number>,
): React.ReactNode {
  if (typeof children === 'string') return replaceTicketRefs(children, re, linkable)
  if (Array.isArray(children)) return children.map((c, i) => (
    <span key={i}>{typeof c === 'string' ? replaceTicketRefs(c, re, linkable) : c}</span>
  ))
  return children
}

// A standalone `UL-n` or `#n`: no letter, digit, `_`, `#` or `-` right before it (so `abc#42` and
// `XUL-42` stay text) and no word character right after it (so `UL-42x` stays text). The number
// must also pass parseTicketRef, so `#0` and over-long ids are not links.
const TICKET_RE = /(?<![\w#-])(?:UL-|#)([0-9]+)(?!\w)/gi
// Docs mode (`ticketHashRefs` false): only the unambiguous `UL-n` form (UI-SPEC U21).
const TICKET_KEY_RE = /(?<![\w#-])UL-([0-9]+)(?!\w)/gi

// With `linkable`, a ref whose id is not in it stays plain text (D-09, `linkableTicketIds`).
function replaceTicketRefs(
  text: string,
  re: RegExp,
  linkable?: ReadonlySet<number>,
): React.ReactNode {
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(re)) {
    const idx = m.index ?? 0
    const id = parseTicketRef(m[1])
    if (id === null || (linkable && !linkable.has(id))) continue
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
