import { useId, useState } from 'react'
import { App, Button, Card, Flex, Input, Skeleton, Typography, theme } from 'antd'
import {
  useGetMyDailyQuery,
  usePutMyDailyMutation,
  type DailyPost,
  type MyDailyResponse,
} from '@/entities/Daily'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Title, Text } = Typography

// The server's per-section cap (05.4-08 `daily_service.MAX_SECTION`); past it the counter turns
// red and the request is still sent, so the server's `daily_too_long` answers (05.4-10).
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

/** The fields, initialised once from what `GET /daily/me` returned. */
const DailyFields = ({ initial }: { initial: MyDailyResponse }) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const baseId = useId()
  const [post, setPost] = useState<DailyPost | null>(initial.post)
  const [values, setValues] = useState<Values>(() => valuesOf(initial.post))
  const [putMyDaily, { isLoading: saving }] = usePutMyDailyMutation()

  const save = async () => {
    if (saving) return
    const wasPosted = post !== null
    try {
      // The three texts and, once a post exists, its revision. Never a day or a user: the server
      // decides today's day and writes only the caller's own post (D-10).
      const saved = await putMyDaily({
        dailyPut: { ...values, ...(post ? { revision: post.revision } : {}) },
      }).unwrap()
      setPost(saved)
      setValues(valuesOf(saved))
      message.success(wasPosted ? 'Daily saved.' : 'Daily posted.')
    } catch (e) {
      // Every save error gets its own state in 05.4-10; until then the shared copy, text kept.
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  return (
    <Flex vertical gap={16}>
      {SECTIONS.map((s) => {
        const headingId = `${baseId}-${s.field}-title`
        const helperId = `${baseId}-${s.field}-helper`
        return (
          <Flex vertical gap={4} key={s.field}>
            <Title level={5} id={headingId} style={{ margin: 0 }}>
              {s.title}
            </Title>
            <Text type="secondary" id={helperId} style={{ fontSize: token.fontSizeSM }}>
              {s.helper}
            </Text>
            <Input.TextArea
              aria-labelledby={headingId}
              aria-describedby={helperId}
              value={values[s.field]}
              placeholder={s.placeholder}
              autoSize={{ minRows: 2, maxRows: 10 }}
              count={{
                show: ({ count }) => `${fmt(count)} / ${fmt(SECTION_MAX)}`,
                max: SECTION_MAX,
              }}
              onChange={(e) => setValues((v) => ({ ...v, [s.field]: e.target.value }))}
            />
          </Flex>
        )
      })}
      <Flex>
        <Button type="primary" loading={saving} onClick={() => void save()}>
          {post ? 'Save daily' : 'Post daily'}
        </Button>
      </Flex>
    </Flex>
  )
}

/**
 * Today's daily for the signed-in user (D-10, D-13; UI-SPEC "Daily page", Interaction Contract 7):
 * Progress, Blocker and Help, saved only by the button (no autosave). 05.4-10 adds the due and
 * saved lines and every save and load error state.
 */
export const PostDailyForm = () => {
  const { data, isLoading } = useGetMyDailyQuery()
  return (
    <Card title="Your daily" style={{ maxWidth: 880 }}>
      {/* No form without the loaded post, so a save can never overwrite text it did not show. */}
      {data ? (
        <DailyFields initial={data} />
      ) : isLoading ? (
        <Skeleton active title={false} paragraph={{ rows: 4 }} />
      ) : null}
    </Card>
  )
}
