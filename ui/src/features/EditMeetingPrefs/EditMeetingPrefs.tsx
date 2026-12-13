import { useEffect, useId, useRef, useState } from 'react'
import { Alert, App, Button, Flex, Skeleton, Switch, Typography, theme } from 'antd'
import { useGetMeetingPrefsQuery, usePutMeetingPrefsMutation } from '@/entities/Meeting'
import { errorMessage, getErrorCode, hasErrorCopy, type MeetingPrefs } from '@/shared/api'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

type PrefKey = 'remind_24h' | 'remind_15m' | 'quiet_bypass'

/**
 * The bypass helper (U41). The quiet hours come from the server (`quiet_hours`, e.g. `22-09` in
 * team time); null means Telegram has no quiet hours, so the sentence names no times. Only the
 * 15-minute reminder comes through them, and the one-message-a-minute pace still applies (07-13).
 */
const bypassHelper = (remind15m: boolean, quietHours: string | null, t: (key: TranslationKey, params?: Record<string, string | number>) => string) => {
  if (!remind15m) return t('meetings.turnOnReminder')
  const hours = quietHours ? ` (${quietHours})` : ''
  return t('meetings.quietHoursWait', { hours })
}

/**
 * Settings → Meetings → Reminders (D-23, U33, U40, U41; Interaction Contract 9): the three
 * switches from `GET /meetings/prefs`. Each saves on toggle with `PUT /meetings/prefs` carrying
 * only its own key, shows `loading` while in flight and is never optimistic: it keeps the saved
 * value until the server answers, then shows the server's answer for that key (the PUT returns the
 * prefs) until the `MeetingPrefs` refetch lands, so a saved switch never flips back for a moment
 * (R1 IN-06), even when another switch's refetch landed while it was in flight (R3 IN-05), and
 * only each switch's latest request counts (R2 IN-02); a failure leaves it there
 * with a toast. The bypass is disabled while the 15-minute reminder is off (its saved value
 * is kept). Rendered by `pages/SettingsPage` inside the Meetings card.
 */
export const EditMeetingPrefs = () => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  // UI-SPEC "Settings → Meetings": the label and the on / off toast of each switch.
  const LABEL: Record<PrefKey, string> = {
    remind_24h: t('meetings.remind24h'),
    remind_15m: t('meetings.remind15m'),
    quiet_bypass: t('meetings.quietBypass'),
  }
  const SAVED: Record<PrefKey, string> = {
    remind_24h: t('meetings.dayBeforeReminders'),
    remind_15m: t('meetings.fifteenMinuteReminders'),
    quiet_bypass: t('meetings.quietHoursBypass'),
  }
  const { data: loaded, isError, isFetching, refetch } = useGetMeetingPrefsQuery()
  const [putPrefs] = usePutMeetingPrefsMutation()
  // Each switch's value from the server's answer to its own latest save, kept against the prefs
  // it was saved over: once the refetch brings newer prefs, they win. Per key (R2 IN-02): one
  // switch's late answer never carries another switch's older value back.
  const [confirmed, setConfirmed] = useState<{
    over: MeetingPrefs
    values: Partial<Record<PrefKey, boolean>>
  } | null>(null)
  const prefs = loaded && confirmed && confirmed.over === loaded ? { ...loaded, ...confirmed.values } : loaded
  // The prefs on screen when an answer lands (R3 IN-05): another switch's refetch may have
  // replaced the ones seen at the toggle, and an answer kept against those would never show.
  const loadedRef = useRef(loaded)
  useEffect(() => {
    loadedRef.current = loaded
  }, [loaded])
  const [saving, setSaving] = useState<Partial<Record<PrefKey, boolean>>>({})
  // The latest request per switch: an answer to an older one is ignored.
  const requests = useRef(0)
  const latest = useRef<Partial<Record<PrefKey, number>>>({})
  const ids = {
    remind_24h: useId(),
    remind_15m: useId(),
    quiet_bypass: useId(),
  }
  const helperId = useId()
  const introId = useId()

  if (!prefs) {
    return isError ? (
      <Alert
        type="error"
        showIcon
        title={t('meetings.loadError')}
        description={t('settings.checkConnection')}
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            {t('meetings.reload')}
          </Button>
        }
      />
    ) : (
      <Skeleton active paragraph={{ rows: 3 }} />
    )
  }

  const save = async (key: PrefKey, value: boolean) => {
    const id = ++requests.current
    latest.current[key] = id
    const current = () => latest.current[key] === id
    setSaving((s) => ({ ...s, [key]: true }))
    try {
      const answer = await putPrefs({ meetingPrefsPut: { [key]: value } }).unwrap()
      if (!current()) return
      // Kept against the prefs loaded now, not at the toggle (R3 IN-05). `prefs` was set at the
      // toggle, so `loaded` was too, and a query's data only changes to newer data (R2 IN-07).
      const over = loadedRef.current as MeetingPrefs
      setConfirmed((c) => ({
        over,
        values: { ...(c && c.over === over ? c.values : {}), [key]: answer[key] },
      }))
      message.success(`${SAVED[key]} ${value ? t('meetings.on') : t('meetings.off')}`)
    } catch (e: unknown) {
      if (!current()) return
      const code = getErrorCode(e)
      message.error(hasErrorCopy(code) ? errorMessage(code, language) : t('settings.saveFailed'))
    } finally {
      if (current()) setSaving((s) => ({ ...s, [key]: false }))
    }
  }

  const row = (key: PrefKey, opts: { disabled?: boolean; describedBy?: string } = {}) => (
    <Flex align="center" gap={8}>
      <Switch
        checked={prefs[key]}
        loading={!!saving[key]}
        disabled={opts.disabled}
        aria-labelledby={ids[key]}
        aria-describedby={opts.describedBy}
        onChange={(value) => void save(key, value)}
      />
      <Text id={ids[key]} style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
        {LABEL[key]}
      </Text>
    </Flex>
  )

  return (
    <Flex vertical gap={16}>
      <Flex vertical gap={4}>
        <Text strong>{t('meetings.reminders')}</Text>
        <Text id={introId} type="secondary">
          {t('meetings.intro')}
        </Text>
      </Flex>
      {row('remind_24h', { describedBy: introId })}
      {row('remind_15m', { describedBy: introId })}
      <Flex vertical gap={4}>
        {row('quiet_bypass', { disabled: !prefs.remind_15m, describedBy: helperId })}
        <Text id={helperId} type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {bypassHelper(prefs.remind_15m, prefs.quiet_hours, t)}
        </Text>
      </Flex>
    </Flex>
  )
}
