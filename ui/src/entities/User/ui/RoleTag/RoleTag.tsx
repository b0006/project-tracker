import { Tag } from 'antd'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  isLead: boolean
  subLead?: boolean
}

// UI-SPEC "Color: role tag": lead is the purple preset, sub-lead the same hue outlined ("some lead
// power, not a lead"), member the neutral default, so the accent color stays reserved for actions.
// Always exactly one tag. Callers decide with isLeadUser() / isSubLead(). The tag words are the
// role display names (13-12); the role tech values (`lead`/`member`) never reach this component.
export const RoleTag = ({ isLead, subLead = false }: Props) => {
  const { t } = useLanguageContext()
  if (isLead) return <Tag color="purple">{t('users.roleLead')}</Tag>
  if (subLead)
    return (
      <Tag color="purple" variant="outlined">
        {t('users.roleSubLead')}
      </Tag>
    )
  return <Tag>{t('users.roleMember')}</Tag>
}
