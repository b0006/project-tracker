import type { ReactNode } from 'react'
import { Alert, Button, Card, Flex, Skeleton, Tag, Typography, theme } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  MinusCircleOutlined,
} from '@ant-design/icons'
import { useListSystemJobsQuery, type JobState } from '@/entities/GitHub'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { jobCopy } from './jobCopy'

const { Text } = Typography

/** The worker retries a failed run up to three times (D-05). */
const MAX_ATTEMPTS = 3

const OFF_KEYS: Record<NonNullable<JobState['off_reason']>, TranslationKey> = {
  needs_token: 'github.jobOffNeedsToken',
  needs_token_and_hook: 'github.jobOffNeedsTokenAndHook',
  turned_off: 'github.jobOffDisabled',
}

const LastRun = ({ state }: { state: JobState }) => {
  const { language, t } = useLanguageContext()
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const run = state.last_run

  let tag: ReactNode = null
  let line: string
  let error: string | null = null
  if (!state.enabled) {
    tag = <Tag icon={<MinusCircleOutlined />}>{t('github.jobOff')}</Tag>
    line = t(OFF_KEYS[state.off_reason ?? 'needs_token'])
  } else if (!run) {
    line = t('github.jobNotRunYet')
  } else if (run.status === 'done') {
    tag = (
      <Tag color="success" icon={<CheckCircleOutlined />}>
        {t('github.jobDone')}
      </Tag>
    )
    line = `${run.period_key} · ${formatTimestamp(run.finished_at ?? run.started_at, undefined, undefined, language)}`
  } else if (run.status === 'running') {
    tag = <Tag icon={<ClockCircleOutlined />}>{t('github.jobRunning')}</Tag>
    line = t('github.jobStarted', { time: formatTimestamp(run.started_at, undefined, undefined, language) })
  } else {
    tag = (
      <Tag color="error" icon={<CloseCircleOutlined />}>
        {t('github.jobFailed')}
      </Tag>
    )
    line = t('github.jobAttempt', {
      time: formatTimestamp(run.finished_at ?? run.started_at, undefined, undefined, language),
      attempts: run.attempts,
      max: MAX_ATTEMPTS,
    })
    error = run.error
  }

  return (
    <Flex vertical gap={4}>
      <Flex align="center" gap={8} wrap>
        {tag}
        <Text>{line}</Text>
      </Flex>
      {error && (
        // Stored sanitised and at most 500 characters (T-04-35), rendered as text only. Two
        // lines at most; the full text is in the title. `data-clamp` names the clamp for tests:
        // jsdom drops -webkit-line-clamp, so the visual check is a by-hand backstop.
        <Text
          type="secondary"
          title={error}
          data-clamp="2"
          style={{
            ...small,
            display: '-webkit-box',
            WebkitBoxOrient: 'vertical',
            WebkitLineClamp: 2,
            overflow: 'hidden',
            overflowWrap: 'anywhere',
          }}
        >
          {error}
        </Text>
      )}
    </Flex>
  )
}

const Rows = ({ jobs }: { jobs: JobState[] }) => {
  const { language } = useLanguageContext()
  const { token } = theme.useToken()
  const byName = new Map(jobs.map((j) => [j.job, j]))
  return (
    <Flex vertical gap={16}>
      {jobCopy(language).map(({ job, name, schedule }) => {
        const state = byName.get(job)
        if (!state) return null
        return (
          <Flex key={job} vertical gap={4} data-job={job}>
            <Flex align="baseline" gap={8} wrap>
              <Text strong>{name}</Text>
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {schedule}
              </Text>
            </Flex>
            <LastRun state={state} />
          </Flex>
        )
      })}
    </Flex>
  )
}

/**
 * The GitHub page's Scheduled jobs card (UI-SPEC "GitHub page", D-07, U25): whether the Friday
 * drafts, the docs sync, the nightly resync and the missed-delivery sweep ran, or why they are off
 * (a job shows only when the server lists it). It loads and
 * fails on its own. State only: nothing here starts, stops or configures a job.
 */
export const JobsCard = () => {
  const { t } = useLanguageContext()
  // Not polled (U24), but refetched on focus and on every mount (ui2 WR-04), so a job that ran
  // while the lead was in another tab shows up when they come back.
  const { data: jobs, isError, refetch } = useListSystemJobsQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  })

  let body: ReactNode
  if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('github.jobsLoadFailed')}
        action={<Button onClick={() => void refetch()}>{t('github.reloadJobs')}</Button>}
      />
    )
  } else if (!jobs) {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  } else {
    body = <Rows jobs={jobs} />
  }

  return <Card title={t('github.cardJobs')}>{body}</Card>
}
