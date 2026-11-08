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
 */
export const ConfirmEmail = ({ token }: ConfirmEmailProps) => {
  const [verify, { isLoading }] = useVerifyEmailMutation()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState(false)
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
      setError(errorMessage(getErrorCode(e)))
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

  return (
    <>
      <Paragraph>Press the button to confirm this address for your {APP_NAME} account.</Paragraph>
      {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}
      <Button
        type="primary"
        size="large"
        block
        autoFocus
        disabled={!token}
        loading={isLoading}
        onClick={confirm}
      >
        Confirm email
      </Button>
    </>
  )
}
