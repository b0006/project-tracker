import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { RoleTag } from './RoleTag'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

// 08 UI-SPEC §2: lead / sub-lead / member, always exactly one tag.
const tags = (ui: React.ReactElement) => {
  const { container } = render(ui)
  return Array.from(container.querySelectorAll('.ant-tag'))
}

describe('RoleTag', () => {
  it('a lead reads lead, filled purple', () => {
    const t = tags(<RoleTag isLead />)
    expect(t.map((el) => el.textContent)).toEqual(['lead'])
    expect(t[0]).toHaveClass('ant-tag-purple')
    expect(t[0]).not.toHaveClass('ant-tag-outlined')
  })

  it('a sub-lead reads sub-lead, outlined purple', () => {
    const t = tags(<RoleTag isLead={false} subLead />)
    expect(t.map((el) => el.textContent)).toEqual(['sub-lead'])
    expect(t[0]).toHaveClass('ant-tag-purple')
    expect(t[0]).toHaveClass('ant-tag-outlined')
  })

  it('neither reads member, neutral', () => {
    const t = tags(<RoleTag isLead={false} />)
    expect(t.map((el) => el.textContent)).toEqual(['member'])
    expect(t[0]).not.toHaveClass('ant-tag-purple')
  })

  it('a lead with the sub-lead flag reads only lead, never two tags', () => {
    expect(tags(<RoleTag isLead subLead />).map((el) => el.textContent)).toEqual(['lead'])
  })
})
