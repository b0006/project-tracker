import { BrowserRouter } from 'react-router-dom'
import { StoreProvider } from '@/app/providers/StoreProvider/StoreProvider'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { LanguageProvider } from '@/app/providers/LanguageProvider'
import { AppErrorBoundary } from '@/app/providers/ErrorBoundary'
import { AppRouter } from '@/app/providers/router/AppRouter'

// The error boundary sits inside the theme so its recovery screen is styled, and around every
// route, so a render error never leaves a blank tab (CR-UI-01). It must stay inside the router:
// it resets on every navigation and its "Go to the dashboard" button navigates (WR-R2-03).
// LanguageProvider nests inside ThemeProvider so both the theme algorithm and the AntD locale
// (ru_RU/en_US) apply; it carries the current language down to the whole tree.
export const App = () => (
  <StoreProvider>
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <AppErrorBoundary>
            <AppRouter />
          </AppErrorBoundary>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>
  </StoreProvider>
)
