import type { ReactNode } from 'react'
import { Alert, Button, Card, Flex, Skeleton, Tag, Typography, theme } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  MinusCircleOutlined,
} from '@ant-design/icons'
import { useListSystemJobsQuery, type JobState } from '@/entities/GitHub'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { JOB_COPY } from './jobCopy'

const { Text } = Typography

/** The worker retries a failed run up to three times (D-05). */
const MAX_ATTEMPTS = 3

const OFF_COPY: Record<NonNullable<JobState['off_reason']>, string> = {
  needs_token: 'Needs a GitHub token.',
  needs_token_and_hook: 'Needs a GitHub token and GITHUB_HOOK_ID.',
  turned_off: 'Turned off in the server settings.',
}

const LastRun = ({ state }: { state: JobState }) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const run = state.last_run

  let tag: ReactNode = null
  let line: string
  let error: string | null = null
  if (!state.enabled) {
    tag = <Tag icon={<MinusCircleOutlined />}>Off</Tag>
    line = OFF_COPY[state.off_reason ?? 'needs_token']
  } else if (!run) {
    line = 'Not run yet'
  } else if (run.status === 'done') {
    tag = (
      <Tag color="success" icon={<CheckCircleOutlined />}>
        Done
      </Tag>
    )
    line = `${run.period_key} · ${formatTimestamp(run.finished_at ?? run.started_at)}`
  } else if (run.status === 'running') {
    tag = <Tag icon={<ClockCircleOutlined />}>Running</Tag>
    line = `started ${formatTimestamp(run.started_at)}`
  } else {
    tag = (
      <Tag color="error" icon={<CloseCircleOutlined />}>
        Failed
      </Tag>
    )
    line = `${formatTimestamp(run.finished_at ?? run.started_at)} · attempt ${run.attempts} of ${MAX_ATTEMPTS}`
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
  const { token } = theme.useToken()
  const byName = new Map(jobs.map((j) => [j.job, j]))
  return (
    <Flex vertical gap={16}>
      {JOB_COPY.map(({ job, name, schedule }) => {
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
        title="Couldn't load the scheduled jobs."
        action={<Button onClick={() => void refetch()}>Reload scheduled jobs</Button>}
      />
    )
  } else if (!jobs) {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  } else {
    body = <Rows jobs={jobs} />
  }

  return <Card title="Scheduled jobs">{body}</Card>
}
