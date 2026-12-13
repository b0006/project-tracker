import { Fragment, type CSSProperties, type ReactNode } from 'react'
import { Alert, Button, Card, Empty, Flex, Skeleton, Tag, Tooltip, Typography, theme } from 'antd'
import { BranchesOutlined, ExportOutlined } from '@ant-design/icons'
import {
  CiTag,
  LinkedOnlyTag,
  PrStateTag,
  ReviewTag,
  RevertTag,
  safeGithubUrl,
  useGetTicketDevelopmentQuery,
  type BranchRow,
  type GitAuthor,
  type PullRequestRow,
} from '@/entities/GitHub'
import { CopyBranchButton } from '@/features/CopyBranch'
import { ResyncTicketButton } from '@/features/ResyncGitHub'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

interface Props {
  /** The ref the page was opened with (`UL-42`); also the cache id of the query. */
  ticketRef: string
  ticketKey: string
  branchName?: string | null
}

const ELLIPSIS: CSSProperties = {
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

/**
 * An external GitHub link, or the same text without a link when the server URL is not a plain
 * `https://github.com/` one (UI-SPEC "External links", T-04-31). The text is always React text.
 */
const ExternalText = ({
  url,
  title,
  children,
}: {
  url: string | null | undefined
  title: string
  children: ReactNode
}) => {
  const { t } = useLanguageContext()
  const href = safeGithubUrl(url)
  if (!href) {
    return (
      <span title={title} style={ELLIPSIS}>
        {children}
      </span>
    )
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={`${title}${t('ticket.devOpensGithub')}`}
      style={{ display: 'inline-flex', alignItems: 'center', gap: 4, minWidth: 0 }}
    >
      <span style={ELLIPSIS}>{children}</span>
      <ExportOutlined aria-hidden="true" style={{ flex: 'none' }} />
    </a>
  )
}

/** Mapped: initials avatar + name (never a GitHub avatar image, U12). Unmapped: `@login`. */
const Author = ({ author }: { author: GitAuthor }) => {
  const { t } = useLanguageContext()
  if (author.user_id !== null && author.name) {
    return (
      <Flex component="span" align="center" gap={4} style={{ display: 'inline-flex' }}>
        <UserAvatar name={author.name} size={16} />
        {author.name}
      </Flex>
    )
  }
  if (author.login) {
    return (
      <Tooltip title={t('ticket.devUnmappedTip')}>
        <span>{`@${author.login}`}</span>
      </Tooltip>
    )
  }
  return null
}

/** `a · b · c`, wrapping, in the 12px secondary meta style. */
const MetaLine = ({ parts }: { parts: ReactNode[] }) => {
  const { token } = theme.useToken()
  return (
    // `anywhere`: a long `head_ref → base_ref` wraps inside the card at 320 px (ui2 WR-05).
    <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
      {parts.map((p, i) => (
        <Fragment key={i}>
          {i > 0 && ' · '}
          {p}
        </Fragment>
      ))}
    </Text>
  )
}

const PrRowView = ({ pr, ticketKey }: { pr: PullRequestRow; ticketKey: string }) => {
  const { language, t } = useLanguageContext()
  const title = pr.title || `PR #${pr.number}`
  const mergedElsewhere =
    pr.state === 'merged' && !pr.merged_into_default && pr.base_ref ? pr.base_ref : null
  const refs = pr.base_ref ? `${pr.head_ref} → ${pr.base_ref}` : pr.head_ref
  const author = <Author author={pr.author} />
  const meta: ReactNode[] = [
    <Text code key="ref">{`${pr.repo_name}#${pr.number}`}</Text>,
    <Text code key="refs">{refs}</Text>,
    ...(pr.author.login || pr.author.name ? [author] : []),
    t('ticket.prUpdated', { when: formatTimestamp(pr.updated_at, undefined, undefined, language) }),
  ]
  const hasTags =
    pr.review_state !== 'none' || pr.ci_state !== 'none' || !pr.drives || pr.is_revert

  return (
    <Flex vertical gap={4} data-testid="pr-row">
      <Flex align="center" gap={8} style={{ minWidth: 0 }}>
        {/* Rigid (`flex: none`): a plain state tag is nowrap with `overflow: visible`, so a slot
            that shrank next to a long title let the tag spill over the title link (R2 ui CR-01).
            `maxWidth` alone caps a long "Merged into <branch>" tag, which then ends in an ellipsis
            with the full text in its tooltip, so it never pushes the title past the card (ui2 WR-05). */}
        <span style={{ flex: 'none', maxWidth: '60%', display: 'inline-flex' }}>
          <PrStateTag
            state={pr.state}
            draft={pr.draft}
            mergedInto={mergedElsewhere}
            defaultBranch={pr.default_branch}
          />
        </span>
        <ExternalText url={pr.url} title={title}>
          {title}
        </ExternalText>
      </Flex>
      <MetaLine parts={meta} />
      {hasTags && (
        <Flex wrap gap={4}>
          <ReviewTag state={pr.review_state} />
          <CiTag state={pr.ci_state} />
          {!pr.drives && <LinkedOnlyTag ticketKey={ticketKey} />}
          {pr.is_revert && <RevertTag />}
        </Flex>
      )}
    </Flex>
  )
}

const BranchRowView = ({ branch, ticketKey }: { branch: BranchRow; ticketKey: string }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const small = { fontSize: token.fontSizeSM }
  return (
    <Flex align="center" wrap gap={8} data-testid="branch-row" style={{ minWidth: 0 }}>
      <BranchesOutlined aria-hidden="true" />
      {/* The clipping span is the flex item and the code styling sits inside it (ui2 WR-05): with
          `<Text code>` outside, its inner <code> kept `min-width: auto`, never shrank, and a long
          branch name spilled past the card at 320 px. Verify visually at 320 px (jsdom has no
          layout). A deleted branch has no page on GitHub any more: its name stays, without a link. */}
      <span style={{ minWidth: 0, maxWidth: '100%', display: 'inline-flex' }}>
        <ExternalText url={branch.exists ? branch.url : null} title={branch.ref}>
          <Text code>{branch.ref}</Text>
        </ExternalText>
      </span>
      <Text type="secondary" style={small}>
        {branch.repo_name}
      </Text>
      {!branch.drives && <LinkedOnlyTag ticketKey={ticketKey} kind="branch" />}
      {!branch.exists && <Tag variant="outlined">{t('ticket.branchDeleted')}</Tag>}
      <Text type="secondary" style={small}>
        {t('ticket.branchUpdated', { when: formatTimestamp(branch.updated_at, undefined, undefined, language) })}
      </Text>
    </Flex>
  )
}

const Group = ({ label, children }: { label: string; children: ReactNode[] }) => {
  const { token } = theme.useToken()
  return (
    <Flex vertical>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        {label}
      </Text>
      {children.map((child, i) => (
        <div
          key={i}
          style={{
            padding: '8px 0',
            borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
          }}
        >
          {child}
        </div>
      ))}
    </Flex>
  )
}

/**
 * What GitHub knows about the ticket (D-25, UI-SPEC "Development panel", Contract 3): its PRs
 * with state, review and CI, and its branches, in the server's order (driving first). It loads on
 * its own, so a failure stays inside the card and the rest of the ticket page keeps working. It
 * refetches when the tab regains focus, so a teammate's push shows without polling. The card
 * grows with its rows; there is no inner scroll.
 */
export const DevelopmentPanel = ({ ticketRef, ticketKey, branchName }: Props) => {
  const { t } = useLanguageContext()
  // currentData, not data: data keeps the previous ticket's links while the next one loads.
  const { currentData, isFetching, isError, refetch } = useGetTicketDevelopmentQuery(
    { ticketRef },
    { refetchOnFocus: true, refetchOnMountOrArgChange: true },
  )

  const prs = currentData?.pull_requests ?? []
  // The server already hides a branch that is the head of a listed PR; the UI holds the same
  // line, so a branch never shows twice.
  const heads = new Set(prs.map((p) => `${p.repo}\n${p.head_ref}`))
  const branches = (currentData?.branches ?? []).filter((b) => !heads.has(`${b.repo}\n${b.ref}`))

  let body: ReactNode
  if (!currentData && isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('ticket.devLoadFailed')}
        description={t('settings.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('ticket.devReload')}</Button>}
      />
    )
  } else if (!currentData && isFetching) {
    body = <Skeleton active title={false} paragraph={{ rows: 2 }} />
  } else if (prs.length === 0 && branches.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <Flex vertical gap={4}>
            <Text strong>{t('ticket.devEmpty')}</Text>
            <Text type="secondary">{t('ticket.devEmptyHint', { key: ticketKey })}</Text>
          </Flex>
        }
      >
        <CopyBranchButton branchName={branchName} />
      </Empty>
    )
  } else {
    body = (
      <Flex vertical gap={16}>
        {prs.length > 0 && (
          <Group label={t('ticket.pullRequests')}>
            {prs.map((pr) => (
              <PrRowView key={pr.id} pr={pr} ticketKey={ticketKey} />
            ))}
          </Group>
        )}
        {branches.length > 0 && (
          <Group label={t('ticket.branches')}>
            {branches.map((b) => (
              <BranchRowView key={b.id} branch={b} ticketKey={ticketKey} />
            ))}
          </Group>
        )}
      </Flex>
    )
  }

  return (
    <Card size="small" title={t('ticket.development')} extra={<ResyncTicketButton ticketKey={ticketKey} />}>
      {body}
    </Card>
  )
}
