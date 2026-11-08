import { useState } from 'react'
import { Alert, Button, Card, Flex, Grid, Typography, theme } from 'antd'
import {
  githubProfileUrl,
  useListUnmappedAccountsQuery,
  type UnmappedAccountRow,
} from '@/entities/GitHub'
import { DismissAccountButton, MapToButtons, MapToSelect } from '@/features/MapGitHubAccount'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text, Link } = Typography

const HELPER =
  'These accounts moved tickets, credited to GitHub. Map each one to a teammate so new work is credited to them. Past activity stays credited to GitHub.'

// `en-CA` formats a date as YYYY-MM-DD in the browser's zone, the shape formatTeamDay reads.
const LOCAL_DAY = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/** `today`, `yesterday` or `Tue, Nov 3` for a server timestamp, by the browser's local day. */
const seenDay = (iso: string): string => {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return iso
  return formatTeamDay(LOCAL_DAY.format(at), LOCAL_DAY.format(new Date()))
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
  const { token } = theme.useToken()
  const phone = Grid.useBreakpoint().md === false
  const [busy, setBusy] = useState(false)
  const handle = `@${account.login}`
  const href = githubProfileUrl(account.login)
  const meta = [`last seen ${seenDay(account.last_seen)}`, account.sample_ref]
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
              No likely match.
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
  const { token } = theme.useToken()
  const { data, isError, isFetching, refetch } = useListUnmappedAccountsQuery()

  // Only a list that never loaded shows the error; a failed refetch keeps the last rows.
  if (isError && !data) {
    return (
      <Alert
        type="error"
        showIcon
        title="Couldn't load unmapped GitHub accounts."
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            Reload unmapped accounts
          </Button>
        }
        style={{ marginBottom: token.marginMD }}
      />
    )
  }
  if (!data || data.length === 0) return null

  return (
    <Card title="Unmapped GitHub accounts" style={{ marginBottom: token.marginMD }}>
      <Text type="secondary" style={{ display: 'block', marginBottom: token.marginXS }}>
        {HELPER}
      </Text>
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {data.map((account, i) => (
          <UnmappedRow key={account.id} account={account} first={i === 0} />
        ))}
      </ul>
    </Card>
  )
}
