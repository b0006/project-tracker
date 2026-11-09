import { Fragment } from 'react'
import { Alert, Collapse, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { TzCode, type TzImportReport } from '@/entities/TzItem'
import { plural } from '@/shared/lib/plural'
import {
  fieldWord,
  isNothingNew,
  itemParts,
  linkParts,
  skipsRemovedLinks,
  ticketParts,
  type ImportProblem,
  type SummaryPart,
} from './importTzReport'

const { Text } = Typography

// Everything here comes from the server's report, which echoes text from the file (codes,
// warnings, problem paths and messages): it is rendered as React text only, never as markup
// (T-05.3-31).

const WARNINGS_SHOWN = 20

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

const Warnings = ({ warnings }: { warnings: string[] }) => {
  const more = warnings.length - WARNINGS_SHOWN
  return (
    <Alert
      type="warning"
      showIcon
      title={plural(warnings.length, 'warning')}
      description={
        <Flex vertical gap={4}>
          {warnings.slice(0, WARNINGS_SHOWN).map((w, i) => (
            <div key={i} style={{ overflowWrap: 'anywhere' }}>
              {w}
            </div>
          ))}
          {more > 0 && <div>…and {more} more.</div>}
          <div>Warnings don&apos;t stop the import.</div>
        </Flex>
      }
    />
  )
}

/** A 12px secondary line under a detail row (React text). */
const Note = ({ children }: { children: string }) => {
  const { token } = theme.useToken()
  return (
    <div>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
        {children}
      </Text>
    </div>
  )
}

/**
 * The rows behind the summary, a panel only when non-empty: the items whose file version differs
 * from the tracker's (which stays), and the links the import leaves out because someone removed
 * them in the tracker.
 */
const Details = ({ report }: { report: TzImportReport }) => {
  const differ = report.item_rows.filter((r) => r.action === 'differs')
  const skipped = report.link_skips
  const items = []
  if (differ.length > 0) {
    items.push({
      key: 'differ',
      label: `Items that differ (${differ.length})`,
      children: (
        <Flex vertical gap={8}>
          {differ.map((r) => (
            <div key={r.code} style={{ minWidth: 0 }}>
              <TzCode code={r.code} />
              <Note>{`Differs in: ${r.fields.map(fieldWord).join(', ')}`}</Note>
              <Note>The tracker&apos;s version stays.</Note>
            </div>
          ))}
        </Flex>
      ),
    })
  }
  if (skipped.length > 0) {
    items.push({
      key: 'links-skipped',
      label: `Links skipped (${skipped.length})`,
      children: (
        <Flex vertical gap={8}>
          {skipped.map((s, i) => (
            <div key={i} style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
              <div>{`${s.ticket_key} · ${s.code}`}</div>
              <Note>Removed in the tracker, so it isn&apos;t added again.</Note>
            </div>
          ))}
        </Flex>
      ),
    })
  }
  return items.length > 0 ? <Collapse ghost items={items} /> : null
}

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
      {isNothingNew(report) && (
        <Alert
          type="info"
          showIcon
          title={
            skipsRemovedLinks(report)
              ? 'Applying this file would change nothing: everything in it is already in the tracker or was removed there.'
              : 'Everything in this file is already in the tracker. Applying would change nothing.'
          }
        />
      )}
      {report.warnings.length > 0 && <Warnings warnings={report.warnings} />}
      <Details report={report} />
    </Flex>
  )
}

/** Step 3: what the apply created, kept and skipped, from the server's applied report. */
export const ImportTzResult = ({ report }: { report: TzImportReport }) => {
  const { items, links, tickets_touched: tickets, warnings } = report
  const created = items.create + links.add > 0
  return (
    <Result
      status="success"
      title="ТЗ imported"
      subTitle={
        <Flex vertical gap={4}>
          {created ? (
            <div>
              Created {plural(items.create, 'item')} and {plural(links.add, 'link')} on{' '}
              {plural(tickets, 'ticket')}.
            </div>
          ) : (
            <div>Nothing new was added.</div>
          )}
          {items.differs > 0 && (
            <div>Kept {plural(items.differs, 'item')} that differ from the file.</div>
          )}
          {links.skipped_removed > 0 && (
            <div>Skipped {plural(links.skipped_removed, 'link')} removed in the tracker.</div>
          )}
          {warnings.length > 0 && (
            <div>{plural(warnings.length, 'warning')} about codes the ТЗ doesn&apos;t have.</div>
          )}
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
