import type { ReactNode } from 'react'
import { Button, Result } from 'antd'
import { ErrorBoundary } from '@/shared/ui/ErrorBoundary'

interface Props {
  children: ReactNode
  /** Defaults to a full page reload; tests pass a spy. */
  onReload?: () => void
}

const reloadPage = () => window.location.reload()

/**
 * The app-wide recovery screen: a render error anywhere in the routes shows this instead of a
 * blank page. Reloading fetches everything again, which is the one action that always helps.
 */
export const AppErrorBoundary = ({ children, onReload = reloadPage }: Props) => (
  <ErrorBoundary
    fallback={
      <Result
        status="error"
        title="Something went wrong on this page."
        subTitle="Reload the page to try again. Your saved work is not affected."
        style={{ paddingTop: 96 }}
        extra={
          <Button type="primary" onClick={onReload}>
            Reload page
          </Button>
        }
      />
    }
  >
    {children}
  </ErrorBoundary>
)
