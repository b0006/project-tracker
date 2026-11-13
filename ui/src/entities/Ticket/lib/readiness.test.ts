import { describe, expect, it } from 'vitest'
import { isReadinessEmpty, readinessView } from './readiness'

const ready = { ready: true, blocked_by: [], blocks_count: 0 }
const NONE = { ready: false, blockedBy: [], blocksCount: 0 }

// UI-SPEC "Readiness tag" rule table and the Test hooks row for `readinessView`.
describe('readinessView', () => {
  it.each(['DONE', 'WONTFIX'])('%s shows nothing, even with open needs or blocked tickets', (status) => {
    expect(readinessView(status, { ready: false, blocked_by: ['UL-8'], blocks_count: 4 })).toEqual(NONE)
    expect(readinessView(status, ready)).toEqual(NONE)
  })

  it.each(['IDEA', 'BACKLOG', 'TODO'])('%s with every need closed reads Ready', (status) => {
    expect(readinessView(status, ready)).toEqual({ ready: true, blockedBy: [], blocksCount: 0 })
  })

  it.each(['IN_PROGRESS', 'IN_REVIEW', 'BLOCKED'])('%s with every need closed shows no Ready', (status) => {
    expect(readinessView(status, ready)).toEqual(NONE)
  })

  it('a started ticket that blocks others shows Blocks only', () => {
    expect(readinessView('IN_PROGRESS', { ...ready, blocks_count: 3 })).toEqual({
      ready: false,
      blockedBy: [],
      blocksCount: 3,
    })
  })

  it.each(['IDEA', 'TODO', 'IN_PROGRESS', 'IN_REVIEW', 'BLOCKED'])(
    '%s with open needs reads Blocked by, and Blocks after it',
    (status) => {
      expect(readinessView(status, { ready: false, blocked_by: ['UL-8'], blocks_count: 2 })).toEqual({
        ready: false,
        blockedBy: ['UL-8'],
        blocksCount: 2,
      })
    },
  )

  it('a ready TODO that blocks others shows Ready and Blocks', () => {
    expect(readinessView('TODO', { ...ready, blocks_count: 1 })).toEqual({
      ready: true,
      blockedBy: [],
      blocksCount: 1,
    })
  })

  it('no readiness (an old cached row) shows nothing', () => {
    expect(readinessView('TODO', undefined)).toEqual(NONE)
    expect(readinessView('TODO', null)).toEqual(NONE)
  })

  it('missing or malformed fields read as nothing open and nothing blocked', () => {
    expect(readinessView('TODO', {})).toEqual({ ready: true, blockedBy: [], blocksCount: 0 })
    expect(
      readinessView('TODO', { blocked_by: 'UL-8' as unknown as string[], blocks_count: -1 }),
    ).toEqual({ ready: true, blockedBy: [], blocksCount: 0 })
  })

  it('isReadinessEmpty is true only when no tag applies', () => {
    expect(isReadinessEmpty(readinessView('DONE', ready))).toBe(true)
    expect(isReadinessEmpty(readinessView('TODO', ready))).toBe(false)
    expect(isReadinessEmpty(readinessView('IN_PROGRESS', { ...ready, blocks_count: 1 }))).toBe(false)
  })
})
