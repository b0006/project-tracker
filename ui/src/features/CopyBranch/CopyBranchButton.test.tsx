import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CopyBranchButton } from './CopyBranchButton'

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

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

const renderButton = (branchName: string) =>
  render(
    <App>
      <CopyBranchButton branchName={branchName} />
    </App>,
  )

describe('CopyBranchButton', () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, 'clipboard')
  })

  it('copies exactly git checkout -b plus the server branch name', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderButton('feat/UL-42-fix-login')
    fireEvent.click(screen.getByRole('button', { name: /Copy branch/ }))
    expect(await screen.findByText('Branch command copied.')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledTimes(1)
    expect(writeText).toHaveBeenCalledWith('git checkout -b feat/UL-42-fix-login')
  })

  it('shows the manual-copy copy when the clipboard refuses', async () => {
    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    renderButton('feat/UL-42-fix-login')
    fireEvent.click(screen.getByRole('button', { name: /Copy branch/ }))
    expect(
      await screen.findByText("Couldn't copy. Select the branch name in the sidebar and copy it by hand."),
    ).toBeInTheDocument()
  })

  it('renders nothing without a branch name', () => {
    renderButton('')
    expect(screen.queryByRole('button', { name: /Copy branch/ })).toBeNull()
  })
})
