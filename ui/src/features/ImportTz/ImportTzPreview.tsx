import { Fragment } from 'react'
import { Alert, Collapse, Flex, Result, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { TzCode, type TzImportReport } from '@/entities/TzItem'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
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

const ITEM_FORMS: CountForms = {
  one: 'item',
  ruOne: 'пункт',
  ruFew: 'пункта',
  ruMany: 'пунктов',
}
const LINK_FORMS: CountForms = {
  one: 'link',
  ruOne: 'связь',
  ruFew: 'связи',
  ruMany: 'связей',
}
const TICKET_FORMS: CountForms = {
  one: 'ticket',
  ruOne: 'тикет',
  ruFew: 'тикета',
  ruMany: 'тикетов',
}
const WARNING_FORMS: CountForms = {
  one: 'warning',
  ruOne: 'предупреждение',
  ruFew: 'предупреждения',
  ruMany: 'предупреждений',
}

/** One summary line: the label, then the parts above zero joined by ·, or "nothing new". */
const SummaryLine = ({
  label,
  parts,
  nothingWord,
}: {
  label: string
  parts: SummaryPart[]
  nothingWord: string
}) => (
  <div data-part="summary-line" style={{ overflowWrap: 'anywhere' }}>
    <Text strong>{label}:</Text>{' '}
    {parts.length === 0
      ? nothingWord
      : parts.map((p, i) => (
          <Fragment key={i}>
            {i > 0 && ' · '}
            <Text strong>{p.n}</Text> {p.words}
          </Fragment>
        ))}
  </div>
)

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
  const { language, t } = useLanguageContext()
  const differ = report.item_rows.filter((r) => r.action === 'differs')
  const skipped = report.link_skips
  const items = []
  if (differ.length > 0) {
    items.push({
      key: 'differ',
      label: t('tz.import.differsPanel', { count: differ.length }),
      children: (
        <Flex vertical gap={8}>
          {differ.map((r) => (
            <div key={r.code} style={{ minWidth: 0 }}>
              <TzCode code={r.code} />
              <Note>
                {t('roadmap.import.differsIn', {
                  fields: r.fields.map((f) => fieldWord(f, language)).join(', '),
                })}
              </Note>
              <Note>{t('tz.import.trackerStays')}</Note>
            </div>
          ))}
        </Flex>
      ),
    })
  }
  if (skipped.length > 0) {
    items.push({
      key: 'links-skipped',
      label: t('tz.import.linksSkippedPanel', { count: skipped.length }),
      children: (
        <Flex vertical gap={8}>
          {skipped.map((s, i) => (
            <div key={i} style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
              <div>{`${s.ticket_key} · ${s.code}`}</div>
              <Note>{t('tz.import.linkRemovedNote')}</Note>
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
          label={t('tz.import.itemsLabel')}
          parts={itemParts(report, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <SummaryLine
          label={t('tz.import.linksLabel')}
          parts={linkParts(report, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <SummaryLine
          label={t('roadmap.import.ticketsLabel')}
          parts={ticketParts(report, t)}
          nothingWord={t('roadmap.import.nothingNew')}
        />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {t('tz.import.ruleLine', { notStarted: t('tz.statusNotStarted') })}
        </Text>
      </Flex>
      {isNothingNew(report) && (
        <Alert
          type="info"
          showIcon
          title={
            skipsRemovedLinks(report)
              ? t('tz.import.nothingNewSkips')
              : t('roadmap.import.nothingNewPlain')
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
  const { language, t } = useLanguageContext()
  const { items, links, tickets_touched: tickets, warnings } = report
  const created = items.create + links.add > 0
  return (
    <Result
      status="success"
      title={t('tz.import.resultTitle')}
      subTitle={
        <Flex vertical gap={4}>
          {created ? (
            <div>
              {t('tz.import.createdLine', {
                items: counted(items.create, language, ITEM_FORMS),
                links: counted(links.add, language, LINK_FORMS),
                tickets: counted(tickets, language, TICKET_FORMS),
              })}
            </div>
          ) : (
            <div>{t('tz.import.noNew')}</div>
          )}
          {items.differs > 0 && (
            <div>
              {t('tz.import.keptLine', { items: counted(items.differs, language, ITEM_FORMS) })}
            </div>
          )}
          {links.skipped_removed > 0 && (
            <div>
              {t('tz.import.skippedLinks', {
                links: counted(links.skipped_removed, language, LINK_FORMS),
              })}
            </div>
          )}
          {warnings.length > 0 && (
            <div>
              {t('tz.import.warningsAbout', {
                warnings: counted(warnings.length, language, WARNING_FORMS),
              })}
            </div>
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
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={8}>
      <Alert
        type="error"
        showIcon
        title={t('tz.import.mismatch')}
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
