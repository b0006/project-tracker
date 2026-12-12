import { describe, expect, it } from 'vitest'
import { KIND_LABEL, describeEvent, type ActivityEvent, type EventKind } from '@/entities/Notification'

const nameOf = (id: number | null | undefined) => (id === 1 ? 'Lena' : id == null ? '—' : `#${id}`)

const event = (
  kind: EventKind | string,
  payload: Record<string, unknown> = {},
  actor_id: number | null = 1,
): ActivityEvent => ({
  id: 1,
  ticket_id: 42,
  ticket_key: 'UL-42',
  actor_id,
  kind: kind as EventKind,
  payload_json: payload,
  created_at: '2026-11-09T10:00:00Z',
})

const summary = (kind: string, payload: Record<string, unknown> = {}) =>
  describeEvent(event(kind, payload), nameOf, 'en').summary

describe('describeEvent: CYCLE_CHANGE', () => {
  it('plan, none → K reads "added it to K"', () => {
    expect(summary('CYCLE_CHANGE', { from: null, to: '2026-W46', reason: 'plan' })).toBe(
      'added it to 2026-W46',
    )
  })

  it('plan, K → none reads "removed it from K"', () => {
    expect(summary('CYCLE_CHANGE', { from: '2026-W46', to: null, reason: 'plan' })).toBe(
      'removed it from 2026-W46',
    )
  })

  it('auto_add reads "added it to K on moving to IN_PROGRESS"', () => {
    expect(summary('CYCLE_CHANGE', { to: '2026-W46', reason: 'auto_add' })).toBe(
      'added it to 2026-W46 on moving to IN_PROGRESS',
    )
  })

  it('carry_over reads "carried it over from K1 to K2"', () => {
    expect(summary('CYCLE_CHANGE', { from: '2026-W45', to: '2026-W46', reason: 'carry_over' })).toBe(
      'carried it over from 2026-W45 to 2026-W46',
    )
  })

  it('an unknown reason falls back to "cycle from → to" with none for a missing side', () => {
    expect(summary('CYCLE_CHANGE', { from: '2026-W45', to: null, reason: 'mystery' })).toBe(
      'cycle 2026-W45 → none',
    )
    expect(summary('CYCLE_CHANGE', {})).toBe('cycle none → none')
  })
})

describe('describeEvent: actor', () => {
  it('a null actor is "Tracker"', () => {
    const d = describeEvent(
      event('CYCLE_CHANGE', { from: '2026-W45', to: '2026-W46', reason: 'carry_over' }, null),
      nameOf,
      'en',
    )
    expect(d.actor).toBe('Tracker')
  })

  it('a known actor is named through nameOf', () => {
    expect(describeEvent(event('CLOSE'), nameOf, 'en').actor).toBe('Lena')
  })
})

describe('describeEvent: existing kinds keep their wording', () => {
  it.each([
    ['CREATE', { title: 'Fix login' }, 'created: Fix login'],
    ['CREATE', {}, 'created the ticket'],
    ['EDIT', { field: 'title' }, 'edited title'],
    ['STATUS_CHANGE', { from: 'TODO', to: 'IN_PROGRESS' }, 'status TODO → IN_PROGRESS'],
    ['ASSIGNEE_CHANGE', { from: [], to: [1] }, 'assignee changed'],
    ['AREA_CHANGE', { from: 'FRONTEND', to: 'BACKEND' }, 'area FRONTEND → BACKEND'],
    ['PRIORITY_CHANGE', { from: 'LOW', to: 'HIGH' }, 'priority LOW → HIGH'],
    ['TYPE_CHANGE', { from: 'TASK', to: 'BUG' }, 'type TASK → BUG'],
    ['LABEL_CHANGE', {}, 'labels updated'],
    ['COMMENT_ADD', { excerpt: 'Looks good' }, 'commented: "Looks good"'],
    ['COMMENT_EDIT', {}, 'edited a comment'],
    ['COMMENT_DELETE', {}, 'deleted a comment'],
    ['ATTACHMENT_ADD', { filename: 'a.png' }, 'attached a.png'],
    ['ATTACHMENT_DELETE', { filename: 'a.png' }, 'removed a.png'],
    ['CLOSE', {}, 'closed'],
    ['REOPEN', {}, 'reopened'],
    ['WATCH', {}, 'watch'],
    ['SOMETHING_NEW', {}, 'something new'],
  ])('%s %j → %s', (kind, payload, expected) => {
    expect(summary(kind, payload)).toBe(expected)
  })
})

