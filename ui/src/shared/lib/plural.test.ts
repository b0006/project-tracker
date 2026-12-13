import { describe, expect, it } from 'vitest'
import { counted } from '@/shared/lib/i18n/plural'
import { plural, ruForm } from './plural'

describe('plural (language-aware since 13-16, ADR 0009 deviation)', () => {
  it('keeps the English wording byte-identical', () => {
    expect(plural(0, 'ticket')).toBe('0 tickets')
    expect(plural(1, 'ticket')).toBe('1 ticket')
    expect(plural(2, 'ticket')).toBe('2 tickets')
    expect(plural(2, 'person', 'people')).toBe('2 people')
    expect(plural(1, 'person', 'people', { ru: ['человек', 'человека', 'людей'], language: 'en' })).toBe(
      '1 person',
    )
  })

  it('gives Russian 1 / 2-4 / 5+ agreement when forms and `ru` are given', () => {
    const ru = ['день', 'дня', 'дней'] as const
    expect(plural(1, 'day', 'days', { ru, language: 'ru' })).toBe('1 день')
    expect(plural(2, 'day', 'days', { ru, language: 'ru' })).toBe('2 дня')
    expect(plural(5, 'day', 'days', { ru, language: 'ru' })).toBe('5 дней')
    expect(plural(11, 'day', 'days', { ru, language: 'ru' })).toBe('11 дней')
    expect(plural(21, 'day', 'days', { ru, language: 'ru' })).toBe('21 день')
    expect(plural(111, 'day', 'days', { ru, language: 'ru' })).toBe('111 дней')
  })

  it('ruForm picks only the word (no count): the same one rule', () => {
    expect(ruForm(3, ['тикет', 'тикета', 'тикетов'])).toBe('тикета')
    expect(ruForm(22, ['тикет', 'тикета', 'тикетов'])).toBe('тикета')
    expect(ruForm(25, ['тикет', 'тикета', 'тикетов'])).toBe('тикетов')
  })

  it('counted delegates to the same rule for both languages', () => {
    const forms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }
    expect(counted(1, 'en', forms)).toBe('1 ticket')
    expect(counted(4, 'en', forms)).toBe('4 tickets')
    expect(counted(1, 'ru', forms)).toBe('1 тикет')
    expect(counted(4, 'ru', forms)).toBe('4 тикета')
    expect(counted(11, 'ru', forms)).toBe('11 тикетов')
  })
})
