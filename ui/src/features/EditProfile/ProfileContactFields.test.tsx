import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App, Form } from 'antd'
import { describe, expect, it, vi } from 'vitest'
import type { User } from '@/entities/User'
import { contactPatch, CONTACT_FIELD_OF_CODE, emailDiffers, ProfileContactFields } from './index'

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

const baseUser = {
  id: 3,
  username: 'andrey',
  name: 'Andrey',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  email: null,
  email_verified: false,
  telegram_handle: null,
} as User

const renderFields = (over: Partial<User> = {}, linkWindowOpen = false) => {
  const me = { ...baseUser, ...over }
  render(
    <App>
      <Form
        layout="vertical"
        initialValues={{ email: me.email ?? '', telegram_handle: me.telegram_handle ?? '' }}
      >
        <ProfileContactFields
          me={me}
          linkWindowOpen={linkWindowOpen}
          resendSlot={<button type="button">Resend slot</button>}
        />
      </Form>
    </App>,
  )
  return me
}

const NONE_HINT = 'Add an email to sign in with it and to get sign-in links.'
const SENT_LINE = 'We sent a confirmation link to this address.'

describe('ProfileContactFields: the saved email state line (U31)', () => {
  it('a confirmed address shows the success check and Confirmed, no tag and no resend', () => {
    renderFields({ email: 'ivan@example.com', email_verified: true })
    const confirmed = screen.getByText('Confirmed')
    expect(confirmed.parentElement?.closest('.ant-space')?.querySelector('.anticon-check-circle')).not.toBeNull()
    expect(screen.queryByText('unconfirmed')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Resend slot' })).toBeNull()
  })

  it('an unconfirmed address shows the warning tag, the sent line and the resend slot', () => {
    renderFields({ email: 'ivan@example.com', email_verified: false })
    expect(screen.getByText('unconfirmed').closest('.ant-tag')).toHaveClass('ant-tag-warning')
    expect(screen.getByText(SENT_LINE)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Resend slot' })).toBeInTheDocument()
    expect(screen.queryByText('Confirmed')).toBeNull()
  })

  it('no saved address shows the hint only', () => {
    renderFields()
    expect(screen.getByText(NONE_HINT)).toBeInTheDocument()
    expect(screen.queryByText(SENT_LINE)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Resend slot' })).toBeNull()
  })

  it('the line reads the saved value, not the typed one', async () => {
    renderFields({ email: 'ivan@example.com', email_verified: true })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: '' } })
    await waitFor(() => expect(screen.getByLabelText('Current password')).toBeInTheDocument())
    expect(screen.getByText('Confirmed')).toBeInTheDocument()
    expect(screen.queryByText(NONE_HINT)).toBeNull()
  })

  it('the email line and the Telegram field carry the spec copy', () => {
    renderFields()
    expect(screen.getByLabelText('Telegram')).toHaveAttribute('placeholder', '@ivan_petrov')
    expect(screen.getByText('Your Telegram username. A leading @ is fine.')).toBeInTheDocument()
    expect(document.querySelector('.anticon-mail')).not.toBeNull()
  })
})

describe('ProfileContactFields: Current password (D-03)', () => {
  it('is absent while the address is the saved one, letter case aside', async () => {
    renderFields({ email: 'ivan@example.com', email_verified: true })
    expect(screen.queryByLabelText('Current password')).toBeNull()
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'IVAN@Example.com' } })
    // Give the watch a chance to report the typed value.
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveValue('IVAN@Example.com'))
    expect(screen.queryByLabelText('Current password')).toBeNull()
  })

  it('appears for a different address with its extra, and goes when the address is restored', async () => {
    renderFields({ email: 'ivan@example.com', email_verified: true })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'boris@example.com' } })
    expect(await screen.findByLabelText('Current password')).toBeInTheDocument()
    expect(screen.getByText('Needed to change your email.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    await waitFor(() => expect(screen.queryByLabelText('Current password')).toBeNull())
  })

  it('appears when the first address is added outside the link window', async () => {
    renderFields()
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    expect(await screen.findByLabelText('Current password')).toBeInTheDocument()
  })

  it('never appears inside the fresh-link window', async () => {
    renderFields({ email: 'ivan@example.com' }, true)
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'boris@example.com' } })
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveValue('boris@example.com'))
    expect(screen.queryByLabelText('Current password')).toBeNull()
  })
})

describe('contactPatch', () => {
  const me = { ...baseUser, email: 'ivan@example.com', telegram_handle: 'ivan_petrov' } as User

  it('is empty when nothing changed, a leading @ and spaces aside', () => {
    expect(contactPatch({ email: ' ivan@example.com ', telegram_handle: '@ivan_petrov' }, me)).toEqual({})
  })

  it('sends a different address trimmed, with the current password', () => {
    expect(
      contactPatch({ email: ' boris@example.com ', telegram_handle: 'ivan_petrov', current_password: 'pw-1234567' }, me),
    ).toEqual({ email: 'boris@example.com', current_password: 'pw-1234567' })
  })

  it('sends a letter-case change of the address without the password', () => {
    expect(
      contactPatch({ email: 'Ivan@Example.com', telegram_handle: 'ivan_petrov', current_password: 'stale' }, me),
    ).toEqual({ email: 'Ivan@Example.com' })
  })

  it('a blank address or handle clears it (null)', () => {
    expect(contactPatch({ email: '  ', telegram_handle: '' }, me)).toEqual({
      email: null,
      telegram_handle: null,
    })
  })

  it('sends a new handle without its leading @, and never a password without an email change', () => {
    expect(
      contactPatch({ email: 'ivan@example.com', telegram_handle: ' @new_handle ', current_password: 'x' }, me),
    ).toEqual({ telegram_handle: 'new_handle' })
  })

  it('a blank field for an account with none sends nothing', () => {
    expect(contactPatch({ email: '', telegram_handle: '' }, baseUser)).toEqual({})
  })

  it('emailDiffers ignores spaces and letter case', () => {
    expect(emailDiffers(' IVAN@example.com', 'ivan@example.com')).toBe(false)
    expect(emailDiffers('', null)).toBe(false)
    expect(emailDiffers('', 'ivan@example.com')).toBe(true)
  })

  it('maps every contact code to its field (Interaction Contract 7)', () => {
    expect(CONTACT_FIELD_OF_CODE).toEqual({
      email_taken: 'email',
      email_invalid: 'email',
      telegram_taken: 'telegram_handle',
      telegram_invalid: 'telegram_handle',
      invalid_current_password: 'current_password',
    })
  })
})
