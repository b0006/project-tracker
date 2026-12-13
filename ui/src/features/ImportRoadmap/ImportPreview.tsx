import { Fragment, type ReactNode } from 'react'
import { Alert, Collapse, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import type { ImportReport } from '@/entities/Phase'
import { TicketKey, parseTicketRef } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { counted, type CountForms, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { fieldWord, isNothingNew, skipsAnything, type ImportProblem } from './importReport'

const { Text } = Typography

// Everything here comes from the server's report, which echoes text from the file (titles,
// warnings): it is rendered as React text only, never as markup (T-05.2-30).

const WARNINGS_SHOWN = 20

const PHASE_FORMS: CountForms = {
  one: 'phase',
  ruOne: 'фаза',
  ruFew: 'фазы',
  ruMany: 'фаз',
}
const BACKLOG_ITEM_FORMS: CountForms = {
  one: 'backlog item',
  ruOne: 'элемент бэклога',
  ruFew: 'элемента бэклога',
  ruMany: 'элементов бэклога',
}
const DEPENDENCY_FORMS: CountForms = {
  one: 'dependency',
  many: 'dependencies',
  ruOne: 'зависимость',
  ruFew: 'зависимости',
  ruMany: 'зависимостей',
}
const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }
const WARNING_FORMS: CountForms = {
  one: 'warning',
  ruOne: 'предупреждение',
  ruFew: 'предупреждения',
  ruMany: 'предупреждений',
}

/** A bold number followed by its words, e.g. **15** to create. */
const part = (n: number, words: string): ReactNode => (
  <>
    <Text strong>{n}</Text> {words}
  </>
)

/** One summary line: the label, then the parts above zero joined by ·, or "nothing new". */
const SummaryLine = ({
  label,
  parts,
  nothingWord,
}: {
  label: string
  parts: (ReactNode | null)[]
  nothingWord: string
}) => {
  const shown = parts.filter((p): p is ReactNode => p !== null)
  return (
    <div data-part="summary-line" style={{ overflowWrap: 'anywhere' }}>
      <Text strong>{label}:</Text>{' '}
      {shown.length === 0
        ? nothingWord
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

const phaseParts = (c: ImportReport['phases'], t: (key: TranslationKey) => string) => [
  c.create > 0 ? part(c.create, t('roadmap.import.toCreate')) : null,
  c.unchanged > 0 ? part(c.unchanged, t('roadmap.import.unchanged')) : null,
  c.differs > 0 ? part(c.differs, t('roadmap.import.differsKept')) : null,
  (c.deleted_skipped ?? 0) > 0
    ? part(c.deleted_skipped ?? 0, t('roadmap.import.deletedSkipped'))
    : null,
  (c.num_taken ?? 0) > 0 ? part(c.num_taken ?? 0, t('roadmap.import.numTaken')) : null,
]

const linkParts = (r: ImportReport, t: (key: TranslationKey) => string) => {
  const skipped = r.links_skipped?.length ?? 0
  return [
    r.links_add > 0 ? part(r.links_add, t('roadmap.import.toAdd')) : null,
    skipped > 0 ? part(skipped, t('roadmap.import.notAdded')) : null,
  ]
}

// Why the import skips a phase or leaves out an edge (the report's reason codes → i18n keys).
const SKIPPED_PHASE_KEYS: Partial<Record<PhaseRow['action'], TranslationKey>> = {
  deleted_skipped: 'roadmap.import.phaseDeletedReason',
  num_taken: 'roadmap.import.phaseNumTakenReason',
}
const LINK_SKIP_KEYS: Record<LinkSkip['reason'], TranslationKey> = {
  existing_phase: 'roadmap.import.linkExistingReason',
  skipped_phase: 'roadmap.import.linkSkippedReason',
  would_loop: 'roadmap.import.linkLoopReason',
}

/** A `would_loop` skip's loop in the tracker's numbers, e.g. `3 → 1 → 2 → 3`; else none. */
const loopLine = (e: LinkSkip) =>
  e.reason === 'would_loop' && Array.isArray(e.path) && e.path.length > 0
    ? e.path.join(' → ')
    : undefined

/** `{num} · {title}`, with the tracker's number when the lead renumbered the phase. */
const phaseLine = (
  r: PhaseRow,
  t: (key: TranslationKey, params?: Record<string, string | number>) => string,
) =>
  r.tracker_num && r.tracker_num !== r.num
    ? t('roadmap.import.phaseRenumbered', { num: r.num, tracker: r.tracker_num, title: r.title })
    : `${r.num} · ${r.title}`

const ticketParts = (
  t2: ImportReport['tickets'],
  t: (key: TranslationKey, params?: Record<string, string | number>) => string,
) => {
  const split = [
    t2.create_todo > 0 ? t('roadmap.import.asTodo', { count: t2.create_todo }) : null,
    t2.create_backlog > 0 ? t('roadmap.import.asBacklog', { count: t2.create_backlog }) : null,
  ].filter((s): s is string => s !== null)
  return [
    t2.create > 0 ? (
      <>
        <Text strong>{t2.create}</Text> {t('roadmap.import.toCreate')}
        {split.length > 0 && ` (${split.join(', ')})`}
      </>
    ) : null,
    t2.exists > 0 ? part(t2.exists, t('roadmap.import.alreadyImported')) : null,
    t2.deleted_skipped > 0
      ? part(t2.deleted_skipped, t('roadmap.import.deletedSkipped'))
      : null,
    (t2.phase_skipped ?? 0) > 0
      ? part(t2.phase_skipped ?? 0, t('roadmap.import.inSkippedPhase'))
      : null,
  ]
}

const Warnings = ({ warnings }: { warnings: string[] }) => {
  const { language, t } = useLanguageContext()
  const more = warnings.length - WARNINGS_SHOWN
  return (
    <Alert
      type="warning"
      showIcon
      title={counted(warnings.length, language, WARNING_FORMS)}
      description={
        <Flex vertical gap={4}>
          {warnings.slice(0, WARNINGS_SHOWN).map((w, i) => (
            <div key={i} style={{ overflowWrap: 'anywhere' }}>
              {w}
            </div>
          ))}
          {more > 0 && <div>{t('roadmap.import.andMore', { count: more })}</div>}
          <div>{t('roadmap.import.warningsNote')}</div>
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
  const { language, t } = useLanguageContext()
  const differ = report.phase_rows.filter((r) => r.action === 'differs')
  const skippedPhases = report.phase_rows.filter((r) => SKIPPED_PHASE_KEYS[r.action])
  const links = report.link_rows ?? []
  const linksSkipped = report.links_skipped ?? []
  const deleted = report.ticket_rows.filter((r) => r.action === 'deleted_skipped')
  const phaseSkipped = report.ticket_rows.filter((r) => r.action === 'phase_skipped')
  const edgeLine = (e: { phase: string; depends_on: string }) =>
    t('roadmap.import.edgeLine', { phase: e.phase, other: e.depends_on })
  const items = []
  if (differ.length > 0) {
    items.push({
      key: 'differ',
      label: t('roadmap.import.differsPanel', { count: differ.length }),
      children: (
        <Flex vertical gap={8}>
          {differ.map((r) => (
            <DetailRow
              key={r.num}
              text={phaseLine(r, t)}
              note={t('roadmap.import.differsIn', {
                fields: r.fields.map((f) => fieldWord(f, language)).join(', '),
              })}
            />
          ))}
        </Flex>
      ),
    })
  }
  if (skippedPhases.length > 0) {
    items.push({
      key: 'skipped-phases',
      label: t('roadmap.import.skippedPhasesPanel', { count: skippedPhases.length }),
      children: (
        <Flex vertical gap={8}>
          {skippedPhases.map((r) => {
            const reasonKey = SKIPPED_PHASE_KEYS[r.action]
            return (
              <DetailRow
                key={r.num}
                text={phaseLine(r, t)}
                note={reasonKey ? t(reasonKey) : undefined}
              />
            )
          })}
        </Flex>
      ),
    })
  }
  if (links.length > 0) {
    items.push({
      key: 'links',
      label: t('roadmap.import.depsToAddPanel', { count: links.length }),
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
      label: t('roadmap.import.depsNotAddedPanel', { count: linksSkipped.length }),
      children: (
        <Flex vertical gap={8}>
          {linksSkipped.map((e, i) => (
            <DetailRow
              key={i}
              text={edgeLine(e)}
              note={t(LINK_SKIP_KEYS[e.reason])}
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
      label: t('roadmap.import.ticketsDeletedPanel', { count: deleted.length }),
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
      label: t('roadmap.import.ticketsSkippedPanel', { count: phaseSkipped.length }),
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
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={16}>
      <div style={{ minWidth: 0 }}>
        <Text strong>{t('roadmap.import.preview')}</Text>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
            {filename}
          </Text>
        </div>
      </div>
      <Flex vertical gap={4}>
        <SummaryLine
          label={t('roadmap.import.phasesLabel')}
          parts={phaseParts(report.phases, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <SummaryLine
          label={t('roadmap.import.backlogLabel')}
          parts={phaseParts(report.backlog, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <SummaryLine
          label={t('roadmap.import.depsLabel')}
          parts={linkParts(report, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <SummaryLine
          label={t('roadmap.import.ticketsLabel')}
          parts={ticketParts(report.tickets, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {t('roadmap.import.ruleLine')}
        </Text>
      </Flex>
      {isNothingNew(report) && (
        <Alert
          type="info"
          showIcon
          title={
            skipsAnything(report)
              ? t('roadmap.import.nothingNewSkips')
              : t('roadmap.import.nothingNewPlain')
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
const phasesAndItems = (
  phaseCount: number,
  itemCount: number,
  language: Language,
  andWord: string,
) =>
  [
    phaseCount > 0 ? counted(phaseCount, language, PHASE_FORMS) : null,
    itemCount > 0 ? counted(itemCount, language, BACKLOG_ITEM_FORMS) : null,
  ]
    .filter((s): s is string => s !== null)
    .join(andWord)

/** Step 3: what the apply created, with the first and last new ticket keys from the server. */
export const ImportResult = ({ report, onNavigate }: ResultProps) => {
  const { language, t } = useLanguageContext()
  const { phases, backlog, links_add: links, tickets, created_keys: keys } = report
  // Phases and backlog items are counted apart, as in the preview's summary lines.
  const andWord = t('roadmap.import.andWord')
  const phasesDeleted = phasesAndItems(phases.deleted_skipped ?? 0, backlog.deleted_skipped ?? 0, language, andWord)
  const phasesTaken = phasesAndItems(phases.num_taken ?? 0, backlog.num_taken ?? 0, language, andWord)
  const ticketsInSkipped = tickets.phase_skipped ?? 0
  const linksLeftOut = report.links_skipped?.length ?? 0
  return (
    <Result
      status="success"
      title={t('roadmap.import.resultTitle')}
      subTitle={
        <Flex vertical gap={4}>
          <div>
            {t('roadmap.import.createdLine', {
              phases: counted(phases.create, language, PHASE_FORMS),
              backlog: counted(backlog.create, language, BACKLOG_ITEM_FORMS),
              links: counted(links, language, DEPENDENCY_FORMS),
              tickets: counted(tickets.create, language, TICKET_FORMS),
            })}
          </div>
          {keys && tickets.create > 0 ? (
            <div>
              {t('roadmap.import.ticketsLabel')} <KeyLink ticketKey={keys.first} onFollow={onNavigate} />{' '}
              {t('roadmap.import.ticketsRangeTo')}{' '}
              <KeyLink ticketKey={keys.last} onFollow={onNavigate} />.
            </div>
          ) : (
            <div>{t('roadmap.import.noNewTickets')}</div>
          )}
          {tickets.deleted_skipped > 0 && (
            <div>
              {t('roadmap.import.skippedTicketsDeleted', {
                count: counted(tickets.deleted_skipped, language, TICKET_FORMS),
              })}
            </div>
          )}
          {phasesDeleted && (
            <div>{t('roadmap.import.skippedPhasesDeleted', { list: phasesDeleted })}</div>
          )}
          {phasesTaken && (
            <div>{t('roadmap.import.skippedPhasesTaken', { list: phasesTaken })}</div>
          )}
          {ticketsInSkipped > 0 && (
            <div>
              {t('roadmap.import.skippedTicketsInPhases', {
                count: counted(ticketsInSkipped, language, TICKET_FORMS),
              })}
            </div>
          )}
          {linksLeftOut > 0 && (
            <div>
              {t('roadmap.import.leftOutDeps', {
                count: counted(linksLeftOut, language, DEPENDENCY_FORMS),
              })}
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
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={8}>
      <Alert
        type="error"
        showIcon
        title={t('roadmap.import.mismatch')}
        description={t('roadmap.import.fixProblems')}
      />
      {problems.length > 0 && (
        <div
          role="region"
          aria-label={t('roadmap.import.problemsAria')}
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
          {t('roadmap.import.firstProblems')}
        </Text>
      )}
    </Flex>
  )
}
