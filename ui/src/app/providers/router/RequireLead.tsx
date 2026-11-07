import type { ReactNode } from 'react'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { Button, Result } from 'antd'
import { selectIsLead } from '@/entities/User'
import { getRouteDashboard } from '@/shared/const/router'

interface Props {
  children: ReactNode
}

/**
 * Lead-only routes (UI-SPEC §1). A member gets the 403 Result in place, inside AppShell, with
 * no redirect: the URL stays and the page says why. It decides from `selectIsLead` alone and
 * does not wait for a server 403, because members can still read the users list. This is UX
 * only; the server refuses every lead-only mutation.
 */
export const RequireLead = ({ children }: Props) => {
  const isLead = useSelector(selectIsLead)
  const navigate = useNavigate()

  if (isLead) return <>{children}</>

  return (
    <Result
      status="403"
      title="Leads only"
      subTitle="Only a team lead can manage users. Ask your lead if a teammate's account needs changing."
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteDashboard())}>
          Go to dashboard
        </Button>
      }
    />
  )
}
