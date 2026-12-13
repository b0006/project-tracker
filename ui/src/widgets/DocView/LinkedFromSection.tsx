import { Flex, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { useListDocBacklinksQuery } from '@/entities/Doc'
import { TicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Title } = Typography

interface Props {
  pageId: number
}

/**
 * "Linked from tickets" (D-09, UI-SPEC "Page view"): the tickets whose description or comments
 * link to this page, newest first, at most 20, no count. Its own query (fresh on every visit);
 * nothing at all while it loads, fails or finds none, so it never pushes the page around. Titles
 * are React text.
 */
export const LinkedFromSection = ({ pageId }: Props) => {
  const { t } = useLanguageContext()
  // `currentData`: never another page's rows while this page's list loads (WR-01).
  const { currentData: data } = useListDocBacklinksQuery(
    { pageId },
    { refetchOnMountOrArgChange: true },
  )
  const items = data?.items ?? []
  if (items.length === 0) return null

  // `:` is never in a heading anchor (the slugger drops it), so no body heading can take this id.
  const headingId = `doc:linked-from:${pageId}`
  return (
    <section aria-labelledby={headingId} style={{ marginTop: 16 }}>
      <Title level={5} id={headingId} style={{ marginTop: 0 }}>
        {t('docs.linkedFromTitle')}
      </Title>
      <Flex vertical gap={8}>
        {items.map((t) => (
          <Link
            key={t.id}
            to={getRouteTicket(t.key)}
            title={`${t.key} ${t.title}`}
            style={{
              display: 'flex',
              gap: 8,
              alignItems: 'baseline',
              minWidth: 0,
            }}
          >
            <TicketKey id={t.id} ticketKey={t.key} />
            <span
              style={{
                minWidth: 0,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {t.title}
            </span>
          </Link>
        ))}
      </Flex>
    </section>
  )
}
