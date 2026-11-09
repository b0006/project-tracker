import { Flex, Typography, theme } from 'antd'
import { PostDailyForm } from '@/features/PostDaily'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'

const { Title, Text } = Typography

/**
 * The async daily (D-13; UI-SPEC "Daily page (/daily)", Interaction Contract 6): today's form for
 * everyone. The team's posts and the day navigator fill the slot under the form in 05.4-11, the
 * person history in 05.4-12.
 */
export const DailyPage = () => {
  useDocumentTitle(`Daily · ${APP_NAME}`)
  const { token } = theme.useToken()
  return (
    <Flex vertical gap={24}>
      <div style={{ minWidth: 0 }}>
        <Title level={3} style={{ margin: 0 }}>
          Daily
        </Title>
        <Text type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
          Progress, blockers and help, written once a day instead of a meeting. Mention tickets as
          UL-41.
        </Text>
      </div>
      <PostDailyForm />
    </Flex>
  )
}
