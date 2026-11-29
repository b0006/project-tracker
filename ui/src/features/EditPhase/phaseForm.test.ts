import { describe, expect, it } from 'vitest'
import {
  bodyDiff,
  composeTitle,
  createDefaults,
  dependencyChoices,
  nextBacklogNum,
  nextWholeNum,
  normaliseSpecLabel,
  SPEC_LABEL_RE,
  splitTitle,
  toCreateBody,
  validatePhaseForm,
  type PhaseFormValues,
} from './phaseForm'

const values = (over: Partial<PhaseFormValues> = {}): PhaseFormValues => ({
  ...createDefaults([]),
  num: '16',
  theme: 'Files',
  scope: 'upload, previews',
  area: 'FULLSTACK',
  ...over,
})

const create = { mode: 'create' as const }

describe('composeTitle and splitTitle', () => {
  it('joins trimmed parts with one space, an em dash and one space', () => {
    expect(composeTitle('  Файлы ', ' загрузка, превью  ')).toBe('Файлы — загрузка, превью')
  })

  it('splits on the first dash and keeps a title without one as the theme', () => {
    expect(splitTitle('Files — upload — previews')).toEqual({
      theme: 'Files',
      scope: 'upload — previews',
    })
    expect(splitTitle('PWA and a queue')).toEqual({ theme: 'PWA and a queue', scope: '' })
  })
})

describe('default numbers', () => {
  it('takes the next whole number after the highest numbered phase, ignoring the backlog', () => {
    expect(nextWholeNum([{ num: '5.2' }, { num: '15' }, { num: '999.13' }])).toBe('16')
    expect(nextWholeNum([])).toBe('1')
  })

  it('takes the next free 999.x', () => {
    expect(nextBacklogNum([{ num: '999.2' }, { num: '999.13' }, { num: '15' }])).toBe('999.14')
    expect(nextBacklogNum([{ num: '3' }])).toBe('999.1')
  })
})

describe('validatePhaseForm', () => {
  it('accepts a complete numbered phase', () => {
    expect(validatePhaseForm(values(), create)).toEqual({})
  })

  it('asks for a number and refuses a leading zero', () => {
    expect(validatePhaseForm(values({ num: ' ' }), create).num).toBe('Give the phase a number.')
    expect(validatePhaseForm(values({ num: '05' }), create).num).toBe(
      'Use digits separated by dots, like 5, 5.2 or 999.4, with no leading zeros.',
    )
    expect(validatePhaseForm(values({ num: '999' }), create).num).toBeDefined()
  })

  it('asks for a theme, a scope and an area', () => {
    const errors = validatePhaseForm(values({ theme: '', scope: ' ', area: undefined }), create)
    expect(errors.theme).toBe('Give the phase a theme.')
    expect(errors.scope).toBe('List what the phase covers.')
    expect(errors.area).toBe('Pick an area.')
  })

  it('refuses the dash inside the theme', () => {
    expect(validatePhaseForm(values({ theme: 'A — B' }), create).theme).toBe(
      'Put the dash between the theme and the scope, not inside the theme.',
    )
  })

  it('keeps theme and scope under 200 characters together', () => {
    const ok = validatePhaseForm(values({ theme: 'T', scope: 'x'.repeat(196) }), create)
    expect(ok).toEqual({})
    expect(validatePhaseForm(values({ theme: 'T', scope: 'x'.repeat(197) }), create).scope).toBe(
      'Keep the theme and scope under 200 characters together.',
    )
  })

  it('asks a backlog item for a title under 200 characters and ignores theme and scope', () => {
    const backlog = values({ num: '999.4', theme: '', scope: '' })
    expect(validatePhaseForm(backlog, create).title).toBe('Give the item a title.')
    expect(validatePhaseForm({ ...backlog, title: 'y'.repeat(201) }, create).title).toBe(
      'Keep the title under 200 characters.',
    )
    expect(validatePhaseForm({ ...backlog, title: 'Free — any — text' }, create)).toEqual({})
  })

  it('allows 20 success criteria, not 21', () => {
    const twenty = Array.from({ length: 20 }, (_, i) => `c${i}`)
    expect(validatePhaseForm(values({ success_criteria: twenty }), create)).toEqual({})
    expect(
      validatePhaseForm(values({ success_criteria: [...twenty, 'one more'] }), create)
        .success_criteria,
    ).toBe('A phase can have up to 20 success criteria.')
  })

  it('drops blank criteria rows before counting', () => {
    const twenty = Array.from({ length: 20 }, (_, i) => `c${i}`)
    expect(
      validatePhaseForm(values({ success_criteria: [...twenty, '', '   '] }), create),
    ).toEqual({})
    expect(toCreateBody(values({ success_criteria: [' a ', '', 'b'] })).success_criteria).toEqual([
      'a',
      'b',
    ])
  })

  it('keeps each criterion under 500 characters', () => {
    expect(
      validatePhaseForm(values({ success_criteria: ['z'.repeat(501)] }), create).success_criteria,
    ).toBe('Keep each criterion under 500 characters.')
    expect(validatePhaseForm(values({ success_criteria: ['z'.repeat(500)] }), create)).toEqual({})
  })

  it('keeps the goal and the notes under 4,000 characters', () => {
    expect(validatePhaseForm(values({ goal: 'g'.repeat(4001) }), create).goal).toBe(
      'Keep the goal under 4,000 characters.',
    )
    expect(validatePhaseForm(values({ notes_md: 'n'.repeat(4001) }), create).notes_md).toBe(
      'Keep the notes under 4,000 characters.',
    )
    expect(validatePhaseForm(values({ goal: 'g'.repeat(4000) }), create)).toEqual({})
  })

  it('keeps the schedule under 100 characters', () => {
    expect(validatePhaseForm(values({ schedule: 's'.repeat(101) }), create).schedule).toBe(
      'Keep the schedule under 100 characters.',
    )
  })

  it('checks the spec label rule', () => {
    expect(validatePhaseForm(values({ spec_labels: ['spec:Bad'] }), create).spec_labels).toBe(
      'Spec labels use lowercase letters, numbers and dashes after spec:, like spec:login.',
    )
    expect(validatePhaseForm(values({ spec_labels: ['spec:login-2'] }), create)).toEqual({})
  })

  it('allows 10 spec labels, not 11', () => {
    const labels = Array.from({ length: 11 }, (_, i) => `spec:l${i}`)
    expect(validatePhaseForm(values({ spec_labels: labels }), create).spec_labels).toBe(
      'A phase can have up to 10 spec labels.',
    )
    expect(validatePhaseForm(values({ spec_labels: labels.slice(0, 10) }), create)).toEqual({})
  })

  it('refuses a dependency on the phase itself', () => {
    expect(
      validatePhaseForm(values({ num: '6', depends_on: ['5'] }), { mode: 'edit', selfNum: '5' })
        .depends_on,
    ).toBe('That makes a loop: 5 → 5. Remove one of these dependencies.')
    expect(validatePhaseForm(values({ num: '6', depends_on: ['6'] }), create).depends_on).toBe(
      'That makes a loop: 6 → 6. Remove one of these dependencies.',
    )
  })
})

