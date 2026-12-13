import { useState } from 'react'
import { Alert, Typography, type AlertProps } from 'antd'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { LoginForm } from '@/features/AuthByCredentials'
import { CodeStep, EmailStep, type EmailStepVariant } from '@/features/AuthByEmailLink'
import {
  selectIsAuthenticated,
  selectIsInitializing,
  selectLogoutReason,
  useGetAuthOptionsQuery,
  type LogoutReason,
} from '@/entities/User'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

// UI-SPEC "Login page: logout reasons". A manual logout clears the reason, so it shows none.
const LOGOUT_BANNER: Record<
  LogoutReason,
  Pick<AlertProps, 'type'> & { titleKey: TranslationKey; descriptionKey: TranslationKey }
> = {
  session_revoked: {
    type: 'info',
    titleKey: 'auth.logoutRevokedTitle',
    descriptionKey: 'auth.logoutRevokedBody',
  },
  account_deactivated: {
    type: 'warning',
    titleKey: 'auth.deactivatedTitle',
    descriptionKey: 'auth.deactivatedBody',
  },
  expired: {
    type: 'info',
    titleKey: 'auth.expiredTitle',
    descriptionKey: 'auth.expiredBody',
  },
}

interface LocationState {
  from?: { pathname?: string; search?: string }
}

type Step = 'password' | 'email' | 'code'

// U36: the email step starts from the password step's identifier when it looks like an email.
const asEmail = (identifier: string) => (identifier.includes('@') ? identifier : '')

/**
 * The login card (UI-SPEC Contract 2): one card, three steps held here, password → email →
 * code. The typed email and the step live in component state only; nothing reaches the URL.
 */
export const LoginPage = () => {
  const { t } = useLanguageContext()
  const isAuthenticated = useSelector(selectIsAuthenticated)
  const isInitializing = useSelector(selectIsInitializing)
  const logoutReason = useSelector(selectLogoutReason)
  const navigate = useNavigate()
  const location = useLocation()
  // The password step renders at once; the email option waits for a `true` answer (D-15).
  const { data: options } = useGetAuthOptionsQuery()
  const [step, setStep] = useState<Step>('password')
  const [variant, setVariant] = useState<EmailStepVariant>('signin')
  const [identifier, setIdentifier] = useState('')
  const [email, setEmail] = useState('')

  if (!isInitializing && isAuthenticated) {
    return <Navigate to={getRouteRoot()} replace />
  }

  const banner = logoutReason ? LOGOUT_BANNER[logoutReason] : null

  const openEmailStep = (next: EmailStepVariant) => (typed: string) => {
    setIdentifier(typed)
    setEmail(asEmail(typed))
    setVariant(next)
    setStep('email')
  }

  const onSignedIn = () => {
    const from = (location.state as LocationState | null)?.from
    navigate(from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteRoot(), {
      replace: true,
    })
  }

  const backToPassword = () => setStep('password')

  return (
    <AuthLayout>
      <Title level={3} style={{ marginBottom: 4 }}>
        {APP_NAME}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
        {t('auth.signInToContinue')}
      </Text>
      {banner && (
        <Alert
          showIcon
          type={banner.type}
          title={t(banner.titleKey)}
          description={t(banner.descriptionKey)}
          style={{ marginBottom: 16 }}
        />
      )}
      {step === 'password' && (
        <LoginForm
          emailLogin={options?.email_login}
          initialIdentifier={identifier}
          onEmailLink={openEmailStep('signin')}
          onForgot={openEmailStep('reset')}
        />
      )}
      {step === 'email' && (
        <EmailStep
          variant={variant}
          initialEmail={email}
          onSent={(sent) => {
            setEmail(sent)
            setStep('code')
          }}
          onBack={backToPassword}
        />
      )}
      {step === 'code' && (
        <CodeStep
          email={email}
          onUseDifferentEmail={() => setStep('email')}
          onBack={backToPassword}
          onSignedIn={onSignedIn}
        />
      )}
    </AuthLayout>
  )
}
