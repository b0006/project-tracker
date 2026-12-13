import { useMemo, useState, type CSSProperties, type Key } from 'react'
import { Alert, Button, Empty, Grid, Skeleton, Tree, Typography, theme } from 'antd'
import type { TreeDataNode } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link, useNavigate } from 'react-router-dom'
import {
  adrNumber,
  buildTree,
  DocStatusTag,
  folderKey,
  LeadOnlyTag,
  useListDocTreeQuery,
  type DocTreeNode,
} from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { getRouteDoc, getRouteNewDoc } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import './DocsTree.css'

const { Text } = Typography

interface Props {
  /** The page being read; its node is selected and its folders expanded. */
  currentPath?: string
  /** `column` (the 240px left column), `drawer` (the Pages drawer), `landing` (the /docs body). */
  variant: 'column' | 'drawer' | 'landing'
  /** Called after a page link is followed (the Pages drawer closes on it). */
  onNavigate?: () => void
}

interface DocsTreeDataNode extends TreeDataNode {
  doc: DocTreeNode
  children?: DocsTreeDataNode[]
}

const ONE_LINE: CSSProperties = {
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  minWidth: 0,
}

const toTreeData = (nodes: DocTreeNode[]): DocsTreeDataNode[] =>
  nodes.map((doc) => ({
    key: doc.key,
    title: doc.label,
    doc,
    // A folder without its own page is not a page: nothing to select or open.
    selectable: doc.page !== null,
    isLeaf: doc.children.length === 0,
    children: doc.children.length > 0 ? toTreeData(doc.children) : undefined,
  }))

/** The lead's **New page** (UI-SPEC "Toolbar"): default, small, 32px tall below `md`; opens
 * the editor with the path following the title under `product/`. */
export const NewPageButton = ({ onNavigate }: { onNavigate?: () => void }) => {
  const navigate = useNavigate()
  const screens = Grid.useBreakpoint()
  const { t } = useLanguageContext()
  return (
    <Button
      size={screens.md === false ? 'middle' : 'small'}
      icon={<PlusOutlined aria-hidden />}
      onClick={() => {
        onNavigate?.()
        navigate(getRouteNewDoc({ path: 'product/' }))
      }}
    >
      {t('docs.newPage')}
    </Button>
  )
}

/**
 * The Docs page tree (D-03, D-16, UI-SPEC "Tree group labels and node labels"): groups and labels
 * from `buildTree` only, as an AntD `Tree` whose page titles are router links (Cmd/Ctrl-click opens
 * a new tab). Fresh on focus and on every mount. Titles render as React text (T-05-20).
 */
export const DocsTree = ({ currentPath, variant, onNavigate }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const { data, isError, refetch } = useListDocTreeQuery(undefined, {
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  const tree = useMemo(
    () => buildTree(data?.pages ?? [], { currentPath, language }),
    [data, currentPath, language],
  )
  const treeData = useMemo(() => toTreeData(tree.groups), [tree])

  // Controlled expansion: the default until the reader toggles a folder; opening another page
  // always adds that page's folders (adjusted during render, not in an effect).
  const [toggled, setToggled] = useState<Key[] | null>(null)
  const [seenPath, setSeenPath] = useState(currentPath)
  if (seenPath !== currentPath) {
    setSeenPath(currentPath)
    if (toggled) setToggled([...new Set([...toggled, ...tree.expandedKeys])])
  }
  const expandedKeys = toggled ?? tree.expandedKeys

  const renderTitle = (node: DocsTreeDataNode) => {
    const { doc } = node
    const isAdr = doc.page?.kind === 'adr'
    const number = isAdr ? adrNumber(doc.path) : null
    const status = isAdr ? doc.page?.status : null
    const superseded = status === 'superseded'
    const label = (
      <span style={{ display: 'flex', alignItems: 'baseline', gap: 4, minWidth: 0 }}>
        {number && (
          <Text
            type="secondary"
            style={{ fontSize: token.fontSizeSM, fontFamily: token.fontFamilyCode, flexShrink: 0 }}
          >
            {number}
          </Text>
        )}
        {superseded ? (
          <Text type="secondary" title={doc.label} style={ONE_LINE}>
            {doc.label}
          </Text>
        ) : (
          <span title={doc.label} style={ONE_LINE}>
            {doc.label}
          </span>
        )}
        {/* Accepted is the normal case and stays quiet (UI-SPEC). */}
        {(status === 'proposed' || superseded) && (
          <span style={{ flexShrink: 0 }}>
            <DocStatusTag status={status} />
          </span>
        )}
        {doc.page?.visibility === 'lead' && (
          <span style={{ flexShrink: 0 }}>
            <LeadOnlyTag />
          </span>
        )}
      </span>
    )
    if (!doc.page) return label
    return (
      <Link
        to={getRouteDoc(doc.page.path)}
        onClick={() => onNavigate?.()}
        style={{ display: 'block', minWidth: 0 }}
      >
        {label}
      </Link>
    )
  }

  const selectedKeys = currentPath ? [currentPath, folderKey(currentPath)] : []

  let body
  if (data && data.pages.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <>
            <Text strong>{t('docs.noDocs')}</Text>
            <br />
            <Text type="secondary">{t('docs.noDocsHint')}</Text>
          </>
        }
      >
        {isLead && <NewPageButton onNavigate={onNavigate} />}
      </Empty>
    )
  } else if (data) {
    body = (
      <Tree<DocsTreeDataNode>
        blockNode
        treeData={treeData}
        selectedKeys={selectedKeys}
        expandedKeys={expandedKeys}
        onExpand={(keys) => setToggled(keys)}
        titleRender={renderTitle}
      />
    )
  } else if (isError) {
    // The content column still loads the page; only the tree says it failed.
    body = (
      <Alert
        type="error"
        showIcon
        title={t('docs.treeLoadError')}
        description={t('docs.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('docs.reloadDocs')}</Button>}
      />
    )
  } else {
    body = <Skeleton active title={false} paragraph={{ rows: 8 }} />
  }

  // The lead's New page tops the tree column and the Pages drawer (the landing has its own in
  // the no-product line; an empty tree has it in the empty state).
  const showNewPage = isLead && variant !== 'landing' && !(data && data.pages.length === 0)

  return (
    <nav aria-label={t('docs.treeNav')} className={`docs-tree docs-tree-${variant}`}>
      {showNewPage && (
        <div style={{ marginBottom: 12 }}>
          <NewPageButton onNavigate={onNavigate} />
        </div>
      )}
      {body}
    </nav>
  )
}
