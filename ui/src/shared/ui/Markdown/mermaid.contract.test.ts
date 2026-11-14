import mermaid from 'mermaid'
import { describe, expect, it } from 'vitest'

// The real mermaid 12.2.0 parser, no mock: jsdom cannot render, but parse works (RESEARCH
// Pitfall 4). The sample is written for this test in the shape the lead pastes into
// `product/db-schema` (quoted entity names, Cyrillic labels, a self relation, a many-to-many).
// Plan 11-05 adds the generator's golden diagrams here.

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

  it('rejects an unclosed attribute block', async () => {
    await expect(mermaid.parse('erDiagram\n  "User" {\n    String id PK\n')).rejects.toThrow()
  })
})
