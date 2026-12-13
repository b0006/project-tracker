import { useRef } from 'react'
import { Button, Flex, Form, Grid, Input, Typography, theme } from 'antd'
import {
  ArrowDownOutlined,
  ArrowUpOutlined,
  MinusCircleOutlined,
  PlusOutlined,
} from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import { LIMITS, cleanCriteria, criterionError } from './phaseForm'

const { Text } = Typography

type Part = 'text' | 'up' | 'down' | 'add'

/**
 * Success criteria as an ordered list (D-01, UI-SPEC U19): one row per criterion with move up,
 * move down and remove buttons that name the criterion, and Add criterion under the rows, which
 * stops at 20. Reordering needs no drag and drop, so it works from the keyboard. Focus follows
 * the change (UI-SPEC Accessibility notes): after a move it stays on the moved row's same button
 * (the other one when the row reached an end and that button is disabled), after a remove it
 * goes to the next row's text, or to Add criterion. Blank rows are dropped on save.
 */
export const CriteriaListEditor = () => {
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const { language, t } = useLanguageContext()
  const box = useRef<HTMLDivElement>(null)
  // 24px buttons from md, 32px below (Phase 2 touch rule).
  const size = screens.md ? 'small' : 'middle'

  /** Focuses a row part once Form.List has rendered the change. */
  const focusLater = (index: number, part: Part, fallback?: Part) => {
    setTimeout(() => {
      const find = (p: Part) =>
        box.current?.querySelector<HTMLElement>(
          p === 'add' ? '[data-part="add"]' : `[data-row="${index}"][data-part="${p}"]`,
        )
      const target = find(part)
      const usable = target && !(target as HTMLButtonElement).disabled ? target : undefined
      ;(usable ?? (fallback ? find(fallback) : undefined))?.focus()
    }, 0)
  }

  return (
    <Form.List
      name="success_criteria"
      rules={[
        {
          validator: async (_, rows: string[] | undefined) => {
            if (cleanCriteria(rows ?? []).length > LIMITS.criteria) throw new Error(t('phase.criteriaMax'))
          },
        },
      ]}
    >
      {(fields, { add, remove, move }, { errors }) => {
        const full = fields.length >= LIMITS.criteria
        const last = fields.length - 1
        return (
          <Flex vertical gap={8} ref={box}>
            {fields.map((field, i) => (
              <Flex key={field.key} gap={8} align="start" style={{ minWidth: 0 }}>
                <Text type="secondary" style={{ lineHeight: `${token.controlHeight}px` }}>
                  {i + 1}.
                </Text>
                <Form.Item
                  name={field.name}
                  rules={[
                    {
                      validator: async (_, text: string | undefined) => {
                        const message = criterionError(text, language)
                        if (message) throw new Error(message)
                      },
                    },
                  ]}
                  style={{ flex: 1, minWidth: 0, marginBottom: 0 }}
                >
                  <Input.TextArea
                    autoSize={{ minRows: 1, maxRows: 4 }}
                    aria-label={t('phase.criterionAria', { n: i + 1 })}
                    data-row={i}
                    data-part="text"
                  />
                </Form.Item>
                <Button
                  size={size}
                  icon={<ArrowUpOutlined aria-hidden />}
                  aria-label={t('phase.criterionUpAria', { n: i + 1 })}
                  disabled={i === 0}
                  data-row={i}
                  data-part="up"
                  onClick={() => {
                    move(i, i - 1)
                    focusLater(i - 1, 'up', 'down')
                  }}
                />
                <Button
                  size={size}
                  icon={<ArrowDownOutlined aria-hidden />}
                  aria-label={t('phase.criterionDownAria', { n: i + 1 })}
                  disabled={i === last}
                  data-row={i}
                  data-part="down"
                  onClick={() => {
                    move(i, i + 1)
                    focusLater(i + 1, 'down', 'up')
                  }}
                />
                <Button
                  size={size}
                  icon={<MinusCircleOutlined aria-hidden />}
                  aria-label={t('phase.criterionRemoveAria', { n: i + 1 })}
                  onClick={() => {
                    remove(i)
                    // The next row now has this index; after the last row, Add criterion.
                    focusLater(i, i < last ? 'text' : 'add')
                  }}
                />
              </Flex>
            ))}
            <Button
              type="dashed"
              icon={<PlusOutlined aria-hidden />}
              disabled={full}
              data-part="add"
              onClick={() => {
                add('')
                focusLater(fields.length, 'text')
              }}
              style={{ alignSelf: 'flex-start' }}
            >
              {t('phase.addCriterion')}
            </Button>
            {full && (
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {t('phase.criteriaMax')}
              </Text>
            )}
            <Form.ErrorList errors={errors} />
          </Flex>
        )
      }}
    </Form.List>
  )
}
