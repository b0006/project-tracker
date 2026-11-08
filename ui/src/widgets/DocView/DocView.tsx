import {
  Fragment,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type ReactNode,
} from 'react'
import {
  Alert,
  App,
  Breadcrumb,
  Button,
  Flex,
  Result,
  Skeleton,
  Tag,
  Tooltip,
  Typography,
  theme,
} from 'antd'
import { EditOutlined, LinkOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  adrNumber,
  breadcrumbLabels,
  DocStatusTag,
  LeadOnlyTag,
  RepoTag,
  useGetDocPageQuery,
  useListDocTreeQuery,
  type DocPage,
  type DocRef,
} from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { DocEditor } from '@/features/EditDoc'
import { getErrorCode } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteBoard, getRouteDoc, getRouteDocs, getRouteNewDoc } from '@/shared/const/router'
import { isReservedDocPath, isValidDocPath } from '@/shared/lib/docAnchor'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { Markdown } from '@/shared/ui/Markdown'
import { jumpToHeading } from './lib/outline'
import './DocView.css'

const { Text, Title } = Typography

/** Answers that mean "there is no page here for you" (D-19: a hidden page is a missing one). */
const NOT_FOUND_CODES = new Set(['not_found', 'invalid_doc_path'])

interface NotFoundProps {
  /** The path the reader asked for (the URL splat), shown as code; never a request path. */
  path: string
}

/**
 * The docs 404 (UI-SPEC "Page view", D-19): a missing page, a path that fails the path rule and a
 * lead-only page read by a member all look exactly the same, so nothing tells them apart. A
 * lead also gets **Create this page** for a valid path outside the repo roots (05-08).
 */
export const DocNotFound = ({ path }: NotFoundProps) => {
  const navigate = useNavigate()
  const isLead = useSelector(selectIsLead)
  const canCreate = isLead && isValidDocPath(path) && !isReservedDocPath(path)
  // Real links (open in a new tab works); a plain click navigates in the app.
  const inApp = (to: string) => (event: MouseEvent<HTMLElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return
    }
    event.preventDefault()
    navigate(to)
  }
  const newDoc = getRouteNewDoc({ path })
  return (
    <Result
      status="404"
      title="No page here"
      subTitle={
        <>
          There's no doc at <Text code>{`/docs/${path}`}</Text>. It may have moved, or the link has
          a typo.
        </>
      }
      style={{ paddingTop: 48 }}
      extra={
        <Flex gap={8} wrap justify="center">
          <Button type="primary" href={getRouteDocs()} onClick={inApp(getRouteDocs())}>
            Go to Docs
          </Button>
          {canCreate && (
            <Button href={newDoc} onClick={inApp(newDoc)}>
              Create this page
            </Button>
          )}
        </Flex>
      }
    />
  )
}

const ONE_LINE: CSSProperties = {
  display: 'inline-block',
  maxWidth: '100%',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  verticalAlign: 'bottom',
}

/** The board filtered to one label; encoded, so a label can never add query parameters (T-05-22).
 * The same route helper and `?label=` parameter as the Team page Specs panel. */
const boardForLabel = (label: string) => `${getRouteBoard()}?label=${encodeURIComponent(label)}`

/** An ADR link's text: `0016 Worker container and migrate one-shot` (React text, T-05-20). */
const adrText = (ref: DocRef) => {
  const number = adrNumber(ref.path)
  return number ? `${number} ${ref.title}` : ref.title
}

const AdrLink = ({ docRef }: { docRef: DocRef }) => (
  <Link to={getRouteDoc(docRef.path)}>{adrText(docRef)}</Link>
)

/**
 * Copy link after each h1-h4 (D-08, UI-SPEC Contract 5, U20): copies the absolute link with the
 * anchor percent-encoded (Cyrillic slugs survive any paste target) and sets the hash with
 * replaceState, so the address bar has it even when the clipboard is refused. No history entry.
 */
