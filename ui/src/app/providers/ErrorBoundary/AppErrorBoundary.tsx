import type { ReactNode } from 'react'
import { Button, Result } from 'antd'
import { useLocation, useNavigate } from 'react-router-dom'
import { ErrorBoundary } from '@/shared/ui/ErrorBoundary'
import { getRouteRoot } from '@/shared/const/router'

interface Props {
  children: ReactNode
  /** Defaults to a full page reload; tests pass a spy. */
  onReload?: () => void
}

const reloadPage = () => window.location.reload()

/**
 * The app-wide recovery screen: a render error anywhere in the routes shows this instead of a
 * blank page. It must sit inside the router. Any navigation (browser Back, a link, the button
 * below) renders the routes again, because the boundary resets on the location key (WR-R2-03).
 * **Go to My work** is the way out of a crash that a reload of the same URL would repeat;
 * **Reload page** fetches everything again.
 */
export const AppErrorBoundary = ({ children, onReload = reloadPage }: Props) => {
  const location = useLocation()
  const navigate = useNavigate()
  return (
    <ErrorBoundary
      resetKey={location.key}
      fallback={
        <Result
          status="error"
          title="Something went wrong on this page."
          subTitle="Go to My work or reload the page. Your saved work is not affected, but anything you hadn't saved on this page yet may be lost."
          style={{ paddingTop: 96 }}
          extra={[
            <Button key="home" type="primary" onClick={() => navigate(getRouteRoot())}>
              Go to My work
            </Button>,
            <Button key="reload" onClick={onReload}>
              Reload page
            </Button>,
          ]}
        />
      }
    >
      {children}
    </ErrorBoundary>
  )
}
