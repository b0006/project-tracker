import type { CSSProperties, ReactNode } from 'react'

// The standard visually-hidden pattern: off screen for sighted users, read by screen readers.
// Unlike `aria-label` on a role-less element (ARIA 1.2 prohibits it on the generic role, and
// screen readers often skip it), this text is part of the accessibility tree everywhere.
const STYLE: CSSProperties = {
  position: 'absolute',
  width: 1,
  height: 1,
  padding: 0,
  margin: -1,
  overflow: 'hidden',
  clip: 'rect(0 0 0 0)',
  clipPath: 'inset(50%)',
  whiteSpace: 'nowrap',
  border: 0,
}

interface Props {
  children: ReactNode
  /** For `aria-describedby` from a control (e.g. "(opens in a new tab)" on an anchor). */
  id?: string
  /** `aria-live` for a hidden announcement that changes only when its words change. */
  'aria-live'?: 'polite' | 'assertive'
}

/** Text for assistive tech only. */
export const VisuallyHidden = ({ children, id, 'aria-live': live }: Props) => (
  <span id={id} style={STYLE} aria-live={live} data-visually-hidden="">
    {children}
  </span>
)
