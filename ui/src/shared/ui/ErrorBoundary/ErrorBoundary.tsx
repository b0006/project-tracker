import { Component, type ReactNode } from 'react'

interface Props {
  children: ReactNode
  /** What renders instead of `children` once one of them has thrown during render. */
  fallback: ReactNode
}

interface State {
  failed: boolean
}

/**
 * Catches a render error below it and shows `fallback`, so one bad render (an unexpected
 * response shape, a bug) does not unmount the whole React root and leave a blank tab.
 * React still reports the error to the console in development.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}
