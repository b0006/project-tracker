import { Tag, theme } from 'antd'
import { CheckCircleFilled, CloseCircleOutlined, StopOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'

/**
 * ✓ / ✗ beside a need (Phase 9 D-02, UI-SPEC P6): a closed need is a check (green for DONE,
 * secondary for WONTFIX, whose `WontFixTag` carries the attention), an open one a cross in the
 * warning hue of the `Blocked by` hourglass. The meaning is in the accessible name, not the color.
 */
export const NeedStateIcon = ({ status }: { status: string }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  if (status === 'DONE') {
    return (
      <CheckCircleFilled
        role="img"
        aria-label={t('ticket.closedMark')}
        style={{ color: token.colorSuccess }}
      />
    )
  }
  if (status === 'WONTFIX') {
    return (
      <CheckCircleFilled
        role="img"
        aria-label={t('ticket.wontFixMark')}
        style={{ color: token.colorTextSecondary }}
      />
    )
  }
  return (
    <CloseCircleOutlined role="img" aria-label={t('ticket.openMark')} style={{ color: token.colorWarning }} />
  )
}

/**
 * `won't fix` on a need closed as WONTFIX (D-02, UI-SPEC P7): closed, so it no longer blocks,
 * but worth noticing. It replaces the WONTFIX status tag on that row, so it is not shown twice.
 */
export const WontFixTag = () => {
  const { t } = useLanguageContext()
  return (
    <Tag
      variant="outlined"
      color="warning"
      icon={<StopOutlined aria-hidden />}
      style={{ marginInlineEnd: 0 }}
    >
      {t('ticket.wontFixTag')}
    </Tag>
  )
}
