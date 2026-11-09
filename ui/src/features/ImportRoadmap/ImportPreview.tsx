import { Fragment, type ReactNode } from 'react'
import { Alert, Collapse, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import type { ImportReport } from '@/entities/Phase'
import { TicketKey, parseTicketRef } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'
import { fieldWord, isNothingNew, skipsAnything, type ImportProblem } from './importReport'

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

type LinkSkip = NonNullable<ImportReport['links_skipped']>[number]
type PhaseRow = ImportReport['phase_rows'][number]

const phaseParts = (c: ImportReport['phases']) => [
  c.create > 0 ? part(c.create, 'to create') : null,
  c.unchanged > 0 ? part(c.unchanged, 'unchanged') : null,
  c.differs > 0 ? part(c.differs, 'differs (kept as it is)') : null,
  (c.deleted_skipped ?? 0) > 0 ? part(c.deleted_skipped ?? 0, 'deleted in the tracker, skipped') : null,
  (c.num_taken ?? 0) > 0 ? part(c.num_taken ?? 0, 'number taken, skipped') : null,
]

const linkParts = (r: ImportReport) => {
  const skipped = r.links_skipped?.length ?? 0
  return [
    r.links_add > 0 ? part(r.links_add, 'to add') : null,
    skipped > 0 ? part(skipped, 'not added') : null,
  ]
}

// Why the import skips a phase or leaves out an edge (the report's reason codes).
const SKIPPED_PHASE_REASON: Partial<Record<PhaseRow['action'], string>> = {
  deleted_skipped: "Deleted in the tracker, so it isn't created again.",
  num_taken: 'Another imported phase has this number now.',
}
const LINK_SKIP_REASON: Record<LinkSkip['reason'], string> = {
  existing_phase: 'Both phases are already in the tracker, so their dependencies stay as they are.',
  skipped_phase: 'One of them is skipped by this import.',
  would_loop: "It would close a loop through the tracker's dependencies.",
}

/** A `would_loop` skip's loop in the tracker's numbers, e.g. `3 → 1 → 2 → 3`; else none. */
const loopLine = (e: LinkSkip) =>
  e.reason === 'would_loop' && Array.isArray(e.path) && e.path.length > 0
    ? e.path.join(' → ')
    : undefined

/** `{num} · {title}`, with the tracker's number when the lead renumbered the phase. */
const phaseLine = (r: PhaseRow) =>
  r.tracker_num && r.tracker_num !== r.num
    ? `${r.num} (now ${r.tracker_num}) · ${r.title}`
    : `${r.num} · ${r.title}`

/** `{phase} depends on {depends_on}`: the file's phase numbers. */
const edgeLine = (e: { phase: string; depends_on: string }) => `${e.phase} depends on ${e.depends_on}`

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
    (t.phase_skipped ?? 0) > 0 ? part(t.phase_skipped ?? 0, 'in a skipped phase, skipped') : null,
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

/** A row with optional 12px secondary lines under it: a static note, then a detail (React text). */
const DetailRow = ({ text, note, detail }: { text: string; note?: string; detail?: string }) => {
  const { token } = theme.useToken()
  return (
    <div style={{ overflowWrap: 'anywhere' }}>
      <div>{text}</div>
      {note && (
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {note}
          </Text>
        </div>
      )}
      {detail && (
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {detail}
          </Text>
        </div>
      )}
    </div>
  )
}

/**
 * The rows behind the summary, a panel only when non-empty: the phases that differ (with the
 * tracker's number for a renumbered one), the skipped phases, the dependencies to add and the
 * ones left out with why, and the tickets that are skipped.
 */
const Details = ({ report }: { report: ImportReport }) => {
  const differ = report.phase_rows.filter((r) => r.action === 'differs')
  const skippedPhases = report.phase_rows.filter((r) => SKIPPED_PHASE_REASON[r.action])
  const links = report.link_rows ?? []
  const linksSkipped = report.links_skipped ?? []
  const deleted = report.ticket_rows.filter((r) => r.action === 'deleted_skipped')
  const phaseSkipped = report.ticket_rows.filter((r) => r.action === 'phase_skipped')
  const items = []
  if (differ.length > 0) {
    items.push({
      key: 'differ',
      label: `Phases that differ (${differ.length})`,
      children: (
        <Flex vertical gap={8}>
          {differ.map((r) => (
            <DetailRow
              key={r.num}
              text={phaseLine(r)}
              note={`Differs in: ${r.fields.map(fieldWord).join(', ')}`}
            />
          ))}
        </Flex>
      ),
    })
  }
  if (skippedPhases.length > 0) {
    items.push({
      key: 'skipped-phases',
      label: `Phases skipped (${skippedPhases.length})`,
      children: (
        <Flex vertical gap={8}>
          {skippedPhases.map((r) => (
            <DetailRow key={r.num} text={phaseLine(r)} note={SKIPPED_PHASE_REASON[r.action]} />
          ))}
        </Flex>
      ),
    })
  }
  if (links.length > 0) {
    items.push({
      key: 'links',
      label: `Dependencies to add (${links.length})`,
      children: (
        <Flex vertical gap={4}>
          {links.map((e, i) => (
            <DetailRow key={i} text={edgeLine(e)} />
          ))}
        </Flex>
      ),
    })
  }
  if (linksSkipped.length > 0) {
    items.push({
      key: 'links-skipped',
      label: `Dependencies not added (${linksSkipped.length})`,
      children: (
        <Flex vertical gap={8}>
          {linksSkipped.map((e, i) => (
            <DetailRow
              key={i}
              text={edgeLine(e)}
              note={LINK_SKIP_REASON[e.reason]}
              detail={loopLine(e)}
            />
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
            <DetailRow key={i} text={`${r.phase} · ${r.title}`} />
          ))}
        </Flex>
      ),
    })
  }
  if (phaseSkipped.length > 0) {
    items.push({
      key: 'phase-skipped',
      label: `Tickets in skipped phases (${phaseSkipped.length})`,
      children: (
        <Flex vertical gap={4}>
          {phaseSkipped.map((r, i) => (
            <DetailRow key={i} text={`${r.phase} · ${r.title}`} />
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
        <SummaryLine label="Dependencies" parts={linkParts(report)} />
        <SummaryLine label="Tickets" parts={ticketParts(report.tickets)} />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Existing phases keep their fields, and existing tickets stay as they are. New tickets in
          phases 1–5 start as TODO, the rest as BACKLOG. Nobody is assigned, and no ticket joins a
          cycle. A dependency is added only when this import creates at least one of its phases.
        </Text>
      </Flex>
      {isNothingNew(report) && (
        <Alert
          type="info"
          showIcon
          title={
            skipsAnything(report)
              ? 'Applying this file would change nothing: everything in it is already in the tracker or skipped.'
              : 'Everything in this file is already in the tracker. Applying would change nothing.'
          }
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

/** `1 phase and 2 backlog items`, leaving out a zero part; empty when both are zero. */
const phasesAndItems = (phaseCount: number, itemCount: number) =>
  [
    phaseCount > 0 ? plural(phaseCount, 'phase') : null,
    itemCount > 0 ? plural(itemCount, 'backlog item') : null,
  ]
    .filter((s): s is string => s !== null)
    .join(' and ')

/** Step 3: what the apply created, with the first and last new ticket keys from the server. */
export const ImportResult = ({ report, onNavigate }: ResultProps) => {
  const { phases, backlog, links_add: links, tickets, created_keys: keys } = report
  // Phases and backlog items are counted apart, as in the preview's summary lines.
  const phasesDeleted = phasesAndItems(phases.deleted_skipped ?? 0, backlog.deleted_skipped ?? 0)
  const phasesTaken = phasesAndItems(phases.num_taken ?? 0, backlog.num_taken ?? 0)
  const ticketsInSkipped = tickets.phase_skipped ?? 0
  const linksLeftOut = report.links_skipped?.length ?? 0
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
          {phasesDeleted && <div>Skipped {phasesDeleted} deleted in the tracker.</div>}
          {phasesTaken && (
            <div>Skipped {phasesTaken} whose number another imported phase has now.</div>
          )}
          {ticketsInSkipped > 0 && (
            <div>Skipped {plural(ticketsInSkipped, 'ticket')} in skipped phases.</div>
          )}
          {linksLeftOut > 0 && (
            <div>
              Left out {plural(linksLeftOut, 'dependency', 'dependencies')} between phases
              already in the tracker, on skipped phases, or that would close a loop.
            </div>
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
