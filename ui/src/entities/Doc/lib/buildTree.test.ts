import { describe, expect, it } from 'vitest'
import type { DocTreeRow } from '../model/types'
import {
  adrNumber,
  ancestorKeys,
  breadcrumbLabels,
  buildTree,
  DEPRECATED_KEY,
  isDeprecatedPath,
  segmentLabel,
  type DocTreeNode,
} from './buildTree'

const row = (path: string, title: string, over: Partial<DocTreeRow> = {}): DocTreeRow => ({
  path,
  title,
  kind: 'page',
  source: 'team',
  status: null,
  visibility: 'team',
  spec_labels: [],
  position: 0,
  ...over,
})

const adr = (path: string, title: string, status = 'accepted', source = 'repo') =>
  row(path, title, { kind: 'adr', status, source, position: Number(adrNumber(path)) })

const REPO: DocTreeRow[] = [
  row('conventions/backend-and-infra', 'Backend and infra', { source: 'repo', position: 1 }),
  row('conventions/frontend', 'Frontend pattern library', { source: 'repo', position: 0 }),
  row('guides/mcp-setup', 'MCP setup', { source: 'repo', position: 3 }),
  adr('tracker/adr/0016-worker', 'Worker container'),
  adr('tracker/adr/0002-sqlite', 'SQLite'),
  adr('tracker/adr/0010-cycles', 'Cycles'),
  row('tracker/architecture', 'Architecture: Project Tracker', { source: 'repo', position: 2 }),
]

const labels = (nodes: DocTreeNode[]) => nodes.map((n) => n.label)

describe('buildTree groups', () => {
  it('orders the fixed groups, then other team folders A→Z, then Deprecated', () => {
    const { groups } = buildTree([
      row('zeta/notes', 'Notes'),
      row('project/process', 'Process'),
      row('lead/plans', 'Plans', { visibility: 'lead' }),
      ...REPO,
      row('product/architecture', 'Product architecture page'),
      row('alpha', 'Zebra handbook'),
    ])
    expect(labels(groups)).toEqual([
      'Project',
      'Product architecture',
      'Guides',
      'Lead',
      'Zebra handbook',
      'Zeta',
      'Deprecated',
    ])
    const deprecated = groups.at(-1)!
    expect(deprecated.key).toBe(DEPRECATED_KEY)
    expect(deprecated.page).toBeNull()
    expect(labels(deprecated.children)).toEqual(['Team conventions', 'Tracker architecture'])
  })

  it('puts the generated pages in their own Generated group after Product architecture (D-12)', () => {
    const { groups } = buildTree([
      row('tracker/architecture', 'Architecture: Project Tracker', { source: 'repo' }),
      row('generated/db-schema', 'Database schema', { source: 'generated' }),
      row('product/architecture', 'Product architecture page'),
      row('guides/mcp-setup', 'MCP setup', { source: 'repo' }),
      row('project/process', 'Process'),
    ])
    expect(labels(groups)).toEqual([
      'Project',
      'Product architecture',
      'Generated',
      'Guides',
      'Deprecated',
    ])
    const generated = groups.find((g) => g.path === 'generated')!
    expect(generated.key).toBe('dir:generated')
    expect(labels(generated.children)).toEqual(['Database schema'])
    expect(labels(groups.at(-1)!.children)).toEqual(['Tracker architecture'])
    expect(isDeprecatedPath('generated/db-schema')).toBe(false)
    expect(breadcrumbLabels('generated/db-schema')).toEqual(['Generated'])
  })

  it('adds no Deprecated group when there are no legacy docs', () => {
    const { groups } = buildTree([row('project/process', 'Process')])
    expect(labels(groups)).toEqual(['Project'])
  })

  it('labels a folder by the page at that path, else the capitalised segment with spaces', () => {
    const { groups } = buildTree([
      row('onboarding-notes/day-one', 'Day one'),
      row('team-handbook', 'The team handbook'),
      row('team-handbook/rituals', 'Rituals'),
    ])
    expect(labels(groups)).toEqual(['Onboarding notes', 'The team handbook'])
    expect(segmentLabel('onboarding-notes')).toBe('Onboarding notes')
    expect(segmentLabel('project')).toBe('Project')
  })

  it('makes a folder with its own page that page, and a folder without one not a page', () => {
    const { groups } = buildTree([
      row('team-handbook', 'The team handbook'),
      row('team-handbook/rituals', 'Rituals'),
      row('project/process', 'Process'),
    ])
    const handbook = groups.find((g) => g.path === 'team-handbook')
    expect(handbook?.page?.title).toBe('The team handbook')
    expect(handbook?.key).toBe('dir:team-handbook')
    expect(groups.find((g) => g.path === 'project')?.page).toBeNull()
  })

  it('keeps the fixed group labels even when a page sits at the group path', () => {
    const { groups } = buildTree([row('product', 'Our product'), row('product/login', 'Login')])
    expect(labels(groups)).toEqual(['Product architecture'])
  })

  it('names tracker/adr and product/adr ADRs', () => {
    const { groups } = buildTree([
      ...REPO,
      adr('product/adr/0001-auth', 'Auth', 'proposed', 'team'),
      row('product/architecture', 'Architecture'),
    ])
    const legacy = groups.find((g) => g.key === DEPRECATED_KEY)!.children
    const tracker = legacy.find((g) => g.path === 'tracker')
    const product = groups.find((g) => g.path === 'product')
    expect(labels(tracker!.children)).toEqual(['Architecture: Project Tracker', 'ADRs'])
    expect(labels(product!.children)).toEqual(['Architecture', 'ADRs'])
  })
})

