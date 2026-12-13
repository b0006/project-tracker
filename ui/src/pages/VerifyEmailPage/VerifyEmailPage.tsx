import { Typography } from 'antd'
import { ConfirmEmail } from '@/features/VerifyEmail'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { useFragmentToken } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'

const { Title } = Typography

/**
 * `/verify-email#<token>`: the page the confirmation mail opens (D-20, UI-SPEC "Verify email
 * page"). Public, outside AuthGuard and the app shell (D-25): it never boots or writes a session
 * and sends nothing until the person presses Confirm email. The token comes only from the
 * fragment, read once and cleared at once (A12, U11).
 */
export const VerifyEmailPage = () => {
  const { t } = useLanguageContext()
  const token = useFragmentToken()

  return (
    <AuthLayout>
      <Title level={3} style={{ marginBottom: 16 }}>
        {t('auth.confirmEmailTitle')}
      </Title>
      {/* Keyed on the token: a link opened in this tab again starts over. */}
      <ConfirmEmail key={token ?? ''} token={token} />
    </AuthLayout>
  )
}
