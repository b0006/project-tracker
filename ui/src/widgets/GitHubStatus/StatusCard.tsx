import type { ComponentType, CSSProperties, ReactNode } from 'react'
import { Alert, Button, Card, Flex, Skeleton, Typography, theme } from 'antd'
import {
  ApiOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  DisconnectOutlined,
  KeyOutlined,
  MailOutlined,
  ScheduleOutlined,
  SendOutlined,
  UserSwitchOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  useGetGithubStatusQuery,
  type DbSchemaStatus,
  type GithubStatusResponse,
} from '@/entities/GitHub'
import { ResyncSchemaButton } from '@/features/ResyncGitHub'
import { getRouteDoc, getRouteUsers } from '@/shared/const/router'
import { formatAge } from '@/shared/lib/formatAge'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { plural } from '@/shared/lib/plural'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Text } = Typography

/** The worker is healthy up to this age, the same bound as the compose healthcheck (D-02, U24). */
const HEALTHY_MAX_SECONDS = 60

// The only polling the GitHub work adds (U24): while this card is mounted, i.e. on the lead-only
// /github page, and only while the tab has focus. The age shown is the server's number at each
// response; the browser never adds its own clock. RTK does not poll at once on refocus, so the
// card also refetches on focus: after the D-09 ping check in another tab it agrees with the
// focus-refetched Recent deliveries instead of lagging them by up to 15 s (R2 ui IN-01).
const POLLING = {
  pollingInterval: 15000,
  skipPollingIfUnfocused: true,
  refetchOnFocus: true,
} as const

interface LineProps {
  icon: ComponentType<{ 'aria-hidden'?: boolean; style?: CSSProperties }>
  color: string
  children: ReactNode
}

/** One status row: a colored icon (decoration only, `aria-hidden`) and the words that carry it. */
const Line = ({ icon: Icon, color, children }: LineProps) => (
  <Flex align="baseline" gap={8}>
    <Icon aria-hidden style={{ color }} />
    <Text>{children}</Text>
  </Flex>
)

type WorkerState = 'not running' | 'running with errors' | 'healthy' | 'may have stopped'

/** The worker's state word: all the live region announces (ui2 WR-03). */
const workerState = ({ worker }: GithubStatusResponse): WorkerState => {
  const age = worker.age_seconds
  if (age === null) return 'not running'
  if (age <= HEALTHY_MAX_SECONDS && worker.last_tick_ok === false) return 'running with errors'
  if (age <= HEALTHY_MAX_SECONDS) return 'healthy'
  return 'may have stopped'
}

/**
 * The mail outbox line (UI-SPEC "the Email line", D-13, U33): the backend first, since `disabled`
 * and `console` mean nothing reaches an inbox whatever the counts say, then the 24 h counts.
 */
const EmailLine = ({ email }: { email: GithubStatusResponse['email'] }) => {
  const { token } = theme.useToken()
  if (email.backend === 'disabled') {
    return (
      <Line icon={MailOutlined} color={token.colorWarning}>
        Email: off. Sign-in links are hidden on the login page, and confirmation emails wait until
        RESEND_API_KEY is set on the server.
      </Line>
    )
  }
  if (email.backend === 'console') {
    return (
      <Line icon={MailOutlined} color={token.colorWarning}>
        Email: console only. Messages go to the worker log, not to inboxes.
      </Line>
    )
  }
  if (email.failed_24h > 0) {
    return (
      <Line icon={MailOutlined} color={token.colorError}>
        Email: {plural(email.failed_24h, 'message')} failed in the last 24 h. Check the worker logs.
        ({email.pending} waiting, {email.sent_24h} sent.)
      </Line>
    )
  }
  return (
    <Line icon={MailOutlined} color={token.colorSuccess}>
      {`Email: on. ${email.pending} waiting, ${email.sent_24h} sent in the last 24 h.`}
    </Line>
  )
}

/**
 * The Telegram line (UI-SPEC "the Telegram line", D-24, D-31, T20), after the Email line. Off is a
 * valid state (TG-04), so it is secondary, not a warning. Counts only: the server never sends a
 * chat id, a username or a body.
 */
const TelegramLine = ({ telegram }: { telegram: GithubStatusResponse['telegram'] }) => {
  const { token } = theme.useToken()
  const linked = plural(telegram.linked_users, 'person', 'people')
  if (!telegram.enabled) {
    return (
      <Line icon={SendOutlined} color={token.colorTextSecondary}>
        Telegram: off. Telegram messages and team-chat posting wait until TELEGRAM_BOT_TOKEN is set
        on the server.
      </Line>
    )
  }
  if (telegram.failed_24h > 0) {
    return (
      <Line icon={SendOutlined} color={token.colorError}>
        {`Telegram: ${plural(telegram.failed_24h, 'message')} failed in the last 24 h. Check the worker logs. (${telegram.pending} waiting, ${telegram.sent_24h} sent, ${linked} linked.)`}
      </Line>
    )
  }
  return (
    <Line icon={SendOutlined} color={token.colorSuccess}>
      {`Telegram: on. ${linked} linked, team chat ${telegram.team_chat_bound ? 'connected' : 'not connected'}. ${telegram.pending} waiting, ${telegram.sent_24h} sent in the last 24 h.`}
    </Line>
  )
}

