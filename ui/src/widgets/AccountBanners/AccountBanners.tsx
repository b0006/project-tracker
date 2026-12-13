import { useState, type ReactNode } from 'react'
import { Alert, Button, Grid, theme } from 'antd'
import { useSelector } from 'react-redux'
import { useLocation, useNavigate } from 'react-router-dom'
import { selectUser } from '@/entities/User'
import { ResendConfirmationButton } from '@/features/VerifyEmail'
import { useLinkSession } from '@/shared/api'
import { getRouteSettings } from '@/shared/const/router'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import { useLanguageContext } from '@/shared/lib/language'

// sessionStorage can throw (storage disabled); a banner that cannot remember its dismissal just
// shows again, which is harmless.
const readDismissedEmail = (): string | null => {
  try {
    return sessionStorage.getItem(STORAGE_KEYS.emailBannerDismissed)
  } catch {
    return null
  }
}
const writeDismissedEmail = (email: string) => {
  try {
    sessionStorage.setItem(STORAGE_KEYS.emailBannerDismissed, email)
  } catch {
    // Not remembered: the banner comes back on the next mount.
  }
}

interface BannerProps {
  title: string
  body?: string
  action: ReactNode
  /** Below sm the action goes inside the description, so the title keeps the width at 320px. */
  narrow: boolean
  onClose: () => void
}

const Banner = ({ title, body, action, narrow, onClose }: BannerProps) => {
  const { t } = useLanguageContext()
  const { token } = theme.useToken()
  const description = narrow ? (
    <>
      {body && <div>{body}</div>}
      <div style={body ? { marginTop: token.marginXS } : undefined}>{action}</div>
    </>
  ) : (
    body
  )
  return (
    <Alert
      type="info"
      title={title}
      description={description}
      action={narrow ? undefined : action}
      // An object without closeIcon renders no close button in this AntD version.
      closable={{ closeIcon: true, onClose, 'aria-label': t('auth.bannerDismiss') }}
    />
  )
}

/**
 * The app-wide nudges above the page content (UI-SPEC "Banners", Interaction Contract 6, U29,
 * U30), link banner first, 16px apart and 16px above the page:
 * - **Link session** while the fresh-link window is open (D-10), except on `/settings`, where the
 *   password card has its own note. Closing it lasts for this window (component state only).
 * - **Confirm email** while the saved address is unconfirmed (D-19). Closing it keeps it away for
 *   this session and this address (`sessionStorage`, the address only); a new address shows it again.
 */
export const AccountBanners = () => {
  const { t } = useLanguageContext()
  const { token } = theme.useToken()
  const me = useSelector(selectUser)
  const link = useLinkSession()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const narrow = Grid.useBreakpoint().sm === false
  // The window (its end) whose banner was closed; a later link sign-in has a new end.
  const [linkClosedFor, setLinkClosedFor] = useState<number | null>(null)
  const [dismissedEmail, setDismissedEmail] = useState(readDismissedEmail)

  const linkUntil = link?.until.getTime() ?? null
  const showLink = linkUntil !== null && linkUntil !== linkClosedFor && pathname !== getRouteSettings()
  const email = me?.email ?? null
  const showConfirm = email !== null && email !== '' && !me?.email_verified && dismissedEmail !== email

  if (!showLink && !showConfirm) return null

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: token.margin,
        marginBottom: token.margin,
      }}
    >
      {showLink && (
        <Banner
          title={t('auth.bannerLinkTitle')}
          narrow={narrow}
          onClose={() => setLinkClosedFor(linkUntil)}
          action={
            <Button size="small" onClick={() => navigate(getRouteSettings('password'))}>
              {t('auth.bannerLinkAction')}
            </Button>
          }
        />
      )}
      {showConfirm && (
        <Banner
          title={t('auth.bannerConfirmTitle', { email })}
          body={t('auth.bannerConfirmBody')}
          narrow={narrow}
          onClose={() => {
            writeDismissedEmail(email)
            setDismissedEmail(email)
          }}
          action={<ResendConfirmationButton email={email} size="small" />}
        />
      )}
    </div>
  )
}
