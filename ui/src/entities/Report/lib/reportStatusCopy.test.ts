import { describe, expect, it } from 'vitest'
import { reportStatusCopy } from './reportStatusCopy'

// The English copy is the pre-i18n literals, byte for byte; `ru` is what the team reads by default.
describe('reportStatusCopy', () => {
  it('keeps the English tag, sentence and button wording under `en`', () => {
    expect(reportStatusCopy('not_started', 'en').tag).toBe('Not started')
    expect(reportStatusCopy('not_started', 'en').button).toBe('Start my report')
    expect(reportStatusCopy('not_started', 'en').sentence({ cycleKey: '2026-W46' })).toBe(
      "You haven't started your report for 2026-W46.",
    )

    expect(reportStatusCopy('draft', 'en').tag).toBe('Draft')
    expect(reportStatusCopy('draft', 'en').sentence({ cycleKey: '2026-W46', timestamp: '16:20' })).toBe(
      "Your draft was last saved 16:20. It isn't submitted yet.",
    )
    expect(reportStatusCopy('draft', 'en').sentence({ cycleKey: '2026-W46' })).toBe(
      "Your draft isn't submitted yet.",
    )

    expect(reportStatusCopy('submitted', 'en').tag).toBe('Submitted')
    expect(reportStatusCopy('submitted', 'en').sentence({ cycleKey: '2026-W46', timestamp: '16:20' })).toBe(
      'Submitted 16:20.',
    )

    expect(reportStatusCopy('edited_after_submit', 'en').tag).toBe('Submitted')
    expect(reportStatusCopy('edited_after_submit', 'en').note).toBe('· edited after submit')
    expect(
      reportStatusCopy('edited_after_submit', 'en').sentence({ cycleKey: 'k', timestamp: '16:20' }),
    ).toBe('Submitted 16:20, then edited. Submit again so your lead sees the changes.')
  })

  it('defaults to English so an un-localized caller keeps the old copy', () => {
    expect(reportStatusCopy('not_started').tag).toBe('Not started')
    expect(reportStatusCopy('draft').button).toBe('Open my report')
    expect(reportStatusCopy('submitted').button).toBe('View my report')
    expect(reportStatusCopy('submitted').primary).toBe(false)
  })

  it('reads Russian under `ru`', () => {
    expect(reportStatusCopy('not_started', 'ru').tag).toBe('Не начат')
    expect(reportStatusCopy('not_started', 'ru').sentence({ cycleKey: '2026-W46' })).toBe(
      'Вы не начали отчёт за 2026-W46.',
    )
    expect(reportStatusCopy('draft', 'ru').tag).toBe('Черновик')
    expect(reportStatusCopy('draft', 'ru').sentence({ cycleKey: '2026-W46' })).toBe(
      'Черновик ещё не отправлен.',
    )
    expect(reportStatusCopy('submitted', 'ru').tag).toBe('Отправлен')
    expect(reportStatusCopy('submitted', 'ru').button).toBe('Смотреть мой отчёт')
    expect(reportStatusCopy('edited_after_submit', 'ru').tag).toBe('Отправлен')
    expect(reportStatusCopy('edited_after_submit', 'ru').note).toBe('· изменено после отправки')
    expect(
      reportStatusCopy('edited_after_submit', 'ru').sentence({ cycleKey: 'k', timestamp: '16:20' }),
    ).toBe('Отправлен 16:20, затем изменён. Отправьте снова, чтобы лид увидел изменения.')
  })

  it('keeps the icon, color and primary the same in every language', () => {
    for (const language of ['en', 'ru'] as const) {
      expect(reportStatusCopy('draft', language).icon).toBe('EditOutlined')
      expect(reportStatusCopy('draft', language).color).toBeUndefined()
      expect(reportStatusCopy('draft', language).primary).toBe(true)
      expect(reportStatusCopy('submitted', language).icon).toBe('CheckCircleOutlined')
      expect(reportStatusCopy('submitted', language).color).toBe('success')
      expect(reportStatusCopy('submitted', language).note).toBeNull()
    }
  })
})
