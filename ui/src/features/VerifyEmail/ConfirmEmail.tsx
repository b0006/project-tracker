import { useRef, useState } from 'react'
import { Alert, Button, Result, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { useVerifyEmailMutation } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'

const { Paragraph } = Typography

interface ConfirmEmailProps {
  /** The confirmation token from the URL fragment, held in the page's component state only. */
  token: string | null
}

/**
 * The one-button confirmation of an emailed verify link (UI-SPEC "Verify email page",
 * Contract 3, D-20). Nothing is sent on mount, so a mail scanner's prefetch cannot spend the
 * link. Only the button POSTs the token, once at a time. It never signs anyone in: success shows
 * the Result, and Go to the tracker goes to `/`, where AuthGuard boots a session or asks for one.
 *
 * No token (opened without a fragment, or reloaded after the page cleared it) and an
 * `invalid_link` answer (used, expired, superseded, or the address changed since) end the page
 * with Go to the tracker. The invalid line is this page's own: the shared one speaks of a
 * sign-in link (U12). A rate limit or a network error keeps Confirm email for a retry.
 */
export const ConfirmEmail = ({ token }: ConfirmEmailProps) => {
  const [verify, { isLoading }] = useVerifyEmailMutation()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [dead, setDead] = useState(false)
  // A second press while the request runs does nothing (the ConsumeLink pattern).
  const inFlight = useRef(false)

  const goHome = () => navigate(getRouteRoot(), { replace: true })

  const confirm = async () => {
    if (!token || inFlight.current) return
    inFlight.current = true
    setError(null)
    try {
      const req = verify({ verifyEmailRequest: { token } })
      await req.unwrap().finally(() => req.reset())
      setConfirmed(true)
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'invalid_link') setDead(true)
      else setError(errorMessage(code))
      inFlight.current = false
    }
  }

  if (confirmed) {
    return (
      <Result
        status="success"
        title="Email confirmed"
        subTitle="You can now use this address to sign in, by password or by email link."
        extra={
          <Button type="primary" autoFocus onClick={goHome}>
            Go to the tracker
          </Button>
        }
      />
    )
  }

  // Its own key: a fresh button, not the Confirm email one with its leaving loading icon.
  const goHomeButton = (
    <Button key="home" type="primary" size="large" block autoFocus onClick={goHome}>
      Go to the tracker
    </Button>
  )

  if (!token || dead) {
    return (
      <>
        <Alert
          type="error"
          showIcon
          title={
            token
              ? 'This confirmation link is invalid or has expired.'
              : 'This confirmation link is incomplete.'
          }
          description={
            token ? 'Sign in and send a new one from Settings.' : 'Open it from the email again.'
          }
          style={{ marginBottom: 16 }}
        />
        {goHomeButton}
      </>
    )
  }

  return (
    <>
      <Paragraph>Press the button to confirm this address for your {APP_NAME} account.</Paragraph>
      {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}
      <Button
        key="confirm"
        type="primary"
        size="large"
        block
        autoFocus
        loading={isLoading}
        onClick={confirm}
      >
        Confirm email
      </Button>
    </>
  )
}
