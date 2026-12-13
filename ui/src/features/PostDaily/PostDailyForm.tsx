import { useEffect, useId, useRef, useState } from 'react'
import { Alert, App, Button, Card, Flex, Grid, Input, Skeleton, Typography, theme } from 'antd'
import type { TextAreaRef } from 'antd/es/input/TextArea'
import {
  formatDayShort,
  formatTeamTime,
  invalidateDailyFeed,
  isAfterDueOnWeekday,
  teamToday,
  useGetMyDailyQuery,
  useMinuteClock,
  usePutMyDailyMutation,
  type DailyPost,
  type MyDailyResponse,
} from '@/entities/Daily'
import { errorMessage, getErrorCode, getErrorExtra, getErrorKeys } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import { useAppDispatch } from '@/shared/lib/hooks'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

// The server's per-section cap (05.4-08 `daily_service.MAX_SECTION`); past it the counter turns
// red and the request is still sent, so the server's `daily_too_long` answers.
const SECTION_MAX = 2000

type Field = 'progress' | 'blocker' | 'help'
type Values = Record<Field, string>

interface SectionSpec {
  field: Field
  title: string
  helper: string
  /** A Russian example of the format (D-13); the team writes its dailies in Russian. */
  placeholder: string
}

// The three sections with their labels, helpers and example placeholders in the reader's language
// (13-13). The titles are UI copy; the placeholders are the deliberate Russian format examples in
// every language, and the text people post is data.
const sectionsOf = (language: Language): SectionSpec[] => [
  {
    field: 'progress',
    title: translate(language, 'daily.sectionProgress'),
    helper: translate(language, 'daily.progressHelper'),
    placeholder: translate(language, 'daily.progressPlaceholder'),
  },
  {
    field: 'blocker',
    title: translate(language, 'daily.sectionBlocker'),
    helper: translate(language, 'daily.blockerHelper'),
    placeholder: translate(language, 'daily.blockerPlaceholder'),
  },
  {
    field: 'help',
    title: translate(language, 'daily.sectionHelp'),
    helper: translate(language, 'daily.helpHelper'),
    placeholder: translate(language, 'daily.helpPlaceholder'),
  },
]

const fmt = (n: number) => n.toLocaleString('en-US')

const valuesOf = (post: DailyPost | null): Values => ({
  progress: post?.progress ?? '',
  blocker: post?.blocker ?? '',
  help: post?.help ?? '',
})

const sameValues = (a: Values, b: Values) =>
  a.progress === b.progress && a.blocker === b.blocker && a.help === b.help

const isField = (v: unknown): v is Field => v === 'progress' || v === 'blocker' || v === 'help'

// The `UL-n` tokens the server checks, by its rule (`core/report_format.py` `TICKET_KEY_IN_TEXT`
// and `key_number`): case-insensitive, not inside a word or a longer number, leading zeros
// dropped, and past 32 significant digits the one id no ticket can have. Kept here because a
// feature never imports another feature (FSD). Compared as the keys the server answers, so a typed
// `UL-0099` meets `UL-99`, and keys outside 1..999,999,999 (`UL-0`, `UL-1234567890`) still match.
const KEY_RE = /(?<![A-Za-z0-9])UL-([0-9]+)(?!\p{Nd})/giu
const KEY_DIGITS_KEPT = 32
const TOO_LONG_KEY = 'UL-1000000000'
const serverKey = (digits: string) => {
  const significant = digits.replace(/^0+/, '') || '0'
  return significant.length > KEY_DIGITS_KEPT ? TOO_LONG_KEY : `UL-${significant}`
}
const keySet = (keys: readonly string[]) =>
  new Set(
    keys.map((k) => {
      const m = /^UL-([0-9]+)$/i.exec(k.trim())
      return m ? serverKey(m[1]) : k.trim().toUpperCase()
    }),
  )
const holdsAnyKey = (text: string, keys: Set<string>) =>
  Array.from(text.matchAll(KEY_RE)).some((m) => keys.has(serverKey(m[1])))

/**
 * `stale_daily` with `revision: null`: the save carried the loaded post's revision and today has no
 * post, so the loaded post is an earlier day's (the team day turned). The form never reads the
 * server's message.
 */
const isNewDay = (error: unknown) => {
  const extra = getErrorExtra(error)
  return Object.hasOwn(extra, 'revision') && extra.revision === null
}

/** A save answer the form shows in place, the text kept (UI-SPEC "Daily page" error rows). */
type Problem =
  | { code: 'daily_empty' }
  | { code: 'daily_too_long'; field: Field | null }
  | { code: 'unknown_ticket_keys'; keys: string[] }
  // `stale_daily` and `revision_required` both land here; `newDay` picks the new-day copy.
  | { code: 'stale_daily'; newDay: boolean }

