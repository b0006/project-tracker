import { Flex, Tag, Tooltip, Typography } from 'antd'
import { CheckCircleOutlined, EditOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import { reportStatusCopy } from '../../lib/reportStatusCopy'
import type { ReportStatus } from '../../model/types'

interface Props {
  status: ReportStatus
}

const ICONS = {
  EditOutlined: <EditOutlined />,
  CheckCircleOutlined: <CheckCircleOutlined />,
}

/**
 * Where a report stands (D-08, UI-SPEC Color): Not started and Draft are neutral, Submitted is
 * green. Edited after submit keeps the green tag (the last submission is still valid) with a
 * secondary note. Every state carries text, so color is never the only cue.
 */
export const ReportStatusTag = ({ status }: Props) => {
  const { language, t } = useLanguageContext()
  const copy = reportStatusCopy(status, language)
  const tag = (
    <Tag color={copy.color} icon={copy.icon ? ICONS[copy.icon] : undefined}>
      {copy.tag}
    </Tag>
  )
  if (!copy.note) return tag
  return (
    <Flex align="center" gap={4}>
      {tag}
      <Tooltip title={t('report.editedTooltip')}>
        <Typography.Text type="secondary">{copy.note}</Typography.Text>
      </Tooltip>
    </Flex>
  )
}
