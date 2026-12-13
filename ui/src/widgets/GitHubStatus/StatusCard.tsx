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
import type { Language } from '@/shared/const/languages'
import { getRouteDoc, getRouteUsers } from '@/shared/const/router'
import { formatAge } from '@/shared/lib/formatAge'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { counted, translate, type CountForms, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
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

const MESSAGE_FORMS: CountForms = {
  one: 'message',
  ruOne: 'письмо',
  ruFew: 'письма',
  ruMany: 'писем',
}

const PERSON_FORMS: CountForms = {
  one: 'person',
  many: 'people',
  ruOne: 'человек',
  ruFew: 'человека',
  ruMany: 'человек',
}

const FAILED_DELIVERY_FORMS: CountForms = {
  one: 'failed delivery',
  many: 'failed deliveries',
  ruOne: 'сбойная доставка',
  ruFew: 'сбойные доставки',
  ruMany: 'сбойных доставок',
}

const UNMAPPED_FORMS: CountForms = {
  one: 'unmapped GitHub account',
  many: 'unmapped GitHub accounts',
  ruOne: 'несопоставленный GitHub-аккаунт',
  ruFew: 'несопоставленных GitHub-аккаунта',
  ruMany: 'несопоставленных GitHub-аккаунтов',
}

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

const WORKER_STATE_KEY: Record<WorkerState, TranslationKey> = {
  'not running': 'github.workerStateNotRunning',
  'running with errors': 'github.workerStateErrors',
  healthy: 'github.workerStateHealthy',
  'may have stopped': 'github.workerStateStopped',
}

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
  const { t, language } = useLanguageContext()
  const { token } = theme.useToken()
  if (email.backend === 'disabled') {
    return (
      <Line icon={MailOutlined} color={token.colorWarning}>
        {t('github.emailOff')}
      </Line>
    )
  }
  if (email.backend === 'console') {
    return (
      <Line icon={MailOutlined} color={token.colorWarning}>
        {t('github.emailConsole')}
      </Line>
    )
  }
  if (email.failed_24h > 0) {
    return (
      <Line icon={MailOutlined} color={token.colorError}>
        {t('github.emailFailed', {
          failed: counted(email.failed_24h, language, MESSAGE_FORMS),
          pending: email.pending,
          sent: email.sent_24h,
        })}
      </Line>
    )
  }
  return (
    <Line icon={MailOutlined} color={token.colorSuccess}>
      {t('github.emailOn', { pending: email.pending, sent: email.sent_24h })}
    </Line>
  )
}

/**
 * The Telegram line (UI-SPEC "the Telegram line", D-24, D-31, T20), after the Email line. Off is a
 * valid state (TG-04), so it is secondary, not a warning. Counts only: the server never sends a
 * chat id, a username or a body.
 */
const TelegramLine = ({ telegram }: { telegram: GithubStatusResponse['telegram'] }) => {
  const { t, language } = useLanguageContext()
  const { token } = theme.useToken()
  const linked = counted(telegram.linked_users, language, PERSON_FORMS)
  if (!telegram.enabled) {
    return (
      <Line icon={SendOutlined} color={token.colorTextSecondary}>
        {t('github.telegramOff')}
      </Line>
    )
  }
  if (telegram.failed_24h > 0) {
    return (
      <Line icon={SendOutlined} color={token.colorError}>
        {t('github.telegramFailed', {
          failed: counted(telegram.failed_24h, language, MESSAGE_FORMS),
          pending: telegram.pending,
          sent: telegram.sent_24h,
          linked,
        })}
      </Line>
    )
  }
  return (
    <Line icon={SendOutlined} color={token.colorSuccess}>
      {t('github.telegramOn', {
        linked,
        chat: t(telegram.team_chat_bound ? 'github.telegramConnected' : 'github.telegramNotConnected'),
        pending: telegram.pending,
        sent: telegram.sent_24h,
      })}
    </Line>
  )
}

/** A failed check's code in words (D-07); the code itself never shows. */
const SCHEMA_ERROR_KEYS: Record<NonNullable<DbSchemaStatus['error']>, TranslationKey> = {
  schema_not_found: 'github.schemaErrNotFound',
  schema_too_large: 'github.schemaErrTooLarge',
  schema_not_text: 'github.schemaErrNotText',
  github_rate_limited: 'github.schemaErrRateLimited',
  github_unavailable: 'github.schemaErrUnavailable',
  github_token_rejected: 'github.schemaErrTokenRejected',
  page_path_taken: 'github.schemaErrPathTaken',
  schema_page_too_long: 'github.schemaErrPageTooLong',
  internal_error: 'github.schemaErrInternal',
}

/** Without GITHUB_TOKEN the check is anonymous, so a 403 is GitHub refusing the anonymous request
 * (a secondary rate limit or blocked access), never "the server token" (review IN-01). */
const schemaErrorWords = (
  code: DbSchemaStatus['error'],
  tokenConfigured: boolean,
  language: Language,
): string => {
  if (!code) return translate(language, 'github.schemaErrUnavailable')
  if (code === 'github_token_rejected' && !tokenConfigured)
    return translate(language, 'github.schemaAnonymousRefused')
  return translate(language, SCHEMA_ERROR_KEYS[code])
}

/** "with <path> at <short sha> (<commit time>)", or less when the last good check had no commit
 * (the dev CLI's local file). The path, sha and time are data: they stay verbatim. */
