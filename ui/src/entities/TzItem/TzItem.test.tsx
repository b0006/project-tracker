import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import {
  normaliseTzCode,
  normaliseTzSection,
  TZ_CODE_RE,
  TZ_SECTION_RE,
  TZ_STATUSES,
  TZ_STATUS_WORD,
  TzCode,
  TzStatusBar,
  TzStatusTag,
} from './index'

// The status tag and the bar read the language context; English keeps the assertions.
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

describe('ТЗ codes: the browser mirror of core/tz_codes', () => {
  it('accepts a code after trim and upper-case', () => {
    expect(normaliseTzCode(' tz-chat-03 ')).toBe('TZ-CHAT-03')
    expect(normaliseTzCode('\t\r\nTZ-CHAT-03\f\v ')).toBe('TZ-CHAT-03')
    expect(normaliseTzCode('TZ-PRODUCT-104')).toBe('TZ-PRODUCT-104')
    expect(TZ_CODE_RE.test('TZ-CHAT-03')).toBe(true)
  })

  it.each([
    // ﬁ upper-cases to "FI": the ASCII check runs before toUpperCase, so it never sneaks through.
    'tz-ﬁle-01',
    // Cyrillic Т and З look like the Latin TZ.
    'ТЗ-CHAT-03',
    'TZ-CHAT-3',
    'TZ-CHAT-0001',
    'TZ-CHAT',
    'TZ--03',
    '',
    '../x',
    `TZ-${'A'.repeat(40)}-01`,
    // Only ASCII spaces, tabs and line breaks are stripped, as on the server (api-engine IN-02):
    // a no-break, ideographic, thin or zero-width no-break space, NEL or U+001F is refused.
    '\u00a0TZ-CHAT-03',
    'TZ-CHAT-03\u3000',
    '\u2009TZ-CHAT-03',
    'TZ-CHAT-03\ufeff',
    'TZ-CHAT-03\u0085',
    '\u001fTZ-CHAT-03',
  ])('refuses %j', (raw) => {
    expect(normaliseTzCode(raw)).toBeNull()
  })

  it('checks a section the same way', () => {
    expect(normaliseTzSection(' chat ')).toBe('CHAT')
    expect(TZ_SECTION_RE.test('CHAT')).toBe(true)
    expect(normaliseTzSection('ﬁle')).toBeNull()
    expect(normaliseTzSection('CHAT1')).toBeNull()
    expect(normaliseTzSection('')).toBeNull()
    expect(normaliseTzSection('\tchat\n')).toBe('CHAT')
    expect(normaliseTzSection('\u00a0CHAT')).toBeNull()
    expect(normaliseTzSection('CHAT\u3000')).toBeNull()
  })
})

describe('ТЗ status words', () => {
  it('lists the four statuses in display order with their words', () => {
    expect(TZ_STATUSES).toEqual(['NOT_STARTED', 'IN_PROGRESS', 'DONE', 'DROPPED'])
    expect(TZ_STATUSES.map((s) => TZ_STATUS_WORD[s])).toEqual([
      'Not started',
      'In progress',
      'Done',
      'Dropped',
    ])
  })
})

describe('TzStatusTag', () => {
  it.each([
    ['NOT_STARTED', 'Not started', '.anticon-clock-circle'],
    ['IN_PROGRESS', 'In progress', '.anticon-sync'],
    ['DONE', 'Done', '.anticon-check-circle'],
    ['DROPPED', 'Dropped', '.anticon-stop'],
  ])('renders %s as an outlined tag with its word and icon', (status, word, icon) => {
    const { container } = render(<TzStatusTag status={status} />)
    const tag = container.querySelector('.ant-tag') as HTMLElement
    expect(tag).toHaveTextContent(word)
    expect(tag).toHaveClass('ant-tag-outlined')
    expect(tag.querySelector(icon)).not.toBeNull()
    // In progress never spins (no new animation).
    expect(tag.querySelector('.anticon-spin')).toBeNull()
  })

  it('renders an unknown status as sent', () => {
    render(<TzStatusTag status="ARCHIVED" />)
    expect(screen.getByText('ARCHIVED')).toBeInTheDocument()
  })
})

describe('TzCode', () => {
  it('draws the code as a nowrap code chip', () => {
    const { container } = render(<TzCode code="TZ-CHAT-03" />)
    const code = container.querySelector('code') as HTMLElement
    expect(code).toHaveTextContent('TZ-CHAT-03')
    expect(container.firstElementChild).toHaveStyle({ whiteSpace: 'nowrap' })
  })

  it('links the code when given a route', () => {
    render(
      <MemoryRouter>
        <TzCode code="TZ-CHAT-03" to="/tz?item=TZ-CHAT-03" />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: 'TZ-CHAT-03' })).toHaveAttribute(
      'href',
      '/tz?item=TZ-CHAT-03',
    )
  })
})

describe('TzStatusBar', () => {
  it('draws one segment per non-zero count, sized by the count, and names the counts', () => {
    render(<TzStatusBar done={3} inProgress={2} notStarted={11} label="Section CHAT" />)
    const bar = screen.getByRole('img', {
      name: 'Section CHAT: 3 done, 2 in progress, 11 not started',
    })
    const segments = [...bar.querySelectorAll<HTMLElement>('[data-segment]')]
    expect(segments.map((s) => s.dataset.segment)).toEqual(['done', 'in-progress'])
    expect(segments.map((s) => s.style.flexGrow)).toEqual(['3', '2'])
  })

  it('leaves out a zero segment', () => {
    render(<TzStatusBar done={0} inProgress={4} notStarted={1} label="All items" />)
    const bar = screen.getByRole('img', { name: 'All items: 0 done, 4 in progress, 1 not started' })
    const segments = [...bar.querySelectorAll<HTMLElement>('[data-segment]')]
    expect(segments.map((s) => s.dataset.segment)).toEqual(['in-progress'])
  })

  it('renders nothing when every count is zero', () => {
    const { container } = render(
      <TzStatusBar done={0} inProgress={0} notStarted={0} label="Section VOICE" />,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
