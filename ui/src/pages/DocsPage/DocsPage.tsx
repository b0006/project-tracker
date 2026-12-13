import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Button, Drawer, Flex, Grid, Input, Result, Typography, theme } from 'antd'
import { FolderOutlined, PlusOutlined, ProfileOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  useGetDocPageQuery,
  useGetDocVersionQuery,
  useListDocTreeQuery,
  type DocSectionRef,
} from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { DocsTree } from '@/widgets/DocsTree'
import { DocEditor, parseNewDocQuery } from '@/features/EditDoc'
import {
  DOC_SEARCH_MIN,
  DocNotFound,
  DocOutline,
  DocSearchResults,
  DocView,
  hasOutline,
  jumpToHeading,
} from '@/widgets/DocView'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDoc, getRouteDocs, getRouteNewDoc } from '@/shared/const/router'
import { isValidDocPath } from '@/shared/lib/docAnchor'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Title, Paragraph, Text } = Typography

/** Sticky columns sit under the fixed header plus the content padding (UI-SPEC Spacing). */
const TREE_COLUMN_TOP = 88
const TREE_COLUMN_WIDTH = 240
const OUTLINE_COLUMN_WIDTH = 200

/** A sticky side column under the header with its own scroll (UI-SPEC "Layout dimensions"). */
const stickyColumn = (width: number) =>
  ({
    width,
    flexShrink: 0,
    position: 'sticky',
    top: TREE_COLUMN_TOP,
    maxHeight: `calc(100vh - ${TREE_COLUMN_TOP + 24}px)`,
    overflowY: 'auto',
  }) as const

/** The "No product pages" line (UI-SPEC "Docs landing"); a lead gets **New page** with it. */
const NoProductPages = () => {
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  if (!isLead) {
    return <Text type="secondary">{t('docs.noProductMember')}</Text>
  }
  return (
    <Flex gap={8} align="center" wrap>
      <Text type="secondary">{t('docs.noProduct')}</Text>
      <Button
        icon={<PlusOutlined aria-hidden />}
        onClick={() => navigate(getRouteNewDoc({ path: 'product/' }))}
      >
        {t('docs.newPage')}
      </Button>
    </Flex>
  )
}

/** `/docs`: the title, the intro and the tree as the body (no tree column, U4). */
const DocsLanding = () => {
  // The same cached query as the tree's own; only read here for the "no product pages" line.
  const { data } = useListDocTreeQuery()
  const { t } = useLanguageContext()
  useDocumentTitle(`${t('docs.title')} · ${APP_NAME}`)
  const pages = data?.pages ?? []
  const hasProduct = pages.some((p) => p.path === 'product' || p.path.startsWith('product/'))
  return (
    <div style={{ maxWidth: 760, minWidth: 0 }}>
      <Title level={3}>{t('docs.title')}</Title>
      <Paragraph type="secondary">{t('docs.landingIntro')}</Paragraph>
      <DocsTree variant="landing" />
      {pages.length > 0 && !hasProduct && (
        <div style={{ marginTop: 16 }}>
          <NoProductPages />
        </div>
      )}
    </div>
  )
}

/** Where a search started (location state), so clearing it returns there (UI-SPEC "Search"). */
interface SearchState {
  docsSearchFrom?: string
}

/**
 * The docs search field (D-10, UI-SPEC U7, Contract 14): a `form role="search"` with a visually
 * hidden label. It shows `?q=` from the URL; Enter (2+ characters) navigates to `/docs?q=…`,
 * remembering the route the search started from; the clear icon or Esc goes back there. No
 * search-as-you-type: nothing is sent until Enter.
 */
const DocsSearchField = () => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const urlQ = params.get('q') ?? ''
  const from = (location.state as SearchState | null)?.docsSearchFrom
  const [value, setValue] = useState(urlQ)
  const [tooShort, setTooShort] = useState(false)
  // Follow the URL (Back, a new search) without remounting, so focus stays in the field.
  const [shownQ, setShownQ] = useState(urlQ)
  if (shownQ !== urlQ) {
    setShownQ(urlQ)
    setValue(urlQ)
    setTooShort(false)
  }
  const inputId = useId()
  const helperId = useId()

  const submit = (raw: string) => {
    const q = raw.trim()
    if (q.length < DOC_SEARCH_MIN) {
      setTooShort(true)
      return
    }
    setTooShort(false)
    if (q === urlQ) return
    // A refined search keeps the original starting point.
    const origin = urlQ
      ? (from ?? getRouteDocs())
      : `${location.pathname}${location.search}${location.hash}`
    navigate(getRouteDocs(q), { state: { docsSearchFrom: origin } satisfies SearchState })
  }

  const leave = () => {
    setTooShort(false)
    if (!urlQ) {
      setValue('')
      return
    }
    navigate(from ?? getRouteDocs())
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') leave()
  }

  return (
    <form role="search" onSubmit={(event) => event.preventDefault()} style={{ minWidth: 0 }}>
      <label htmlFor={inputId}>
        <VisuallyHidden>{t('docs.searchDocs')}</VisuallyHidden>
      </label>
      <Input.Search
        id={inputId}
        placeholder={t('docs.searchDocs')}
        allowClear
        value={value}
        aria-describedby={tooShort ? helperId : undefined}
        onChange={(event) => {
          setValue(event.target.value)
          setTooShort(false)
        }}
        onSearch={(next, _event, info) => (info?.source === 'clear' ? leave() : submit(next))}
        onKeyDown={onKeyDown}
      />
      {tooShort && (
        <Text
          id={helperId}
          type="secondary"
          style={{ fontSize: token.fontSizeSM, display: 'block', marginTop: 4 }}
        >
          {t('docs.searchTooShort')}
        </Text>
      )}
    </form>
  )
}