describe('buildTree order within a level', () => {
  it('orders pages by server position, then title', () => {
    const { groups } = buildTree([
      row('product/b', 'Bravo', { position: 1 }),
      row('product/c', 'Alpha', { position: 1 }),
      row('product/a', 'Zulu', { position: 0 }),
    ])
    expect(labels(groups[0].children)).toEqual(['Zulu', 'Alpha', 'Bravo'])
  })

  it('orders ADR pages by path (their number)', () => {
    const { groups } = buildTree(REPO)
    const legacy = groups.find((g) => g.key === DEPRECATED_KEY)!.children
    const adrs = legacy.find((g) => g.path === 'tracker')!.children.find((n) => n.adrFolder)!
    expect(adrs.children.map((n) => n.path)).toEqual([
      'tracker/adr/0002-sqlite',
      'tracker/adr/0010-cycles',
      'tracker/adr/0016-worker',
    ])
  })

  it('puts plain pages before folders and ADR folders last', () => {
    const { groups } = buildTree([
      adr('product/adr/0001-auth', 'Auth', 'accepted', 'team'),
      row('product/login/api', 'Login API'),
      row('product/overview', 'Overview', { position: 5 }),
    ])
    expect(labels(groups[0].children)).toEqual(['Overview', 'Login', 'ADRs'])
  })
})

describe('buildTree expansion', () => {
  it('expands every group and plain folder, and collapses ADR folders by default', () => {
    const { expandedKeys } = buildTree(REPO)
    expect(expandedKeys).toContain('dir:guides')
    expect(expandedKeys).not.toContain('dir:tracker/adr')
  })

  it('expands the Deprecated group with the other groups', () => {
    const { expandedKeys } = buildTree(REPO)
    expect(expandedKeys).toEqual(
      expect.arrayContaining([DEPRECATED_KEY, 'dir:conventions', 'dir:tracker']),
    )
  })

  it('expands the ADR folder holding the current page', () => {
    const { expandedKeys } = buildTree(REPO, { currentPath: 'tracker/adr/0016-worker' })
    expect(expandedKeys).toContain('dir:tracker/adr')
    expect(expandedKeys).toContain('dir:tracker')
  })

  it('keeps the ADR folder collapsed when the current page is elsewhere', () => {
    const { expandedKeys } = buildTree(REPO, { currentPath: 'tracker/architecture' })
    expect(expandedKeys).not.toContain('dir:tracker/adr')
  })
})

describe('buildTree helpers', () => {
  it('adrNumber takes the last segment’s leading digits', () => {
    expect(adrNumber('tracker/adr/0016-worker-container')).toBe('0016')
    expect(adrNumber('product/adr/12-x')).toBe('12')
    expect(adrNumber('product/login')).toBeNull()
  })

  it('ancestorKeys lists the folders above a page', () => {
    expect(ancestorKeys('tracker/adr/0016-worker')).toEqual([
      DEPRECATED_KEY,
      'dir:tracker',
      'dir:tracker/adr',
    ])
    expect(ancestorKeys('product/adr/0001-x')).toEqual(['dir:product', 'dir:product/adr'])
    expect(ancestorKeys('onboarding')).toEqual([])
    expect(ancestorKeys(undefined)).toEqual([])
  })

  it('breadcrumbLabels gives the group and folder labels, not the page', () => {
    expect(breadcrumbLabels('tracker/adr/0016-worker')).toEqual([
      'Deprecated',
      'Tracker architecture',
      'ADRs',
    ])
    expect(breadcrumbLabels('conventions/frontend')).toEqual(['Deprecated', 'Team conventions'])
    expect(
      breadcrumbLabels('product/login/api', [row('product/login', 'Login spec')]),
    ).toEqual(['Product architecture', 'Login spec'])
    expect(breadcrumbLabels('project/process')).toEqual(['Project'])
    expect(breadcrumbLabels('onboarding')).toEqual([])
  })

  it('keeps a markup title as plain text in the label', () => {
    const { groups } = buildTree([row('x/<img src=x onerror=alert(1)>', '<b>bold</b>')])
    expect(groups[0].children[0].label).toBe('<b>bold</b>')
  })
})

describe('buildTree prototype keys (WR-06)', () => {
  it.each(['constructor', 'toString', '__proto__', 'hasOwnProperty'])(
    'labels a %s/ folder from its segment, never an Object.prototype value',
    (segment) => {
      const rows = [row(`${segment}/notes`, 'Notes'), row('alpha', 'Alpha')]
      const { groups } = buildTree(rows)
      for (const group of groups) expect(typeof group.label).toBe('string')
      const crumbs = breadcrumbLabels(`${segment}/notes`, rows)
      for (const crumb of crumbs) expect(typeof crumb).toBe('string')
    },
  )
})
