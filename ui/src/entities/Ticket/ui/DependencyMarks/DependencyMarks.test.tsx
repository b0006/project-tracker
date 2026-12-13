import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { NeedStateIcon, WontFixTag } from '@/entities/Ticket'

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

describe('NeedStateIcon', () => {
  it('draws a closed DONE need as a check named Closed', () => {
    render(<NeedStateIcon status="DONE" />)
    const icon = screen.getByRole('img', { name: 'Closed' })
    expect(icon).toHaveClass('anticon-check-circle')
  })

  it("draws a WONTFIX need as a check named Closed, won't fix", () => {
    render(<NeedStateIcon status="WONTFIX" />)
    expect(screen.getByRole('img', { name: "Closed, won't fix" })).toHaveClass('anticon-check-circle')
  })

  it.each(['TODO', 'IN_PROGRESS', 'BLOCKED'])('draws an open %s need as a cross named Open', (status) => {
    render(<NeedStateIcon status={status} />)
    expect(screen.getByRole('img', { name: 'Open' })).toHaveClass('anticon-close-circle')
  })
})

describe('WontFixTag', () => {
  it("reads won't fix on an outlined warning tag with an aria-hidden icon", () => {
    render(<WontFixTag />)
    const tag = screen.getByText("won't fix").closest('.ant-tag') as HTMLElement
    expect(tag).toHaveClass('ant-tag-warning')
    expect(tag).toHaveClass('ant-tag-outlined')
    expect(tag.querySelector('.anticon')).toHaveAttribute('aria-hidden')
  })
})
