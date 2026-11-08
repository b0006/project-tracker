import type { ReactNode } from 'react'
import { Card, Grid, theme } from 'antd'

interface AuthLayoutProps {
  /** The card's max width: 420 for the sign-in pages, 480 for /group12 (UI-SPEC U37). */
  maxWidth?: number
  children: ReactNode
}

/**
 * The centered public card of the sign-in and forced pages, outside the app shell. From `sm` up
 * the page and the card body are padded 24; below `sm` both drop to 16, so the six OTP boxes of
 * the code step fit at 320px (UI-SPEC "Spacing exceptions").
 */
export const AuthLayout = ({ maxWidth = 420, children }: AuthLayoutProps) => {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const padding = screens.sm === false ? token.padding : token.paddingLG

  return (
    <div
      style={{
        display: 'grid',
        placeItems: 'center',
        minHeight: '100vh',
        background: token.colorBgLayout,
        padding,
      }}
    >
      <Card style={{ width: '100%', maxWidth }} styles={{ body: { padding } }}>
        {children}
      </Card>
    </div>
  )
}
