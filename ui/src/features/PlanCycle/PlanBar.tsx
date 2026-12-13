import { Affix, Alert, App, Button, Card, Flex, Typography, theme } from 'antd'
import { formatCycleRange, type Cycle } from '@/entities/Cycle'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import type { Language } from '@/shared/const/languages'
import { counted, translate, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import type { PlanIgnored } from './usePlanMode'

const { Text } = Typography

type Translator = (key: TranslationKey, params?: Record<string, string | number>) => string

interface Props {
  cycle: Pick<Cycle, 'key' | 'first_day' | 'last_day'>
  addCount: number
  removeCount: number
  reviewing: boolean
  onReview: () => void
  onExit: () => void
  /** What the URL held that can't be planned; shown as a warning (WR-UI-03). */
  ignored?: PlanIgnored
}

const SHOWN = 5
const clip = (v: string) => (v.length > 40 ? `${v.slice(0, 40)}…` : v)
const listOf = (values: string[], quote: boolean, language: Language) => {
  const shown = values.slice(0, SHOWN).map((v) => (quote ? `“${clip(v)}”` : clip(v)))
  const more = values.length - shown.length
  return more > 0
    ? translate(language, 'cycles.plan.listAndMore', { list: shown.join(', '), n: more })
    : shown.join(', ')
}

// One sentence per kind, plain and short (UI-SPEC voice). The values come from the URL, so they
// are clipped and rendered as text only.
const ignoredLines = ({ invalid, conflicts }: PlanIgnored, language: Language): string[] => {
  const lines: string[] = []
  if (invalid.length === 1) {
    lines.push(
      translate(language, 'cycles.plan.ignoredInvalidOne', { list: listOf(invalid, true, language) }),
    )
  } else if (invalid.length > 1) {
    lines.push(
      translate(language, 'cycles.plan.ignoredInvalidMany', { list: listOf(invalid, true, language) }),
    )
  }
  if (conflicts.length === 1) {
    lines.push(
      translate(language, 'cycles.plan.ignoredConflictOne', {
        list: listOf(conflicts, false, language),
      }),
    )
  } else if (conflicts.length > 1) {
    lines.push(
      translate(language, 'cycles.plan.ignoredConflictMany', {
        list: listOf(conflicts, false, language),
      }),
    )
  }
  return lines
}

// `1 change` / `2 changes` / `2 изменения` — the counted noun carries the language.
const CHANGE_FORMS = {
  one: 'change',
  ruOne: 'изменение',
  ruFew: 'изменения',
  ruMany: 'изменений',
}

const countText = (a: number, r: number, language: Language, t: Translator) =>
  a + r === 0 ? t('cycles.plan.noChanges') : t('cycles.plan.pickedCount', { a, r })

/**
 * The pinned Plan-mode bar (UI-SPEC "Plan mode", focal point: Review changes). It stays under the
 * header while the lead scrolls, and wraps to two lines on narrow screens.
 */
export const PlanBar = ({
  cycle,
  addCount,
  removeCount,
  reviewing,
  onReview,
  onExit,
  ignored,
}: Props) => {
  const { modal } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const picks = addCount + removeCount

  const exit = () => {
    if (picks === 0) {
      onExit()
      return
    }
    modal.confirm({
      title: t('cycles.plan.discardTitle'),
      content: t(picks === 1 ? 'cycles.plan.discardOne' : 'cycles.plan.discardMany', {
        n: counted(picks, language, CHANGE_FORMS),
      }),
      okText: t('cycles.plan.discardOk'),
      cancelText: t('cycles.plan.keepPlanning'),
      onOk: onExit,
    })
  }

  return (
    <div>
      <Affix offsetTop={HEADER_HEIGHT + 8}>
        <Card size="small" style={{ background: token.colorBgLayout }}>
          <Flex justify="space-between" align="center" gap={8} wrap>
            <Flex align="baseline" gap={8} wrap>
              <Text strong>{t('cycles.plan.title', { key: cycle.key })}</Text>
              <Text type="secondary">{formatCycleRange(cycle.first_day, cycle.last_day, language)}</Text>
              <Text aria-live="polite">{countText(addCount, removeCount, language, t)}</Text>
            </Flex>
            <Flex gap={8} wrap>
              <Button onClick={exit}>{t('cycles.plan.exit')}</Button>
              <Button type="primary" disabled={picks === 0} loading={reviewing} onClick={onReview}>
                {t('cycles.plan.review')}
              </Button>
            </Flex>
          </Flex>
        </Card>
      </Affix>
      <Text type="secondary" style={{ display: 'block', marginTop: 8 }}>
        {t('cycles.plan.hint')}
      </Text>
      {ignored && ignoredLines(ignored, language).length > 0 && (
        <Alert
          type="warning"
          showIcon
          title={t('cycles.plan.ignoredTitle')}
          description={
            <Flex vertical gap={4}>
              {ignoredLines(ignored, language).map((line) => (
                <span key={line}>{line}</span>
              ))}
            </Flex>
          }
          style={{ marginTop: 8 }}
        />
      )}
    </div>
  )
}
