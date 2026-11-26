import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import mermaid from 'mermaid'
import { describe, expect, it } from 'vitest'
import { mermaidConfig } from './mermaidLoader'

// The real mermaid 12.2.0 parser, no mock: jsdom cannot render, but parse works (RESEARCH
// Pitfall 4). The sample is written for this test in the shape the lead pastes into
// `product/db-schema` (quoted entity names, Cyrillic labels, a self relation, a many-to-many).
// The generator's golden diagrams (11-02, `api/src/core/schema_doc.py`) are parsed here too, so
// the generated schema page always draws with the mermaid release the UI ships (D-05, D-13).

const SAMPLE = `erDiagram
  "Workspace" ||--o{ "Channel" : "содержит"
  "User" |o--o{ "User" : "пригласил"
  "Channel" }o--o{ "User" : "участники"
  "Workspace" {
    String id PK
    String name
    DateTime createdAt
  }
  "User" {
    String id PK
    String email UK
    String invitedById FK
  }
`

describe('mermaid contract', () => {
  it('parses a draft-style erDiagram with Cyrillic labels, a self and a many-to-many relation', async () => {
    await expect(mermaid.parse(SAMPLE)).resolves.toMatchObject({ diagramType: 'er' })
  })

  it('rejects a type named like a key marker, which is why the generator suffixes it (WR-03)', async () => {
    await expect(mermaid.parse('erDiagram\n  "User" {\n    Uk country\n  }\n')).rejects.toThrow()
    await expect(
      mermaid.parse('erDiagram\n  "User" {\n    Uk_ country\n  }\n'),
    ).resolves.toMatchObject({ diagramType: 'er' })
  })

  it('rejects an unclosed attribute block', async () => {
    await expect(mermaid.parse('erDiagram\n  "User" {\n    String id PK\n')).rejects.toThrow()
  })
})

/** The api fixtures, from this file's directory (the CI ui job checks out the whole repo). A
 * plain path, not `new URL(…, import.meta.url)`, which Vite would turn into an asset import. */
const FIXTURES = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../../api/src/tests/fixtures/prisma',
)

const golden = (name: string) => readFileSync(resolve(FIXTURES, name), 'utf8')

/** The page's one mermaid fence, without the fence lines. */
const mermaidFence = (markdown: string) => {
  const fences = [...markdown.matchAll(/^```mermaid\n([\s\S]*?)^```$/gm)]
  expect(fences).toHaveLength(1)
  return fences[0][1]
}

describe("mermaid contract: the generator's goldens", () => {
  it('parses the diagram of planktonic_sample.expected.md', async () => {
    const diagram = mermaidFence(golden('planktonic_sample.expected.md'))
    // The tricky shapes are inside what is parsed: a keyword-named entity, a renamed `pk` field,
    // an enum type named `Uk` (WR-03), an Unsupported type, a self relation and a many-to-many.
    expect(diagram).toMatch(/^erDiagram\n/)
    expect(diagram).toContain('"end" {')
    expect(diagram).toContain('Int pk_')
    expect(diagram).toContain('Uk_ country')
    expect(diagram).toContain('Unsupported embedding')
    expect(diagram).toContain('"Message" |o--o{ "Message" : "parent"')
    expect(diagram).toContain('"Message" }o--o{ "Task" : "tasks"')
    await expect(mermaid.parse(diagram)).resolves.toMatchObject({ diagramType: 'er' })
  })

  it('parses the entities-only diagram planktonic_sample.entities.mmd', async () => {
    const diagram = golden('planktonic_sample.entities.mmd')
    // Bare quoted entity lines (no attribute block) and the same relations.
    expect(diagram).toMatch(/^erDiagram\n/)
    expect(diagram).toMatch(/^ +"end"$/m)
    expect(diagram).toMatch(/^ +"User"$/m)
    expect(diagram).toContain('"Message" |o--o{ "Message" : "parent"')
    expect(diagram).toContain('"Message" }o--o{ "Task" : "tasks"')
    await expect(mermaid.parse(diagram)).resolves.toMatchObject({ diagramType: 'er' })
  })
})

describe('mermaid contract: a diagram cannot loosen the pinned config (WR-04)', () => {
  it.each([
    ['an init directive', '%%{init: {"layout": "elk", "look": "neo"}}%%\nflowchart TD\n  A-->B\n'],
    ['front matter', '---\nconfig:\n  layout: elk\n  look: handDrawn\n---\nflowchart TD\n  A-->B\n'],
  ])('keeps dagre and the classic look against %s', async (_how, source) => {
    mermaid.initialize(mermaidConfig(false))
    const result = await mermaid.parse(source)
    expect(result).toMatchObject({ diagramType: 'flowchart-v2' })
    expect(result && result.config).not.toHaveProperty('layout')
    expect(result && result.config).not.toHaveProperty('look')
    const config = mermaid.mermaidAPI.getConfig()
    expect(config.layout).toBe('dagre')
    expect(config.look).toBe('classic')
    expect(config.securityLevel).toBe('strict')
  })
})