/**
 * The line over the fields (D-11, UI-SPEC "Saved state" / "Not posted"), every time in team time,
 * the words in the reader's language (13-13): the English reads
 * "Posted 10:42 · editable until midnight" (+ " · edited 11:05"; "Posted for Thu, Nov 12 at 00:30"
 * when a save landed on another day than the form had loaded), or, with no post, "Due 13:00."
 * before the due time and "Not posted yet · due 13:00" after it. Only a weekday past the due time
 * turns warning; nothing ever calls a post overdue.
 */
const StatusLine = ({
  daily,
  post,
  otherDay,
  now,
}: {
  daily: MyDailyResponse
  post: DailyPost | null
  /** The post was saved for another day than the form had loaded (the team day turned). */
  otherDay: boolean
  /** The clock the form ticks once a minute, so the due line turns without a refetch. */
  now: number
}) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const style = { fontSize: token.fontSizeSM }
  const at = (iso: string) => formatTeamTime(iso, daily.tz)
  if (post) {
    const edited = new Date(post.updated_at).getTime() !== new Date(post.posted_at).getTime()
    return (
      <Text type="secondary" style={style}>
        {otherDay
          ? t('daily.postedForDay', {
              day: formatDayShort(post.day, undefined, language),
              time: at(post.posted_at),
            })
          : t('myWork.posted', { time: at(post.posted_at) })}{' '}
        · {t('daily.editableUntilMidnight')}
        {edited ? ` · ${t('daily.editedPart', { time: at(post.updated_at) })}` : ''}
      </Text>
    )
  }
  const due = at(daily.due_at)
  if (now < new Date(daily.due_at).getTime()) {
    return (
      <Text type="secondary" style={style}>
        {t('myWork.dailyDue', { due })}
      </Text>
    )
  }
  const warn = isAfterDueOnWeekday(daily.day, daily.due_at, new Date(now))
  return (
    <Text type={warn ? 'warning' : 'secondary'} style={style}>
      {t('myWork.dailyNotPostedDue', { due })}
    </Text>
  )
}

interface FieldsProps {
  /** The latest `GET /daily/me` answer (refetched on focus and after every save). */
  daily: MyDailyResponse
  /**
   * Reloads the daily reads (this form, and the day view and a history by their feed tag) and
   * answers this form's fresh `GET /daily/me` (Reload daily, a new local team day).
   */
  reload: () => Promise<MyDailyResponse>
  /** The form is mounted but hidden (a past day, a history): no clock, no shortcut. */
  hidden: boolean
}

/**
 * The fields, initialised from `GET /daily/me` and re-initialised from each save's answer. A later
 * refetch re-initialises a clean form silently; it never touches typed text (nor the loaded post,
 * whose revision goes with the next save). The server guards every edit: a revision that is not
 * today's post's is 409 `stale_daily` (revisions are monotonic across a person's days), so an
 * edit never lands on the wrong day, and a first post (no revision) goes to the server's today,
 * which the saved line then names when it differs from the day the form had loaded. The clock
 * only renders the lines and, when the local team day changes, refetches the daily reads once.
 */
