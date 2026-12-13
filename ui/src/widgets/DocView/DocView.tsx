import {
  Fragment,
  useCallback,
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
import { EditOutlined, HistoryOutlined, LinkOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link, useLocation, useNavigate, useNavigationType } from 'react-router-dom'
import {
  adrNumber,
  breadcrumbLabels,
  DocStatusTag,
  GeneratedTag,
  isDeprecatedPath,
  LeadOnlyTag,
  RepoTag,
  useGetDocPageQuery,
  useGetDocVersionQuery,
  useListDocTreeQuery,
  type DocPage,
  type DocRef,
  type DocVersion,
} from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { DocHistoryDrawer, VersionBanner } from '@/features/DocHistory'
import { ArchiveMenu, DocEditor, UnarchiveButton } from '@/features/EditDoc'
import { getErrorCode } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteBoard, getRouteDoc, getRouteDocs, getRouteNewDoc } from '@/shared/const/router'
import { isReservedDocPath, isValidDocPath } from '@/shared/lib/docAnchor'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import { isFootnoteAnchor, Markdown } from '@/shared/ui/Markdown'
import { CommentsSection } from './CommentsSection'
import { LinkedFromSection } from './LinkedFromSection'
import { jumpToHeading, replaceHash } from './lib/outline'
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
  const { t } = useLanguageContext()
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
      title={t('docs.noPage')}
      subTitle={
        <>
          {t('docs.noPageBefore')}
          <Text code style={{ overflowWrap: 'anywhere' }}>{`/docs/${path}`}</Text>
          {t('docs.noPageAfter')}
        </>
      }
      style={{ paddingTop: 48 }}
      extra={
        <Flex gap={8} wrap justify="center">
          <Button type="primary" href={getRouteDocs()} onClick={inApp(getRouteDocs())}>
            {t('docs.goToDocs')}
          </Button>
          {canCreate && (
            <Button href={newDoc} onClick={inApp(newDoc)}>
              {t('docs.createThisPage')}
            </Button>
          )}
        </Flex>
      }
    />
  )
}

// An h1 on the body's first non-blank line, up to three spaces in as in CommonMark (four make it
// a code block): ATX (`# Title`, `#\tTitle`, a bare `#`, also with lines after it) or setext
// (`Title` over `===`). A fenced `# not a heading` starts with the fence, so it never counts, and
// a fence opener over `===` is no setext title either (R2 IN-07).
const LEADING_H1 = /^ {0,3}(?:#(?:[ \t]|\n|$)|(?!```|~~~)[^\s][^\n]*\n {0,3}=+[ \t]*(?:\n|$))/

/** Whether the body opens with its own h1 (U10: the title shows once; IN-03). CRLF line ends
 * count as LF, as the markdown parser reads them (R2 IN-07). */
const startsWithOwnTitle = (body: string): boolean =>
  LEADING_H1.test(body.replace(/\r\n?/g, '\n').replace(/^(?:[ \t]*\n)+/, ''))

/** `?version=n` for a version the page does not have (UI-SPEC "Viewing an old version"). */
const VersionNotFound = ({ path, version }: { path: string; version: number }) => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Result
      status="404"
      title={t('docs.noPage')}
      subTitle={t('docs.noVersionSub', { version })}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteDoc(path))}>
          {t('docs.goToCurrentVersion')}
        </Button>
      }
    />
  )
}

/**
 * The page as that version had it (U24): title, body, sections, status, superseded-by, labels,
 * visibility, author and time come from the version; everything else (path, kind, source,
 * supersedes, archived) stays the page's.
 */
