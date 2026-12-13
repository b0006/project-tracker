import type { Ref } from 'react'
import { theme, Typography } from 'antd'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

interface Props {
  title: string
  /** Absent: the bare title (the Items card while its next answer loads). */
  count?: number
  unit: CountForms
  /** The jump target's id, ref and tabIndex (the Items card heading takes the focus). */
  id?: string
  ref?: Ref<HTMLDivElement>
  tabIndex?: number
}

/**
 * A card title with a 14px secondary count after it (UI-SPEC "Sections card title"); the bare
 * number is named through `counted` in its title (`16 sections`, `16 разделов`). It is a level-2
 * heading (UI-SPEC
 * §8 "Cards have heading titles"; the page title above is level 1, the Items group headings below
 * are level 3), so heading navigation finds the Sections, Uncovered and Items cards (ui-core
 * WR-04, R2 IN-01).
 */
export const CountTitle = ({ title, count, unit, id, ref, tabIndex }: Props) => {
  const { token } = theme.useToken()
  const { language } = useLanguageContext()
  return (
    <div
      id={id}
      ref={ref}
      tabIndex={tabIndex}
      role="heading"
      aria-level={2}
      style={{ display: 'flex', gap: 8, alignItems: 'baseline', outline: 'none' }}
    >
      <span>{title}</span>{' '}
      {count !== undefined ? (
        <Text
          type="secondary"
          title={counted(count, language, unit)}
          style={{ fontWeight: 400, fontSize: token.fontSize }}
        >
          {count}
        </Text>
      ) : null}
    </div>
  )
}