interface ToolbarProps {
  isPhone: boolean
  /** The Pages and On this page buttons, when the route has them. */
  actions?: ReactNode
}

/**
 * The toolbar above the columns (UI-SPEC Contract 2): from `md` one row, the search field (max
 * 400px) and the buttons right-aligned; below `md` the field on its own row, the buttons under it.
 * It stays mounted across every Docs route, so focus survives a search.
 */
const DocsToolbar = ({ isPhone, actions }: ToolbarProps) =>
  isPhone ? (
    <Flex vertical gap={8} style={{ marginBottom: 16 }}>
      <DocsSearchField />
      {actions && <Flex gap={8}>{actions}</Flex>}
    </Flex>
  ) : (
    <Flex gap={8} align="flex-start" justify="space-between" style={{ marginBottom: 16 }}>
      <div style={{ flex: 1, minWidth: 0, maxWidth: 400 }}>
        <DocsSearchField />
      </div>
      {actions && <Flex gap={8}>{actions}</Flex>}
    </Flex>
  )

/** `?version=` as a version number (a positive integer); anything else is no version. */
const parseVersion = (raw: string | null): number | undefined => {
  if (!raw || !/^[1-9]\d{0,8}$/.test(raw)) return undefined
  return Number(raw)
}

interface LayoutProps {
  path: string
  /** The old version a lead opened (`?version=n`); never set for a member (U23). */
  version?: number
  isPhone: boolean
  /** From `xl`: the page's h2/h3 outline as the right column (null: no column). */
  outline: DocSectionRef[] | null
}

/**
 * A page with the tree beside it (UI-SPEC Interaction Contract 2): from `md` a 240px sticky tree
 * column with its own scroll (below `md` the tree is in the Pages drawer, in `DocsPage`); from
 * `xl` the 200px sticky outline column on the right when the page has h2/h3 sections.
 */
const DocsPageLayout = ({ path, version, isPhone, outline }: LayoutProps) => (
  <Flex gap={24} align="flex-start">
    {!isPhone && (
      <aside data-testid="docs-tree-column" style={stickyColumn(TREE_COLUMN_WIDTH)}>
        <DocsTree variant="column" currentPath={path} />
      </aside>
    )}
    <div style={{ flex: 1, minWidth: 0 }}>
      {/* Keyed by path: a page's comment draft, editor and History drawer never carry over to
          another page, even when that page is already cached (WR-01). */}
      <DocView key={path} path={path} version={version} />
    </div>
    {outline && (
      <aside data-testid="docs-outline-column" style={stickyColumn(OUTLINE_COLUMN_WIDTH)}>
        <DocOutline sections={outline} />
      </aside>
    )}
  </Flex>
)

/** A member on `/docs/_new` (UI-SPEC "403"): writes are the lead's, reading and comments are not. */
const LeadsOnly = () => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Result
      status="403"
      title={t('docs.leadsOnly')}
      subTitle={t('docs.leadsOnlySub')}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteDocs())}>
          {t('docs.goToDocs')}
        </Button>
      }
    />
  )
}

/**
 * `/docs/_new` (U33, Contract 8): the lead's create editor beside the tree column (from `md`),
 * prefilled from `?path=` and `?spec=` once; members get the 403. Creating opens the new page in
 * place of the editor (no history entry for the editor); Discard draft goes back to where the
 * lead came from, or to the landing when the editor was the first page opened.
 */
const NewDoc = ({ isPhone }: { isPhone: boolean }) => {
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()
  const location = useLocation()
  const { t } = useLanguageContext()
  const [initial] = useState(() => parseNewDocQuery(location.search))
  useDocumentTitle(`${t('docs.newPage')} · ${t('docs.title')} · ${APP_NAME}`)
  if (!isLead) return <LeadsOnly />
  const back = () => {
    if (location.key !== 'default') navigate(-1)
    else navigate(getRouteDocs())
  }
  return (
    <Flex gap={24} align="flex-start">
      {!isPhone && (
        <aside data-testid="docs-tree-column" style={stickyColumn(TREE_COLUMN_WIDTH)}>
          <DocsTree variant="column" />
        </aside>
      )}
      <div style={{ flex: 1, minWidth: 0 }}>
        <DocEditor
          mode="create"
          initial={initial}
          onDone={(path) => navigate(getRouteDoc(path), { replace: true })}
          onCancel={back}
        />
      </div>
    </Flex>
  )
}

