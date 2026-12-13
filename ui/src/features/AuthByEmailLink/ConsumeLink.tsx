import { useRef, useState } from 'react'
import { Alert, Button, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { startSession, useConsumeEmailLinkMutation } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getRouteLogin } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Paragraph } = Typography

interface ConsumeLinkProps {
  /** The link token from the URL fragment, held in the page's component state only. */
  token: string
  onSignedIn: () => void
}

/**
 * The one-button spend of an emailed or lead-made sign-in link (UI-SPEC Contract 3, D-09).
 * Nothing is sent on mount, so a mail scanner's prefetch cannot burn the link. Only the button
 * POSTs the token, once at a time.
 *
 * An `invalid_link` answer (used, expired, superseded or unknown: one line for every cause,
 * D-07) ends the page: the button becomes Back to sign in. A rate limit or a network error keeps
 * Sign in, so the person can retry the same unused link.
 */
export const ConsumeLink = ({ token, onSignedIn }: ConsumeLinkProps) => {
  const { language, t } = useLanguageContext()
  const [consume, { isLoading }] = useConsumeEmailLinkMutation()
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [dead, setDead] = useState(false)
  // A second press while the request runs does nothing (the UserForm `submitting` pattern).
  const inFlight = useRef(false)

  const signIn = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setError(null)
    try {
      const req = consume({ emailLinkConsumeRequest: { token } })
      // The answer carries the access token: read it once and drop it from the cache.
      const res = await req.unwrap().finally(() => req.reset())
      startSession(dispatch, res)
      onSignedIn()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      setError(errorMessage(code, language))
      if (code === 'invalid_link') setDead(true)
      inFlight.current = false
    }
  }

  return (
    <>
      {!dead && <Paragraph>{t('auth.pressToSignIn')}</Paragraph>}
      {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}
      {dead ? (
        // Its own key: a fresh button, not the Sign in one with its leaving loading icon.
        <Button
          key="back"
          type="primary"
          size="large"
          block
          autoFocus
          onClick={() => navigate(getRouteLogin(), { replace: true })}
        >
          {t('auth.backToSignIn')}
        </Button>
      ) : (
        <Button
          key="sign-in"
          type="primary"
          size="large"
          block
          autoFocus
          loading={isLoading}
          onClick={signIn}
        >
          {t('auth.signIn')}
        </Button>
      )}
    </>
  )
}
