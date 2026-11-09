import { describe, expect, it } from 'vitest'
import type { TzItemRow } from '@/entities/TzItem'
import { buildTzOptions, matchTzOption } from './tzOptions'

const row = (code: string, text: string, sectionTitle: string): TzItemRow => ({
  code,
  optional: false,
  required: true,
  section: code.split('-')[1],
  section_title: sectionTitle,
  spec_line: null,
  status: 'NOT_STARTED',
  status_set_at: null,
  suggested_status: 'NOT_STARTED',
  suggestion_differs: false,
  text,
  tickets: [],
})

// In the server's (spec) order, which is not alphabetical: FE before CHAT on purpose.
const ITEMS = [
  row('TZ-FE-01', 'Адаптивная вёрстка до 320px', 'Фронтенд'),
  row('TZ-CHAT-03', 'СОЗДАНИЕ КАНАЛОВ и личных сообщений', 'Чат'),
  row('TZ-CHAT-04', 'Поиск по сообщениям', 'Чат'),
]

describe('buildTzOptions (U17, U20)', () => {
  it('makes one group per section in the given order, labelled {code} · {title}', () => {
    const groups = buildTzOptions(ITEMS, new Set())
    expect(groups.map((g) => g.label)).toEqual(['FE · Фронтенд', 'CHAT · Чат'])
    expect(groups[1].options).toEqual([
      {
        value: 'TZ-CHAT-03',
        label: 'TZ-CHAT-03 · СОЗДАНИЕ КАНАЛОВ и личных сообщений',
        title: 'СОЗДАНИЕ КАНАЛОВ и личных сообщений',
        text: 'СОЗДАНИЕ КАНАЛОВ и личных сообщений',
      },
      {
        value: 'TZ-CHAT-04',
        label: 'TZ-CHAT-04 · Поиск по сообщениям',
        title: 'Поиск по сообщениям',
        text: 'Поиск по сообщениям',
      },
    ])
  })

  it('leaves the linked codes out, and a section with none left has no group', () => {
    const groups = buildTzOptions(ITEMS, new Set(['TZ-CHAT-03', 'TZ-FE-01']))
    expect(groups.map((g) => g.label)).toEqual(['CHAT · Чат'])
    expect(groups[0].options.map((o) => o.value)).toEqual(['TZ-CHAT-04'])
  })

  it('gives no groups for no items', () => {
    expect(buildTzOptions([], new Set())).toEqual([])
  })
})

describe('matchTzOption (UI-SPEC "Cyrillic search")', () => {
  const [, chat] = buildTzOptions(ITEMS, new Set())
  const channels = chat.options[0]
  const search = chat.options[1]

  it('finds the same option for канал and КАНАЛ (toLocaleLowerCase on both sides)', () => {
    expect(matchTzOption('канал', channels)).toBe(true)
    expect(matchTzOption('КАНАЛ', channels)).toBe(true)
    expect(matchTzOption('Канал', channels)).toBe(true)
    expect(matchTzOption('канал', search)).toBe(false)
  })

  it('matches the code in any case', () => {
    expect(matchTzOption('tz-chat', channels)).toBe(true)
    expect(matchTzOption('TZ-CHAT-04', search)).toBe(true)
    expect(matchTzOption('tz-fe', channels)).toBe(false)
  })

  it('never matches a group by itself, so only its matching options stay', () => {
    expect(matchTzOption('чат', chat)).toBe(false)
    expect(matchTzOption('chat', chat)).toBe(false)
  })

  it('ignores surrounding spaces; an empty search matches every option', () => {
    expect(matchTzOption('  поиск ', search)).toBe(true)
    expect(matchTzOption('', search)).toBe(true)
  })

  it('refuses anything that is not an option', () => {
    expect(matchTzOption('x', undefined)).toBe(false)
    expect(matchTzOption('x', null)).toBe(false)
    expect(matchTzOption('1', { value: 1 })).toBe(false)
  })
})
