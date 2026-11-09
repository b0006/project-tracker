import { describe, expect, it } from 'vitest'
import {
  comparePhaseNum,
  isBacklogNum,
  isValidPhaseNum,
  numKey,
  PHASE_NUM_RE,
  sortByNum,
} from './phaseNum'

// The cases mirror api/src/tests/test_phase_nums.py: the client must accept exactly what the
// server accepts (D-01) and sort the same way (UI-SPEC U31).
describe('isValidPhaseNum', () => {
  it.each(['0', '5', '5.2', '9999', '999.0', '999.13', '1.2.3.4'])('accepts %s', (num) => {
    expect(isValidPhaseNum(num)).toBe(true)
  })

  it.each([
    '',
    ' ',
    '05',
    '5.02',
    '10000',
    '1.2.3.4.5',
    '5.',
    '.5',
    '5..2',
    'a',
    '5,2',
    '999',
    '..%2Fusers',
    '5/2',
    ' 5',
  ])('refuses %j', (num) => {
    expect(isValidPhaseNum(num)).toBe(false)
  })

  it('keeps the bare backlog root out of the regex check only', () => {
    // "999" matches the shape; only isValidPhaseNum refuses it (it is not a phase).
    expect(PHASE_NUM_RE.test('999')).toBe(true)
    expect(isValidPhaseNum('999')).toBe(false)
  })
})

describe('comparePhaseNum', () => {
  it('orders by integer segments and puts the backlog after the numbered phases', () => {
    const nums = ['5.10', '5.9', '999.10', '999.2', '5', '5.0', '10', '998.9']
    expect([...nums].sort(comparePhaseNum)).toEqual([
      '5',
      '5.0',
      '5.9',
      '5.10',
      '10',
      '998.9',
      '999.2',
      '999.10',
    ])
  })

  it('never ties two distinct numbers', () => {
    const nums = ['0', '5', '5.0', '5.0.0', '5.1', '5.10', '50', '999.1', '999.10', '1.2.3.4']
    for (const a of nums) {
      for (const b of nums) {
        if (a !== b) expect(comparePhaseNum(a, b)).not.toBe(0)
      }
    }
  })

  it('reads the segments as integers, never as a float', () => {
    expect(numKey('5.10')).toEqual([5, 10])
    expect(comparePhaseNum('5.10', '5.1')).toBeGreaterThan(0)
  })
})

describe('isBacklogNum', () => {
  it('is true only for a first segment of 999', () => {
    expect(isBacklogNum('999.1')).toBe(true)
    expect(isBacklogNum('999.13')).toBe(true)
    expect(isBacklogNum('998.9')).toBe(false)
    expect(isBacklogNum('9999')).toBe(false)
    expect(isBacklogNum('5.999')).toBe(false)
  })
})

describe('sortByNum', () => {
  it('returns a sorted copy and leaves frozen input alone', () => {
    const rows = Object.freeze([
      { num: '999.10' },
      { num: '5.10' },
      { num: '999.2' },
      { num: '5.9' },
    ])
    expect(sortByNum(rows).map((r) => r.num)).toEqual(['5.9', '5.10', '999.2', '999.10'])
    expect(rows.map((r) => r.num)).toEqual(['999.10', '5.10', '999.2', '5.9'])
  })
})
