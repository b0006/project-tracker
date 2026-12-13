import { useMemo } from 'react'
import { Flex, Typography, theme } from 'antd'
import { WarningOutlined } from '@ant-design/icons'
import type { DailyPost } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'

const { Text } = Typography

interface Props {
  post: DailyPost
}

const SECTIONS = [
  { field: 'progress', labelKey: 'daily.sectionProgress' },
  { field: 'blocker', labelKey: 'daily.sectionBlocker' },
  { field: 'help', labelKey: 'daily.sectionHelp' },
] as const

/**
 * The three sections of one daily (D-09, UI-SPEC §8, U14, U15, U24): each non-blank section under
 * its 12px label, translated (13-13; Blocker in warning text with an icon: the lead scans blockers
 * first), 16px apart. The label is UI copy; the section's text is the author's data and is never
 * translated. The text goes only through the sanitised `Markdown`, with `ticketHashRefs` off (so
 * `PR #23` stays text) and only the server's resolved tickets as links (a deleted ticket's key
 * stays text). Read-only: editing is the form's job, and only today's.
 */
export const DailyPostBody = ({ post }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const linkable = useMemo(
    () => new Set(post.tickets.map((ticket) => ticket.id)),
    [post.tickets],
  )
  const label = { fontSize: token.fontSizeSM }
  return (
    <Flex vertical gap={16} style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
      {SECTIONS.map(({ field, labelKey }) => {
        const text = post[field]
        if (!text.trim()) return null
        const name = t(labelKey)
        return (
          <Flex key={field} vertical gap={4} style={{ minWidth: 0 }}>
            {field === 'blocker' ? (
              <Text type="warning" style={label}>
                <WarningOutlined aria-hidden /> {name}
              </Text>
            ) : (
              <Text type="secondary" style={label}>
                {name}
              </Text>
            )}
            <Markdown ticketHashRefs={false} linkableTicketIds={linkable}>
              {text}
            </Markdown>
          </Flex>
        )
      })}
    </Flex>
  )
}
