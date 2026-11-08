import { useEffect, useRef, useState } from 'react'
import { Alert, Button, Flex, Form, Grid, Input, Typography, theme, type GetRef } from 'antd'
import { ArrowLeftOutlined, MailOutlined, SendOutlined } from '@ant-design/icons'
import {
  startSession,
  useRequestEmailLinkMutation,
  useSignInWithCodeMutation,
} from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'

const { Title, Text, Paragraph } = Typography

const CODE_LENGTH = 6
const CODE_RE = /^\d{6}$/
// U7: one resend a minute. The server supersedes the older link (D-06) and caps an address at
// 3 links per 15 min (D-12), so a cooldown avoids silent drops.
const RESEND_COOLDOWN_MS = 60_000
// The code step's own `invalid_link` line (R2-WR-01, UI-SPEC amendment): once a user's links took
// the day's wrong-code budget the server refuses every code, the right one included, while the
// emailed link still works. So the line points at the link before "ask for a new one", which
// alone would loop. `/signin/link` keeps the shared line.
const CODE_STEP_INVALID =
  'This code is invalid or has expired. Open the link in the newest email, or ask for a new one.'
// UI-SPEC "Component Inventory": the OTP keeps digits only.
const digitsOnly = (v: string) => v.replace(/\D/g, '')

export type EmailStepVariant = 'signin' | 'reset'

const EMAIL_STEP_COPY: Record<EmailStepVariant, { title: string; helper: string }> = {
  signin: {
    title: 'Sign in by email link',
    helper: "We'll email you a link and a 6-digit code. Both work for 15 minutes.",
  },
  reset: {
    title: 'Reset your password',
    helper: "We'll email you a sign-in link. Then set a new password in Settings.",
  },
}

interface EmailStepProps {
  variant: EmailStepVariant
  initialEmail?: string
  /** Any 2xx: the typed email (trimmed). Nothing is read from the answer (D-07). */
  onSent: (email: string) => void
  onBack: () => void
}

