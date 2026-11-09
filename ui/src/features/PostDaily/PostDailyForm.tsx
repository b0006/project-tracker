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
import { useAppDispatch } from '@/shared/lib/hooks'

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

const SECTIONS: SectionSpec[] = [
  {
    field: 'progress',
    title: 'Progress',
    helper: 'What moved since yesterday.',
    placeholder: 'Прогресс: UL-41 — PR #23 на ревью…',
  },
  {
    field: 'blocker',
    title: 'Blocker',
    helper: 'What stops you right now. Tickets named here show as stuck on the Team page.',
    placeholder: 'Блокер: …',
  },
  {
    field: 'help',
    title: 'Help',
    helper: 'Who you need, and for what.',
    placeholder: 'Помощь: …',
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

// The local line for `unknown_ticket_keys` (U33): the shared copy says "your report".
const UNKNOWN_KEYS_LINE =
  "Some ticket keys in your daily don't exist. Fix or remove them, then post again."

// The stale Alert after a day turn onto a day that already has a post (UI-SPEC U20).
const NEW_DAY_POSTED_TITLE = "A new day started, and today's daily was already posted elsewhere."
const NEW_DAY_POSTED_LINE = "Copy your text, then reload to edit today's daily."

/**
 * `stale_daily` with `revision: null`: the save carried a revision, and today has no post to edit.
 * The server's message says whether a new team day started; the form never reads it and picks its
 * own copy from what it knows (the day it loaded against the team clock, then the reload's day).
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
  // `newDay`: the team day turned and the new day already has a post (written elsewhere), so
  // the Alert says a new day started instead of the info Alert's promise that cannot hold.
  | { code: 'stale_daily'; newDay?: boolean }

/**
 * The line over the fields (D-11, UI-SPEC "Saved state" / "Not posted"), every time in team time:
 * "Posted 10:42 · editable until midnight" (+ " · edited 11:05"), or, with no post, "Due 13:00."
 * before the due time and "Not posted yet · due 13:00" after it. Only a weekday past the due time
 * turns warning; nothing ever calls a post overdue.
 */
const StatusLine = ({
  daily,
  post,
  now,
}: {
  daily: MyDailyResponse
  post: DailyPost | null
  /** The clock the form ticks once a minute, so the due line turns without a refetch. */
  now: number
}) => {
  const { token } = theme.useToken()
  const style = { fontSize: token.fontSizeSM }
  const at = (iso: string) => formatTeamTime(iso, daily.tz)
  if (post) {
    const edited = new Date(post.updated_at).getTime() !== new Date(post.posted_at).getTime()
    return (
      <Text type="secondary" style={style}>
        Posted {at(post.posted_at)} · editable until midnight
        {edited ? ` · edited ${at(post.updated_at)}` : ''}
      </Text>
    )
  }
  const due = at(daily.due_at)
  if (now < new Date(daily.due_at).getTime()) {
    return (
      <Text type="secondary" style={style}>
        Due {due}.
      </Text>
    )
  }
  const warn = isAfterDueOnWeekday(daily.day, daily.due_at, new Date(now))
  return (
    <Text type={warn ? 'warning' : 'secondary'} style={style}>
      Not posted yet · due {due}
    </Text>
  )
}

interface FieldsProps {
  /** The latest `GET /daily/me` answer (refetched on focus and after every save). */
  daily: MyDailyResponse
  /**
   * Reloads every daily read (the `Daily` tag: this form, the day view, a history) and answers
   * this form's fresh `GET /daily/me` (Reload daily, a new team day).
   */
  reload: () => Promise<MyDailyResponse>
  /** The form is mounted but hidden (a past day, a history): no clock, no shortcut. */
  hidden: boolean
}

/**
 * The fields, initialised from `GET /daily/me` and re-initialised from each save's answer. A later
 * refetch re-initialises a clean form silently; it never touches typed text. When it brings a new
 * team day while the form is dirty, the text stays, the loaded revision is dropped and an info
 * Alert says where the text goes (U20): the server decides the day, the form never sends one.
 * The day is not left to window focus: once a minute, and right before every save, the form
 * compares the team day (in the server's `tz`) with the loaded one and refetches when it turned.
 * It asks once per local team day: a device clock on the wrong date disagrees with every answer,
 * so after the server has answered for this local day the form waits for the next one.
 */
const DailyFields = ({ daily, reload: reloadDaily, hidden }: FieldsProps) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const baseId = useId()
  const [seen, setSeen] = useState(daily)
  const [post, setPost] = useState<DailyPost | null>(daily.post)
  const [values, setValues] = useState<Values>(() => valuesOf(daily.post))
  const [problem, setProblem] = useState<Problem | null>(null)
  const [rolledOver, setRolledOver] = useState<string | null>(null)
  const [reloading, setReloading] = useState(false)
  const [putMyDaily, { isLoading: saving }] = usePutMyDailyMutation()
  const inFlight = useRef(false)
  // The same, for render: a refetch that lands mid-save may already carry the save's own revision.
  const [submitting, setSubmitting] = useState(false)
  const fieldRefs = useRef<Partial<Record<Field, TextAreaRef | null>>>({})
  // The team clock, once a minute (the due line, and a day that turned); stopped while hidden.
  // The local team day the server last answered at. An answer whose day differs from it means
  // the device clock disagrees with the server's: asking again before the local day changes
  // would get the same answer (every minute, forever).
  const answeredAt = useRef<string | null>(null)
  useEffect(() => {
    answeredAt.current = teamToday(daily.tz)
  }, [daily])
  /** The local team day when it says the day turned and the server was not asked yet. */
  const turnedDay = (): string | null => {
    const local = teamToday(daily.tz)
    return local !== daily.day && local !== answeredAt.current ? local : null
  }
  const now = useMinuteClock(!hidden, () => {
    // Team midnight passed: reload, and the new day lands through the branch below (U20). The
    // same answer is kept by structural sharing, so the mark is set here too, not only above.
    const local = turnedDay()
    if (local === null) return
    void reloadDaily().then(
      () => {
        answeredAt.current = local
      },
      () => undefined,
    )
  })
  // Dirty against what the server holds: the loaded or last saved post (empty with none).
  const dirty = !sameValues(values, valuesOf(post))

  const adopt = (next: MyDailyResponse) => {
    setPost(next.post)
    setValues(valuesOf(next.post))
    setRolledOver(null)
    setProblem(null)
  }

  // A refetch answered (React's "adjust state when a prop changes" pattern, no effect).
  if (daily !== seen) {
    setSeen(daily)
    if (!dirty && !saving) {
      adopt(daily)
    } else if (daily.day !== seen.day) {
      // A new day under typed text: keep it, forget yesterday's post and its revision.
      setPost(null)
      if (daily.post) {
        // Today already has a post (from another tab or the AI client): posting would fail, so
        // only the stale Alert shows (Copy my text, Reload daily), never "Posting now saves".
        setRolledOver(null)
        setProblem({ code: 'stale_daily', newDay: true })
      } else {
        setRolledOver(daily.day)
        // An earlier stale Alert (a revision-null answer before this reload) no longer holds.
        setProblem((p) => (p?.code === 'stale_daily' ? null : p))
      }
    } else if (!submitting && (daily.post?.revision ?? null) !== (post?.revision ?? null)) {
      // Same day, but the server moved on under typed text (a post appeared or changed
      // elsewhere). Compared with the form's own post, so the refetch after our own save
      // (same revision) never trips it, and never while a save is in flight: a refetch landing
      // then may carry that save's revision before its answer does. The text stays; the stale
      // Alert offers the way out (a real change elsewhere is refused by the save itself).
      setProblem({ code: 'stale_daily' })
    }
  }

  const focusField = (field: Field) => fieldRefs.current[field]?.focus()

  const unknownKeys = problem?.code === 'unknown_ticket_keys' ? keySet(problem.keys) : null
  const inError = (field: Field) =>
    (problem?.code === 'daily_too_long' && problem.field === field) ||
    (unknownKeys !== null && holdsAnyKey(values[field], unknownKeys))

  const submit = async () => {
    // One request at a time; Save daily with nothing changed does nothing (the button is off).
    if (inFlight.current || (post !== null && !dirty)) return
    // A stale Alert the save answers with again keeps its copy (a new day already posted).
    const stale = problem?.code === 'stale_daily' ? problem : { code: 'stale_daily' as const }
    setProblem(null)
    if (SECTIONS.every((s) => values[s.field].trim() === '')) {
      setProblem({ code: 'daily_empty' })
      focusField('progress')
      return
    }
    inFlight.current = true
    setSubmitting(true)
    const wasPosted = post !== null
    try {
      // Right before the save, the team clock: if the day turned since the form loaded, refetch
      // instead of saving, so the "A new day started." Alert shows and the next click posts the
      // text as today's daily. When the server still answers the same day, it decides: save.
      const local = turnedDay()
      if (local !== null) {
        try {
          const fresh = await reloadDaily()
          answeredAt.current = local
          if (fresh.day !== daily.day) return
        } catch {
          // No answer: send the save; the server's stale_daily answer covers a new day.
        }
      }
      // The three texts and, once a post exists, its revision. Never a day or a user: the server
      // decides today's day and writes only the caller's own post (D-10).
      const saved = await putMyDaily({
        dailyPut: { ...values, ...(post ? { revision: post.revision } : {}) },
      }).unwrap()
      setPost(saved)
      setValues(valuesOf(saved))
      setRolledOver(null)
      // A saved post is the latest: no stale Alert outlives it.
      setProblem(null)
      // Focus stays where it was (the button, after a click).
      message.success(wasPosted ? 'Daily saved.' : 'Daily posted.')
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
        const first = SECTIONS.find((s) => holdsAnyKey(values[s.field], unknown))
        if (first) focusField(first.field)
      } else if (code === 'stale_daily' && isNewDay(e)) {
        // No post today to edit: keep the text and drop the loaded post. A team clock past the
        // loaded day means a new day: say so at once. Otherwise the reload decides: a new day
        // lands through the rollover branch above (with the stale Alert if it already has a
        // post); the same day gets the stale Alert, with Reload daily.
        setPost(null)
        const next = teamToday(daily.tz)
        if (next > daily.day) {
          setRolledOver(next)
          void reloadDaily().catch(() => undefined)
        } else {
          try {
            const fresh = await reloadDaily()
            if (fresh.day === daily.day) setProblem(stale)
          } catch {
            setProblem(stale)
          }
        }
      } else if (code === 'stale_daily' || code === 'revision_required') {
        // `revision_required`: the form sent no revision but today already has a post, written
        // somewhere else meanwhile. The same Alert as a stale revision, so the text is not lost.
        setProblem(stale)
      } else {
        // Network and the rest: the shared line as a toast, the text kept.
        message.error(errorMessage(code))
      }
    } finally {
      inFlight.current = false
      setSubmitting(false)
    }
  }

  const copyText = async () => {
    const text = SECTIONS.map((s) => `${s.title}: ${values[s.field]}`).join('\n')
    try {
      await navigator.clipboard.writeText(text)
      message.success('Copied your text.')
    } catch {
      message.error("Couldn't copy. Select the text and copy it by hand.")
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
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      setReloading(false)
    }
  }

  // `daily_too_long` shows under the field `extra.field` names; without a known field, and for
  // `daily_empty`, the line sits above the button.
  const lineField = problem?.code === 'daily_too_long' ? problem.field : null
  const formLine =
    problem?.code === 'daily_empty' || (problem?.code === 'daily_too_long' && lineField === null)
      ? errorMessage(problem.code)
      : null

  return (
    <Flex vertical gap={16}>
      <StatusLine daily={daily} post={post} now={now} />
      {SECTIONS.map((s) => {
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
                {errorMessage('daily_too_long')}
              </Text>
            )}
          </Flex>
        )
      })}
      {/* One Alert at a time: the stale one wins, it carries the way out. */}
      {rolledOver !== null && problem?.code !== 'stale_daily' && (
        <Alert
          type="info"
          showIcon
          title="A new day started."
          description={`Posting now saves this text as today's daily (${formatDayShort(
            rolledOver,
          )}).`}
        />
      )}
      {problem?.code === 'stale_daily' && (
        <Alert
          type="warning"
          showIcon
          title={problem.newDay ? NEW_DAY_POSTED_TITLE : errorMessage('stale_daily')}
          description={problem.newDay ? NEW_DAY_POSTED_LINE : undefined}
          action={
            <Flex gap={8} wrap>
              <Button size="small" onClick={() => void copyText()}>
                Copy my text
              </Button>
              <Button size="small" loading={reloading} onClick={() => void reload()}>
                Reload daily
              </Button>
            </Flex>
          }
        />
      )}
      {problem?.code === 'unknown_ticket_keys' && (
        <Alert
          type="error"
          showIcon
          title={UNKNOWN_KEYS_LINE}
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
          {post ? 'Save daily' : 'Post daily'}
        </Button>
        {dirty && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            Unsaved changes
          </Text>
        )}
        {screens.md && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            Ctrl+Enter to post (⌘+Enter on a Mac)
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
  // Refetched on focus too; the form's own clock catches a day that turns without one (U20).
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
    <Card ref={card} title="Your daily" style={{ maxWidth: 880 }}>
      {/* No form without the loaded post, so a save can never overwrite text it did not show. */}
      {data ? (
        <DailyFields daily={data} reload={reload} hidden={hidden} />
      ) : isError ? (
        <Alert
          type="error"
          showIcon
          title="Couldn't load your daily."
          action={<Button onClick={() => void refetch()}>Reload your daily</Button>}
        />
      ) : (
        <Skeleton active title={false} paragraph={{ rows: 4 }} />
      )}
    </Card>
  )
}