const pageAtVersion = (page: DocPage, version: DocVersion): DocPage => ({
  ...page,
  title: version.title,
  body_md: version.body_md,
  sections: version.sections,
  status: version.status,
  superseded_by: version.superseded_by,
  spec_labels: version.spec_labels,
  visibility: version.visibility,
  author: version.author,
  updated_at: version.created_at,
  version: version.version,
})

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
  const { t } = useLanguageContext()
  const copy = async () => {
    const route = getRouteDoc(path, anchor)
    if (anchor) replaceHash(anchor)
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${route}`)
      message.success(t('docs.linkCopied'))
    } catch {
      message.error(t('docs.linkCopyFailed'))
    }
  }
  return (
    <Tooltip title={t('docs.copyLink')}>
      <Button
        className="doc-heading-link"
        type="text"
        size="small"
        icon={<LinkOutlined aria-hidden />}
        aria-label={t('docs.copyLinkAria', { heading })}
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
 * The hash the address bar shows: the router's after every navigation, then whatever the outline
 * or a Copy link put there with replaceState (announced by a `hashchange` event, which a native
 * `#anchor` click also fires). The router alone would keep the old hash (WR-07).
 */
const useLiveHash = (routerHash: string, navKey: string): string => {
  const [live, setLive] = useState({ navKey, hash: routerHash })
  // A navigation resets it to the router's hash (adjusting state during render).
  if (live.navKey !== navKey) setLive({ navKey, hash: routerHash })
  useEffect(() => {
    const onHashChange = () => setLive((s) => ({ ...s, hash: window.location.hash }))
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])
  return live.navKey === navKey ? live.hash : routerHash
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
  /** The archived and version banners: after the Breadcrumb, before the missing-section notice
   * (Contract 3 order: archived / version / missing section / superseded). */
  banners?: ReactNode
}

const DocMeta = ({
  page,
  missingSection = false,
  onCloseMissing,
  actions,
  banners,
}: DocMetaProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  // The tree is cached (the tree column reads the same query); labels fall back to the segments.
  const { data: tree } = useListDocTreeQuery()
  const crumbs = breadcrumbLabels(page.path, tree?.pages, language)
  const isAdr = page.kind === 'adr'
  const when = formatTimestamp(page.updated_at, undefined, undefined, language)
  // A repo page reads as synced, a generated page as generated from the product's schema (Phase
  // 11, D-10); a team page names its version author (null is the repo, D-07). `Repo` is the
  // author's label, not UI copy, so it stays verbatim in every language.
  const metaText =
    page.source === 'repo'
      ? t('docs.syncedMeta', { time: when })
      : page.source === 'generated'
        ? t('docs.generatedMeta', { time: when })
        : t('docs.updatedMeta', { time: when, name: page.author?.name ?? 'Repo' })
  const small: CSSProperties = { fontSize: token.fontSizeSM }

  return (
    <Flex vertical gap={8} data-testid="doc-meta" style={{ marginBottom: 16, minWidth: 0 }}>
      {crumbs.length > 0 && (
        <Breadcrumb
          aria-label={t('docs.breadcrumb')}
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
      {banners}
      {missingSection && (
        <Alert
          type="info"
          showIcon
          closable
          onClose={onCloseMissing}
          title={t('docs.missingSection')}
        />
      )}
      {isDeprecatedPath(page.path) && (
        <Alert type="warning" showIcon title={t('docs.deprecatedBanner')} />
      )}
      {isAdr && page.status === 'superseded' && page.superseded_by && (
        <Alert
          type="info"
          showIcon
          title={
            <>
              {t('docs.supersededBy')}{' '}
              <AdrLink docRef={page.superseded_by} />.
            </>
          }
        />
      )}
      <Flex wrap gap={8} align="center" justify="space-between" style={{ minWidth: 0 }}>
        <Flex wrap gap={4} align="center" style={{ minWidth: 0 }}>
          {isAdr && <DocStatusTag status={page.status} />}
          {page.source === 'repo' && <RepoTag />}
          {page.source === 'generated' && <GeneratedTag />}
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
          {t('docs.supersedes')}{' '}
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
  /** `?version=n` (lead only, U23): show that old version with its banner instead of the current
   * text. Ignored for members. */
  version?: number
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
export const DocView = ({ path, version }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  // `currentData`, not `data`: following a link to another page shows its skeleton, never the
  // page before it.
  const { currentData: page, error, isError, refetch } = useGetDocPageQuery(
    { path },
    { refetchOnFocus: true, refetchOnMountOrArgChange: true },
  )
  useDocumentTitle(page ? `${page.title} · ${t('docs.title')} · ${APP_NAME}` : undefined)
  const { hash, key: navKey } = useLocation()
  // POP is Back, Forward or a reload: the browser puts the reader where they were (R2 WR-02).
  const isPop = useNavigationType() === 'POP'
  const isLead = useSelector(selectIsLead)
  // History and old versions are the lead's (D-16): a member's `?version=` shows the current page.
  const shownVersion = isLead ? version : undefined
  const viewingVersion = shownVersion !== undefined
  const {
    currentData: versionData,
    error: versionError,
    isError: versionIsError,
    refetch: refetchVersion,
  } = useGetDocVersionQuery(
    { pageId: page?.id ?? 0, version: shownVersion ?? 0 },
    { skip: !page || !viewingVersion, refetchOnMountOrArgChange: true },
  )
  // What the reader sees: the page, or the page as the version had it.
  const shown = page && viewingVersion && versionData ? pageAtVersion(page, versionData) : page
  const [historyOpen, setHistoryOpen] = useState(false)
  // The path being edited (so opening another page leaves the editor; D-05, Contract 8).
  const [editingPath, setEditingPath] = useState<string | null>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  // Closing the editor (Stop editing, No changes to save, a save) puts focus back on Edit, which
  // mounts again with the page view; otherwise it would fall to the body (IN-06).
  const refocusEdit = useRef(false)
  const closeEditor = () => {
    refocusEdit.current = true
    setEditingPath(null)
  }
  const editButtonRef = (button: HTMLButtonElement | null) => {
    if (button && refocusEdit.current) {
      refocusEdit.current = false
      button.focus()
    }
  }
  // The notice a reader closed, per page and hash, so it stays closed until the link changes.
  const [closedFor, setClosedFor] = useState<string | null>(null)
  const pagePath = page?.path
  // The address bar's hash for the notice (the outline and Copy link change it without a
  // navigation); the jump below follows navigations only.
  const liveHash = useLiveHash(hash, navKey)
  const anchor = hashAnchor(liveHash)
  // The server's sections are the page's anchors (the fixture test proves the body ids match).
  // While a version is shown its own sections are the anchors (Contract 6).
  const missingSection =
    shown !== undefined &&
    (!viewingVersion || versionData !== undefined) &&
    anchor !== null &&
    // A footnote link's target (`user-content-Doc-fn-1`) is in the body, not a section. Only the
    // footnote ids are exempt, so a stale `#user-content-x` link still gets the notice (R2 IN-03).
    !isFootnoteAnchor(anchor) &&
    !shown.sections.some((s) => s.anchor === anchor) &&
    closedFor !== `${shown.path}${liveHash}`
  // Stable across refetches, so the body's headings and their Copy links update in place.
  const linkPath = shown?.path ?? path
  const renderHeadingLink = useCallback(
    (headingAnchor: string, text: string) => (
      <CopyHeadingLink path={linkPath} anchor={headingAnchor} heading={text} />
    ),
    [linkPath],
  )

  const hasShown = shown !== undefined
  const versionReady = !viewingVersion || versionData !== undefined
  // The navigation the effect below last handled (router entry, page, shown version), and the
  // page it was on. A refetch, such as a teammate's save arriving on tab focus, changes none of
  // them, so the reader's scroll and focus stay where they are (WR-03).
  const handledNav = useRef<string | null>(null)
  const lastPath = useRef<string | null>(null)

  // After the body renders, once per navigation (a link, Back, a hash change, opening or leaving
  // an old version): a deep link scrolls to its heading at once, under the fixed header
  // (scroll-margin-top), and focuses it; another page opened without a hash starts at the top
  // (the window is the scroll container, WR-02), unless the reader came Back or Forward to it or
  // reloaded (a POP), where the browser keeps their place (R2 WR-02); either way a page with no
  // hash focuses its title, so screen readers start at the content (U34).
  useEffect(() => {
    const content = contentRef.current
    if (!pagePath || !hasShown || !versionReady || !content) return
    const nav = `${navKey}|${pagePath}|${shownVersion ?? ''}`
    if (handledNav.current === nav) return
    handledNav.current = nav
    const newPage = lastPath.current !== pagePath
    lastPath.current = pagePath
    const target = hashAnchor(hash)
    if (target !== null && jumpToHeading(target, content)) return
    if (newPage && !isPop) window.scrollTo({ top: 0 })
    if (target === null) content.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
  }, [hash, navKey, pagePath, shownVersion, hasShown, versionReady, isPop])

  // Opening an old version leaves the editor (Edit is hidden while one is shown).
  if (viewingVersion && editingPath !== null) setEditingPath(null)

  if (isError && NOT_FOUND_CODES.has(getErrorCode(error) ?? '')) {
    return <DocNotFound path={path} />
  }

  const editing =
    page !== undefined && !viewingVersion && editingPath === page.path && page.source === 'team'
  const isTeam = page?.source === 'team'
  // Lead-only page actions (UI-SPEC "Page view", U11): Edit · History · More on a team page; repo
  // pages change through pull requests and generated pages through the product's schema, so they
  // get History only. An old version hides Edit and
  // More (U24). Nothing anywhere deletes a page (D-05).
  const actions =
    isLead && page ? (
      <>
        {isTeam && !viewingVersion && (
          <Button
            ref={editButtonRef}
            size="small"
            icon={<EditOutlined aria-hidden />}
            onClick={() => setEditingPath(page.path)}
          >
            {t('docs.editButton')}
          </Button>
        )}
        <Button
          size="small"
          icon={<HistoryOutlined aria-hidden />}
          onClick={() => setHistoryOpen(true)}
        >
          {t('docs.historyButton')}
        </Button>
        {/* An archived page offers only Unarchive (in its banner), never Archive again (WR-04). */}
        {isTeam && !viewingVersion && !page.archived && <ArchiveMenu page={page} />}
      </>
    ) : undefined

  let content
  if (page && viewingVersion && !versionData) {
    if (versionIsError && getErrorCode(versionError) === 'not_found') {
      content = <VersionNotFound path={page.path} version={shownVersion} />
    } else if (versionIsError) {
      content = (
        <Alert
          type="error"
          showIcon
          title={t('docs.pageLoadError')}
          description={t('docs.checkConnection')}
          action={<Button onClick={() => void refetchVersion()}>{t('docs.reloadPage')}</Button>}
        />
      )
    } else {
      content = <Skeleton active title paragraph={{ rows: 8 }} />
    }
  } else if (page && editing) {
    // The editor replaces the page in the content column; the tree stays (U12). A save already
    // put the new version in the cache, so the view shows it at once.
    content = (
      <DocEditor
        key={page.id}
        mode="edit"
        page={page}
        onDone={closeEditor}
        onCancel={closeEditor}
      />
    )
  } else if (page && shown) {
    const hasOwnTitle = startsWithOwnTitle(shown.body_md)
    content = (
      <>
        <DocMeta
          page={shown}
          actions={actions}
          banners={
            <>
              {page.archived && (
                // Everyone sees it (links to an archived page keep working); a lead can undo it
                // on a team page. Not closable: it is what the page is.
                <Alert
                  type="warning"
                  showIcon
                  title={t('docs.archivedBanner')}
                  description={t('docs.archivedSub')}
                  action={isLead && isTeam ? <UnarchiveButton page={page} /> : undefined}
                />
              )}
              {viewingVersion && versionData && <VersionBanner page={page} version={versionData} />}
            </>
          }
          missingSection={missingSection}
          onCloseMissing={() => setClosedFor(`${shown.path}${liveHash}`)}
        />
        {!hasOwnTitle && (
          <Title
            level={1}
            tabIndex={-1}
            style={{ fontSize: token.fontSizeHeading3, lineHeight: 1.3333, margin: '0 0 16px' }}
          >
            {shown.title}
          </Title>
        )}
        <Markdown
          headingIds
          ticketHashRefs={false}
          renderHeadingLink={renderHeadingLink}
        >
          {shown.body_md}
        </Markdown>
        {/* Linked from tickets, then Comments (Contract 3 order). Both belong to the page, not a
            version (U24); archived pages keep comments open (U26). */}
        {!viewingVersion && <LinkedFromSection key={page.id} pageId={page.id} />}
        {!viewingVersion && <CommentsSection key={page.id} pageId={page.id} />}
        {isLead && (
          <DocHistoryDrawer page={page} open={historyOpen} onClose={() => setHistoryOpen(false)} />
        )}
      </>
    )
  } else if (isError) {
    content = (
      <Alert
        type="error"
        showIcon
        title={t('docs.pageLoadError')}
        description={t('docs.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('docs.reloadPage')}</Button>}
      />
    )
  } else {
    content = <Skeleton active title paragraph={{ rows: 8 }} />
  }

  return (
    <div ref={contentRef} data-doc-body="" style={{ maxWidth: 760, minWidth: 0 }}>
      {content}
    </div>
  )
}