/** `/docs?q=…`: the results in the content column, with the landing's tree-less layout. */
const DocsSearch = ({ q }: { q: string }) => {
  const { t } = useLanguageContext()
  useDocumentTitle(`${t('docs.title')} · ${APP_NAME}`)
  return <DocSearchResults q={q} />
}

/**
 * The Docs space (D-16, UI-SPEC Interaction Contract 1), the app's first lazy page: `/docs` is
 * the landing, `/docs?q=…` the search results, `/docs/<path>` a page. The splat is the doc path,
 * without a trailing slash. A path that fails the path rule (the server's PATH_RE) gets the 404
 * with no request (T-05-17). The toolbar (search) sits above every route; below `md` a **Pages**
 * button opens the tree in a left drawer, which closes when a page is opened (and on Esc); below
 * `xl` an **On this page** button opens the outline in a right drawer, which closes on a click.
 */
export const DocsPage = () => {
  const splat = (useParams()['*'] ?? '').replace(/\/+$/, '')
  const [params] = useSearchParams()
  const q = params.get('q') ?? ''
  const { t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  // History is lead-only (D-16): a member's `?version=` is ignored and the current page shows.
  const version = isLead ? parseVersion(params.get('version')) : undefined
  const screens = Grid.useBreakpoint()
  // `=== false`, like the AppShell: before the first measurement the desktop layout shows.
  const isPhone = screens.md === false
  const isWide = screens.xl !== false
  const [pagesOpen, setPagesOpen] = useState(false)
  const [outlineOpen, setOutlineOpen] = useState(false)
  // Both drawers close when the page changes (Back, a swipe, a link in the body), so a drawer left
  // open never reopens by itself on the next page (IN-09). Adjusted during render.
  const [drawersFor, setDrawersFor] = useState(splat)
  if (drawersFor !== splat) {
    setDrawersFor(splat)
    setPagesOpen(false)
    setOutlineOpen(false)
  }
  // The heading an outline click in the drawer went to: focus goes back there once the drawer
  // has closed and returned focus to its button.
  const outlineTarget = useRef<string | null>(null)

  const isPage = Boolean(splat) && isValidDocPath(splat)
  // The same cached query (same args) DocView reads; only its sections are used here.
  const { currentData: page } = useGetDocPageQuery({ path: splat }, { skip: !isPage })
  // While an old version is shown the outline follows its headings (Contract 6); the same cached
  // query (same args) DocView reads. Nothing shows until the version has loaded.
  const { currentData: versionData } = useGetDocVersionQuery(
    { pageId: page?.id ?? 0, version: version ?? 0 },
    { skip: !isPage || !page || version === undefined },
  )
  const pageSections =
    isPage && page?.path === splat
      ? version === undefined
        ? page.sections
        : versionData?.page_id === page.id
          ? versionData.sections
          : null
      : null
  const sections = pageSections && hasOutline(pageSections) ? pageSections : null

  let body
  if (!splat) body = q ? <DocsSearch q={q} /> : <DocsLanding />
  // `_new` is outside the path alphabet, so it is checked before the path rule (U33).
  else if (splat === '_new') body = <NewDoc isPhone={isPhone} />
  else if (!isPage) body = <DocNotFound path={splat} />
  else body = <DocsPageLayout
        path={splat}
        version={version}
        isPhone={isPhone}
        outline={isWide ? sections : null}
      />

  const showPages = isPage && isPhone
  const showOutlineButton = sections !== null && !isWide
  const actions =
    showPages || showOutlineButton ? (
      <>
        {showPages && (
          <Button icon={<FolderOutlined aria-hidden />} onClick={() => setPagesOpen(true)}>
            {t('docs.pagesButton')}
          </Button>
        )}
        {showOutlineButton && (
          <Button icon={<ProfileOutlined aria-hidden />} onClick={() => setOutlineOpen(true)}>
            {t('docs.onThisPage')}
          </Button>
        )}
      </>
    ) : undefined

  return (
    <>
      <DocsToolbar isPhone={isPhone} actions={actions} />
      {body}
      {showPages && (
        <Drawer
          placement="left"
          size={320}
          title={t('docs.title')}
          open={pagesOpen}
          onClose={() => setPagesOpen(false)}
        >
          <DocsTree variant="drawer" currentPath={splat} onNavigate={() => setPagesOpen(false)} />
        </Drawer>
      )}
      {showOutlineButton && (
        <Drawer
          placement="right"
          size={320}
          title={t('docs.onThisPage')}
          open={outlineOpen}
          onClose={() => setOutlineOpen(false)}
          afterOpenChange={(open) => {
            const target = outlineTarget.current
            if (open || !target) return
            outlineTarget.current = null
            // After the drawer's own focus return (it runs right after this callback).
            window.setTimeout(() => jumpToHeading(target), 0)
          }}
        >
          <DocOutline
            sections={sections}
            onNavigate={(anchor) => {
              outlineTarget.current = anchor
              setOutlineOpen(false)
            }}
          />
        </Drawer>
      )}
    </>
  )
}
