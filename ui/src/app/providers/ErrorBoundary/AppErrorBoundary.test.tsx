import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppErrorBoundary } from './AppErrorBoundary'

const Thrower = (): never => {
  throw new TypeError("Cannot read properties of undefined (reading 'is_current')")
}

describe('AppErrorBoundary', () => {
  // React logs every caught render error; keep the test output readable.
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders its children when nothing throws', () => {
    render(
      <AppErrorBoundary>
        <p>Board</p>
      </AppErrorBoundary>,
    )
    expect(screen.getByText('Board')).toBeInTheDocument()
  })

  it('a render error shows the recovery screen, and Reload page reloads', () => {
    const onReload = vi.fn()
    render(
      <AppErrorBoundary onReload={onReload}>
        <Thrower />
      </AppErrorBoundary>,
    )
    expect(screen.getByText('Something went wrong on this page.')).toBeInTheDocument()
    expect(
      screen.getByText('Reload the page to try again. Your saved work is not affected.'),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload page' }))
    expect(onReload).toHaveBeenCalledTimes(1)
  })
})
