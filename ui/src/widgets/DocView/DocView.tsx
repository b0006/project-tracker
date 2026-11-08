import { useGetDocPageQuery } from '@/entities/Doc'
import { Markdown } from '@/shared/ui/Markdown'

interface Props {
  /** A valid doc path (`tracker/architecture`); the page checks the path rule before rendering. */
  path: string
}

/**
 * One doc page (D-16, D-17, UI-SPEC Interaction Contract 3): the body through the sanitised
 * Markdown in docs mode, so headings carry the server's section anchors as ids and `#42` stays
 * text, in a 760px reading column. Fresh on focus and on every visit: a teammate's MCP edit shows
 * when the tab regains focus.
 */
export const DocView = ({ path }: Props) => {
  const { data } = useGetDocPageQuery(
    { path },
    { refetchOnFocus: true, refetchOnMountOrArgChange: true },
  )

  if (!data) return null

  return (
    <div style={{ maxWidth: 760, minWidth: 0 }}>
      <Markdown headingIds ticketHashRefs={false}>
        {data.body_md}
      </Markdown>
    </div>
  )
}
