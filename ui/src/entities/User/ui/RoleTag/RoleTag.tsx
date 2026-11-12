import { Tag } from 'antd'

interface Props {
  isLead: boolean
  subLead?: boolean
}

// UI-SPEC "Color: role tag": lead is the purple preset, sub-lead the same hue outlined ("some lead
// power, not a lead"), member the neutral default, so the accent color stays reserved for actions.
// Always exactly one tag. Callers decide with isLeadUser() / isSubLead().
export const RoleTag = ({ isLead, subLead = false }: Props) => {
  if (isLead) return <Tag color="purple">lead</Tag>
  if (subLead)
    return (
      <Tag color="purple" variant="outlined">
        sub-lead
      </Tag>
    )
  return <Tag>member</Tag>
}