describe('describeEvent: GitHub (D-17, U28)', () => {
  const gh = (payload: Record<string, unknown>, kind = 'GIT_LINK', actor_id: number | null = 99) =>
    describeEvent(event(kind, payload, actor_id), nameOf, 'en')

  it('credits the github system user (not in the users list) to GitHub', () => {
    expect(gh({ change: 'linked', kind: 'pr', pr: 12, source: 'github' }).actor).toBe('GitHub')
  })

  it('credits a mapped teammate by name', () => {
    expect(gh({ change: 'linked', kind: 'pr', pr: 12, source: 'github' }, 'GIT_LINK', 1).actor).toBe(
      'Lena',
    )
  })

  it('an unknown actor without source github keeps the #id fallback', () => {
    expect(gh({ change: 'linked_manually', kind: 'pr', pr: 12, source: 'manual' }).actor).toBe('#99')
  })

  it.each([
    [{ from: 'IN_PROGRESS', to: 'IN_REVIEW', source: 'github', pr: 12, ref: 'feat/UL-42-login' }, 'status IN_PROGRESS → IN_REVIEW · from PR #12'],
    [{ from: 'TODO', to: 'IN_PROGRESS', source: 'github', ref: 'feat/UL-42-login', pr: null }, 'status TODO → IN_PROGRESS · from branch feat/UL-42-login'],
    [{ from: 'IN_REVIEW', to: 'DONE', source: 'github', via: 'reconcile' }, 'status IN_REVIEW → DONE'],
    [{ from: 'TODO', to: 'IN_PROGRESS' }, 'status TODO → IN_PROGRESS'],
  ])('STATUS_CHANGE %j → %s', (payload, expected) => {
    expect(gh(payload, 'STATUS_CHANGE').summary).toBe(expected)
  })

  it.each([
    [{ change: 'linked', kind: 'pr', pr: 12 }, 'linked PR #12'],
    [{ change: 'linked', kind: 'branch', ref: 'feat/UL-42-login' }, 'linked branch feat/UL-42-login'],
    [{ change: 'revert_linked', kind: 'pr', pr: 14 }, "linked revert PR #14 (it doesn't move the ticket)"],
    [{ change: 'revert_linked', kind: 'branch', ref: 'revert-12' }, "linked revert branch revert-12 (it doesn't move the ticket)"],
    [{ change: 'unlinked', kind: 'pr', pr: 12 }, 'unlinked PR #12'],
    [{ change: 'review_changed', kind: 'pr', pr: 12, review: 'changes_requested' }, 'PR #12: changes requested'],
    [{ change: 'review_changed', kind: 'pr', pr: 12, review: 'approved' }, 'PR #12: approved'],
    [{ change: 'review_changed', kind: 'pr', pr: 12, review: 'review_required' }, 'PR #12: review needed'],
    [{ change: 'ci_changed', kind: 'pr', pr: 12, ci: 'failure' }, 'PR #12: CI failing'],
    [{ change: 'ci_changed', kind: 'pr', pr: 12, ci: 'success' }, 'PR #12: CI passed'],
    [{ change: 'ci_changed', kind: 'pr', pr: 12, ci: 'pending' }, 'PR #12: CI running'],
    [{ change: 'linked_manually', kind: 'pr', pr: 12 }, 'linked PR #12 by hand'],
    // Phase 6 D-07: a PR review request to the mapped reviewer.
    [{ change: 'review_requested', kind: 'pr', pr: 12 }, 'PR #12: review requested'],
    [{ change: 'review_requested', kind: 'pr' }, 'GitHub update'],
    [{ change: 'something_new', kind: 'pr', pr: 12 }, 'GitHub update'],
    [{ change: 'ci_changed', kind: 'pr', pr: 12, ci: 'weird' }, 'GitHub update'],
    [{ change: 'linked', kind: 'pr' }, 'GitHub update'],
    [{}, 'GitHub update'],
  ])('GIT_LINK %j → %s', (payload, expected) => {
    expect(gh({ source: 'github', ...payload }).summary).toBe(expected)
  })

  it('a markup ref stays a plain string (rendered as React text)', () => {
    const ref = '<img src=x onerror=alert(1)>'
    expect(gh({ change: 'linked', kind: 'branch', ref, source: 'github' }).summary).toBe(
      `linked branch ${ref}`,
    )
  })

  it('KIND_LABEL.GIT_LINK is GitHub update', () => {
    expect(KIND_LABEL.GIT_LINK).toBe('GitHub update')
  })
})