const CopyHeadingLink = ({ path, anchor, heading }: { path: string; anchor: string; heading: string }) => {
  const { message } = App.useApp()
  const copy = async () => {
    const route = getRouteDoc(path, anchor)
    window.history.replaceState(window.history.state, '', route.slice(route.indexOf('#')))
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${route}`)
      message.success('Link copied. Paste it into a ticket to link this section.')
    } catch {
      message.error("Couldn't copy the link. Copy it from the address bar instead.")
    }
  }
  return (
    <Tooltip title="Copy link">
      <Button
        className="doc-heading-link"
        type="text"
        size="small"
        icon={<LinkOutlined aria-hidden />}
        aria-label={`Copy link to ${heading}`}
        onClick={() => void copy()}
      />
    </Tooltip>
  )
}

/** The section a hash names, decoded (Cyrillic anchors arrive percent-encoded); null for no hash
 * or a malformed escape, which is ignored (Pitfall 10). */
const hashAnchor = (hash: string): string | null => {
  if (hash.length < 2) return null
  try {
    return decodeURIComponent(hash.slice(1))
  } catch {
    return null
  }
}

/**
 * The page chrome above the title (UI-SPEC Interaction Contract 3, "Page view"): Breadcrumb →
 * the superseded banner → the meta row (status, repo, Lead only, spec labels, who and when) → the
 * "Supersedes …" line. Every title, label and name is React text.
 */
interface DocMetaProps {
  page: DocPage
  /** A deep link named a section this page does not have (the notice joins the banners). */
  missingSection?: boolean
  onCloseMissing?: () => void
  /** The lead's page actions, right of the meta row (they wrap under it on narrow widths). */
  actions?: ReactNode
}

const DocMeta = ({ page, missingSection = false, onCloseMissing, actions }: DocMetaProps) => {
  const { token } = theme.useToken()
  // The tree is cached (the tree column reads the same query); labels fall back to the segments.
  const { data: tree } = useListDocTreeQuery()
  const crumbs = breadcrumbLabels(page.path, tree?.pages)
  const isAdr = page.kind === 'adr'
  const when = formatTimestamp(page.updated_at)
  // A repo page reads as synced; a team page names its version author (null is the repo, D-07).
  const metaText =
    page.source === 'repo'
      ? `Synced from the repo ${when}`
      : `Updated ${when} by ${page.author?.name ?? 'Repo'}`
  const small: CSSProperties = { fontSize: token.fontSizeSM }

  return (
    <Flex vertical gap={8} data-testid="doc-meta" style={{ marginBottom: 16, minWidth: 0 }}>
      {crumbs.length > 0 && (
        <Breadcrumb
          aria-label="Breadcrumb"
          separator="›"
          items={crumbs.map((label, i) => ({
            key: `${i}`,
            title: (
              <span title={label} style={ONE_LINE}>
                {label}
              </span>
            ),
          }))}
        />
      )}
      {missingSection && (
        <Alert
          type="info"
          showIcon
          closable
          onClose={onCloseMissing}
          title="That section isn't on this page anymore. It may have been renamed; the outline lists the current ones."
        />
      )}
      {isAdr && page.status === 'superseded' && page.superseded_by && (
        <Alert
          type="info"
          showIcon
          title={
            <>
              Superseded by <AdrLink docRef={page.superseded_by} />.
            </>
          }
        />
      )}
      <Flex wrap gap={8} align="center" justify="space-between" style={{ minWidth: 0 }}>
        <Flex wrap gap={4} align="center" style={{ minWidth: 0 }}>
          {isAdr && <DocStatusTag status={page.status} />}
          {page.source === 'repo' && <RepoTag />}
          {page.visibility === 'lead' && <LeadOnlyTag />}
          {page.spec_labels.map((label) => (
            <Link key={label} to={boardForLabel(label)}>
              <Tag style={{ marginInlineEnd: 0, cursor: 'pointer' }}>{label}</Tag>
            </Link>
          ))}
          <Text type="secondary" title={metaText} style={{ ...small, ...ONE_LINE }}>
            {metaText}
          </Text>
        </Flex>
        {actions && (
          <Flex gap={8} wrap>
            {actions}
          </Flex>
        )}
      </Flex>
      {isAdr && page.supersedes.length > 0 && (
        <Text type="secondary" style={small}>
          Supersedes{' '}
          {page.supersedes.map((ref, i) => (
            <Fragment key={ref.path}>
              {i > 0 && ', '}
              <AdrLink docRef={ref} />
            </Fragment>
          ))}
          .
        </Text>
      )}
    </Flex>
  )
}

interface Props {
  /** A valid doc path (`tracker/architecture`); the page checks the path rule before rendering. */
  path: string
}

/**
 * One doc page (D-16, D-17, UI-SPEC Interaction Contract 3): the body through the sanitised
 * Markdown in docs mode, so headings carry the server's section anchors as ids and `#42` stays
 * text, in a 760px reading column. Fresh on focus and on every visit: a teammate's MCP edit shows
 * when the tab regains focus.
 *
 * The title shows once (U10): a body that starts with an h1 has its title already; any other body
 * gets the page title above it in the same 24/600 h1 style, with no Copy link (it is not a
 * section) and no id. Titles render as React text, bodies only through the sanitised Markdown.
 */
export const DocView = ({ path }: Props) => {
  const { token } = theme.useToken()
  // `currentData`, not `data`: following a link to another page shows its skeleton, never the
  // page before it.
  const { currentData: page, error, isError, refetch } = useGetDocPageQuery(
    { path },
    { refetchOnFocus: true, refetchOnMountOrArgChange: true },
  )
  useDocumentTitle(page ? `${page.title} · Docs · ${APP_NAME}` : undefined)
  const { hash } = useLocation()
  const isLead = useSelector(selectIsLead)
  // The path being edited (so opening another page leaves the editor; D-05, Contract 8).
  const [editingPath, setEditingPath] = useState<string | null>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  // The notice a reader closed, per page and hash, so it stays closed until the link changes.
  const [closedFor, setClosedFor] = useState<string | null>(null)
  const pagePath = page?.path
  const anchor = hashAnchor(hash)
  // The server's sections are the page's anchors (the fixture test proves the body ids match).
  const missingSection =
    page !== undefined &&
    anchor !== null &&
    !page.sections.some((s) => s.anchor === anchor) &&
    closedFor !== `${page.path}${hash}`

  // After the body renders (and on every hash change): a deep link scrolls to its heading at
  // once, under the fixed header (scroll-margin-top), and focuses it; a page opened without a
  // hash focuses its title, so screen readers start at the content (U34).
  useEffect(() => {
    const content = contentRef.current
    if (!pagePath || !content) return
    if (hash.length > 1) {
      const target = hashAnchor(hash)
      if (target !== null) jumpToHeading(target, content)
      return
    }
    content.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
  }, [hash, pagePath])

  if (isError && NOT_FOUND_CODES.has(getErrorCode(error) ?? '')) {
    return <DocNotFound path={path} />
  }

  const editing = page !== undefined && editingPath === page.path && page.source === 'team'
  // Lead-only page actions (UI-SPEC "Page view"): Edit on a team page; repo pages change through
  // pull requests. History and Archive join in 05-09 / 05-10.
  const actions =
    isLead && page?.source === 'team' ? (
      <Button
        size="small"
        icon={<EditOutlined aria-hidden />}
        onClick={() => setEditingPath(page.path)}
      >
        Edit
      </Button>
    ) : undefined

  let content
  if (page && editing) {
    // The editor replaces the page in the content column; the tree stays (U12). A save already
    // put the new version in the cache, so the view shows it at once.
    content = (
      <DocEditor
        key={page.id}
        mode="edit"
        page={page}
        onDone={() => setEditingPath(null)}
        onCancel={() => setEditingPath(null)}
      />
    )
  } else if (page) {
    const hasOwnTitle = page.body_md.trimStart().startsWith('# ')
    content = (
      <>
        <DocMeta
          page={page}
          actions={actions}
          missingSection={missingSection}
          onCloseMissing={() => setClosedFor(`${page.path}${hash}`)}
        />
        {!hasOwnTitle && (
          <Title
            level={1}
            tabIndex={-1}
            style={{ fontSize: token.fontSizeHeading3, lineHeight: 1.3333, margin: '0 0 16px' }}
          >
            {page.title}
          </Title>
        )}
        <Markdown
          headingIds
          ticketHashRefs={false}
          renderHeadingLink={(headingAnchor, text) => (
            <CopyHeadingLink path={page.path} anchor={headingAnchor} heading={text} />
          )}
        >
          {page.body_md}
        </Markdown>
      </>
    )
  } else if (isError) {
    content = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load this page."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload page</Button>}
      />
    )
  } else {
    content = <Skeleton active title paragraph={{ rows: 8 }} />
  }

  return (
    <div ref={contentRef} style={{ maxWidth: 760, minWidth: 0 }}>
      {content}
    </div>
  )
}
