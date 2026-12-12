import { useState, type Ref } from 'react'
import { Select, Typography, theme } from 'antd'
import type { RefSelectProps, SelectProps } from 'antd'
import { formatClock } from '@/shared/lib/timeZone'
import { useLanguageContext } from '@/shared/lib/language'
import {
  matchZoneOption,
  useTimeZoneOptions,
  type TimeZoneGroup,
  type TimeZoneOption,
} from '../lib/useTimeZoneOptions'

const { Text } = Typography

export interface TimeZoneSelectProps {
  /** An IANA name, or null / undefined for none (the team default where one exists). */
  value?: string | null
  /** Clearing calls `onChange(null)`. */
  onChange?: (value: string | null) => void
  allowClear?: boolean
  placeholder?: string
  size?: SelectProps['size']
  autoFocus?: boolean
  id?: string
  ref?: Ref<RefSelectProps>
  'aria-label'?: string
}

/**
 * The one time zone picker (D-05, UI-SPEC Interaction Contract 3): the options rule of
 * `useTimeZoneOptions`, searchable by city and by offset. While the list loads the Select shows
 * `loading` (the form around it keeps working); when it failed the Select is disabled and keeps
 * its placeholder, so the zone stays as it is.
 */
export const TimeZoneSelect = ({
  value,
  onChange,
  allowClear,
  placeholder,
  size,
  autoFocus,
  id,
  ref,
  'aria-label': ariaLabel,
}: TimeZoneSelectProps) => {
  const { t } = useLanguageContext()
  const { groups, loading, failed } = useTimeZoneOptions({ value })
  const [query, setQuery] = useState('')
  return (
    <Select<string, TimeZoneOption | TimeZoneGroup>
      ref={ref}
      id={id}
      aria-label={ariaLabel}
      value={value ?? undefined}
      onChange={(next) => onChange?.(next ?? null)}
      allowClear={allowClear}
      placeholder={placeholder}
      size={size}
      autoFocus={autoFocus}
      options={groups}
      showSearch={{ filterOption: matchZoneOption, onSearch: setQuery }}
      notFoundContent={query.trim() ? t('timeZone.noMatch', { query: query.trim() }) : undefined}
      loading={loading}
      disabled={failed}
      popupMatchSelectWidth={false}
      styles={{ popup: { root: { minWidth: 280, maxWidth: 'calc(100vw - 32px)' } } }}
      style={{ width: '100%' }}
    />
  )
}

/**
 * "It's {HH:mm} there now." under a picker, for the chosen or the default zone (U46). The caller
 * passes its minute clock (`useMinuteClock()` from `entities/Daily`), since an entity must not
 * import another entity.
 */
export const TimeZoneNowLine = ({ zone, now }: { zone: string | null | undefined; now: Date | number }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  return (
    <Text type="secondary" style={{ fontSize: token.fontSizeSM, fontVariantNumeric: 'tabular-nums' }}>
      {t('timeZone.nowLine', { time: formatClock(now, zone) })}
    </Text>
  )
}