describe('describeEvent: PHASE_CHANGE (D-05, U28)', () => {
  it('reads a move into a phase', () => {
    expect(describeEvent(event('PHASE_CHANGE', { from: null, to: '5' }), nameOf, 'en')).toEqual({
      actor: 'Lena',
      summary: 'moved it to phase 5',
    })
  })

  it('reads a move between phases with their numbers as typed', () => {
    expect(summary('PHASE_CHANGE', { from: '4', to: '5' })).toBe(
      'moved it from phase 4 to phase 5',
    )
    expect(summary('PHASE_CHANGE', { from: '5.9', to: '999.10' })).toBe(
      'moved it from phase 5.9 to phase 999.10',
    )
  })

  it('reads a move out of a phase', () => {
    expect(summary('PHASE_CHANGE', { from: '5', to: null })).toBe('removed it from phase 5')
  })

  it('falls back to a plain arrow for an empty or malformed payload', () => {
    expect(summary('PHASE_CHANGE', {})).toBe('phase none → none')
    expect(summary('PHASE_CHANGE', { from: '', to: 5 })).toBe('phase none → none')
  })

  it('has its own fallback kind word', () => {
    expect(KIND_LABEL.PHASE_CHANGE).toBe('phase change')
  })
})

describe('describeEvent: TZ_CHANGE (D-10, U21)', () => {
  it('reads one link, credited to the actor', () => {
    expect(describeEvent(event('TZ_CHANGE', { added: ['TZ-CHAT-03'], removed: [] }), nameOf, 'en')).toEqual({
      actor: 'Lena',
      summary: 'linked TZ-CHAT-03',
    })
  })

  it('reads two links, an unlink, and both at once', () => {
    expect(summary('TZ_CHANGE', { added: ['TZ-CHAT-03', 'TZ-CHAT-04'], removed: [] })).toBe(
      'linked TZ-CHAT-03, TZ-CHAT-04',
    )
    expect(summary('TZ_CHANGE', { added: [], removed: ['TZ-CHAT-05'] })).toBe(
      'unlinked TZ-CHAT-05',
    )
    expect(summary('TZ_CHANGE', { added: ['TZ-CHAT-03'], removed: ['TZ-CHAT-05'] })).toBe(
      'linked TZ-CHAT-03 and unlinked TZ-CHAT-05',
    )
  })

  it('shows the first 3 codes on a side, then "and {m} more"', () => {
    const added = ['TZ-BE-01', 'TZ-BE-02', 'TZ-BE-03', 'TZ-BE-04', 'TZ-BE-05', 'TZ-BE-06', 'TZ-BE-07']
    expect(summary('TZ_CHANGE', { added, removed: [] })).toBe(
      'linked TZ-BE-01, TZ-BE-02, TZ-BE-03 and 4 more',
    )
    expect(summary('TZ_CHANGE', { added: [], removed: added.slice(0, 3) })).toBe(
      'unlinked TZ-BE-01, TZ-BE-02, TZ-BE-03',
    )
  })

  it('joins two sides with "; " when one is cut short, so there is only one "and" a side', () => {
    const many = ['TZ-BE-01', 'TZ-BE-02', 'TZ-BE-03', 'TZ-BE-04', 'TZ-BE-05', 'TZ-BE-06', 'TZ-BE-07']
    expect(summary('TZ_CHANGE', { added: many, removed: ['TZ-BE-09'] })).toBe(
      'linked TZ-BE-01, TZ-BE-02, TZ-BE-03 and 4 more; unlinked TZ-BE-09',
    )
    expect(summary('TZ_CHANGE', { added: ['TZ-BE-09'], removed: many.slice(0, 5) })).toBe(
      'linked TZ-BE-09; unlinked TZ-BE-01, TZ-BE-02, TZ-BE-03 and 2 more',
    )
    // Three codes on each side are shown in full: one "and" between the sides.
    expect(summary('TZ_CHANGE', { added: many.slice(0, 3), removed: ['TZ-BE-09'] })).toBe(
      'linked TZ-BE-01, TZ-BE-02, TZ-BE-03 and unlinked TZ-BE-09',
    )
  })

  it('falls back to the kind word for an empty or malformed payload', () => {
    expect(summary('TZ_CHANGE', {})).toBe('ТЗ links')
    expect(summary('TZ_CHANGE', { added: [], removed: [] })).toBe('ТЗ links')
    expect(summary('TZ_CHANGE', { added: 'TZ-CHAT-03', removed: [] })).toBe('ТЗ links')
    expect(summary('TZ_CHANGE', { added: [3], removed: [] })).toBe('ТЗ links')
  })

  it('a markup code stays a plain string (rendered as React text)', () => {
    const code = '<img src=x onerror=alert(1)>'
    expect(summary('TZ_CHANGE', { added: [code], removed: [] })).toBe(`linked ${code}`)
  })

  it('has its own fallback kind word', () => {
    expect(KIND_LABEL.TZ_CHANGE).toBe('ТЗ links')
  })
})