describe('normaliseSpecLabel', () => {
  it('adds spec: when it is missing and keeps a full label', () => {
    expect(normaliseSpecLabel('messaging')).toBe('spec:messaging')
    expect(normaliseSpecLabel(' spec:login ')).toBe('spec:login')
  })

  it('lowercases, so any case gives the label the server accepts', () => {
    expect(normaliseSpecLabel('Messaging')).toBe('spec:messaging')
    expect(normaliseSpecLabel('SPEC:Login')).toBe('spec:login')
    expect(SPEC_LABEL_RE.test(normaliseSpecLabel('Voice-Rooms'))).toBe(true)
    // Not fixable by case: the rule still refuses it.
    expect(SPEC_LABEL_RE.test(normaliseSpecLabel('Сообщения'))).toBe(false)
  })
})

describe('dependencyChoices', () => {
  it('lists every other phase, numbered first then backlog, in number order', () => {
    const rows = ['999.10', '5.10', '6', '999.2', '5.9', '3'].map((num) => ({ num }))
    expect(dependencyChoices(rows, '6').map((r) => r.num)).toEqual([
      '3',
      '5.9',
      '5.10',
      '999.2',
      '999.10',
    ])
  })
})

describe('phase dates', () => {
  const window = { start_date: '2026-11-09', due_date: '2026-11-20' }

  it('accepts both dates in order, one day, or none', () => {
    expect(validatePhaseForm(values(window), create)).toEqual({})
    expect(
      validatePhaseForm(values({ start_date: '2026-11-09', due_date: '2026-11-09' }), create),
    ).toEqual({})
    expect(validatePhaseForm(values(), create)).toEqual({})
  })

  it('asks for the missing date on its own field', () => {
    expect(validatePhaseForm(values({ start_date: '2026-11-09' }), create)).toEqual({
      due_date: 'Set both dates, or clear both.',
    })
    expect(validatePhaseForm(values({ due_date: '2026-11-20' }), create)).toEqual({
      start_date: 'Set both dates, or clear both.',
    })
  })

  it('refuses a due date before the start', () => {
    expect(
      validatePhaseForm(values({ start_date: '2026-11-20', due_date: '2026-11-09' }), create),
    ).toEqual({ due_date: "The due date can't be before the start date." })
  })

  it('sends the dates as YYYY-MM-DD, or null when empty', () => {
    expect(toCreateBody(values(window))).toMatchObject(window)
    expect(toCreateBody(values())).toMatchObject({ start_date: null, due_date: null })
  })

  it('patches the dates as a pair: set, move one, clear', () => {
    const none = toCreateBody(values())
    const set = toCreateBody(values(window))
    expect(bodyDiff(none, set)).toEqual(window)
    expect(bodyDiff(set, toCreateBody(values({ ...window, due_date: '2026-11-27' })))).toEqual({
      start_date: '2026-11-09',
      due_date: '2026-11-27',
    })
    expect(bodyDiff(set, none)).toEqual({ start_date: null, due_date: null })
    expect(bodyDiff(set, set)).toEqual({})
  })
})
