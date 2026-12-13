import { Alert, Button, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { ConsumeLink } from '@/features/AuthByEmailLink'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { useFragmentToken } from '@/shared/lib/hooks'
import { getRouteLogin, getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

/**
 * `/signin/link#<token>`: the page an emailed sign-in link (or a lead's one-time link) opens
 * (D-08, D-09, UI-SPEC "Sign-in link page"). Public, outside AuthGuard: it never boots the
 * session (U38) and sends nothing until the person presses Sign in. The token comes only from
 * the fragment, read once and cleared at once (A12); a link opened again in the same tab brings
 * its new token.
 */
export const SignInLinkPage = () => {
  const { t } = useLanguageContext()
  const token = useFragmentToken()
  const navigate = useNavigate()

  // No toast (U39): the link banner on `/` says what happened. AuthGuard sends a user who must
  // change their password on to /change-password (U9).
  const onSignedIn = () => navigate(getRouteRoot(), { replace: true })

  return (
    <AuthLayout>
      <Title level={3} style={{ marginBottom: 4 }}>
        {APP_NAME}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
        {t('auth.finishSignIn')}
      </Text>
      {token ? (
        // Keyed on the token: a link opened in this tab again starts over with a fresh button.
        <ConsumeLink key={token} token={token} onSignedIn={onSignedIn} />
      ) : (
        // No fragment: opened without one, or reloaded after the page cleared it (A12). The
        // emailed link is still unused, so opening it from the email again works.
        <>
          <Alert
            type="error"
            showIcon
            title={t('auth.linkIncompleteTitle')}
            description={t('auth.linkIncompleteBody')}
            style={{ marginBottom: 16 }}
          />
          <Button
            type="primary"
            size="large"
            block
            autoFocus
            onClick={() => navigate(getRouteLogin(), { replace: true })}
          >
            {t('auth.backToSignIn')}
          </Button>
        </>
      )}
    </AuthLayout>
  )
}
