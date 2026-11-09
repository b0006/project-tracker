import { Flex, theme, Typography } from 'antd'
import { plural } from '@/shared/lib/plural'

const { Text } = Typography

/**
 * A card title with a 14px secondary count after it (UI-SPEC "Sections card title"); the bare
 * number is named through plural() in its title (`16 sections`).
 */
export const CountTitle = ({ title, count, unit }: { title: string; count: number; unit: string }) => {
  const { token } = theme.useToken()
  return (
    <Flex gap={8} align="baseline">
      <span>{title}</span>
      <Text
        type="secondary"
        title={plural(count, unit)}
        style={{ fontWeight: 400, fontSize: token.fontSize }}
      >
        {count}
      </Text>
    </Flex>
  )
}