describe('describeEvent: DEPENDENCY_CHANGE (Phase 9 D-06, UI-SPEC P14)', () => {
  it('reads one added need, credited to the actor', () => {
    expect(describeEvent(event('DEPENDENCY_CHANGE', { added: ['UL-7'], removed: [] }), nameOf, 'en')).toEqual({
      actor: 'Lena',
      summary: 'added UL-7 to Needs',
    })
  })

  it('reads two added needs, a removed one, and both at once', () => {
    expect(summary('DEPENDENCY_CHANGE', { added: ['UL-7', 'UL-8'], removed: [] })).toBe(
      'added UL-7, UL-8 to Needs',
    )
    expect(summary('DEPENDENCY_CHANGE', { added: [], removed: ['UL-9'] })).toBe('removed UL-9 from Needs')
    expect(summary('DEPENDENCY_CHANGE', { added: ['UL-7'], removed: ['UL-9'] })).toBe(
      'added UL-7 to Needs and removed UL-9',
    )
  })

  it('shows the first 3 keys on a side, then "and {m} more"', () => {
    const many = ['UL-7', 'UL-8', 'UL-9', 'UL-10', 'UL-11', 'UL-12', 'UL-13']
    expect(summary('DEPENDENCY_CHANGE', { added: many, removed: [] })).toBe(
      'added UL-7, UL-8, UL-9 and 4 more to Needs',
    )
    expect(summary('DEPENDENCY_CHANGE', { added: [], removed: many.slice(0, 5) })).toBe(
      'removed UL-7, UL-8, UL-9 and 2 more from Needs',
    )
  })

  it('joins the sides with "; " when one is cut short', () => {
    const many = ['UL-7', 'UL-8', 'UL-9', 'UL-10', 'UL-11', 'UL-12', 'UL-13']
    expect(summary('DEPENDENCY_CHANGE', { added: many, removed: ['UL-2'] })).toBe(
      'added UL-7, UL-8, UL-9 and 4 more to Needs; removed UL-2',
    )
    expect(summary('DEPENDENCY_CHANGE', { added: ['UL-2'], removed: many.slice(0, 4) })).toBe(
      'added UL-2 to Needs; removed UL-7, UL-8, UL-9 and 1 more',
    )
    // Three keys on a side are shown in full: one "and" between the sides.
    expect(summary('DEPENDENCY_CHANGE', { added: many.slice(0, 3), removed: ['UL-2'] })).toBe(
      'added UL-7, UL-8, UL-9 to Needs and removed UL-2',
    )
  })

  it('falls back to the kind word for an empty or malformed payload', () => {
    expect(summary('DEPENDENCY_CHANGE', {})).toBe('dependencies')
    expect(summary('DEPENDENCY_CHANGE', { added: [], removed: [] })).toBe('dependencies')
    expect(summary('DEPENDENCY_CHANGE', { added: 'x' })).toBe('dependencies')
    expect(summary('DEPENDENCY_CHANGE', { added: [7], removed: [] })).toBe('dependencies')
  })

  it('a markup key stays a plain string (rendered as React text)', () => {
    const key = '<img src=x onerror=alert(1)>'
    expect(summary('DEPENDENCY_CHANGE', { added: [key], removed: [] })).toBe(`added ${key} to Needs`)
  })

  it('has its own fallback kind word', () => {
    expect(KIND_LABEL.DEPENDENCY_CHANGE).toBe('dependencies')
  })
})
