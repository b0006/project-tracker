import { Alert, Button, Flex, Skeleton, Typography, theme } from 'antd'
import { useListDocCommentsQuery } from '@/entities/Doc'
import { DocCommentForm, DocCommentItem } from '@/features/DocComments'
import { useLanguageContext } from '@/shared/lib/language'

const { Text, Title } = Typography

interface Props {
  pageId: number
}

/**
 * The page's Comments (UI-SPEC "Comments", Contract 11): its own query, so it loads and fails on
 * its own while the page stays readable. Oldest first, then the form. DocView hides the section
 * while an old version is shown (U24: comments belong to the page, not a version).
 */
export const CommentsSection = ({ pageId }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  // `currentData`: never another page's comments while this page's list loads (WR-01).
  const { currentData: data, isLoading, isFetching, isError, refetch } = useListDocCommentsQuery({
    pageId,
  })
  const comments = data?.items ?? []

  let list
  if (isLoading || (!data && isFetching)) {
    list = <Skeleton active avatar paragraph={{ rows: 2 }} />
  } else if (isError && !data) {
    list = (
      <Alert
        type="error"
        showIcon
        title={t('docs.commentsLoadError')}
        action={<Button onClick={() => void refetch()}>{t('docs.reloadComments')}</Button>}
      />
    )
  } else if (comments.length === 0) {
    list = (
      <Text type="secondary" style={{ fontSize: token.fontSize }}>
        {t('docs.commentsEmpty')}
      </Text>
    )
  } else {
    list = (
      <Flex vertical gap={16}>
        {comments.map((c) => (
          <DocCommentItem key={c.id} comment={c} />
        ))}
      </Flex>
    )
  }

  return (
    // `:` is never in a heading anchor (the slugger drops it), so no body heading can take this id.
    <section aria-labelledby={`doc:comments:${pageId}`} style={{ marginTop: 16 }}>
      <Title level={5} id={`doc:comments:${pageId}`} style={{ marginTop: 0 }}>
        {t('docs.commentsTitle')}
      </Title>
      <Flex vertical gap={16}>
        {list}
        <DocCommentForm pageId={pageId} />
      </Flex>
    </section>
  )
}
