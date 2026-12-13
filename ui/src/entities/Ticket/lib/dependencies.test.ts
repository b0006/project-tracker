import { describe, expect, it } from 'vitest'
import {
  dependenciesForbidden,
  dependenciesGeneric,
  dependenciesUnknown,
  MAX_NEEDS,
  needsCapLine,
  dependencyErrorParts,
} from '@/entities/Ticket'

const err = (status: number, data: Record<string, unknown>) => ({ status, data })

describe('dependencyErrorParts (UI-SPEC "Error code → copy")', () => {
  it('forbidden reads the card-local line, not the global lead-only one', () => {
    expect(dependencyErrorParts(err(403, { detail: 'x', code: 'forbidden' }))).toEqual({
      line: dependenciesForbidden(),
    })
    expect(dependenciesForbidden('en')).toBe('Only a lead or a sub-lead can change dependencies.')
  })

  it('dependency_cycle reads the loop line plus the path joined with arrows', () => {
    const e = err(422, { detail: 'x', code: 'dependency_cycle', path: ['UL-12', 'UL-9', 'UL-12'] })
    expect(dependencyErrorParts(e)).toEqual({
      line: 'That would make tickets wait on each other in a loop:',
      detail: 'UL-12 → UL-9 → UL-12',
    })
  })

  it('a path that is not a string list shows the line alone', () => {
    for (const path of [undefined, 'UL-1', [1, 2], ['UL-1', 2], []]) {
      const e = err(422, { detail: 'x', code: 'dependency_cycle', path })
      expect(dependencyErrorParts(e)).toEqual({
        line: 'That would make tickets wait on each other in a loop:',
      })
    }
  })

  it('unknown_ticket_keys reads the card-local line plus the keys', () => {
    const e = err(422, { detail: 'x', code: 'unknown_ticket_keys', keys: ['UL-99'] })
    expect(dependencyErrorParts(e)).toEqual({ line: dependenciesUnknown(), detail: 'UL-99' })
    expect(dependenciesUnknown('en')).toBe(
      "Some of these tickets don't exist anymore. Reload the page and try again.",
    )
  })

  it('dependency_self, too_many_dependencies, invalid_ticket_key and not_found use the global lines', () => {
    expect(dependencyErrorParts(err(422, { code: 'dependency_self' }))).toEqual({
      line: "A ticket can't need itself.",
    })
    expect(dependencyErrorParts(err(422, { code: 'too_many_dependencies' }))).toEqual({
      line: 'A ticket can need up to 30 other tickets.',
    })
    expect(dependencyErrorParts(err(422, { code: 'invalid_ticket_key' }))).toEqual({
      line: 'Use a ticket key like UL-42, or just the number.',
    })
    expect(dependencyErrorParts(err(404, { code: 'not_found' }))).toEqual({
      line: "We couldn't find that. It may have been deleted.",
    })
  })

  it('an unknown code or no code reads the generic dependency line', () => {
    expect(dependencyErrorParts(err(500, { code: 'something_new' }))).toEqual({
      line: "Couldn't update dependencies. Reload the page and try again.",
    })
    expect(dependencyErrorParts(new Error('boom'))).toEqual({ line: dependenciesGeneric() })
  })

  it('the card lines are language-aware and keep their English under en', () => {
    expect(dependencyErrorParts(err(403, { code: 'forbidden' }), 'ru').line).toBe(
      'Менять зависимости может только лид или сублид.',
    )
    expect(needsCapLine('ru')).toBe('Тикет может зависеть максимум от 30 других тикетов.')
    expect(needsCapLine('en')).toBe('A ticket can need up to 30 other tickets.')
  })

  it('the cap is 30 and its line', () => {
    expect(MAX_NEEDS).toBe(30)
    expect(needsCapLine()).toBe('A ticket can need up to 30 other tickets.')
  })
})
