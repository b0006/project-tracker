import { useRef } from 'react'
import { App, Button, type ButtonProps } from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { useResendVerificationMutation } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

interface ResendConfirmationButtonProps {
  /** The saved address the link goes to, named in the success toast. */
  email: string
  size?: ButtonProps['size']
  type?: ButtonProps['type']
}

/**
 * **Resend confirmation** (UI-SPEC "Settings" and "Banners", Contract 6): a signed-in
 * `POST /auth/verify-email/resend` with the button loading, then a toast. Used by the Settings
 * email line and the confirm-email banner (05.1-14). A refusal toasts its shared copy: a rate
 * limit, or `email_already_verified` when the address was confirmed meanwhile.
 */
export const ResendConfirmationButton = ({
  email,
  size,
  type = 'default',
}: ResendConfirmationButtonProps) => {
  const { language, t } = useLanguageContext()
  const { message } = App.useApp()
  const [resend, { isLoading }] = useResendVerificationMutation()
  // A second press while the request runs does nothing.
  const inFlight = useRef(false)

  const onClick = async () => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      const req = resend()
      await req.unwrap().finally(() => req.reset())
      message.success(t('auth.resendSentToast', { email }))
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      inFlight.current = false
    }
  }

  return (
    <Button size={size} type={type} icon={<SendOutlined />} loading={isLoading} onClick={onClick}>
      {t('auth.resendConfirmation')}
    </Button>
  )
}
