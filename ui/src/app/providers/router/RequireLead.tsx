import type { ReactNode } from 'react'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { Button, Result } from 'antd'
import { selectIsLead } from '@/entities/User'
import { getRouteRoot } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  children: ReactNode
  /** Why the page is lead-only. Defaults to the Users page copy. */
  subTitle?: ReactNode
  /** The way out (primary button). Defaults to Go to my work (Home). */
  action?: { label: string; to: string }
}

/**
 * Lead-only routes (UI-SPEC §1, U23). A member gets the 403 Result in place, inside AppShell,
 * with no redirect: the URL stays and the page says why. Each route can say it its own way
 * (`subTitle`, `action`). It decides from `selectIsLead` alone and does not wait for a server
 * 403. This is UX only; the server refuses every lead-only read and write.
 */
export const RequireLead = ({ children, subTitle, action }: Props) => {
  const { t } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()

  if (isLead) return <>{children}</>

  const { label, to } = action ?? { label: t('common.goToMyWorkLower'), to: getRouteRoot() }
  return (
    <Result
      status="403"
      title={t('common.leadsOnly')}
      subTitle={subTitle ?? t('users.leadOnlySubTitle')}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(to)}>
          {label}
        </Button>
      }
    />
  )
}