const schemaSource = (s: DbSchemaStatus, language: Language): string => {
  if (!s.commit_sha) return ''
  const path = s.path ?? translate(language, 'github.schemaDefaultPath')
  const sha = s.commit_sha.slice(0, 7)
  return s.commit_at
    ? translate(language, 'github.schemaSource', {
        path,
        sha,
        when: formatTimestamp(s.commit_at, undefined, undefined, language),
      })
    : translate(language, 'github.schemaSourceNoTime', { path, sha })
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
  const { t, language } = useLanguageContext()
  const { token } = theme.useToken()
  let color: string = token.colorTextSecondary
  let words: ReactNode
  if (!schema.enabled) {
    words = t('github.schemaOff')
  } else if (schema.pending) {
    words = t('github.schemaChecking')
  } else if (schema.outcome === 'error') {
    color = token.colorError
    const why = schemaErrorWords(schema.error, tokenConfigured, language)
    words = t('github.schemaFailed', { why })
  } else if (schema.outcome && schema.checked_at) {
    color = token.colorSuccess
    words = (
      <>
        {t('github.schemaUpToDate', {
          source: schemaSource(schema, language),
          checked: formatTimestamp(schema.checked_at, undefined, undefined, language),
        })}{' '}
        <Link to={getRouteDoc(schema.page_path)}>{t('github.schemaOpenPage')}</Link>
      </>
    )
  } else {
    words = t('github.schemaNeverChecked')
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
  const { t, language } = useLanguageContext()
  const { token } = theme.useToken()
  const age = status.worker.age_seconds
  const { pending, failed } = status.queue
  const state = workerState(status)

  let worker: ReactNode
  if (age === null) {
    worker = (
      <Line icon={DisconnectOutlined} color={token.colorError}>
        {t('github.workerLineNotRunning')}
      </Line>
    )
  } else if (state === 'running with errors') {
    // Alive but failing (ui2 WR-02): the heartbeat is fresh, yet its last tick hit an error (a lock
    // storm, a crashing job, a broken inbox drain). Never a green check then.
    worker = (
      <Line icon={WarningOutlined} color={token.colorWarning}>
        {t('github.workerLineErrors', { age: formatAge(age, language) })}
      </Line>
    )
  } else if (state === 'healthy') {
    worker = (
      <Line icon={CheckCircleOutlined} color={token.colorSuccess}>
        {t('github.workerLineHealthy', { age: formatAge(age, language) })}
      </Line>
    )
  } else {
    worker = (
      <Line icon={WarningOutlined} color={token.colorWarning}>
        {t('github.workerLineStale', { age: formatAge(age, language) })}
      </Line>
    )
  }

  let webhook: ReactNode
  if (!status.webhook_configured) {
    webhook = (
      <Line icon={DisconnectOutlined} color={token.colorError}>
        {t('github.webhookOff')}
      </Line>
    )
  } else if (status.last_delivery) {
    webhook = (
      <Line icon={ApiOutlined} color={token.colorSuccess}>
        {t('github.webhookLast', {
          time: formatTimestamp(status.last_delivery.received_at, undefined, undefined, language),
          event: status.last_delivery.event,
        })}
      </Line>
    )
  } else {
    webhook = (
      <Line icon={ApiOutlined} color={token.colorTextSecondary}>
        {t('github.webhookNoDeliveries')}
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
        {t(status.token_configured ? 'github.tokenSet' : 'github.tokenUnset')}
      </Line>
      <Line
        icon={ScheduleOutlined}
        color={status.sweep_configured ? token.colorSuccess : token.colorTextSecondary}
      >
        {t(status.sweep_configured ? 'github.sweepOn' : 'github.sweepOff')}
      </Line>
      <Line
        icon={ClockCircleOutlined}
        color={failed > 0 ? token.colorError : token.colorTextSecondary}
      >
        {pending === 0 && failed === 0
          ? t('github.queueEmpty')
          : t('github.queueCounts', {
              pending,
              failed: counted(failed, language, FAILED_DELIVERY_FORMS),
            })}
      </Line>
      {status.unmapped_count > 0 && (
        <Line icon={UserSwitchOutlined} color={token.colorTextSecondary}>
          {`${counted(status.unmapped_count, language, UNMAPPED_FORMS)}.`}{' '}
          <Link to={getRouteUsers()}>{t('github.mapThemOnUsers')}</Link>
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
  const { t } = useLanguageContext()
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
        title={t('github.statusLoadFailed')}
        action={<Button onClick={() => void refetch()}>{t('github.reloadStatus')}</Button>}
      />
    )
  } else if (!status) {
    body = <Skeleton active paragraph={{ rows: 2 }} />
  } else {
    body = <Lines status={status} />
  }

  return (
    <Card title={t('github.cardStatus')}>
      {/* Only the worker state is live, and only its state word: the visible line carries the age,
          which changes on every 15 s poll and would be re-announced each time (ui2 WR-03). The
          hidden text changes, and is announced once, only when the state changes. It sits above the
          error / lines switch and is fed the last known status, so a failed poll neither unmounts
          it (a remounted region resets and misses the next change) nor changes its words, and a
          state change across the error is still announced (UI audit fix 2, IN-02). */}
      <VisuallyHidden aria-live="polite">
        {lastState ? t('github.workerLive', { state: t(WORKER_STATE_KEY[lastState]) }) : ''}
      </VisuallyHidden>
      {body}
    </Card>
  )
}
