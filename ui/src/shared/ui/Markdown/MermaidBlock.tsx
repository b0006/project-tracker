import { useEffect, useState, type ReactNode } from 'react'
import { theme, Typography } from 'antd'
import {
  isDarkColor,
  loadMermaid,
  MERMAID_MAX_CHARS,
  MermaidLoadError,
  nextDiagramId,
  RENDER_DEBOUNCE_MS,
} from './mermaidLoader'

interface Props {
  /** The fence's text, exactly as written. */
  source: string
  /** The plain code block the fence renders as today: the fallback and the "Show source" body. */
  fallback: ReactNode
}

type Failure = 'render' | 'load' | 'size'

/** The `flowchart-elk` header asks for the ELK layout through its detector, which `secure`
 * cannot stop (review WR-04): such a diagram shows its code block instead of loading ELK. */
const ELK_HEADER = /^\s*flowchart-elk\b/m

type State = { svg?: string; error?: Exclude<Failure, 'size'> }

const FAILURE_COPY: Record<Failure, string> = {
  render: 'Diagram could not be rendered.',
  // Never an automatic reload: a doc editor's unsaved text would be lost (T-11-05).
  load: 'Diagram could not be loaded. Reload the page to try again.',
  size: 'This diagram is too large to draw.',
}

/**
 * A ` ```mermaid ` fence drawn as a diagram (D-06, D-13, D-18). mermaid loads lazily on the first
 * fence, renders at most once per RENDER_DEBOUNCE_MS (an editor preview re-renders per keystroke),
 * and a result that arrives after a newer source is dropped. The source stays copyable under the
 * diagram; when mermaid cannot draw it (a parse error, a failed chunk, a source over
 * MERMAID_MAX_CHARS, which is never handed to mermaid) the code block shows with one line why.
 */
export const MermaidBlock = ({ source, fallback }: Props) => {
  const { token } = theme.useToken()
  const dark = isDarkColor(token.colorBgContainer)
  const [state, setState] = useState<State>({})
  const tooLarge = source.length > MERMAID_MAX_CHARS
  const elk = ELK_HEADER.test(source)

  useEffect(() => {
    if (source.length > MERMAID_MAX_CHARS || ELK_HEADER.test(source)) return
    let live = true
    const timer = setTimeout(async () => {
      try {
        const mermaid = await loadMermaid(dark)
        const { svg } = await mermaid.render(nextDiagramId(), source)
        if (live) setState({ svg })
      } catch (error) {
        if (live) setState({ error: error instanceof MermaidLoadError ? 'load' : 'render' })
      }
    }, RENDER_DEBOUNCE_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [source, dark])

  const failure: Failure | undefined = tooLarge ? 'size' : elk ? 'render' : state.error
  if (failure) {
    return (
      <div className="md-diagram-fallback">
        {fallback}
        <Typography.Text type="secondary">{FAILURE_COPY[failure]}</Typography.Text>
      </div>
    )
  }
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
