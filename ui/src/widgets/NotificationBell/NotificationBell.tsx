import { useState } from 'react'
import { Badge, Button } from 'antd'
import { BellOutlined } from '@ant-design/icons'
import { useUnreadCountQuery } from '@/entities/Notification'
import { useLanguageContext } from '@/shared/lib/language'
import { NotificationsPanel } from '@/widgets/NotificationsPanel'

export const NotificationBell = () => {
  const [open, setOpen] = useState(false)
  const { t } = useLanguageContext()
  // Poll every 30s. Gently invalidated by any mutation via RTK Query tags too.
  const { data } = useUnreadCountQuery(undefined, { pollingInterval: 30_000 })
  const count = data?.count ?? 0

  return (
    <>
      <Badge count={count} overflowCount={99} size="small">
        <Button
          type="text"
          shape="circle"
          icon={<BellOutlined style={{ fontSize: 18 }} />}
          onClick={() => setOpen(true)}
          aria-label={t('notifications.bellLabel')}
        />
      </Badge>
      <NotificationsPanel open={open} onClose={() => setOpen(false)} />
    </>
  )
}
