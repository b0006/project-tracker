import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { TicketLoadAlert } from './TicketLoadAlert'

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

const renderAlert = (error: unknown) => {
  const onShowAll = vi.fn()
  const onClearAll = vi.fn()
  const onReload = vi.fn()
  render(<TicketLoadAlert error={error} onShowAll={onShowAll} onClearAll={onClearAll} onReload={onReload} />)
  return { onShowAll, onClearAll, onReload }
}

describe('TicketLoadAlert (WR-GAP-02)', () => {
  it('invalid_cycle_key keeps the cycle warning, and Show all tickets drops only the cycle', () => {
    const { onShowAll, onClearAll } = renderAlert({ status: 422, data: { detail: 'x', code: 'invalid_cycle_key' } })
    expect(screen.getByText("That cycle filter isn't valid.")).toBeInTheDocument()
    expect(screen.getByText('Cycle keys look like 2026-W46.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show all tickets' }))
    expect(onShowAll).toHaveBeenCalledTimes(1)
    expect(onClearAll).not.toHaveBeenCalled()
  })

  it.each([
    ['invalid_input', { status: 422, data: { detail: 'x', code: 'invalid_input' } }],
    ['invalid_ticket_key', { status: 422, data: { detail: 'x', code: 'invalid_ticket_key' } }],
    ['a 422 without a code', { status: 422, data: { detail: [{ loc: ['query', 'offset'] }] } }],
    ['a 400', { status: 400, data: { detail: 'bad' } }],
  ])('%s is an invalid filter, and Show all tickets clears every filter', (_name, error) => {
    const { onClearAll, onReload } = renderAlert(error)
    expect(screen.getByText("This filter isn't valid.")).toBeInTheDocument()
    expect(screen.getByText("Part of the page address isn't a value the filters accept.")).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load tickets.")).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reload tickets' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show all tickets' }))
    expect(onClearAll).toHaveBeenCalledTimes(1)
    expect(onReload).not.toHaveBeenCalled()
  })

  it.each([
    ['a 500', { status: 500, data: 'Internal Server Error' }],
    ['a 502', { status: 502, data: undefined }],
    ['a network failure', { status: 'FETCH_ERROR', error: 'TypeError: Failed to fetch' }],
  ])('%s keeps the reload error', (_name, error) => {
    const { onReload } = renderAlert(error)
    expect(screen.getByText("Couldn't load tickets.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    expect(onReload).toHaveBeenCalledTimes(1)
  })
})

describe('TicketLoadAlert with rows still on screen (WR-R2-04)', () => {
  it('a failed refresh is a warning that the rows may be out of date, with Reload tickets', () => {
    const onReload = vi.fn()
    render(
      <TicketLoadAlert
        error={{ status: 'FETCH_ERROR', error: 'TypeError: Failed to fetch' }}
        onShowAll={vi.fn()}
        onClearAll={vi.fn()}
        onReload={onReload}
        stale
      />,
    )
    expect(screen.getByText("Couldn't refresh the tickets.")).toBeInTheDocument()
    expect(
      screen.getByText('What you see may be out of date. Check your connection and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load tickets.")).not.toBeInTheDocument()
    expect(document.querySelector('.ant-alert-warning')).not.toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    expect(onReload).toHaveBeenCalledTimes(1)
  })
})
