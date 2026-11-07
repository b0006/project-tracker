import { describe, expect, it } from 'vitest'
import { describeEvent, type ActivityEvent, type EventKind } from '@/entities/Notification'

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
  describeEvent(event(kind, payload), nameOf).summary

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
    )
    expect(d.actor).toBe('Tracker')
  })

  it('a known actor is named through nameOf', () => {
    expect(describeEvent(event('CLOSE'), nameOf).actor).toBe('Lena')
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