const DailyFields = ({ daily, reload: reloadDaily, hidden }: FieldsProps) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const sections = sectionsOf(language)
  const baseId = useId()
  const [seen, setSeen] = useState(daily)
  // The day of the answer the fields were last initialised from.
  const [loadedDay, setLoadedDay] = useState(daily.day)
  const [post, setPost] = useState<DailyPost | null>(daily.post)
  const [values, setValues] = useState<Values>(() => valuesOf(daily.post))
  const [problem, setProblem] = useState<Problem | null>(null)
  // A saved post's day when the save landed on another day than the form had loaded.
  const [postedFor, setPostedFor] = useState<string | null>(null)
  const [reloading, setReloading] = useState(false)
  const [putMyDaily, { isLoading: saving }] = usePutMyDailyMutation()
  const inFlight = useRef(false)
  const fieldRefs = useRef<Partial<Record<Field, TextAreaRef | null>>>({})
  // The team clock, once a minute (the due line); stopped while hidden. A change of the local team
  // day refetches the daily reads once (edge-triggered: a device clock on the wrong date asks once
  // per local day, never every minute); the answer lands through the refetch rule below. It starts
  // from the loaded answer's day, not the device's day at mount: a cached answer from before
  // midnight (kept alive by My work) is refetched on the first tick (R4 WR-01).
  const lastDay = useRef(daily.day)
  const now = useMinuteClock(!hidden, () => {
    const local = teamToday(daily.tz)
    if (local === lastDay.current) return
    lastDay.current = local
    void reloadDaily().catch(() => undefined)
  })
  // Dirty against what the server holds: the loaded or last saved post (empty with none).
  const dirty = !sameValues(values, valuesOf(post))

  const adopt = (next: MyDailyResponse) => {
    setPost(next.post)
    setValues(valuesOf(next.post))
    setLoadedDay(next.day)
    setProblem(null)
  }

  // A refetch answered (React's "adjust state when a prop changes" pattern, no effect). Under
  // typed text nothing changes: a save the server refuses shows the stale Alert.
  if (daily !== seen) {
    setSeen(daily)
    if (!dirty && !saving) adopt(daily)
  }

  const focusField = (field: Field) => fieldRefs.current[field]?.focus()

  const unknownKeys = problem?.code === 'unknown_ticket_keys' ? keySet(problem.keys) : null
  const inError = (field: Field) =>
    (problem?.code === 'daily_too_long' && problem.field === field) ||
    (unknownKeys !== null && holdsAnyKey(values[field], unknownKeys))

  const submit = async () => {
    // One request at a time; Save daily with nothing changed does nothing (the button is off).
    if (inFlight.current || (post !== null && !dirty)) return
    setProblem(null)
    if (sections.every((s) => values[s.field].trim() === '')) {
      setProblem({ code: 'daily_empty' })
      focusField('progress')
      return
    }
    inFlight.current = true
    const wasPosted = post !== null
    try {
      // The three texts and, once a post exists, its revision. Never a day or a user: the server
      // decides today's day and writes only the caller's own post (D-10).
      const saved = await putMyDaily({
        dailyPut: { ...values, ...(post ? { revision: post.revision } : {}) },
      }).unwrap()
      setPost(saved)
      setValues(valuesOf(saved))
      setPostedFor(saved.day !== loadedDay ? saved.day : null)
      // A saved post is the latest: no stale Alert outlives it.
      setProblem(null)
      // Focus stays where it was (the button, after a click).
      message.success(wasPosted ? t('daily.savedToast') : t('daily.postedToast'))
    } catch (e) {
      const code = getErrorCode(e)
      if (code === 'daily_empty') {
        setProblem({ code })
        focusField('progress')
      } else if (code === 'daily_too_long') {
        const field = getErrorExtra(e).field
        const target = isField(field) ? field : null
        setProblem({ code, field: target })
        focusField(target ?? 'progress')
      } else if (code === 'unknown_ticket_keys') {
        const keys = getErrorKeys(e)
        setProblem({ code, keys })
        const unknown = keySet(keys)
        const first = sections.find((s) => holdsAnyKey(values[s.field], unknown))
        if (first) focusField(first.field)
      } else if (code === 'stale_daily' || code === 'revision_required') {
        // The one Alert, the text kept. `revision_required`: the form sent no revision but today
        // already has a post, written somewhere else meanwhile. `revision: null`: the loaded post
        // is an earlier day's.
        setProblem({ code: 'stale_daily', newDay: code === 'stale_daily' && isNewDay(e) })
      } else {
        // Network and the rest: the shared line as a toast, the text kept.
        message.error(errorMessage(code, language))
      }
    } finally {
      inFlight.current = false
    }
  }

  const copyText = async () => {
    const text = sections.map((s) => `${s.title}: ${values[s.field]}`).join('\n')
    try {
      await navigator.clipboard.writeText(text)
      message.success(t('daily.copiedText'))
    } catch {
      message.error(t('daily.copyFailed'))
    }
  }

  // Reload daily: the latest version replaces the fields, and its revision is the one sent next.
  const reload = async () => {
    setReloading(true)
    try {
      const fresh = await reloadDaily()
      setSeen(fresh)
      adopt(fresh)
    } catch (e) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      setReloading(false)
    }
  }

  // `daily_too_long` shows under the field `extra.field` names; without a known field, and for
  // `daily_empty`, the line sits above the button.
  const lineField = problem?.code === 'daily_too_long' ? problem.field : null
  const formLine =
    problem?.code === 'daily_empty' || (problem?.code === 'daily_too_long' && lineField === null)
      ? errorMessage(problem.code, language)
      : null

  return (
    <Flex vertical gap={16}>
      <StatusLine
        daily={daily}
        post={post}
        otherDay={post !== null && post.day === postedFor}
        now={now}
      />
      {sections.map((s) => {
        const headingId = `${baseId}-${s.field}-title`
        const helperId = `${baseId}-${s.field}-helper`
        const errorId = `${baseId}-${s.field}-error`
        const showLine = lineField === s.field
        const invalid = inError(s.field)
        return (
          <Flex vertical gap={4} key={s.field}>
            <Title level={5} id={headingId} style={{ margin: 0 }}>
              {s.title}
            </Title>
            <Text type="secondary" id={helperId} style={{ fontSize: token.fontSizeSM }}>
              {s.helper}
            </Text>
            <Input.TextArea
              ref={(el) => {
                fieldRefs.current[s.field] = el
              }}
              aria-labelledby={headingId}
              aria-describedby={showLine ? `${helperId} ${errorId}` : helperId}
              aria-invalid={invalid || undefined}
              status={invalid ? 'error' : undefined}
              readOnly={saving}
              value={values[s.field]}
              placeholder={s.placeholder}
              autoSize={{ minRows: 2, maxRows: 10 }}
              count={{
                show: ({ count }) => `${fmt(count)} / ${fmt(SECTION_MAX)}`,
                max: SECTION_MAX,
              }}
              onChange={(e) => setValues((v) => ({ ...v, [s.field]: e.target.value }))}
              onKeyDown={(e) => {
                // Ctrl+Enter, or Cmd+Enter on a Mac, posts from any field; a plain Enter is a line.
                // Never from the hidden form (a past-day or history view).
                if (!hidden && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                  e.preventDefault()
                  void submit()
                }
              }}
            />
            {showLine && (
              <Text
                type="danger"
                role="alert"
                id={errorId}
                style={{ fontSize: token.fontSizeSM }}
              >
                {errorMessage('daily_too_long', language)}
              </Text>
            )}
          </Flex>
        )
      })}
      {problem?.code === 'stale_daily' && (
        <Alert
          type="warning"
          showIcon
          title={problem.newDay ? t('daily.newDayTitle') : errorMessage('stale_daily', language)}
          description={problem.newDay ? t('daily.newDayLine') : undefined}
          action={
            <Flex gap={8} wrap>
              <Button size="small" onClick={() => void copyText()}>
                {t('daily.copyMyText')}
              </Button>
              <Button size="small" loading={reloading} onClick={() => void reload()}>
                {t('daily.reloadDaily')}
              </Button>
            </Flex>
          }
        />
      )}
      {problem?.code === 'unknown_ticket_keys' && (
        <Alert
          type="error"
          showIcon
          title={t('daily.unknownKeysLine')}
          description={
            problem.keys.length > 0 ? (
              <Flex gap={8} wrap>
                {problem.keys.map((k) => (
                  <Text code key={k}>
                    {k}
                  </Text>
                ))}
              </Flex>
            ) : undefined
          }
        />
      )}
      {formLine && (
        <Text type="danger" role="alert">
          {formLine}
        </Text>
      )}
      <Flex align="center" gap={16} wrap>
        {/* Save daily only once something changed (U18); Post daily stays enabled. */}
        <Button
          type="primary"
          loading={saving}
          disabled={post !== null && !dirty}
          onClick={() => void submit()}
        >
          {post ? t('daily.save') : t('daily.post')}
        </Button>
        {dirty && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('daily.unsavedChanges')}
          </Text>
        )}
        {screens.md && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('daily.shortcutHint')}
          </Text>
        )}
      </Flex>
    </Flex>
  )
}

