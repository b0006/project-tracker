import type { CSSProperties, ReactNode } from 'react'
import { Flex, Tooltip, Typography, theme } from 'antd'
import { ExportOutlined } from '@ant-design/icons'
import { safeGithubUrl } from '@/shared/lib/safeGithubUrl'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import type { GitAuthor, TeamPr } from '../model/types'

const { Text } = Typography

interface Props {
  pr: TeamPr
  /** Before the title (the person card's compact state tag). */
  leading?: ReactNode
  /**
   * The linked tickets' keys, rendered by the caller: `entities/GitHub` never imports
   * `entities/Team` or the router (UI-SPEC FSD note).
   */
  keySlot?: ReactNode
  /** Right of the row: tags, `Waiting 3 days`, `requested today`. */
  trailing?: ReactNode
  /** The first row of a list draws no top border. */
  first?: boolean
}

const ELLIPSIS: CSSProperties = {
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

// The title keeps a 120px basis, so on a narrow card the rest of the row wraps under it.
const TITLE: CSSProperties = { flex: '1 1 120px', minWidth: 0 }

/** Mapped: initials avatar + name (never a GitHub avatar image). Unmapped: `@login`. */
const PrAuthor = ({ author, fontSize }: { author: GitAuthor; fontSize: number }) => {
  const { t } = useLanguageContext()
  if (author.user_id !== null && author.name) {
    return (
      <Flex component="span" align="center" gap={4} style={{ display: 'inline-flex', fontSize }}>
        <UserAvatar name={author.name} size={16} />
        <Text type="secondary" style={{ fontSize }}>
          {author.name}
        </Text>
      </Flex>
    )
  }
  if (author.login) {
    return (
      <Tooltip title={t('ticket.devUnmappedTip')}>
        <Text type="secondary" style={{ fontSize }}>{`@${author.login}`}</Text>
      </Tooltip>
    )
  }
  return null
}

/**
 * One open PR on the Team page and My work (D-26, UI-SPEC Interaction Contract 4, the Phase 3
 * ticket row pattern): leading slot · PR title as a GitHub link in a new tab (one-line ellipsis,
 * the full title in `title`) · `project-tracker#12` · the caller's ticket-key slot · author ·
 * trailing slot. Titles, refs and logins come from GitHub, so they render as React text only, and
 * the link goes through `safeGithubUrl`: anything but a plain github.com URL stays unlinked text.
 * A row is a piece of work, never a number on a person.
 */
export const PrRow = ({ pr, leading, keySlot, trailing, first }: Props) => {
  const { t } = useLanguageContext()
  const { token } = theme.useToken()
  const small = token.fontSizeSM
  const title = pr.title || `PR #${pr.number}`
  const href = safeGithubUrl(pr.url)

  return (
    <Flex
      align="center"
      gap={8}
      wrap
      data-testid="team-pr-row"
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      {leading}
      {href ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          title={`${title}${t('ticket.devOpensGithub')}`}
          style={{ ...TITLE, display: 'inline-flex', alignItems: 'center', gap: 4 }}
        >
          <span style={ELLIPSIS}>{title}</span>
          <ExportOutlined aria-hidden="true" style={{ flex: 'none' }} />
        </a>
      ) : (
        <span title={title} style={{ ...TITLE, ...ELLIPSIS }}>
          {title}
        </span>
      )}
      <Text
        type="secondary"
        title={`${pr.repo}#${pr.number}`}
        style={{ fontSize: small, whiteSpace: 'nowrap' }}
      >
        {`${pr.repo_name}#${pr.number}`}
      </Text>
      {keySlot}
      <PrAuthor author={pr.author} fontSize={small} />
      {trailing}
    </Flex>
  )
}
