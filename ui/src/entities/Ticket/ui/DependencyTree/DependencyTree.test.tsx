import { render, screen, within } from '@testing-library/react'
import { useState, type Key } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import {
  DependencyTree,
  treeKeys,
  type DependencyTreeAnswer as Tree,
  type DependencyTreeNode,
} from '@/entities/Ticket'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

// AntD's Tree measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const node = (id: number, children: DependencyTreeNode[] = [], over: Partial<DependencyTreeNode> = {}) => ({
  id,
  key: `UL-${id}`,
  title: `Ticket ${id}`,
  status: 'TODO',
  closed: false,
  repeat: false,
  children,
  ...over,
})

const tree = (nodes: DependencyTreeNode[], over: Partial<Tree> = {}): Tree => ({
  root: { id: 42, key: 'UL-42', title: 'Chat', status: 'TODO', closed: false },
  direction: 'needs',
  nodes,
  truncated: false,
  max_depth: 30,
  max_nodes: 200,
  ...over,
})

// UL-9 needs UL-4; UL-10 needs UL-4 too, which the tree has shown already.
const DAG = tree([
  node(9, [node(4, [node(2)])]),
  node(10, [node(4, [], { repeat: true })]),
])

// The card's wiring: controlled expansion starting on level 1.
const Host = ({ data, direction = 'needs' }: { data: Tree; direction?: 'needs' | 'blocks' }) => {
  const [expanded, setExpanded] = useState<Key[]>(treeKeys(data).level1)
  return (
    <MemoryRouter>
      <DependencyTree tree={data} direction={direction} expandedKeys={expanded} onExpand={setExpanded} />
    </MemoryRouter>
  )
}

describe('DependencyTree (Phase 9 D-03, UI-SPEC P13, Contract 3)', () => {
  it('builds path keys, so a ticket that repeats in a DAG never repeats an AntD key', () => {
    expect(treeKeys(DAG)).toEqual({
      level1: ['UL-9', 'UL-10'],
      all: ['UL-9', 'UL-9/UL-4', 'UL-9/UL-4/UL-2', 'UL-10'],
    })
  })

  it('expands level 1, marks the repeat (shown elsewhere), gives it no expander and explains it once', () => {
    render(<Host data={DAG} />)
    expect(screen.getByRole('tree')).toBeInTheDocument()
    // Level 1 expanded: both UL-4 rows show, UL-2 (level 3) does not yet.
    expect(screen.getAllByText('UL-4')).toHaveLength(2)
    expect(screen.queryByText('UL-2')).not.toBeInTheDocument()
    const seeAbove = screen.getByText('(shown elsewhere)')
    const repeatRow = seeAbove.closest('.ant-tree-treenode') as HTMLElement
    expect(within(repeatRow).getByText('UL-4')).toBeInTheDocument()
    expect(repeatRow.querySelector('.ant-tree-switcher-noop')).not.toBeNull()
    expect(
      screen.getAllByText(
        'Tickets marked (shown elsewhere) are shown in full elsewhere in this tree, with their own links.',
      ),
    ).toHaveLength(1)
  })

  it('in the Needs direction each node shows ✓ / ✗; a WONTFIX node shows the won\'t fix tag', () => {
    render(<Host data={tree([node(7, [], { status: 'WONTFIX', closed: true }), node(8)])} />)
    expect(screen.getByRole('img', { name: "Closed, won't fix" })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Open' })).toBeInTheDocument()
    expect(screen.getByText("won't fix")).toBeInTheDocument()
  })

  it('in the Blocks direction nodes show no ✓ / ✗', () => {
    render(<Host data={tree([node(57)], { direction: 'blocks' })} direction="blocks" />)
    expect(screen.getByText('UL-57')).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /^(Open|Closed)/ })).not.toBeInTheDocument()
  })

  it('a node title is a link with the full title as its title, cut at 240px', () => {
    const long = 'Очень длинное название задачи, которое не помещается в одну строку на телефоне'
    render(<Host data={tree([node(7, [], { title: long })])} />)
    const link = screen.getByRole('link', { name: long })
    expect(link).toHaveAttribute('href', '/tickets/UL-7')
    expect(link).toHaveAttribute('title', long)
    expect(link).toHaveStyle({ maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' })
  })

  it('truncated shows the truncation notice', () => {
    render(<Host data={tree([node(7)], { truncated: true })} />)
    expect(
      screen.getByText(
        'Showing the first 200 tickets, up to 30 levels deep. Open a ticket in the tree to see the rest from there.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/shown in full elsewhere/)).not.toBeInTheDocument()
  })

  it("the truncation notice names the answer's own caps (IN-01)", () => {
    render(<Host data={tree([node(7)], { truncated: true, max_nodes: 50, max_depth: 4 })} />)
    expect(
      screen.getByText(
        'Showing the first 50 tickets, up to 4 levels deep. Open a ticket in the tree to see the rest from there.',
      ),
    ).toBeInTheDocument()
  })

  it('an empty direction shows its line and no tree', () => {
    const { unmount } = render(<Host data={tree([])} />)
    expect(screen.getByText('This ticket needs nothing.')).toBeInTheDocument()
    expect(screen.queryByRole('tree')).not.toBeInTheDocument()
    unmount()
    render(<Host data={tree([], { direction: 'blocks' })} direction="blocks" />)
    expect(screen.getByText('No ticket needs this one, directly or through others.')).toBeInTheDocument()
  })

  it('sits in a focusable, labelled region that scrolls sideways, with no virtual height', () => {
    render(<Host data={DAG} />)
    const region = screen.getByRole('region', { name: 'Dependency tree' })
    expect(region).toHaveAttribute('tabindex', '0')
    expect(region).toHaveStyle({ overflowX: 'auto' })
    expect(within(region).getByRole('tree')).toBeInTheDocument()
  })
})
