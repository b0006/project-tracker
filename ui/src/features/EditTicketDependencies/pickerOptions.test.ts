import { describe, expect, it } from 'vitest'
import type { SearchHit } from '@/entities/Ticket'
import { pickerOptions } from './pickerOptions'

const hit = (id: number, over: Partial<SearchHit> = {}): SearchHit => ({
  kind: 'ticket',
  ticket_id: id,
  ticket_key: `UL-${id}`,
  id,
  title: `Ticket ${id}`,
  snippet: '',
  rank: 1,
  created_at: '2026-11-01T10:00:00Z',
  exact: false,
  ...over,
})

describe('pickerOptions (UI-SPEC P10, Contract 1 "Search")', () => {
  it('keeps ticket hits only, deduped by ticket_id, in server order, without self and both lists', () => {
    const hits = [
      hit(57, { exact: true }),
      hit(42),
      hit(7),
      hit(60, { kind: 'comment', id: 900 }),
      hit(61),
      hit(9),
      hit(57, { id: 57 }),
      hit(60),
    ]
    const keys = pickerOptions(hits, { self: 'UL-42', excluded: ['UL-7', 'UL-9'] }).map(
      (h) => h.ticket_key,
    )
    expect(keys).toEqual(['UL-57', 'UL-61', 'UL-60'])
  })

  it('answers [] for no hits', () => {
    expect(pickerOptions(undefined, { self: 'UL-42', excluded: [] })).toEqual([])
    expect(pickerOptions([], { self: 'UL-42', excluded: [] })).toEqual([])
  })
})
