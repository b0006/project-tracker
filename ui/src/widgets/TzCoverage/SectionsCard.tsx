import { Card, Flex, theme, Typography } from 'antd'
import { TzCode, TzStatusBar, type TzSectionRow } from '@/entities/TzItem'
import type { Language } from '@/shared/const/languages'
import { counted, translate, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'
import { CountTitle } from './CountTitle'
import { useCardBody } from './useCardBody'
import './SectionsCard.css'

const { Text } = Typography

const SECTION_FORMS: CountForms = {
  one: 'section',
  ruOne: 'раздел',
  ruFew: 'раздела',
  ruMany: 'разделов',
}
const ITEM_FORMS: CountForms = {
  one: 'item',
  ruOne: 'пункт',
  ruFew: 'пункта',
  ruMany: 'пунктов',
}

// The ` · ` between count parts is punctuation, not copy: it reads the same in both languages.
const SEPARATOR = ' · '

/**
 * Line 3 of a section row (UI-SPEC "Section row, line 3"). Zero parts stay: they are the shape of
 * the section (U12); dropped only when there are any. With nothing in scope the line says why
 * there is no % and no bar: only optional items (VOICE under Required) or every item dropped.
 */
const countLine = (s: TzSectionRow, language: Language = 'en'): string => {
  if (s.total === 0) {
    return s.dropped > 0
      ? translate(language, 'tz.allDropped', {
          count: counted(s.dropped, language, ITEM_FORMS),
        })
      : translate(language, 'tz.optionalOnly')
  }
  const { DONE, IN_PROGRESS, NOT_STARTED } = s.by_status
  const parts: string[] = [
    translate(language, 'tz.countsDone', { done: DONE, total: s.total }),
    translate(language, 'tz.countsLinked', { pct: s.linked_pct }),
    translate(language, 'tz.countsInProgress', { inProgress: IN_PROGRESS }),
    translate(language, 'tz.countsNotStarted', { notStarted: NOT_STARTED }),
  ]
  if (s.dropped > 0) parts.push(translate(language, 'tz.countsDropped', { count: s.dropped }))
  return parts.join(SEPARATOR)
}

/**
 * One section (UI-SPEC Contract 2 "Section row"): the Russian title at 600 (as sent: an unknown
 * section's title is its code), the code chip and the server's done % at the right; the stacked
 * bar; the count line. With `onShow` the title is a button that shows the section's items.
 */
const SectionRow = ({
  section,
  first,
  onShow,
}: {
  section: TzSectionRow
  first: boolean
  onShow?: (code: string) => void
}) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const inScope = section.total > 0
  const titleStyle = {
    fontWeight: 600,
    color: token.colorText,
    flex: '0 1 auto',
    minWidth: 0,
    overflowWrap: 'anywhere' as const,
  }
  return (
    <li
      style={{
        padding: '16px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex vertical gap={8}>
        <Flex gap={8} align="baseline">
          {onShow ? (
            // The name is "Show items in CHAT: Чат": the app's own part hidden, and `lang` on the
            // Russian title only, so a screen reader reads each part in its own voice (U26).
            <button
              type="button"
              className="tz-section-title"
              onClick={() => onShow(section.code)}
              style={titleStyle}
            >
              <VisuallyHidden>{t('tz.showItemsIn', { code: section.code })}</VisuallyHidden>{' '}
              <span lang="ru">{section.title}</span>
            </button>
          ) : (
            <span lang="ru" style={titleStyle}>
              {section.title}
            </span>
          )}
          <TzCode code={section.code} />
          <span style={{ flex: 1 }} />
          {inScope ? (
            <span style={{ fontWeight: 600, flex: 'none' }}>{`${section.done_pct}%`}</span>
          ) : null}
        </Flex>
        {inScope ? (
          <TzStatusBar
            done={section.by_status.DONE}
            inProgress={section.by_status.IN_PROGRESS}
            notStarted={section.by_status.NOT_STARTED}
            label={t('tz.sectionBarLabel', { code: section.code })}
          />
        ) : null}
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {countLine(section, language)}
        </Text>
      </Flex>
    </li>
  )
}

/**
 * The Sections card (UI-SPEC U6): one dividered row per section, in the server's order. With
 * `onShowSection` each title filters the Items card to its section (Contract 2).
 */
export const SectionsCard = ({
  sections,
  onShowSection,
}: {
  sections: TzSectionRow[]
  onShowSection?: (code: string) => void
}) => {
  const cardBody = useCardBody()
  const { t } = useLanguageContext()
  return (
    <Card
      title={
        <CountTitle title={t('tz.sections')} count={sections.length} unit={SECTION_FORMS} />
      }
      styles={cardBody}
    >
      <ul
        role="list"
        aria-label={t('tz.sections')}
        style={{ listStyle: 'none', margin: 0, padding: 0 }}
      >
        {sections.map((section, i) => (
          <SectionRow
            key={section.code}
            section={section}
            first={i === 0}
            onShow={onShowSection}
          />
        ))}
      </ul>
    </Card>
  )
}
