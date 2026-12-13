import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { OneTimeSecret } from './OneTimeSecret'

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

const writeText = vi.fn()

const renderSecret = () =>
  render(
    <App>
      <OneTimeSecret
        value="K7pQ2mXz9RtV4wNa"
        label="Temporary password"
        warningTitle="Copy this password now. It's shown only once."
        warningBody="Shown once."
        extraCopy={{ label: 'Copy login message', text: 'the login message', copiedMessage: 'Login message copied' }}
      />
    </App>,
  )

describe('OneTimeSecret', () => {
  beforeEach(() => {
    writeText.mockReset()
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  })

  afterEach(() => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
  })

  it('shows the warning, the label and the value', () => {
    renderSecret()
    expect(screen.getByText("Copy this password now. It's shown only once.")).toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent('K7pQ2mXz9RtV4wNa')
  })

  it('copies the password and toasts', async () => {
    writeText.mockResolvedValue(undefined)
    renderSecret()
    fireEvent.click(screen.getByRole('button', { name: /Copy password/ }))
    expect(await screen.findByText('Password copied')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('K7pQ2mXz9RtV4wNa')
  })

  it('copies the extra text with its own toast', async () => {
    writeText.mockResolvedValue(undefined)
    renderSecret()
    fireEvent.click(screen.getByRole('button', { name: /Copy login message/ }))
    expect(await screen.findByText('Login message copied')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('the login message')
  })

  it('a clipboard rejection says to copy by hand and keeps the value visible', async () => {
    writeText.mockRejectedValue(new Error('denied'))
    renderSecret()
    fireEvent.click(screen.getByRole('button', { name: /Copy password/ }))
    expect(
      await screen.findByText("Couldn't copy. Select the password and copy it by hand."),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent('K7pQ2mXz9RtV4wNa')
  })

  it('a missing clipboard API is treated as a rejection', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    renderSecret()
    fireEvent.click(screen.getByRole('button', { name: /Copy password/ }))
    expect(
      await screen.findByText("Couldn't copy. Select the password and copy it by hand."),
    ).toBeInTheDocument()
  })
})

describe('OneTimeSecret copy props (U17)', () => {
  beforeEach(() => {
    writeText.mockReset()
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  })

  afterEach(() => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
  })

  const renderLink = () =>
    render(
      <App>
        <OneTimeSecret
          value="https://tracker.example/signin/link#tok"
          label="Sign-in link"
          warningTitle="Copy this link now. It's shown only once."
          warningBody="Works once, for 24 hours."
          copyLabel="Copy link"
          copiedMessage="Sign-in link copied"
          copyFailedMessage="Couldn't copy. Select the link and copy it by hand."
        />
      </App>,
    )

  it('without the props the button and toasts keep the password copy', async () => {
    writeText.mockResolvedValue(undefined)
    renderSecret()
    expect(screen.getByRole('button', { name: /Copy password/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Copy link/ })).not.toBeInTheDocument()
  })

  it('uses the custom label and copied toast', async () => {
    writeText.mockResolvedValue(undefined)
    renderLink()
    expect(screen.queryByRole('button', { name: /Copy password/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Copy link/ }))
    expect(await screen.findByText('Sign-in link copied')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('https://tracker.example/signin/link#tok')
  })

  it('uses the custom copy-failed line', async () => {
    writeText.mockRejectedValue(new Error('denied'))
    renderLink()
    fireEvent.click(screen.getByRole('button', { name: /Copy link/ }))
    expect(
      await screen.findByText("Couldn't copy. Select the link and copy it by hand."),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Sign-in link')).toHaveTextContent(
      'https://tracker.example/signin/link#tok',
    )
  })
})
