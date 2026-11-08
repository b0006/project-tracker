import { useMemo, useState, type CSSProperties, type Key } from 'react'
import { Alert, Button, Empty, Skeleton, Tree, Typography, theme } from 'antd'
import type { TreeDataNode } from 'antd'
import { Link } from 'react-router-dom'
import {
  adrNumber,
  buildTree,
  DocStatusTag,
  folderKey,
  LeadOnlyTag,
  useListDocTreeQuery,
  type DocTreeNode,
} from '@/entities/Doc'
import { getRouteDoc } from '@/shared/const/router'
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

/**
 * The Docs page tree (D-03, D-16, UI-SPEC "Tree group labels and node labels"): groups and labels
 * from `buildTree` only, as an AntD `Tree` whose page titles are router links (Cmd/Ctrl-click opens
 * a new tab). Fresh on focus and on every mount. Titles render as React text (T-05-20).
 */
export const DocsTree = ({ currentPath, variant, onNavigate }: Props) => {
  const { token } = theme.useToken()
  const { data, isError, refetch } = useListDocTreeQuery(undefined, {
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  const tree = useMemo(
    () => buildTree(data?.pages ?? [], { currentPath }),
    [data, currentPath],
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
            <Text strong>No docs yet</Text>
            <br />
            <Text type="secondary">The repo docs show up here after the next release syncs them.</Text>
          </>
        }
      />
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
        title="Couldn't load the docs."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload docs</Button>}
      />
    )
  } else {
    body = <Skeleton active title={false} paragraph={{ rows: 8 }} />
  }

  return (
    <nav aria-label="Docs pages" className={`docs-tree docs-tree-${variant}`}>
      {body}
    </nav>
  )
}