/** A failed check's code in words (D-07); the code itself never shows. */
const SCHEMA_ERROR_WORDS: Record<NonNullable<DbSchemaStatus['error']>, string> = {
  schema_not_found: 'the schema file was not found on the branch',
  schema_too_large: 'the schema file is over 512 KB',
  schema_not_text: 'the schema file is not UTF-8 text',
  github_rate_limited:
    "GitHub's rate limit is used up; the next push, Resync or nightly check tries again",
  github_unavailable: 'GitHub could not be reached',
  github_token_rejected: 'GitHub refused the server token',
  page_path_taken: 'another page already uses generated/db-schema',
  schema_page_too_long: 'the generated page would be over 1,000,000 characters',
  internal_error: 'the check hit an unexpected error; see the worker logs',
}

/** Without GITHUB_TOKEN the check is anonymous, so a 403 is GitHub refusing the anonymous request
 * (a secondary rate limit or blocked access), never "the server token" (review IN-01). */
const ANONYMOUS_REFUSED = 'GitHub refused the anonymous request, likely a rate limit or blocked access'

const schemaErrorWords = (code: DbSchemaStatus['error'], tokenConfigured: boolean): string => {
  if (!code) return 'GitHub could not be reached'
  if (code === 'github_token_rejected' && !tokenConfigured) return ANONYMOUS_REFUSED
  return SCHEMA_ERROR_WORDS[code]
}

/** "with <path> at <short sha> (<commit time>)", or less when the last good check had no commit
 * (the dev CLI's local file). */
const schemaSource = (s: DbSchemaStatus): string => {
  if (!s.commit_sha) return ''
  const at = s.commit_at ? ` (${formatTimestamp(s.commit_at)})` : ''
  return ` with ${s.path ?? 'the schema'} at ${s.commit_sha.slice(0, 7)}${at}`
}

/**
 * The DB schema page line (Phase 11, D-07, D-16), after the Telegram line, with the lead's
 * Resync schema button beside it. Off and never checked are valid states, so secondary; a check
 * waiting for the worker is secondary too and disables the button; a failure is in words (the
 * page keeps its last good version). The row wraps, so at 320 px the button drops below the
 * words instead of scrolling sideways.
 */
const DbSchemaLine = ({
  schema,
  tokenConfigured,
}: {
  schema: DbSchemaStatus
  tokenConfigured: boolean
}) => {
  const { token } = theme.useToken()
  let color: string = token.colorTextSecondary
  let words: ReactNode
  if (!schema.enabled) {
    words = 'DB schema page: off. Set DB_SCHEMA_REPO on the server to generate it.'
  } else if (schema.pending) {
    words = 'DB schema page: checking for changes…'
  } else if (schema.outcome === 'error') {
    color = token.colorError
    const why = schemaErrorWords(schema.error, tokenConfigured)
    words = `DB schema page: the last check failed (${why}). The page keeps its last good version.`
  } else if (schema.outcome && schema.checked_at) {
    color = token.colorSuccess
    words = (
      <>
        {`DB schema page: up to date${schemaSource(schema)}, checked ${formatTimestamp(schema.checked_at)}.`}{' '}
        <Link to={getRouteDoc(schema.page_path)}>Open the page</Link>
      </>
    )
  } else {
    words =
      'DB schema page: not checked yet. It is checked nightly, after a push that changes the schema, and on Resync.'
  }
  return (
    <Flex wrap align="baseline" gap={8}>
      <div style={{ flex: '1 1 16rem', minWidth: 0 }}>
        <Line icon={DatabaseOutlined} color={color}>
          {words}
        </Line>
      </div>
      <ResyncSchemaButton disabled={!schema.enabled || schema.pending} />
    </Flex>
  )
}

