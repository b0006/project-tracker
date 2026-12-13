import { useState } from 'react'
import { Alert, Card, Flex, Typography } from 'antd'
import { CloseOutlined } from '@ant-design/icons'
import type { ResyncResponse } from '@/entities/GitHub'
import { ResyncAllButton } from '@/features/ResyncGitHub'
import type { Language } from '@/shared/const/languages'
import { counted, translate, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Paragraph } = Typography

const TICKET_FORMS: CountForms = {
  one: 'ticket',
  ruOne: 'тикет',
  ruFew: 'тикета',
  ruMany: 'тикетов',
}

interface Outcome {
  type: 'success' | 'warning' | 'info'
  text: string
}

/**
 * The team run's result in plain words, counts of tickets only (UI-SPEC "Result", U31). A run the
 * server time-boxed (`incomplete`: the budget behind the proxy ran out) is a warning that says so,
 * never a plain success (ui2 WR-01), even when it checked nothing before it stopped. The counts
 * are numbers, the status codes stay English: only the wording translates.
 */
const outcome = (r: ResyncResponse, language: Language): Outcome => {
  if (r.tickets_checked === 0) {
    return r.incomplete
      ? { type: 'warning', text: translate(language, 'github.resyncIncomplete') }
      : { type: 'info', text: translate(language, 'github.resyncNoLinks') }
  }
  const upToDate = Math.max(0, r.tickets_checked - r.tickets_moved - r.tickets_failed)
  let text = translate(language, 'github.resyncChecked', {
    count: counted(r.tickets_checked, language, TICKET_FORMS),
    moved: r.tickets_moved,
    upToDate,
  })
  if (r.tickets_failed > 0)
    text = `${text} ${translate(language, 'github.resyncFetchFailed', { n: r.tickets_failed })}`
  if (r.incomplete) text = `${text} ${translate(language, 'github.resyncIncomplete')}`
  if (r.mode === 'recompute_only') text = translate(language, 'github.resyncRecomputed', { text })
  return { type: r.tickets_failed > 0 || r.incomplete ? 'warning' : 'success', text }
}

/**
 * The GitHub page's Resync card (UI-SPEC "GitHub page", Contract 7, D-22): what a team resync
 * does, the Resync all tickets action, and the last run's result as a closable Alert that stays
 * after the confirm closes. A new run clears the old result first, so a failed run (its error is a
 * toast) never leaves the previous success on screen. Nothing to load, so no Skeleton.
 */
export const ResyncCard = () => {
  const { t, language } = useLanguageContext()
  const [result, setResult] = useState<Outcome | null>(null)

  return (
    <Card title={t('github.cardResync')}>
      <Flex vertical gap={16} align="flex-start">
        <Paragraph style={{ margin: 0 }}>{t('github.resyncExplain')}</Paragraph>
        <ResyncAllButton
          onStart={() => setResult(null)}
          onResult={(r) => setResult(outcome(r, language))}
        />
        {result && (
          <Alert
            // A new run remounts the Alert, so a closed one comes back with the new result.
            key={result.text}
            type={result.type}
            showIcon
            title={result.text}
            closable={{
              closeIcon: <CloseOutlined />,
              onClose: () => setResult(null),
              'aria-label': t('github.resyncCloseAria'),
            }}
            style={{ alignSelf: 'stretch' }}
          />
        )}
      </Flex>
    </Card>
  )
}
