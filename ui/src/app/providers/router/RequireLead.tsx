import type { ReactNode } from 'react'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { Button, Result } from 'antd'
import { selectIsLead } from '@/entities/User'
import { getRouteDashboard } from '@/shared/const/router'

interface Props {
  children: ReactNode
  /** Why the page is lead-only. Defaults to the Users page copy. */
  subTitle?: ReactNode
  /** The way out (primary button). Defaults to Go to dashboard. */
  action?: { label: string; to: string }
}

const USERS_SUBTITLE =
  "Only a team lead can manage users. Ask your lead if a teammate's account needs changing."

/**
 * Lead-only routes (UI-SPEC §1, U23). A member gets the 403 Result in place, inside AppShell,
 * with no redirect: the URL stays and the page says why. Each route can say it its own way
 * (`subTitle`, `action`). It decides from `selectIsLead` alone and does not wait for a server
 * 403. This is UX only; the server refuses every lead-only read and write.
 */
export const RequireLead = ({ children, subTitle = USERS_SUBTITLE, action }: Props) => {
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()

  if (isLead) return <>{children}</>

  const { label, to } = action ?? { label: 'Go to dashboard', to: getRouteDashboard() }
  return (
    <Result
      status="403"
      title="Leads only"
      subTitle={subTitle}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(to)}>
          {label}
        </Button>
      }
    />
  )
}