const Lines = ({ status }: { status: GithubStatusResponse }) => {
  const { token } = theme.useToken()
  const age = status.worker.age_seconds
  const { pending, failed } = status.queue
  const state = workerState(status)

  let worker: ReactNode
  if (age === null) {
    worker = (
      <Line icon={DisconnectOutlined} color={token.colorError}>
        Worker: not running. Scheduled drafts and GitHub updates are paused.
      </Line>
    )
  } else if (state === 'running with errors') {
    // Alive but failing (ui2 WR-02): the heartbeat is fresh, yet its last tick hit an error (a lock
    // storm, a crashing job, a broken inbox drain). Never a green check then.
    worker = (
      <Line icon={WarningOutlined} color={token.colorWarning}>
        Worker: last seen {formatAge(age)}, but its last run hit an error. GitHub updates may be
        delayed.
      </Line>
    )
  } else if (state === 'healthy') {
    worker = (
      <Line icon={CheckCircleOutlined} color={token.colorSuccess}>
        Worker: last seen {formatAge(age)}
      </Line>
    )
  } else {
    worker = (
      <Line icon={WarningOutlined} color={token.colorWarning}>
        Worker: last seen {formatAge(age)}. It may have stopped; scheduled drafts and GitHub
        updates wait until it's back.
      </Line>
    )
  }

  let webhook: ReactNode
  if (!status.webhook_configured) {
    webhook = (
      <Line icon={DisconnectOutlined} color={token.colorError}>
        Webhook: off. GitHub deliveries are refused until GITHUB_WEBHOOK_SECRET is set on the
        server.
      </Line>
    )
  } else if (status.last_delivery) {
    webhook = (
      <Line icon={ApiOutlined} color={token.colorSuccess}>
        Webhook: on. Last delivery {formatTimestamp(status.last_delivery.received_at)} (
        {status.last_delivery.event}).
      </Line>
    )
  } else {
    webhook = (
      <Line icon={ApiOutlined} color={token.colorTextSecondary}>
        Webhook: on. No deliveries yet. Send a ping from the hook's settings on GitHub.
      </Line>
    )
  }

  return (
    <Flex vertical gap={8}>
      {worker}
      {webhook}
      <Line
        icon={KeyOutlined}
        color={status.token_configured ? token.colorSuccess : token.colorTextSecondary}
      >
        {status.token_configured
          ? 'GitHub token: set. Resync fetches fresh data from GitHub, and org invites are on.'
          : 'GitHub token: not set. Resync recomputes from the data the tracker already has, and org invites are off.'}
      </Line>
      <Line
        icon={ScheduleOutlined}
        color={status.sweep_configured ? token.colorSuccess : token.colorTextSecondary}
      >
        {status.sweep_configured
          ? 'Missed deliveries: recovered every 30 minutes.'
          : 'Missed deliveries are recovered only by resync.'}
      </Line>
      <Line
        icon={ClockCircleOutlined}
        color={failed > 0 ? token.colorError : token.colorTextSecondary}
      >
        {pending === 0 && failed === 0
          ? 'Queue: empty.'
          : `Queue: ${pending} waiting, ${plural(failed, 'failed delivery', 'failed deliveries')}`}
      </Line>
      {status.unmapped_count > 0 && (
        <Line icon={UserSwitchOutlined} color={token.colorTextSecondary}>
          {plural(status.unmapped_count, 'unmapped GitHub account')}.{' '}
          <Link to={getRouteUsers()}>Map them on Users</Link>
        </Line>
      )}
      <EmailLine email={status.email} />
      <TelegramLine telegram={status.telegram} />
      <DbSchemaLine schema={status.db_schema} tokenConfigured={status.token_configured} />
    </Flex>
  )
}

/**
 * The GitHub page's Status card (UI-SPEC "GitHub page", Contract 7, D-07, D-23, D-24): whether
 * the worker is alive and whether the webhook, token and missed-delivery sweep are configured,
 * plus the queue, unmapped accounts, whether mail is going out (05.1 U33), whether Telegram is
 * on (Phase 6, D-31) and whether the generated DB schema page is current, with the lead's Resync
 * schema button (Phase 11, D-07, D-16). It loads and fails on its own. Lead-only on the server.
 */
export const StatusCard = () => {
  const { data: status, isError, refetch } = useGetGithubStatusQuery(undefined, POLLING)
  // RTK keeps the last successful response in `data` when a poll fails, so the state word below
  // is the last known one.
  const lastState = status ? workerState(status) : null

  let body: ReactNode
  if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the GitHub status."
        action={<Button onClick={() => void refetch()}>Reload GitHub status</Button>}
      />
    )
  } else if (!status) {
    body = <Skeleton active paragraph={{ rows: 2 }} />
  } else {
    body = <Lines status={status} />
  }

  return (
    <Card title="Status">
      {/* Only the worker state is live, and only its state word: the visible line carries the age,
          which changes on every 15 s poll and would be re-announced each time (ui2 WR-03). The
          hidden text changes, and is announced once, only when the state changes. It sits above the
          error / lines switch and is fed the last known status, so a failed poll neither unmounts
          it (a remounted region resets and misses the next change) nor changes its words, and a
          state change across the error is still announced (UI audit fix 2, IN-02). */}
      <VisuallyHidden aria-live="polite">{lastState ? `Worker ${lastState}` : ''}</VisuallyHidden>
      {body}
    </Card>
  )
}