/**
 * Today's daily for the signed-in user (D-10, D-13; UI-SPEC "Daily page", Interaction Contract 7):
 * Progress, Blocker and Help, saved only by the button or Ctrl/Cmd+Enter (no autosave), with the
 * due, saved and edited lines in team time, and every save problem shown in place, text kept.
 */
export const PostDailyForm = ({ hidden = false }: { hidden?: boolean }) => {
  const dispatch = useAppDispatch()
  const { t } = useLanguageContext()
  // Refetched on focus too; the form's own clock refetches once when the local day changes (U20).
  // Hidden (a past day or a history: the page keeps the form mounted so typed text survives), the
  // form adds no focus or reconnect refetch to those views; back on today it has both again.
  const { data, isError, refetch } = useGetMyDailyQuery(undefined, {
    refetchOnFocus: !hidden,
    refetchOnReconnect: !hidden,
  })
  const card = useRef<HTMLDivElement>(null)
  // A field focused when the form hides (browser Back to a past day) loses focus, so no key
  // lands in an invisible field.
  useEffect(() => {
    const active = document.activeElement
    if (hidden && active instanceof HTMLElement && card.current?.contains(active)) active.blur()
  }, [hidden])
  // The feed reads (a day view, a history) by their own tag, this form by its own refetch: one
  // `GET /daily/me`, whatever else is in flight.
  const reload = () => {
    dispatch(invalidateDailyFeed())
    return refetch().unwrap()
  }
  return (
    <Card ref={card} title={t('myWork.yourDaily')} style={{ maxWidth: 880 }}>
      {/* No form without the loaded post, so a save can never overwrite text it did not show. */}
      {data ? (
        <DailyFields daily={data} reload={reload} hidden={hidden} />
      ) : isError ? (
        <Alert
          type="error"
          showIcon
          title={t('myWork.dailyLoadError')}
          action={<Button onClick={() => void refetch()}>{t('myWork.reloadDaily')}</Button>}
        />
      ) : (
        <Skeleton active title={false} paragraph={{ rows: 4 }} />
      )}
    </Card>
  )
}
