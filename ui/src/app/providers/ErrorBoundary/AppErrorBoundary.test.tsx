import { fireEvent, render, screen } from '@testing-library/react'
import { Link, MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppErrorBoundary } from './AppErrorBoundary'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

const Thrower = (): never => {
  throw new TypeError("Cannot read properties of undefined (reading 'is_current')")
}

// Throws while `flakyBroken` is set: a transient fault that a fresh try gets past.
let flakyBroken = false
const Flaky = () => {
  if (flakyBroken) throw new TypeError('transient')
  return <p>Dashboard</p>
}

const Location = () => <div data-testid="location">{useLocation().pathname}</div>

const renderApp = (path: string, onReload = vi.fn(), dashboard = <p>Dashboard</p>) => {
  render(
    <MemoryRouter initialEntries={[path]}>
      {/* Outside the boundary, like the browser's Back button or an address change. */}
      <nav>
        <Link to="/board">Board link</Link>
        <Link to="/broken">Broken link</Link>
      </nav>
      <AppErrorBoundary onReload={onReload}>
        <Routes>
          <Route path="/" element={dashboard} />
          <Route path="/board" element={<p>Board</p>} />
          <Route path="/broken" element={<Thrower />} />
        </Routes>
      </AppErrorBoundary>
      <Location />
    </MemoryRouter>,
  )
  return onReload
}

describe('AppErrorBoundary', () => {
  // React logs every caught render error; keep the test output readable.
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })
  afterEach(() => {
    vi.restoreAllMocks()
    flakyBroken = false
  })

  it('renders its children when nothing throws', () => {
    renderApp('/board')
    expect(screen.getByText('Board')).toBeInTheDocument()
  })

  it('a render error shows the recovery screen, and Reload page reloads', () => {
    const onReload = renderApp('/broken')
    expect(screen.getByText('Something went wrong on this page.')).toBeInTheDocument()
    expect(
      screen.getByText(
        "Go to My work or reload the page. Your saved work is not affected, but anything you hadn't saved on this page yet may be lost.",
      ),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload page' }))
    expect(onReload).toHaveBeenCalledTimes(1)
  })

  it('navigating away clears the recovery screen and renders the new route (WR-R2-03)', () => {
    renderApp('/broken')
    expect(screen.getByText('Something went wrong on this page.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Board link' }))
    expect(screen.getByTestId('location')).toHaveTextContent('/board')
    expect(screen.getByText('Board')).toBeInTheDocument()
    expect(screen.queryByText('Something went wrong on this page.')).not.toBeInTheDocument()
  })

  it('Go to My work is the primary action and opens My work', () => {
    const onReload = renderApp('/broken')
    const home = screen.getByRole('button', { name: 'Go to My work' })
    expect(home).toHaveClass('ant-btn-primary')
    expect(screen.getByRole('button', { name: 'Reload page' })).not.toHaveClass('ant-btn-primary')
    fireEvent.click(home)
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/$/)
    expect(screen.getByText('Dashboard')).toBeInTheDocument()
    expect(onReload).not.toHaveBeenCalled()
  })

  it('Go to My work retries even when My work itself was the page that failed', () => {
    flakyBroken = true
    renderApp('/', vi.fn(), <Flaky />)
    expect(screen.getByText('Something went wrong on this page.')).toBeInTheDocument()
    flakyBroken = false
    fireEvent.click(screen.getByRole('button', { name: 'Go to My work' }))
    expect(screen.getByText('Dashboard')).toBeInTheDocument()
  })

  it('a route that fails when navigated to shows the screen once, and the next navigation recovers', () => {
    renderApp('/board')
    fireEvent.click(screen.getByRole('link', { name: 'Broken link' }))
    expect(screen.getByTestId('location')).toHaveTextContent('/broken')
    // The key change that led here does not count as a retry of the failure it caused.
    expect(screen.getByText('Something went wrong on this page.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Board link' }))
    expect(screen.getByText('Board')).toBeInTheDocument()
    expect(screen.queryByText('Something went wrong on this page.')).not.toBeInTheDocument()
  })
})
