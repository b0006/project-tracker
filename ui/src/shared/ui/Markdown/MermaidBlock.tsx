import { useEffect, useState, type ReactNode } from 'react'
import { theme } from 'antd'
import { isDarkColor, loadMermaid, nextDiagramId, RENDER_DEBOUNCE_MS } from './mermaidLoader'

interface Props {
  /** The fence's text, exactly as written. */
  source: string
  /** The plain code block the fence renders as today: the fallback and the "Show source" body. */
  fallback: ReactNode
}

type State = { svg?: string; failed?: boolean }

/**
 * A ` ```mermaid ` fence drawn as a diagram (D-06, D-13). mermaid loads lazily on the first fence,
 * renders at most once per RENDER_DEBOUNCE_MS (an editor preview re-renders per keystroke), and a
 * result that arrives after a newer source is dropped. The source stays copyable under the diagram.
 */
export const MermaidBlock = ({ source, fallback }: Props) => {
  const { token } = theme.useToken()
  const dark = isDarkColor(token.colorBgContainer)
  const [state, setState] = useState<State>({})

  useEffect(() => {
    let live = true
    const timer = setTimeout(async () => {
      try {
        const mermaid = await loadMermaid(dark)
        const { svg } = await mermaid.render(nextDiagramId(), source)
        if (live) setState({ svg })
      } catch {
        if (live) setState({ failed: true })
      }
    }, RENDER_DEBOUNCE_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [source, dark])

  if (state.failed) return <>{fallback}</>
  if (state.svg === undefined) {
    return (
      <div aria-busy="true" style={{ minHeight: 120, margin: '0 0 8px' }}>
        Rendering diagram…
      </div>
    )
  }
  return (
    <div className="md-diagram-block">
      <div
        className="md-diagram"
        role="img"
        aria-label="Diagram"
        style={{ overflowX: 'auto', maxWidth: '100%' }}
        // Only mermaid's own output goes in here: rendered in `strict` mode with HTML labels off,
        // so its SVG has been through mermaid's DOMPurify pass. Nothing else is ever inserted.
        dangerouslySetInnerHTML={{ __html: state.svg }}
      />
      <details className="md-diagram-source">
        <summary>Show source</summary>
        {fallback}
      </details>
    </div>
  )
}
