import { Tag } from 'antd'

interface Props {
  isLead: boolean
}

// UI-SPEC "Color: role tag": lead is the purple preset, member the neutral default, so the
// accent color stays reserved for actions. Callers decide `isLead` with isLeadUser().
export const RoleTag = ({ isLead }: Props) =>
  isLead ? <Tag color="purple">lead</Tag> : <Tag>member</Tag>
