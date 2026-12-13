import { Card, Flex, Space } from 'antd'
import { ReadOutlined } from '@ant-design/icons'
import type { TicketDocLink } from '@/entities/Ticket'
import { useLanguageContext } from '@/shared/lib/language'
import { DocLinkRow } from './DocLinkRow'

interface Props {
  links: TicketDocLink[]
}

/**
 * The ticket page Docs card (D-09, UI-SPEC U28): the doc sections and pages the description and
 * comments link to, in the server's order (deduplicated, at most 20). No links, no card. Loading
 * and errors belong to the ticket query.
 */
export const TicketDocLinks = ({ links }: Props) => {
  const { t } = useLanguageContext()
  if (links.length === 0) return null
  return (
    <Card
      size="small"
      title={
        <Space size={8}>
          <ReadOutlined aria-hidden />
          {t('nav.docs')}
        </Space>
      }
    >
      <Flex vertical gap={8}>
        {links.map((link) => (
          <DocLinkRow key={`${link.path}#${link.anchor ?? ''}`} link={link} />
        ))}
      </Flex>
    </Card>
  )
}
