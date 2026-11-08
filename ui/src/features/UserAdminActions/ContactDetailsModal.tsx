import type { User } from '@/entities/User'

interface Props {
  user: User
  isSelf: boolean
  open: boolean
  onClose: () => void
}

// RED stub (05.1-15 Task 2): replaced by the real modal in GREEN.
export const ContactDetailsModal = (props: Props) => (props.open ? null : null)
