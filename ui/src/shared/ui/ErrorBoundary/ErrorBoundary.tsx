import { Component, type ReactNode } from 'react'

interface Props {
  children: ReactNode
  /** What renders instead of `children` once one of them has thrown during render. */
  fallback: ReactNode
  /**
   * When this changes after a failure, the boundary renders `children` again (WR-R2-03). The
   * app passes the router location's key, so any navigation is a fresh try.
   */
  resetKey?: unknown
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

  componentDidUpdate(prevProps: Props, prevState: State) {
    // Only a boundary that had ALREADY failed resets: when the render that changed the key is
    // the one that threw, the new key belongs to the failure and must not retry it at once.
    if (prevState.failed && this.state.failed && !Object.is(prevProps.resetKey, this.props.resetKey)) {
      this.setState({ failed: false })
    }
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}
