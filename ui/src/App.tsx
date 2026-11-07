import { BrowserRouter } from 'react-router-dom'
import { StoreProvider } from '@/app/providers/StoreProvider/StoreProvider'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { AppErrorBoundary } from '@/app/providers/ErrorBoundary'
import { AppRouter } from '@/app/providers/router/AppRouter'

// The error boundary sits inside the theme so its recovery screen is styled, and around every
// route, so a render error never leaves a blank tab (CR-UI-01).
export const App = () => (
  <StoreProvider>
    <BrowserRouter>
      <ThemeProvider>
        <AppErrorBoundary>
          <AppRouter />
        </AppErrorBoundary>
      </ThemeProvider>
    </BrowserRouter>
  </StoreProvider>
)
