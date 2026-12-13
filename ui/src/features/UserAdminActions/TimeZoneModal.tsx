import { useRef, type Ref } from 'react'
import { App, Button, Form, Modal, Space, theme } from 'antd'
import type { RefSelectProps } from 'antd'
import { useMinuteClock } from '@/entities/Daily'
import { TimeZoneNowLine, TimeZoneSelect, useTimeZoneOptions } from '@/entities/TimeZone'
import { profileZoneOf, usePatchUserMutation, type User } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { teamZoneLabel, zoneOffsetLabel } from '@/shared/lib/timeZone'

interface Props {
  user: User
  open: boolean
  onClose: () => void
}

interface ZoneValues {
  /** An IANA name, or null for the team default. */
  timezone: string | null
}

/**
 * The field inside the modal. Only mounted while the modal is open (AntD renders a Modal's body on
 * first open, and `destroyOnHidden` drops it on close), so a Users page with many rows neither
 * asks for the zone list nor runs a minute clock per row until the lead opens one.
 */
const ZoneField = ({ user, selectRef }: { user: User; selectRef: Ref<RefSelectProps> }) => {
  const { t } = useLanguageContext()
  const { token } = theme.useToken()
  const form = Form.useFormInstance<ZoneValues>()
  const value = (Form.useWatch('timezone', form) as string | null | undefined) ?? null
  const { failed, teamTimezone: listTeam } = useTimeZoneOptions({ value })
  const now = useMinuteClock()
  // While the list has not loaded, a default user's effective zone is the team's (07-03).
  const teamTimezone = listTeam ?? (user.timezone_is_default ? user.timezone : undefined)
  const zone = value ?? teamTimezone ?? null
  const placeholder = teamTimezone
    ? t('timeZone.teamDefaultWithOffset', { zone: teamTimezone, offset: zoneOffsetLabel(teamTimezone, now) })
    : t('timeZone.teamDefault')
  const teamWords = teamTimezone
    ? t('timeZone.teamTime', { label: teamZoneLabel(teamTimezone) })
    : t('timeZone.teamTimeDefault')

  const extra = failed ? (
    t('timeZone.zoneListFailed')
  ) : (
    <Space orientation="vertical" size={4} style={{ display: 'flex', marginTop: token.marginXXS }}>
      <span>{t('users.zonePurpose', { name: user.name, team: teamWords })}</span>
      {zone && <TimeZoneNowLine zone={zone} now={now} />}
    </Space>
  )

  return (
    <Form.Item label={t('profile.timeZone')} name="timezone" extra={extra}>
      <TimeZoneSelect ref={selectRef} autoFocus allowClear placeholder={placeholder} />
    </Form.Item>
  )
}

/**
 * The lead's **Time zone** editor for one Users row (D-03, UI-SPEC "Users page (lead): Time zone",
 * Interaction Contract 10, U42), shaped like ContactDetailsModal: `PATCH /users/{id} {timezone}`
 * only when the value changed (null = the team default), nothing sent and no toast otherwise.
 * `invalid_timezone` lands under the field, anything else is a toast. A ref guard stops a second
 * save while one runs; Esc and the mask close it unless the request is in flight. The server's
 * `update_profile` is the real lead check for another user's row (T-07-09).
 */
export const TimeZoneModal = ({ user, open, onClose }: Props) => {
  const { language, t } = useLanguageContext()
  const { message } = App.useApp()
  const [form] = Form.useForm<ZoneValues>()
  const [patchUser, { isLoading }] = usePatchUserMutation()
  const submitting = useRef(false)
  const selectRef = useRef<RefSelectProps>(null)
  const { name } = user
  const saved = profileZoneOf(user)

  const handleSave = async () => {
    if (submitting.current) return
    submitting.current = true
    try {
      const next = (form.getFieldValue('timezone') as string | null | undefined) ?? null
      if (next === saved) {
        onClose()
        return
      }
      await patchUser({ userId: user.id, userPatchRequest: { timezone: next } }).unwrap()
      message.success(t('users.zoneSaved', { name }))
      onClose()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'invalid_timezone') {
        form.setFields([{ name: 'timezone', errors: [errorMessage(code, language)] }])
      } else {
        message.error(errorMessage(code, language))
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <Modal
      open={open}
      title={t('users.zoneTitle', { name })}
      onCancel={onClose}
      closable={!isLoading}
      mask={{ closable: !isLoading }}
      keyboard={!isLoading}
      destroyOnHidden
      // The dialog takes focus as it opens, after the Select's autoFocus; hand it back (U42).
      afterOpenChange={(opened) => {
        if (opened) selectRef.current?.focus()
      }}
      footer={
        <Space size={8}>
          <Button onClick={onClose} disabled={isLoading}>
            {t('users.closeNoSave')}
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void handleSave()}>
            {t('users.saveZone')}
          </Button>
        </Space>
      }
    >
      <Form
        form={form}
        name={`time-zone-${user.id}`}
        layout="vertical"
        preserve={false}
        initialValues={{ timezone: saved }}
      >
        <ZoneField user={user} selectRef={selectRef} />
      </Form>
    </Modal>
  )
}
