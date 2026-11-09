import { Fragment, type ReactNode } from 'react'
import { Alert, Collapse, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import type { ImportReport } from '@/entities/Phase'
import { TicketKey, parseTicketRef } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'
import { fieldWord, isNothingNew, type ImportProblem } from './importReport'

const { Text } = Typography

// Everything here comes from the server's report, which echoes text from the file (titles,
// warnings): it is rendered as React text only, never as markup (T-05.2-30).

const WARNINGS_SHOWN = 20

/** A bold number followed by its words, e.g. **15** to create. */
const part = (n: number, words: string): ReactNode => (
  <>
    <Text strong>{n}</Text> {words}
  </>
)

/** One summary line: the label, then the parts above zero joined by ·, or "nothing new". */
const SummaryLine = ({ label, parts }: { label: string; parts: (ReactNode | null)[] }) => {
  const shown = parts.filter((p): p is ReactNode => p !== null)
  return (
    <div data-part="summary-line" style={{ overflowWrap: 'anywhere' }}>
      <Text strong>{label}:</Text>{' '}
      {shown.length === 0
        ? 'nothing new'
        : shown.map((p, i) => (
            <Fragment key={i}>
              {i > 0 && ' · '}
              {p}
            </Fragment>
          ))}
    </div>
  )
}

const phaseParts = (c: ImportReport['phases']) => [
  c.create > 0 ? part(c.create, 'to create') : null,
  c.unchanged > 0 ? part(c.unchanged, 'unchanged') : null,
  c.differs > 0 ? part(c.differs, 'differs (kept as it is)') : null,
]

const ticketParts = (t: ImportReport['tickets']) => {
  const split = [
    t.create_todo > 0 ? `${t.create_todo} as TODO` : null,
    t.create_backlog > 0 ? `${t.create_backlog} as BACKLOG` : null,
  ].filter((s): s is string => s !== null)
  return [
    t.create > 0 ? (
      <>
        <Text strong>{t.create}</Text> to create{split.length > 0 && ` (${split.join(', ')})`}
      </>
    ) : null,
    t.exists > 0 ? part(t.exists, 'already imported') : null,
    t.deleted_skipped > 0 ? part(t.deleted_skipped, 'deleted in the tracker, skipped') : null,
  ]
}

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

/** The phases that differ and the tickets deleted in the tracker; a panel only when non-empty. */
const Details = ({ report }: { report: ImportReport }) => {
  const { token } = theme.useToken()
  const differ = report.phase_rows.filter((r) => r.action === 'differs')
  const deleted = report.ticket_rows.filter((r) => r.action === 'deleted_skipped')
  const items = []
  if (differ.length > 0) {
    items.push({
      key: 'differ',
      label: `Phases that differ (${differ.length})`,
      children: (
        <Flex vertical gap={8}>
          {differ.map((r) => (
            <div key={r.num} style={{ overflowWrap: 'anywhere' }}>
              <div>
                {r.num} · {r.title}
              </div>
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                Differs in: {r.fields.map(fieldWord).join(', ')}
              </Text>
            </div>
          ))}
        </Flex>
      ),
    })
  }
  if (deleted.length > 0) {
    items.push({
      key: 'deleted',
      label: `Tickets deleted in the tracker (${deleted.length})`,
      children: (
        <Flex vertical gap={4}>
          {deleted.map((r, i) => (
            <div key={i} style={{ overflowWrap: 'anywhere' }}>
              {r.phase} · {r.title}
            </div>
          ))}
        </Flex>
      ),
    })
  }
  return items.length > 0 ? <Collapse ghost items={items} /> : null
}

interface PreviewProps {
  report: ImportReport
  filename: string
}

/**
 * Step 2 (UI-SPEC "Import roadmap", D-17): what the apply would create, straight from the
 * server's preview. Counts come from the report, never re-derived from the rows.
 */
export const ImportPreview = ({ report, filename }: PreviewProps) => {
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
        <SummaryLine label="Phases" parts={phaseParts(report.phases)} />
        <SummaryLine label="Backlog items" parts={phaseParts(report.backlog)} />
        <SummaryLine
          label="Dependencies"
          parts={[report.links_add > 0 ? part(report.links_add, 'to add') : null]}
        />
        <SummaryLine label="Tickets" parts={ticketParts(report.tickets)} />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Existing phases and tickets stay as they are. New tickets in phases 1–5 start as TODO,
          the rest as BACKLOG. Nobody is assigned, and no ticket joins a cycle.
        </Text>
      </Flex>
      {isNothingNew(report) && (
        <Alert
          type="info"
          showIcon
          title="Everything in this file is already in the tracker. Applying would change nothing."
        />
      )}
      {report.warnings.length > 0 && <Warnings warnings={report.warnings} />}
      <Details report={report} />
    </Flex>
  )
}

/** A created ticket key as a same-tab link; following it closes the Modal. */
const KeyLink = ({ ticketKey, onFollow }: { ticketKey: string; onFollow: () => void }) => (
  <Link to={getRouteTicket(ticketKey)} onClick={onFollow}>
    <TicketKey id={parseTicketRef(ticketKey) ?? 0} ticketKey={ticketKey} />
  </Link>
)

interface ResultProps {
  report: ImportReport
  /** Called when a created ticket key is followed. */
  onNavigate: () => void
}

/** Step 3: what the apply created, with the first and last new ticket keys from the server. */
export const ImportResult = ({ report, onNavigate }: ResultProps) => {
  const { phases, backlog, links_add: links, tickets, created_keys: keys } = report
  return (
    <Result
      status="success"
      title="Roadmap imported"
      subTitle={
        <Flex vertical gap={4}>
          <div>
            Created {plural(phases.create, 'phase')}, {plural(backlog.create, 'backlog item')},{' '}
            {plural(links, 'dependency', 'dependencies')} and {plural(tickets.create, 'ticket')}.
          </div>
          {keys && tickets.create > 0 ? (
            <div>
              Tickets <KeyLink ticketKey={keys.first} onFollow={onNavigate} /> to{' '}
              <KeyLink ticketKey={keys.last} onFollow={onNavigate} />.
            </div>
          ) : (
            <div>No new tickets.</div>
          )}
          {tickets.deleted_skipped > 0 && (
            <div>Skipped {plural(tickets.deleted_skipped, 'ticket')} deleted in the tracker.</div>
          )}
        </Flex>
      }
    />
  )
}

/**
 * `invalid_roadmap_file` (D-16): the static line, then each problem the server found as React
 * text (path in code, message in small text) inside a focusable box with its own scroll.
 */
export const ImportProblems = ({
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
        title="This file doesn't match the roadmap format."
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
