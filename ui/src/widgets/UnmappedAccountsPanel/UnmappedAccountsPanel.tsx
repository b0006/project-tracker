import { useState } from 'react'
import { Alert, Button, Card, Flex, Grid, Typography, theme } from 'antd'
import {
  githubProfileUrl,
  useListUnmappedAccountsQuery,
  type UnmappedAccountRow,
} from '@/entities/GitHub'
import { DismissAccountButton, MapToButtons, MapToSelect } from '@/features/MapGitHubAccount'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
import type { Language } from '@/shared/const/languages'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text, Link } = Typography

// `en-CA` formats a date as YYYY-MM-DD in the browser's zone, the shape formatTeamDay reads.
const LOCAL_DAY = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/** `today`, `yesterday` or `Tue, Nov 3` for a server timestamp, by the browser's local day. */
const seenDay = (iso: string, language: Language): string => {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return iso
  return formatTeamDay(LOCAL_DAY.format(at), LOCAL_DAY.format(new Date()), language)
}

interface RowProps {
  account: UnmappedAccountRow
  first: boolean
}

/**
 * One unmapped account: initials (never a GitHub avatar, U12), the `@login` link (only after
 * GitHub's rule and the shared link guard, T-04-56), when it was last seen and on which ref, then
 * its actions. The row owns its in-flight state, so only this row waits while its request runs.
 * Below `md` the actions stack under the login line.
 */
const UnmappedRow = ({ account, first }: RowProps) => {
  const { language, t } = useLanguageContext()
  const { token } = theme.useToken()
  const phone = Grid.useBreakpoint().md === false
  const [busy, setBusy] = useState(false)
  const handle = `@${account.login}`
  const href = githubProfileUrl(account.login)
  // The day label itself comes from the shared team-day helper (13-16); the ref is GitHub data.
  const meta = [
    t('github.lastSeen', { day: seenDay(account.last_seen, language) }),
    account.sample_ref,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <li
      style={{
        padding: `${token.paddingSM}px 0`,
        borderTop: first ? undefined : `1px solid ${token.colorSplit}`,
      }}
    >
      <Flex
        vertical={phone}
        align={phone ? 'stretch' : 'center'}
        justify="space-between"
        gap={token.marginSM}
        wrap
      >
        <Flex align="center" gap={token.marginSM} style={{ minWidth: 0 }}>
          <UserAvatar name={account.login} />
          <Flex vertical style={{ minWidth: 0 }}>
            {href ? (
              <Link href={href} target="_blank" rel="noopener noreferrer">
                {handle}
              </Link>
            ) : (
              <Text>{handle}</Text>
            )}
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {meta}
            </Text>
          </Flex>
        </Flex>
        <Flex vertical={phone} gap={token.marginXS} wrap align={phone ? 'stretch' : 'center'}>
          {account.suggestions.length > 0 ? (
            <MapToButtons account={account} disabled={busy} onBusyChange={setBusy} />
          ) : (
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {t('github.noLikelyMatch')}
            </Text>
          )}
          <MapToSelect account={account} disabled={busy} onBusyChange={setBusy} block={phone} />
          <DismissAccountButton account={account} disabled={busy} onBusyChange={setBusy} />
        </Flex>
      </Flex>
    </li>
  )
}

/**
 * The lead's **Unmapped GitHub accounts** card on the Users page (D-21, GH-07, UI-SPEC U20–U22):
 * GitHub accounts that moved tickets but match no teammate, newest first (server order), each with
 * up to three suggested teammates to map it to in one click, **Someone else…** and **Dismiss
 * account**. Not rendered while it loads or when no undismissed account is left; a first load
 * that fails shows an error with a reload. A 9-person org yields a handful, so it lists them all.
 */
export const UnmappedAccountsPanel = () => {
  const { t } = useLanguageContext()
  const { token } = theme.useToken()
  const { data, isError, isFetching, refetch } = useListUnmappedAccountsQuery()

  // Only a list that never loaded shows the error; a failed refetch keeps the last rows.
  if (isError && !data) {
    return (
      <Alert
        type="error"
        showIcon
        title={t('github.unmappedLoadFailed')}
        action={
          <Button loading={isFetching} onClick={() => void refetch()}>
            {t('github.reloadUnmapped')}
          </Button>
        }
        style={{ marginBottom: token.margin }}
      />
    )
  }
  if (!data || data.length === 0) return null

  return (
    <Card title={t('github.unmappedTitle')} style={{ marginBottom: token.margin }}>
      <Text type="secondary" style={{ display: 'block', marginBottom: token.marginXS }}>
        {t('github.unmappedHelper')}
      </Text>
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {data.map((account, i) => (
          <UnmappedRow key={account.id} account={account} first={i === 0} />
        ))}
      </ul>
    </Card>
  )
}
