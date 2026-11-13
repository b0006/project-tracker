import type { CSSProperties, Key } from 'react'
import { Flex, Tree, Typography, theme } from 'antd'
import { InfoCircleOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'
import type { DependencyTree as TreeAnswer, DependencyTreeNode } from '../../model/types'
import { NeedStateIcon, WontFixTag } from '../DependencyMarks'
import { TicketKey } from '../TicketKey'
import { toTreeData, type NodeData } from './treeData'
import './DependencyTree.css'

const { Text } = Typography

type Direction = 'needs' | 'blocks'

// One line per node: the title ellipsizes at 240px with the full title on hover (UI-SPEC P13).
const TITLE: CSSProperties = {
  display: 'inline-block',
  maxWidth: 240,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  verticalAlign: 'bottom',
}

interface Props {
  tree: TreeAnswer
  direction: Direction
  expandedKeys: Key[]
  onExpand: (keys: Key[]) => void
}

/**
 * The transitive dependency tree (Phase 9 D-03, D-18; UI-SPEC P13, Contract 3), presentational:
 * the root (the ticket itself) is not drawn, so the first level is its direct needs or blocks.
 * Needs nodes carry ✓ / ✗. There is no `height` (it would turn on virtual scroll and lose the
 * sideways scroll): the tree sits in a focusable region that scrolls sideways inside the card, so
 * a 23-level chain never scrolls the page at 320 px. Titles are React text (T-09-27).
 */
export const DependencyTree = ({ tree, direction, expandedKeys, onExpand }: Props) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  if (tree.nodes.length === 0) {
    return (
      <Text type="secondary">
        {direction === 'needs' ? 'This ticket needs nothing.' : 'No ticket needs this one, directly or through others.'}
      </Text>
    )
  }
  const treeData = toTreeData(tree.nodes)
  const hasRepeat = (nodes: readonly DependencyTreeNode[]): boolean =>
    nodes.some((n) => n.repeat === true || hasRepeat(n.children ?? []))

  const renderTitle = ({ node }: NodeData) => (
    <Flex gap={4} align="center" wrap={false}>
      {direction === 'needs' && <NeedStateIcon status={node.status} />}
      <TicketKey id={node.id} ticketKey={node.key} />
      <Link to={getRouteTicket(node.key)} title={node.title} style={TITLE}>
        {node.title}
      </Link>
      {node.status === 'WONTFIX' && <WontFixTag />}
      {node.repeat && (
        <Text type="secondary" style={{ ...small, whiteSpace: 'nowrap' }}>
          (shown elsewhere)
        </Text>
      )}
    </Flex>
  )

  return (
    <Flex vertical gap={8}>
      <div
        role="region"
        aria-label="Dependency tree"
        tabIndex={0}
        className="dependency-tree"
        style={{ overflowX: 'auto' }}
      >
        <Tree<NodeData>
          showLine
          blockNode
          selectable={false}
          treeData={treeData}
          expandedKeys={expandedKeys}
          onExpand={(keys) => onExpand(keys)}
          titleRender={renderTitle}
        />
      </div>
      {hasRepeat(tree.nodes) && (
        <Text type="secondary" style={small}>
          Tickets marked (shown elsewhere) are shown in full elsewhere in this tree, with their own
          links.
        </Text>
      )}
      {tree.truncated && (
        <Text type="secondary" style={small}>
          <InfoCircleOutlined aria-hidden />{' '}
          Showing the first {tree.max_nodes} tickets, up to {tree.max_depth} levels deep. Open a ticket
          in the tree to see the rest from there.
        </Text>
      )}
    </Flex>
  )
}
