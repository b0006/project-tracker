import type { Ref } from 'react'
import { Button, Form, Space, Typography, theme } from 'antd'
import type { RefSelectProps } from 'antd'
import { InfoCircleOutlined } from '@ant-design/icons'
import { useMinuteClock } from '@/entities/Daily'
import { TimeZoneNowLine, TimeZoneSelect, useTimeZoneOptions } from '@/entities/TimeZone'
import type { User } from '@/entities/User'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import { teamZoneLabel, zoneOffsetLabel, zoneOffsetMinutes } from '@/shared/lib/timeZone'
import { ZONE_LIST_FAILED } from './profileZone'

const { Text } = Typography

interface ProfileTimeZoneFieldProps {
  /** The saved account: names the team zone while the list has not loaded (a default user's
   * effective zone is the team's). */
  me: User
  /** The `/settings#timezone` scroll target and the Select to focus there (page-owned). */
  anchorRef?: Ref<HTMLDivElement>
  selectRef?: Ref<RefSelectProps>
}

/**
 * Settings → Profile **Time zone** (D-03, UI-SPEC "Settings → Profile", U43, U46, U47), rendered
 * inside the parent Profile `Form` as the field `timezone` (a name, or null for the team default).
 * Saved by **Save profile** with the other fields. Under it: what the zone is for, the time there
 * now, and, when the browser's zone is listed with another current offset than the field's zone,
 * a hint whose **Use it** fills the field without saving.
 */
export const ProfileTimeZoneField = ({ me, anchorRef, selectRef }: ProfileTimeZoneFieldProps) => {
  const { token } = theme.useToken()
  const form = Form.useFormInstance()
  const value = (Form.useWatch('timezone', form) as string | null | undefined) ?? null
  const { failed, teamTimezone: listTeam, deviceZone } = useTimeZoneOptions({ value })
  const now = useMinuteClock()
  const teamTimezone = listTeam ?? (me.timezone_is_default ? me.timezone : undefined)
  const zone = value ?? teamTimezone ?? null

  const placeholder = teamTimezone
    ? `Team default: ${teamTimezone} (${zoneOffsetLabel(teamTimezone, now)})`
    : 'Team default'
  const teamWords = teamTimezone ? `${teamZoneLabel(teamTimezone)} time` : 'team time'
  const small = { fontSize: token.fontSizeSM }

  const showHint =
    !failed &&
    deviceZone !== null &&
    zone !== null &&
    zoneOffsetMinutes(deviceZone, now) !== zoneOffsetMinutes(zone, now)

  const extra = failed ? (
    ZONE_LIST_FAILED
  ) : (
    <Space orientation="vertical" size={4} style={{ display: 'flex', marginTop: token.marginXXS }}>
      <span>
        Meetings and reminders use this zone. Cycles, the daily deadline and the Friday report stay
        on {teamWords}.
      </span>
      {zone && <TimeZoneNowLine zone={zone} now={now} />}
      {showHint && deviceZone && (
        <Text type="secondary" style={small}>
          <InfoCircleOutlined aria-hidden style={{ marginRight: token.marginXXS }} />
          Your device is set to {deviceZone} ({zoneOffsetLabel(deviceZone, now)}).{' '}
          <Button
            type="link"
            size="small"
            style={{ padding: 0, height: 'auto', fontSize: token.fontSizeSM }}
            onClick={() => form.setFields([{ name: 'timezone', value: deviceZone, touched: true }])}
          >
            Use it
          </Button>
        </Text>
      )}
    </Space>
  )

  return (
    // id="timezone": the /settings#timezone target, below the fixed header (UI-SPEC Contract 3).
    <div id="timezone" ref={anchorRef} style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}>
      <Form.Item label="Time zone" name="timezone" extra={extra}>
        <TimeZoneSelect ref={selectRef} allowClear placeholder={placeholder} />
      </Form.Item>
    </div>
  )
}