/** "Sign in by email link" / "Reset your password": asks for the email and sends the link. */
export const EmailStep = ({ variant, initialEmail, onSent, onBack }: EmailStepProps) => {
  const [requestLink, { isLoading }] = useRequestEmailLinkMutation()
  const [error, setError] = useState<string | null>(null)
  // One request at a time: the loading button blocks clicks, this also blocks Enter.
  const inFlight = useRef(false)
  // False once the step is gone (Back to password while the send ran): a late answer then must
  // not move the page on to the code step. Set inside the effect, so StrictMode's re-run keeps it.
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  const copy = EMAIL_STEP_COPY[variant]

  const handleFinish = async (values: { email: string }) => {
    if (inFlight.current) return
    inFlight.current = true
    setError(null)
    const email = values.email.trim()
    try {
      const req = requestLink({ emailLinkRequest: { email } })
      // The 202 body is the same whether or not an account uses the address (D-07): read
      // nothing from it, and drop it from the cache at once.
      await req.unwrap().finally(() => req.reset())
      if (alive.current) onSent(email)
    } catch (e: unknown) {
      if (alive.current) setError(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
    }
  }

  return (
    <>
      <Title level={5} style={{ marginTop: 0 }}>
        {copy.title}
      </Title>
      <Paragraph type="secondary">{copy.helper}</Paragraph>
      <Form layout="vertical" onFinish={handleFinish} initialValues={{ email: initialEmail ?? '' }}>
        {error && <Alert type="error" title={error} style={{ marginBottom: 16 }} />}
        <Form.Item
          label="Email"
          name="email"
          rules={[
            { required: true, whitespace: true, message: 'Enter your email address.' },
            {
              type: 'email',
              transform: (v: string | undefined) => v?.trim(),
              message: 'Enter a valid email address, like ivan@example.com.',
            },
          ]}
        >
          <Input
            size="large"
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            prefix={<MailOutlined />}
            autoFocus
          />
        </Form.Item>
        <Form.Item>
          <Button type="primary" htmlType="submit" size="large" block loading={isLoading}>
            Email me a link
          </Button>
        </Form.Item>
      </Form>
      <Button type="link" icon={<ArrowLeftOutlined />} onClick={onBack} style={{ padding: 0 }}>
        Back to password
      </Button>
    </>
  )
}

interface CodeStepProps {
  email: string
  onUseDifferentEmail: () => void
  onBack: () => void
  /** The session is written; the page navigates. */
  onSignedIn: () => void
}

/** "Check your email": the hedged sent line and the 6-digit code from the email. */
export const CodeStep = ({ email, onUseDifferentEmail, onBack, onSignedIn }: CodeStepProps) => {
  const [signIn, { isLoading }] = useSignInWithCodeMutation()
  const [requestLink, { isLoading: isResending }] = useRequestEmailLinkMutation()
  const dispatch = useAppDispatch()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  // The code lives in component state only, never in Redux, the cache or storage.
  const [code, setCode] = useState('')
  const [codeStatus, setCodeStatus] = useState<'error' | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [resentAt, setResentAt] = useState<string | null>(null)
  // The step opens right after a send, so the cooldown starts at mount.
  const [cooldownUntil, setCooldownUntil] = useState(() => Date.now() + RESEND_COOLDOWN_MS)
  const [now, setNow] = useState(() => Date.now())
  const otpRef = useRef<GetRef<typeof Input.OTP>>(null)
  const inFlight = useRef(false)
  const resendInFlight = useRef(false)

  const waiting = now < cooldownUntil
  const secondsLeft = Math.ceil((cooldownUntil - now) / 1000)

  useEffect(() => {
    if (!waiting) return
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [waiting])

  // Each box gets its own name (UI-SPEC Contract 11); AntD's OTP has no prop for it.
  useEffect(() => {
    otpRef.current?.nativeElement
      ?.querySelectorAll('input')
      .forEach((input, i) => input.setAttribute('aria-label', `Digit ${i + 1} of ${CODE_LENGTH}`))
  }, [])

  const submit = async (value: string) => {
    if (inFlight.current || !CODE_RE.test(value)) return
    inFlight.current = true
    setError(null)
    try {
      const req = signIn({ emailLinkCodeRequest: { email, code: value } })
      // The answer carries the access token: read it once and drop it from the cache.
      const res = await req.unwrap().finally(() => req.reset())
      startSession(dispatch, res)
      onSignedIn()
    } catch (e: unknown) {
      const errorCode = getErrorCode(e)
      // A wrong, used or expired code, the fifth wrong one (the server then refuses this link's
      // code; the emailed token still works), or a spent daily wrong-code budget: the same line
      // for every cause (D-07). Start over from the first box.
      setError(errorCode === 'invalid_link' ? CODE_STEP_INVALID : errorMessage(errorCode))
      if (errorCode === 'invalid_link') {
        setCode('')
        setCodeStatus('error')
        otpRef.current?.focus()
      }
    } finally {
      inFlight.current = false
    }
  }

  const resend = async () => {
    if (resendInFlight.current) return
    resendInFlight.current = true
    setError(null)
    try {
      const req = requestLink({ emailLinkRequest: { email } })
      // As on the email step: the 202 says nothing about the account, so nothing is read.
      await req.unwrap().finally(() => req.reset())
      const sentAt = Date.now()
      setResentAt(new Date(sentAt).toISOString())
      setNow(sentAt)
      setCooldownUntil(sentAt + RESEND_COOLDOWN_MS)
    } catch (e: unknown) {
      setError(errorMessage(getErrorCode(e)))
    } finally {
      resendInFlight.current = false
    }
  }

  return (
    <>
      <Title level={5} style={{ marginTop: 0 }}>
        Check your email
      </Title>
      <Paragraph style={{ marginBottom: 8 }}>
        If an account uses <Text strong style={{ overflowWrap: 'anywhere' }}>{email}</Text>, we sent
        it a sign-in link and a 6-digit code. Both work for 15 minutes.
      </Paragraph>
      {resentAt && (
        <Text
          type="secondary"
          style={{ display: 'block', fontSize: token.fontSizeSM, marginBottom: 8 }}
        >
          Sent again at {formatTimestamp(resentAt)}. A new email replaces the earlier link and code,
          so use the newest one.
        </Text>
      )}
      <Paragraph type="secondary">Open the link on any device, or type the code here.</Paragraph>
      <Form layout="vertical" onFinish={() => void submit(code)}>
        {error && <Alert type="error" title={error} style={{ marginBottom: 16 }} />}
        <Form.Item label="6-digit code">
          <Input.OTP
            ref={otpRef}
            aria-label="6-digit code"
            length={CODE_LENGTH}
            autoComplete="one-time-code"
            inputMode="numeric"
            formatter={digitsOnly}
            size={screens.sm === false ? 'middle' : 'large'}
            status={codeStatus}
            value={code}
            onInput={(cells) => {
              setCode(cells.join(''))
              if (cells.some(Boolean)) setCodeStatus(undefined)
            }}
            // Fires once all six boxes hold a digit, typed or pasted.
            onChange={(value) => void submit(value)}
            autoFocus
          />
        </Form.Item>
        <Form.Item>
          <Button
            type="primary"
            htmlType="submit"
            size="large"
            block
            loading={isLoading}
            disabled={!CODE_RE.test(code)}
          >
            Sign in with code
          </Button>
        </Form.Item>
      </Form>
      <Flex vertical align="flex-start" gap={8}>
        {/* The label ticks, but the name stays "Send another link" and is not announced. */}
        <Button
          type="link"
          icon={<SendOutlined />}
          aria-label="Send another link"
          disabled={waiting || isResending}
          onClick={() => void resend()}
          style={{ padding: 0 }}
        >
          <span aria-live="off">
            {waiting ? `Send another link in ${secondsLeft} s` : 'Send another link'}
          </span>
        </Button>
        <Button type="link" onClick={onUseDifferentEmail} style={{ padding: 0 }}>
          Use a different email
        </Button>
        <Button type="link" icon={<ArrowLeftOutlined />} onClick={onBack} style={{ padding: 0 }}>
          Back to password
        </Button>
      </Flex>
    </>
  )
}
