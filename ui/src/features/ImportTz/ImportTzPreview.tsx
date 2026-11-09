import { Fragment } from 'react'
import { Alert, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import type { TzImportReport } from '@/entities/TzItem'
import { plural } from '@/shared/lib/plural'
import {
  itemParts,
  linkParts,
  ticketParts,
  type ImportProblem,
  type SummaryPart,
} from './importTzReport'

const { Text } = Typography

// Everything here comes from the server's report, which echoes text from the file (codes,
// warnings, problem paths and messages): it is rendered as React text only, never as markup
// (T-05.3-31).

/** One summary line: the label, then the parts above zero joined by ·, or "nothing new". */
const SummaryLine = ({ label, parts }: { label: string; parts: SummaryPart[] }) => (
  <div data-part="summary-line" style={{ overflowWrap: 'anywhere' }}>
    <Text strong>{label}:</Text>{' '}
    {parts.length === 0
      ? 'nothing new'
      : parts.map((p, i) => (
          <Fragment key={i}>
            {i > 0 && ' · '}
            <Text strong>{p.n}</Text> {p.words}
          </Fragment>
        ))}
  </div>
)

interface PreviewProps {
  report: TzImportReport
  filename: string
}

/**
 * Step 2 (UI-SPEC "Import ТЗ", D-11): what the apply would create and link, straight from the
 * server's preview. Counts come from the report, never re-derived from the rows.
 */
export const ImportTzPreview = ({ report, filename }: PreviewProps) => {
  const { token } = theme.useToken()
  return (
    <Flex vertical gap={16}>
      <div style={{ minWidth: 0 }}>
        <Text strong>Preview</Text>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
            {filename}
          </Text>
        </div>
      </div>
      <Flex vertical gap={4}>
        <SummaryLine label="Items" parts={itemParts(report)} />
        <SummaryLine label="Links" parts={linkParts(report)} />
        <SummaryLine label="Tickets" parts={ticketParts(report)} />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Existing items keep their status and text. New items start as Not started. Links come
          from the tickets the roadmap import created, and a link someone removed stays removed.
          Nobody is notified.
        </Text>
      </Flex>
    </Flex>
  )
}

/** Step 3: what the apply created, kept and skipped, from the server's applied report. */
export const ImportTzResult = ({ report }: { report: TzImportReport }) => {
  const { items, links, tickets_touched: tickets } = report
  return (
    <Result
      status="success"
      title="ТЗ imported"
      subTitle={
        <Flex vertical gap={4}>
          <div>
            Created {plural(items.create, 'item')} and {plural(links.add, 'link')} on{' '}
            {plural(tickets, 'ticket')}.
          </div>
        </Flex>
      }
    />
  )
}

/**
 * `invalid_tz_file`: the static line, then each problem the server found as React text (path in
 * code, message in small text) inside a focusable box with its own scroll.
 */
export const ImportTzProblems = ({
  problems,
  truncated,
}: {
  problems: ImportProblem[]
  /** The server sent its maximum, counted before malformed entries were dropped. */
  truncated: boolean
}) => {
  const { token } = theme.useToken()
  return (
    <Flex vertical gap={8}>
      <Alert
        type="error"
        showIcon
        title="This file doesn't match the ТЗ format."
        description="Fix these problems in the file and choose it again."
      />
      {problems.length > 0 && (
        <div
          role="region"
          aria-label="Problems in the file"
          tabIndex={0}
          style={{ maxHeight: 240, overflow: 'auto' }}
        >
          <Flex vertical gap={8}>
            {problems.map((p, i) => (
              <Flex key={i} gap={8} align="baseline">
                <ExclamationCircleOutlined aria-hidden style={{ color: token.colorError }} />
                <div style={{ minWidth: 0 }}>
                  <Text code style={{ wordBreak: 'break-all' }}>
                    {p.path}
                  </Text>
                  <div style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
                    {p.message}
                  </div>
                </div>
              </Flex>
            ))}
          </Flex>
        </div>
      )}
      {truncated && (
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Showing the first 50 problems.
        </Text>
      )}
    </Flex>
  )
}
