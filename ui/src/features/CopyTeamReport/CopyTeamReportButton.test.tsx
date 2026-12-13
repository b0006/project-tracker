import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CopyTeamReportButton } from './CopyTeamReportButton'

// The report copy is language-aware; these tests assert the English wording.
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

// AntD's Tooltip measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

const TEXT = 'Еженедельный отчёт · 2026-W46 (9–13 ноября)\n\nЛена (@lena)\n  trailing  \n'

const renderButton = (text = TEXT, disabled = false) =>
  render(
    <App>
      <CopyTeamReportButton text={text} disabled={disabled} />
    </App>,
  )

const button = () => screen.getByRole('button', { name: /Copy team report/ })

describe('CopyTeamReportButton', () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, 'clipboard')
  })

  it('copies the server text byte for byte and says where to paste it', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText('Team report copied. Paste it into «Еженедельные отчёты».'),
    ).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledTimes(1)
    expect(writeText).toHaveBeenCalledWith(TEXT)
  })

  it('shows the manual-copy copy when the clipboard refuses', async () => {
    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    renderButton()
    fireEvent.click(button())
    expect(
      await screen.findByText("Couldn't copy. Select the text below and copy it by hand."),
    ).toBeInTheDocument()
  })

  it('is disabled with "Nothing to copy yet." and copies nothing', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderButton('', true)
    expect(button()).toBeDisabled()
    fireEvent.click(button())
    expect(writeText).not.toHaveBeenCalled()
    fireEvent.mouseEnter(button().parentElement as HTMLElement)
    expect(await screen.findByText('Nothing to copy yet.')).toBeInTheDocument()
  })

  it('is primary by default and default when asked (T11: Post to team chat takes the accent)', () => {
    const { unmount } = render(
      <App>
        <CopyTeamReportButton text={TEXT} />
      </App>,
    )
    expect(button()).toHaveClass('ant-btn-primary')
    unmount()
    render(
      <App>
        <CopyTeamReportButton text={TEXT} type="default" />
      </App>,
    )
    expect(button()).not.toHaveClass('ant-btn-primary')
    expect(button()).toHaveClass('ant-btn-default')
  })

  it('goes full width with block', () => {
    render(
      <App>
        <CopyTeamReportButton text={TEXT} block />
      </App>,
    )
    expect(button()).toHaveClass('ant-btn-block')
    expect(button().parentElement).toHaveStyle({ display: 'block' })
  })
})
